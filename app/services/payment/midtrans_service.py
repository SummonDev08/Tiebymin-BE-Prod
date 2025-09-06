# app/services/midtrans_service.py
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
            "transaction_details": {"order_id": order_id, "gross_amount": gross_amount},
            "customer_details": customer_details,
        }
        if finish_redirect_url:
            params["callbacks"] = {"finish": finish_redirect_url}

        return self.snap.create_transaction(params)

    def verify_notification(self, notification_payload: Dict[str, Any]) -> bool:
        order_id = notification_payload.get("order_id")
        status_code = notification_payload.get("status_code")
        gross_amount = notification_payload.get("gross_amount")
        signature_key = notification_payload.get("signature_key")

        if not all([order_id, status_code, gross_amount, signature_key]):
            return False

        my_signature_key = hashlib.sha512(
            f"{order_id}{status_code}{gross_amount}{settings.MIDTRANS_SERVER_KEY}".encode()
        ).hexdigest()
        return signature_key == my_signature_key

midtrans_service = MidtransService()
