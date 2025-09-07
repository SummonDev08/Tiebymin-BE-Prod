import uuid
from datetime import datetime
import os
from sqlalchemy.orm import Session
from app.db.session import SessionLocal

from app.schemas.user_analysis_result import UserAnalysisResultCreate
from app.schemas.user_photo import UserPhotoCreate
from app.schemas.order import OrderUpdate

from app.services.analysis.face_shape_services import face_shape_service
from app.services.analysis.bmi_service import BMIService
from app.services.analysis.color_tone_services import color_tone_service
from app.services.analysis.face_landmark_service import face_landmark_service
from app.services.analysis.celebrity_match_services import CelebrityMatchService
from app.services.storage.storage_service import upload_from_bytes, download_file

from app.repositories.order_repository import OrderRepositoryImpl
from app.repositories.user_analysis_result_repository import UserAnalysisResultRepositoryImpl
from app.repositories.face_shape_repository import FaceShapeRepositoryImpl
from app.repositories.color_analysis_repository import ColorAnalysisRepositoryImpl
from app.repositories.bmi_repository import BMICategoryRepositoryImpl
from app.repositories.celebrity_repository import CelebrityRepositoryImpl
from app.repositories.user_photo_repository import UserPhotoRepositoryImpl

def run_full_analysis_task(order_id: uuid.UUID):
    print(f"✅ [BG Task] Dimulai untuk Order ID: {order_id}")
    db: Session = SessionLocal()
    try:
        order_repo = OrderRepositoryImpl(db)
        result_repo = UserAnalysisResultRepositoryImpl(db)
        face_shape_repo = FaceShapeRepositoryImpl(db)
        color_analysis_repo = ColorAnalysisRepositoryImpl(db)
        photo_repo = UserPhotoRepositoryImpl(db)
        bmi_repo = BMICategoryRepositoryImpl(db)
        celebrity_repo = CelebrityRepositoryImpl(db)
        
        order = order_repo.get_by_id(order_id)
        if not order or not order.input_data:
            print(f"❌ [BG Task] Error: Order {order_id} atau input_data tidak ditemukan.")
            return

        input_data = order.input_data
        original_photo_key = input_data.get('original_photo_key')
        if not original_photo_key:
            order_repo.update(order_id, OrderUpdate(status='ANALYSIS_FAILED'))
            return

        print(f"  [BG Task] Mengunduh foto asli: {original_photo_key}...")
        file_content = download_file(original_photo_key)
        if not file_content:
            print(f"❌ [BG Task] Error: Gagal mengunduh foto {original_photo_key}.")
            order_repo.update(order_id, OrderUpdate(status='ANALYSIS_FAILED'))
            return
        print(f"  [BG Task] Foto asli berhasil diunduh.")

        # --- Proses Analisis Utama ---
        # (Kode ini tidak diubah)
        bmi_service = BMIService(bmi_repo=bmi_repo)
        celebrity_service = CelebrityMatchService(celebrity_repo=celebrity_repo)
        face_shape_result = face_shape_service.predict(image_bytes=file_content)
        color_tone_result = color_tone_service.detect(image_bytes=file_content)
        bmi_value = bmi_service.calculate_bmi_value(input_data['berat_badan'], input_data['tinggi_badan'])
        bmi_result = bmi_service.calculate_bmi(input_data['berat_badan'], input_data['tinggi_badan'])
        bmi_category = bmi_service.classify_bmi(bmi_value)
        face_shape_record = face_shape_repo.get_by_name(face_shape_result.get("label"))
        color_analysis_record = color_analysis_repo.get_by_name(color_tone_result.get("category"))
        celebrity_id = celebrity_service.find_celebrity_match_id(
            face_shape_id=face_shape_record.id if face_shape_record else None,
            color_analysis_id=color_analysis_record.id if color_analysis_record else None
        )
        analysis_details = {"face_shape": face_shape_result, "bmi": bmi_result, "color_tone": color_tone_result}
        new_analysis_data = UserAnalysisResultCreate(
            user_id=order.user_id, analysis_details=analysis_details, is_final_result=True,
            face_shape_id=face_shape_record.id if face_shape_record else None,
            color_analysis_id=color_analysis_record.id if color_analysis_record else None,
            body_shape_id=input_data['body_shape_id'],
            bmi_category_id=bmi_category.id if bmi_category else None,
            celebrity_id=celebrity_id
        )
        created_result = result_repo.create(new_analysis_data)
        analysis_result_id = created_result.id
        print(f"  [BG Task] Hasil analisis utama berhasil dibuat. ID: {analysis_result_id}")

        # --- Proses dan Penyimpanan Foto Landmarked ---
        print("  [BG Task] Memulai proses landmarking wajah...")
        annotated_bytes, blendshape_data = face_landmark_service.analyze_and_annotate(file_content)
        print("  [BG Task] Proses landmarking wajah SELESAI.")

        original_filename = input_data.get("original_photo_filename", "photo.jpg")
        annotated_filename = f"annotated_{original_filename}.png"
        annotated_key = f"analysis/{analysis_result_id}/{annotated_filename}"
        
        print(f"  [BG Task] Mengunggah foto ber-landmark ke: {annotated_key}...")
        upload_from_bytes(annotated_bytes, annotated_key, "image/png")
        print("  [BG Task] Foto ber-landmark BERHASIL diunggah.")

        print("  [BG Task] Membuat record database untuk foto ber-landmark...")
        photo_repo.create(UserPhotoCreate(
            analysis_result_id=analysis_result_id,
            photo_type="face_landmarked",
            file_path=annotated_key,        
            original_filename=annotated_filename,
            file_size=len(annotated_bytes),
            mime_type="image/png",
            is_processed=True,
            analysis_metadata=blendshape_data,
            processed_at=datetime.utcnow()
        ))
        print("  [BG Task] Record database BERHASIL dibuat.")
        
        order_repo.update(order_id, OrderUpdate(status='COMPLETED', analysis_result_id=analysis_result_id))
        print(f"✅ [BG Task] Analisis untuk order {order_id} berhasil diselesaikan.")
    
    except Exception as e:
        print(f"❌ [BG Task] Error dalam background task analisis untuk order {order_id}: {e}")
        if 'order_repo' in locals():
            order_repo.update(order_id, OrderUpdate(status='ANALYSIS_FAILED'))
    finally:
        db.close()