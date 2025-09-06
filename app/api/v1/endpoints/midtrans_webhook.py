from fastapi import APIRouter, Request, Depends, BackgroundTasks
from datetime import datetime
import uuid, hashlib

from sqlalchemy.orm import Session
from app.db.session import get_db
from app.core.config import settings

from app.repositories.order_repository import OrderRepository
from app.repositories.payment_repository import PaymentRepository
from app.dependencies.dependencies import (
    get_order_repository,
    get_payment_repository,
    get_user_analysis_result_repository,
    get_face_shape_repository,
    get_color_analysis_repository,
    get_body_shape_repository,
    get_user_photo_repository,
    get_bmi_repository,
    get_celebrity_repository,
)

from app.models.payment import PaymentModel
from app.services.tasks.run_analysis import run_full_analysis_core

router = APIRouter(prefix="/payments/midtrans", tags=["Payments"])

def verify_midtrans_signature(payload: dict) -> bool:
    expected_raw = f"{payload.get('order_id')}{payload.get('status_code')}{payload.get('gross_amount')}{settings.MIDTRANS_SERVER_KEY}"
    expected_sig = hashlib.sha512(expected_raw.encode("utf-8")).hexdigest()
    return expected_sig == payload.get("signature_key")

@router.post("/webhook")
async def midtrans_webhook(
    request: Request,
    background: BackgroundTasks,
    order_repo: OrderRepository = Depends(get_order_repository),
    payment_repo: PaymentRepository = Depends(get_payment_repository),
    db: Session = Depends(get_db),

    # repos analisis:
    result_repo=Depends(get_user_analysis_result_repository),
    face_shape_repo=Depends(get_face_shape_repository),
    color_analysis_repo=Depends(get_color_analysis_repository),
    body_shape_repo=Depends(get_body_shape_repository),
    photo_repo=Depends(get_user_photo_repository),
    bmi_repo=Depends(get_bmi_repository),
    celebrity_repo=Depends(get_celebrity_repository),
):
    payload = await request.json()

    # 1) Verifikasi signature
    if not verify_midtrans_signature(payload):
        # Signature salah -> balas 200 supaya Midtrans tidak retry spam, tapi kita abaikan
        return {"ok": True}

    order_id_str = payload.get("order_id", "")
    try:
        raw_uuid = order_id_str.split("ORDER-")[1]
        order_id = uuid.UUID(raw_uuid)
    except Exception:
        return {"ok": True}

    order = order_repo.get_by_id(order_id)
    if not order:
        return {"ok": True}

    # 2) Idempotensi sederhana
    if order.status in ("PAID", "ANALYZING", "DONE"):
        return {"ok": True}

    transaction_status = payload.get("transaction_status")
    fraud_status = payload.get("fraud_status")

    is_success = (
        transaction_status == "settlement" or
        (transaction_status == "capture" and fraud_status == "accept")
    )

    # 3) Update payment terbaru
    payment = payment_repo.get_latest_by_order(order.id)
    if not payment:
        payment = PaymentModel(
            order_id=order.id,
            payment_gateway="midtrans",
            gateway_transaction_id=payload.get("transaction_id", ""),
            status="PENDING",
            amount=order.final_amount,
            payment_details=payload,
        )
        payment_repo.create(payment)

    payment.payment_details = payload
    if is_success:
        payment.status = "PAID"
        payment.paid_at = datetime.utcnow()
    else:
        payment.status = (transaction_status or "FAILED").upper()
    payment_repo.update(payment)

    # 4) Kalau belum sukses, tidak jalankan analisis
    if not is_success:
        # pending -> tetap AWAITING_PAYMENT ; lain-lain -> FAILED
        order_update_status = "AWAITING_PAYMENT" if transaction_status == "pending" else "FAILED"
        order.status = order_update_status
        db.commit()
        return {"ok": True}

    # 5) Sukses -> tandai PAID lalu jalankan analisis di background
    order.status = "PAID"
    db.commit()

    async def run_job():
        try:
            input_data = order.input_data or {}
            tmp_path = input_data.get("tmp_path")
            with open(tmp_path, "rb") as f:
                bytes_img = f.read()

            res = await run_full_analysis_core(
                user_id=order.user_id,
                tinggi_badan=float(input_data["tinggi_badan"]),
                berat_badan=float(input_data["berat_badan"]),
                umur=int(input_data["umur"]),
                body_shape_id=uuid.UUID(input_data["body_shape_id"]),
                file_content=bytes_img,
                foto_filename=input_data["foto_filename"],
                foto_mime=input_data["foto_mime"],
                result_repo=result_repo,
                face_shape_repo=face_shape_repo,
                color_analysis_repo=color_analysis_repo,
                body_shape_repo=body_shape_repo,
                photo_repo=photo_repo,
                bmi_repo=bmi_repo,
                celebrity_repo=celebrity_repo,
            )

            order.status = "DONE"
            order.analysis_result_id = res["analysis_result_id"]
            db.commit()
        except Exception as e:
            order.status = "FAILED"
            db.commit()

    background.add_task(run_job)
    return {"ok": True}
