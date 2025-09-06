# import uuid
# from sqlalchemy.orm import Session
# from app.db.session import SessionLocal

# from app.schemas.user_analysis_result import UserAnalysisResultCreate
# from app.schemas.order import OrderUpdate

# from app.services.analysis.face_shape_services import face_shape_service
# from app.services.analysis.bmi_service import BMIService
# from app.services.analysis.color_tone_services import color_tone_service
# from app.services.storage.storage_service import download_file

# from app.repositories.order_repository import OrderRepositoryImpl
# from app.repositories.user_analysis_result_repository import UserAnalysisResultRepositoryImpl
# from app.repositories.face_shape_repository import FaceShapeRepositoryImpl
# from app.repositories.color_analysis_repository import ColorAnalysisRepositoryImpl
# from app.repositories.bmi_repository import BMICategoryRepositoryImpl

# def run_full_analysis_task(order_id: uuid.UUID):
#     db: Session = SessionLocal()
#     try:
#         order_repo = OrderRepositoryImpl(db)
#         result_repo = UserAnalysisResultRepositoryImpl(db)
#         face_shape_repo = FaceShapeRepositoryImpl(db)
#         color_analysis_repo = ColorAnalysisRepositoryImpl(db)
#         bmi_repo = BMICategoryRepositoryImpl(db)

#         order = order_repo.get_by_id(order_id)
#         if not order or not order.input_data:
#             print(f"Error: Order {order_id} atau input_data tidak ditemukan.")
#             return

#         input_data = order.input_data
        
#         original_photo_key = input_data['original_photo_key']
#         file_content = download_file(original_photo_key)
#         if not file_content:
#             order_repo.update(order_id, OrderUpdate(status='ANALYSIS_FAILED'))
#             return

#         bmi_service = BMIService(bmi_repo=bmi_repo)

#         face_shape_result = face_shape_service.predict(image_bytes=file_content)
#         color_tone_result = color_tone_service.detect(image_bytes=file_content)
#         bmi_result = bmi_service.calculate_bmi(input_data['berat_badan'], input_data['tinggi_badan'])
        
#         face_shape_record = face_shape_repo.get_by_name(face_shape_result.get("label"))
#         color_analysis_record = color_analysis_repo.get_by_name(color_tone_result.get("category"))
#         bmi_category = bmi_result.get("category")

#         analysis_details = {"face_shape": face_shape_result, "bmi": bmi_result, "color_tone": color_tone_result}

#         new_analysis_data = UserAnalysisResultCreate(
#             user_id=order.user_id,
#             analysis_details=analysis_details,
#             is_final_result=True,
#             face_shape_id=face_shape_record.id if face_shape_record else None,
#             color_analysis_id=color_analysis_record.id if color_analysis_record else None,
#             body_shape_id=input_data['body_shape_id'],
#             bmi_category_id=bmi_category.get("id") if bmi_category else None,
#         )
#         created_result = result_repo.create(new_analysis_data)

#         order_repo.update(
#             order_id,
#             OrderUpdate(status='COMPLETED', analysis_result_id=created_result.id)
#         )
#         print(f"Analisis untuk order {order_id} selesai. Result ID: {created_result.id}")
#     except Exception as e:
#         print(f"Error dalam background task analisis untuk order {order_id}: {e}")
#         if 'order_repo' in locals():
#             order_repo.update(order_id, OrderUpdate(status='ANALYSIS_FAILED'))
#     finally:
#         db.close()