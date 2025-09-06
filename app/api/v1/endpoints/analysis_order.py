from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends
from typing import Dict, Any
import uuid
from decimal import Decimal

from sqlalchemy.orm import Session
from app.db.session import get_db
from app.core.config import settings

from app.repositories.order_repository import OrderRepository
from app.dependencies.dependencies import get_order_repository, get_payment_repository
from app.repositories.payment_repository import PaymentRepository

from app.schemas.order import OrderCreate
from app.models.payment import PaymentModel

import midtransclient

router = APIRouter(prefix="/analysis", tags=["Analysis"])

@router.post("/init")
async def init_analysis_and_payment(
    user_id: uuid.UUID = Form(...),
    tinggi_badan: float = Form(...),
    berat_badan: float = Form(...),
    umur: int = Form(...),
    body_shape_id: uuid.UUID = Form(...),
    gross_amount: Decimal = Form(...),  # harga final
    foto_wajah: UploadFile = File(...),

    order_repo: OrderRepository = Depends(get_order_repository),
    payment_repo: PaymentRepository = Depends(get_payment_repository),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:

    # 1) simpan file sementara di /tmp (nanti dipakai saat webhook memicu analisis)
    file_bytes = await foto_wajah.read()
    tmp_path = f"/tmp/{uuid.uuid4()}_{foto_wajah.filename}"
    with open(tmp_path, "wb") as f:
        f.write(file_bytes)

    # 2) buat Order (status AWAITING_PAYMENT) via repository
    order_create = OrderCreate(
        user_id=user_id,
        status="AWAITING_PAYMENT",
        original_amount=gross_amount,
        discount_amount=Decimal("0"),
        final_amount=gross_amount,
        input_data={
            "tmp_path": tmp_path,
            "foto_filename": foto_wajah.filename,
            "foto_mime": foto_wajah.content_type,
            "tinggi_badan": float(tinggi_badan),
            "berat_badan": float(berat_badan),
            "umur": int(umur),
            "body_shape_id": str(body_shape_id),
        },
    )
    order = order_repo.create(order_create)

    # 3) Buat Snap token
    snap = midtransclient.Snap(
        is_production=settings.MIDTRANS_IS_PRODUCTION,
        server_key=settings.MIDTRANS_SERVER_KEY,
    )

    order_code = f"ORDER-{order.id}"  # mapping order_id Midtrans
    params: Dict[str, Any] = {
        "transaction_details": {
            "order_id": order_code,
            "gross_amount": int(gross_amount),  # rupiah integer
        },
        "customer_details": {
            "first_name": "user",
            "email": "unknown@example.com",
        },
    }
    if settings.SNAP_ENABLED_PAYMENTS:
        params["enabled_payments"] = settings.SNAP_ENABLED_PAYMENTS

    txn = snap.create_transaction(params)

    # 4) Simpan row payment (status PENDING)
    payment = PaymentModel(
        order_id=order.id,
        payment_gateway="midtrans",
        gateway_transaction_id=txn["token"],  # simpan token utk tracking
        status="PENDING",
        amount=gross_amount,
        payment_details=txn,
    )
    payment_repo.create(payment)

    return {
        "order_id": str(order.id),
        "snap_token": txn["token"],
        "redirect_url": txn["redirect_url"],
    }
