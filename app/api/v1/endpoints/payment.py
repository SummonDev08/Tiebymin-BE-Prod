from fastapi import APIRouter, Depends, HTTPException, status, Request, BackgroundTasks, UploadFile, File, Form
from typing import Dict, Any
import uuid
from decimal import Decimal

from app.schemas.payment import PaymentCreate
from app.schemas.order import OrderCreate, OrderUpdate
from app.schemas.guest_user import GuestUserCreateWithData

from app.repositories.order_repository import OrderRepository
from app.repositories.payment_repository import PaymentRepository
from app.repositories.user_repository import UserRepository
from app.dependencies.dependencies import get_order_repository, get_payment_repository, get_user_repository

from app.services.payment.midtrans_service import midtrans_service
from app.services.analysis.analysis_runner import run_full_analysis_task
from app.services.storage.storage_service import upload_file

router = APIRouter(prefix="/payments", tags=["Payments"])

@router.post("/create-for-guest")
async def create_payment_for_guest(
    background_tasks: BackgroundTasks,
    first_name: str = Form(...),
    last_name: str = Form(...),
    email: str = Form(...),
    phone_number: str = Form(...),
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
    
    guest_user_data = {"first_name": first_name, "last_name": last_name, "email": email, "phone_number": phone_number}
    new_user = user_repo.create_guest(guest_user_data)

    file_content = await foto_wajah.read()
    file_name = f"{uuid.uuid4()}_{foto_wajah.filename}"
    original_photo_key = f"orders/temp/{new_user.id}/{file_name}"
    upload_file(file_content, original_photo_key, foto_wajah.content_type)
    
    analysis_input_data = {
        "tinggi_badan": tinggi_badan,
        "berat_badan": berat_badan,
        "umur": umur,
        "body_shape_id": str(body_shape_id),
        "original_photo_key": original_photo_key,
    }

    order_data = OrderCreate(
        user_id=new_user.id,
        status="AWAITING_PAYMENT",
        original_amount=amount,
        final_amount=amount,
        input_data=analysis_input_data
    )
    new_order = order_repo.create(order_data)

    customer_details = {"first_name": first_name, "last_name": last_name, "email": email, "phone": phone_number}
    try:
        transaction = midtrans_service.create_transaction(str(new_order.id), int(amount), customer_details)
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

    return {"redirect_url": transaction.get('redirect_url'), "order_id": new_order.id}


@router.post("/webhook")
async def midtrans_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    order_repo: OrderRepository = Depends(get_order_repository)
):
    notification = await request.json()
    
    if not midtrans_service.verify_notification(notification):
        raise HTTPException(status_code=403, detail="Invalid signature")

    order_id = notification.get('order_id')
    transaction_status = notification.get('transaction_status')
    
    order = order_repo.get_by_id(uuid.UUID(order_id))
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if transaction_status == 'settlement' and order.status != 'PAID':
        order_repo.update(order.id, OrderUpdate(status='PAID'))
        background_tasks.add_task(run_full_analysis_task, order_id=order.id)
        
    elif transaction_status in ['cancel', 'expire', 'deny']:
        order_repo.update(order.id, OrderUpdate(status='FAILED'))
        
    return {"status": "ok"}