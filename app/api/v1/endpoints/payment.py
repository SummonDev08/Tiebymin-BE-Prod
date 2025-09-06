from fastapi import APIRouter, Depends, HTTPException, status, Request, BackgroundTasks, UploadFile, File, Form
from typing import Dict, Any
import uuid
from decimal import Decimal
import requests

from app.schemas.payment import PaymentCreate
from app.schemas.order import OrderCreate, OrderUpdate
from app.repositories.order_repository import OrderRepository
from app.repositories.payment_repository import PaymentRepository
from app.repositories.user_repository import UserRepository
from app.dependencies.dependencies import get_order_repository, get_payment_repository, get_user_repository

from app.services.payment.midtrans_service import midtrans_service
from app.services.analysis.analysis_runner import run_full_analysis_task
from app.services.storage.storage_service import upload_from_bytes
from app.core.config import settings
from urllib.parse import urljoin

router = APIRouter(prefix="/payments", tags=["Payments"])

ORDERS_API = "https://minecraft-server-tiebymin-be-production.dgrttk.easypanel.host/v1/orders/"

def _to_int_idr_from_str(amount_str: str) -> int:
    return int(Decimal(amount_str).quantize(Decimal("1")))

def _finish_url(analysis_result_id: str) -> str:
    base = str(settings.FRONTEND_ANALYSIS_REDIRECT_URL).rstrip("/")
    return f"{base}/ai-overview?result={analysis_result_id}"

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
    
    if not foto_wajah.content_type or not foto_wajah.content_type.startswith('image/'):
        raise HTTPException(status_code=422, detail="File must be an image")
    
    if amount <= 0:
        raise HTTPException(status_code=422, detail="Amount must be greater than 0")
    
    file_content = await foto_wajah.read()
    if len(file_content) == 0:
        raise HTTPException(status_code=422, detail="Uploaded file is empty")
    
    file_name = f"{uuid.uuid4()}_{foto_wajah.filename}"
    original_photo_key = f"orders/temp/{user.id}/{file_name}"
    
    try:
        upload_from_bytes(file_content, original_photo_key, foto_wajah.content_type)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"File upload failed: {str(e)}")
    
    analysis_input_data = {
        "tinggi_badan": tinggi_badan,
        "berat_badan": berat_badan,
        "umur": umur,
        "body_shape_id": str(body_shape_id),
        "original_photo_key": original_photo_key,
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
        "first_name": user.first_name or "User",
        "last_name": user.last_name or "",
        "email": user.email or "user@example.com",
        "phone": user.phone or ""
    }
    
    finish_redirect_url = _finish_url(str(new_order.id))
    
    try:
        transaction = midtrans_service.create_transaction(
            order_id=str(new_order.id),
            gross_amount=int(amount),
            customer_details=customer_details,
            finish_redirect_url=finish_redirect_url
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Midtrans error: {str(e)}")
    
    payment_data = PaymentCreate(
        order_id=new_order.id,
        payment_gateway="midtrans",
        gateway_transaction_id=transaction.get('token'),
        status="PENDING",
        amount=amount,
        payment_details=transaction
    )
    
    payment_repo.create(payment_data)
    
    return {
        "redirect_url": transaction.get('redirect_url'),
        "finish_url": finish_redirect_url,  
        "order_id": str(new_order.id)
    }


@router.post("/webhook")
async def midtrans_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    order_repo: OrderRepository = Depends(get_order_repository),
    payment_repo: PaymentRepository = Depends(get_payment_repository)
):
    try:
        notification = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    
    if not midtrans_service.verify_notification(notification):
        raise HTTPException(status_code=403, detail="Invalid signature")
    
    order_id = notification.get('order_id')
    transaction_status = notification.get('transaction_status')
    
    if not order_id:
        raise HTTPException(status_code=400, detail="Missing order_id")
    
    try:
        order_uuid = uuid.UUID(order_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid order_id format")
    
    order = order_repo.get_by_id(order_uuid)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if transaction_status == 'settlement' and order.status != 'PAID':
        order_repo.update(order.id, OrderUpdate(status='PAID'))
        
        payment = payment_repo.get_by_order_id(order.id)
        if payment:
            payment_repo.update(payment.id, {"status": "SUCCESS"})
        
        background_tasks.add_task(run_full_analysis_task, order_id=order.id)
        
    elif transaction_status in ['cancel', 'expire', 'deny', 'failure']:
        order_repo.update(order.id, OrderUpdate(status='FAILED'))
        
        payment = payment_repo.get_by_order_id(order.id)
        if payment:
            payment_repo.update(payment.id, {"status": "FAILED"})
    
    return {"status": "ok"}