import os
import mimetypes
import boto3
from botocore.config import Config
from urllib.parse import quote

S3_BUCKET = os.getenv("S3_BUCKET", os.getenv("MINIO_BUCKET", "user-photos"))
S3_ENDPOINT = os.getenv("S3_ENDPOINT", os.getenv("MINIO_ENDPOINT", "")).rstrip("/")
S3_REGION = os.getenv("S3_REGION", "us-east-1")
S3_ACCESS_KEY_ID = os.getenv("S3_ACCESS_KEY_ID", os.getenv("MINIO_ROOT_USER", ""))
S3_SECRET_ACCESS_KEY = os.getenv("S3_SECRET_ACCESS_KEY", os.getenv("MINIO_ROOT_PASSWORD", ""))
S3_USE_SSL = os.getenv("S3_USE_SSL", "true").lower() == "true"
S3_ADDRESSING_STYLE = os.getenv("S3_ADDRESSING_STYLE", "path")

S3_PUBLIC_BASE_URL = os.getenv(
    "S3_PUBLIC_BASE_URL",
    os.getenv("MINIO_PUBLIC_BASE_URL", S3_ENDPOINT)
).rstrip("/")

MINIO_CONSOLE_BASE_URL = os.getenv("MINIO_CONSOLE_BASE_URL", "").rstrip("/")

_session = boto3.session.Session()
s3_client = _session.client(
    "s3",
    endpoint_url=S3_ENDPOINT or None,
    aws_access_key_id=S3_ACCESS_KEY_ID,
    aws_secret_access_key=S3_SECRET_ACCESS_KEY,
    region_name=S3_REGION,
    use_ssl=S3_USE_SSL,
    config=Config(signature_version="s3v4", s3={"addressing_style": S3_ADDRESSING_STYLE}),
)

def guess_content_type(path_or_name: str) -> str:
    ctype, _ = mimetypes.guess_type(path_or_name)
    return ctype or "application/octet-stream"

def build_public_url(object_key: str) -> str:
    key = object_key.lstrip("/")

    if MINIO_CONSOLE_BASE_URL:
        encoded_prefix = quote(key, safe="")
        return (
            f"{MINIO_CONSOLE_BASE_URL}/api/v1/buckets/{S3_BUCKET}"
            f"/objects/download?preview=true&prefix={encoded_prefix}&version_id=null"
        )

    encoded_key = quote(key, safe="/")
    return f"{S3_PUBLIC_BASE_URL}/{S3_BUCKET}/{encoded_key}"

def upload_file(file_path: str, object_name: str | None = None) -> str:
    import os as _os
    if object_name is None:
        object_name = _os.path.basename(file_path)

    content_type = guess_content_type(file_path)

    s3_client.upload_file(
        Filename=file_path,
        Bucket=S3_BUCKET,
        Key=object_name,
        ExtraArgs={
            "ContentType": content_type,
            "ContentDisposition": "inline",
            "CacheControl": "public, max-age=31536000"
        },
    )
    print(f"✅ Upload sukses: s3://{S3_BUCKET}/{object_name} ({content_type})")
    return object_name

def upload_from_bytes(file_content: bytes, object_name: str, content_type: str) -> str:
    try:
        s3_client.put_object(
            Bucket=S3_BUCKET,
            Key=object_name,
            Body=file_content,
            ContentType=content_type,
            ContentDisposition="inline",
            CacheControl="public, max-age=31536000"
        )
        print(f"✅ Upload sukses dari bytes: s3://{S3_BUCKET}/{object_name} ({content_type})")
        return object_name
    except Exception as e:
        print(f"ERROR: Gagal mengunggah dari bytes: {e}")
        raise

def download_file(object_name: str) -> bytes | None:
    try:
        response = s3_client.get_object(Bucket=S3_BUCKET, Key=object_name)
        return response['Body'].read()
    except s3_client.exceptions.NoSuchKey:
        print(f"ERROR: File tidak ditemukan di S3: s3://{S3_BUCKET}/{object_name}")
        return None
    except Exception as e:
        print(f"ERROR: Gagal mengunduh dari S3: {e}")
        return None

def ensure_inline_metadata(object_key: str, content_type: str | None = None) -> None:
    if not content_type:
        content_type = guess_content_type(object_key)

    s3_client.copy_object(
        Bucket=S3_BUCKET,
        CopySource={"Bucket": S3_BUCKET, "Key": object_key},
        Key=object_key,
        Metadata={
            "Content-Type": content_type,
            "Content-Disposition": "inline",
            "Cache-Control": "public, max-age=31536000",
        },
        MetadataDirective="REPLACE",
    )
    print(f"🛠️ Metadata diperbarui: s3://{S3_BUCKET}/{object_key} -> inline/{content_type}")
