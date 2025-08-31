from urllib.parse import urlparse, unquote

def to_object_key(url_or_path: str, bucket_name: str) -> str:
    if not url_or_path:
        return url_or_path

    path = url_or_path
    if url_or_path.startswith("http://") or url_or_path.startswith("https://"):
        parsed = urlparse(url_or_path)
        path = parsed.path or ""

    path = unquote(path.lstrip("/"))
    if bucket_name and path.startswith(f"{bucket_name}/"):
        path = path[len(bucket_name) + 1:]
    return path
