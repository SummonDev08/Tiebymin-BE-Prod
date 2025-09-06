import hashlib
from typing import Dict, Any, Optional
import midtransclient
from app.core.config import settings

class MidtransService:
    def __init__(self):
        self.snap = midtransclient.Snap(
            is_production=settings.MIDTRANS_IS_PRODUCTION,
            server_key=settings.MIDTRANS_SERVER_KEY,
            client_key=settings.MIDTRANS_CLIENT_KEY,
        )

    def create_transaction(
        self,
        order_id: str,
        gross_amount: int,
        customer_details: Dict[str, Any],
        finish_redirect_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        params: Dict[str, Any] = {
            "transaction_details": {
                "order_id": order_id,
                "gross_amount": gross_amount
            },
            "customer_details": customer_details,
            "credit_card": {
                "secure": True
            }
        }
        
        if finish_redirect_url:
            params["callbacks"] = {
                "finish": finish_redirect_url
            }
            params["redirect_url"] = finish_redirect_url
        
        return self.snap.create_transaction(params)

    def verify_notification(self, notification_payload: Dict[str, Any]) -> bool:
        required_fields = ["order_id", "status_code", "gross_amount", "signature_key"]
        
        if not all(field in notification_payload for field in required_fields):
            return False
        
        order_id = notification_payload["order_id"]
        status_code = notification_payload["status_code"]
        gross_amount = notification_payload["gross_amount"]
        signature_key = notification_payload["signature_key"]
        
        signature_string = f"{order_id}{status_code}{gross_amount}{settings.MIDTRANS_SERVER_KEY}"
        my_signature_key = hashlib.sha512(signature_string.encode()).hexdigest()
        
        return signature_key == my_signature_key

midtrans_service = MidtransService()