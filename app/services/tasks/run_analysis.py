import uuid
from datetime import datetime
from typing import Dict, Any, Optional
import os

from app.services.analysis.face_shape_services import face_shape_service
from app.services.analysis.bmi_service import BMIService
from app.services.analysis.color_tone_services import ColorToneService
from app.services.analysis.face_landmark_service import face_landmark_service
from app.services.analysis.celebrity_match_services import CelebrityMatchService

from app.services.storage.storage_service import upload_file, build_public_url
from app.utils.storage_path import to_object_key

from app.schemas.user_analysis_result import UserAnalysisResultCreate
from app.schemas.user_photo import UserPhotoCreate

from app.repositories.user_analysis_result_repository import UserAnalysisResultRepository
from app.repositories.face_shape_repository import FaceShapeRepository
from app.repositories.color_analysis_repository import ColorAnalysisRepository
from app.repositories.body_shape_repository import BodyShapeRepository
from app.repositories.user_photo_repository import UserPhotoRepository
from app.repositories.bmi_repository import BMICategoryRepository
from app.repositories.celebrity_repository import CelebrityRepository

async def run_full_analysis_core(
    *,
    user_id: uuid.UUID,
    tinggi_badan: float,
    berat_badan: float,
    umur: int,
    body_shape_id: uuid.UUID,
    file_content: bytes,
    foto_filename: str,
    foto_mime: str,
    result_repo: UserAnalysisResultRepository,
    face_shape_repo: FaceShapeRepository,
    color_analysis_repo: ColorAnalysisRepository,
    body_shape_repo: BodyShapeRepository,
    photo_repo: UserPhotoRepository,
    bmi_repo: BMICategoryRepository,
    # celebrity_repo: CelebrityRepository,
) -> Dict[str, Any]:

    bmi_service = BMIService(bmi_repo=bmi_repo)
    color_tone_service = ColorToneService()
    celebrity_service = CelebrityMatchService()
    BUCKET_NAME = os.getenv("S3_BUCKET", os.getenv("MINIO_BUCKET", "user-photos"))

    face_shape_result = face_shape_service.predict(image_bytes=file_content)
    color_tone_result = color_tone_service.detect(image_bytes=file_content)
    bmi_value = bmi_service.calculate_bmi_value(berat_badan, tinggi_badan)
    bmi_result = bmi_service.calculate_bmi(berat_badan, tinggi_badan)
    bmi_category = bmi_service.classify_bmi(bmi_value)
    bmi_category_id = bmi_category.id if bmi_category else None

    face_shape_record = face_shape_repo.get_by_name(face_shape_result.get("label"))
    color_analysis_record = color_analysis_repo.get_by_name(color_tone_result.get("category"))
    
    celebrity_id: Optional[uuid.UUID] = None
    if face_shape_record and color_analysis_record:
        celebrity_id = celebrity_service.find_celebrity_match_id(
            face_shape_id=face_shape_record.id,
            color_analysis_id=color_analysis_record.id
        )

    analysis_details = {
        "face_shape": face_shape_result,
        "bmi": bmi_result,
        "color_tone": color_tone_result,
        "user_input": {"age": umur, "height": tinggi_badan, "weight": berat_badan},
        "matched_celebrity_id": str(celebrity_id) if celebrity_id else None
    }

    new_analysis_data = UserAnalysisResultCreate(
        user_id=user_id,
        analysis_details=analysis_details,
        is_final_result=True,
        face_shape_id=face_shape_record.id if face_shape_record else None,
        color_analysis_id=color_analysis_record.id if color_analysis_record else None,
        body_shape_id=body_shape_id,
        bmi_category_id=bmi_category_id,
        celebrity_id=celebrity_id 
    )
    created_result = result_repo.create(new_analysis_data)
    analysis_result_id = created_result.id

    # Fixed: Upload original photo with consistent path format
    tmp_orig = f"/tmp/{foto_filename}"
    with open(tmp_orig, "wb") as f:
        f.write(file_content)
    original_key = upload_file(
        tmp_orig,
        object_name=f"{analysis_result_id}/face_original_{foto_filename}"
    )
    
    # Fixed: Generate proper public URL
    original_url = build_public_url(original_key)

    photo_repo.create(UserPhotoCreate(
        analysis_result_id=analysis_result_id,
        photo_type="face_original",
        file_path=original_url,  # Store full URL instead of key
        original_filename=foto_filename,
        file_size=len(file_content),
        mime_type=foto_mime
    ))

    annotated_bytes, blendshape_data = face_landmark_service.analyze_and_annotate(file_content)
    tmp_annot = f"/tmp/annotated_{foto_filename}.png"
    with open(tmp_annot, "wb") as f:
        f.write(annotated_bytes)

    annotated_key = upload_file(
        tmp_annot,
        object_name=f"{analysis_result_id}/annotated_{foto_filename}.png"
    )
    
    # Fixed: Generate proper public URL for annotated image
    annotated_url = build_public_url(annotated_key)

    photo_repo.create(UserPhotoCreate(
        analysis_result_id=analysis_result_id,
        photo_type="face_landmarked",
        file_path=annotated_url,  # Store full URL instead of key
        original_filename=f"annotated_{foto_filename}.png",
        file_size=len(annotated_bytes),
        mime_type="image/png",
        is_processed=True,
        analysis_metadata=blendshape_data,
        processed_at=datetime.utcnow()
    ))

    # Clean up temporary files
    try:
        os.remove(tmp_orig)
        os.remove(tmp_annot)
    except Exception as e:
        print(f"Warning: Could not clean up temp files: {e}")

    return {
        "message": "Analysis completed and results saved successfully.",
        "analysis_result_id": analysis_result_id
    }