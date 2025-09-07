from fastapi import APIRouter, Depends, HTTPException, status, Request, BackgroundTasks, UploadFile, File, Form
from typing import Dict, Any
import uuid
from decimal import Decimal

from app.schemas.payment import PaymentCreate
from app.schemas.order import OrderCreate, OrderUpdate
from app.repositories.order_repository import OrderRepository
from app.repositories.payment_repository import PaymentRepository
from app.repositories.user_repository import UserRepository
from app.dependencies.dependencies import get_order_repository, get_payment_repository, get_user_repository

from app.services.payment.midtrans_service import midtrans_service
from app.services.analysis.analysis_runner import run_full_analysis_task
from app.services.storage.storage_service import upload_from_bytes

router = APIRouter(prefix="/payments", tags=["Payments"])

@router.post("/create-for-user")
async def create_payment_for_user(
    user_id: uuid.UUID = Form(...),
    tinggi_badan: float = Form(...),
    berat_badan: float = Form(...),
    umur: int = Form(...),
    body_shape_id: uuid.UUID = Form(...),
    amount: Decimal = Form(...),
    foto_wajah: UploadFile = File(...),
    order_repo: OrderRepository = Depends(get_order_repository),
    payment_repo: PaymentRepository = Depends(get_payment_repository),
    user_repo: UserRepository = Depends(get_user_repository)
) -> Dict[str, Any]:

    user = user_repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    file_bytes = await foto_wajah.read()
    filename = f"{uuid.uuid4()}_{foto_wajah.filename}"
    # Fixed: Use consistent path format with user_id in path
    original_photo_key = f"{user.id}/{filename}"

    content_type = foto_wajah.content_type or "application/octet-stream"
    upload_from_bytes(file_bytes, original_photo_key, content_type)

    analysis_input_data = {
        "tinggi_badan": tinggi_badan,
        "berat_badan": berat_badan,
        "umur": umur,
        "body_shape_id": str(body_shape_id),
        "original_photo_key": original_photo_key,
        "foto_filename": filename,  # Added for analysis_runner
        "foto_mime": content_type,  # Added for analysis_runner
    }

    order_data = OrderCreate(
        user_id=user.id,
        status="AWAITING_PAYMENT",
        original_amount=amount,
        final_amount=amount,
        input_data=analysis_input_data
    )
    new_order = order_repo.create(order_data)

    customer_details = {
        "first_name": getattr(user, "first_name", None),
        "last_name": getattr(user, "last_name", None),
        "email": getattr(user, "email", None),
        "phone": getattr(user, "phone", None),
    }

    try:
        gross_amount = int(Decimal(amount))
        transaction = midtrans_service.create_transaction(str(new_order.id), gross_amount, customer_details)
    except Exception as e:
        try:
            order_repo.update(new_order.id, OrderUpdate(status="FAILED"))
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=f"Midtrans error: {str(e)}")

    payment_data = PaymentCreate(
        order_id=new_order.id,
        payment_gateway="midtrans",
        gateway_transaction_id=transaction.get("token"),
        status="PENDING",
        amount=amount,
        payment_details=transaction
    )
    payment_repo.create(payment_data)

    return {
        "redirect_url": transaction.get("redirect_url"),
        "order_id": new_order.id
    }

@router.post("/webhook")
async def midtrans_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    order_repo: OrderRepository = Depends(get_order_repository),
):
    notification = await request.json()

    if not midtrans_service.verify_notification(notification):
        raise HTTPException(status_code=403, detail="Invalid signature")

    order_id_str = notification.get("order_id")
    transaction_status = notification.get("transaction_status")

    try:
        order_uuid = uuid.UUID(order_id_str)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid order_id")

    order = order_repo.get_by_id(order_uuid)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if transaction_status == "settlement" and order.status != "PAID":
        order_repo.update(order.id, OrderUpdate(status="PAID"))
        # Jalankan analisis full di background
        background_tasks.add_task(run_full_analysis_task, order_id=order.id)

    elif transaction_status in ["cancel", "expire", "deny"]:
        if order.status not in ["FAILED", "PAID"]:
            order_repo.update(order.id, OrderUpdate(status="FAILED"))

    return {"status": "ok"}