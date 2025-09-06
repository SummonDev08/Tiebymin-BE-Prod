import hashlib
from typing import Dict, Any
from fastapi import BackgroundTasks, HTTPException
import uuid

from app.core.config import settings
from app.repositories.order_repository import OrderRepository
from app.schemas.order import OrderUpdate
from app.services.analysis.analysis_runner import run_full_analysis_task

class MidtransWebhookService:
    def __init__(self, order_repo: OrderRepository):
        self.order_repo = order_repo
        self.server_key = settings.MIDTRANS_SERVER_KEY

    def _verify_signature(self, notification: Dict[str, Any]) -> bool:
        order_id = notification.get('order_id')
        status_code = notification.get('status_code')
        gross_amount = notification.get('gross_amount')
        signature_key = notification.get('signature_key')
        
        if not all([order_id, status_code, gross_amount, signature_key]):
            return False

        my_signature_key = hashlib.sha512(f"{order_id}{status_code}{gross_amount}{self.server_key}".encode()).hexdigest()
        return signature_key == my_signature_key

    def handle_notification(self, notification: Dict[str, Any], background_tasks: BackgroundTasks):
        if not self._verify_signature(notification):
            raise HTTPException(status_code=403, detail="Invalid signature")

        order_id_str = notification.get('order_id')
        transaction_status = notification.get('transaction_status')
        order_id = uuid.UUID(order_id_str)

        if transaction_status == 'settlement':
            
            print(f"DEMO MODE: Payment for order {order_id_str} successful. Triggering background analysis.")
            background_tasks.add_task(run_full_analysis_task, order_id=order_id, is_demo=True)
        
        elif transaction_status in ['cancel', 'expire', 'deny']:
            print(f"DEMO MODE: Payment for order {order_id_str} failed or was cancelled.")
            
        return {"status": "ok"}