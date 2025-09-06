import uuid
from pydantic import BaseModel
from typing import Optional, Dict, Any
from decimal import Decimal

class PaymentBase(BaseModel):
    order_id: uuid.UUID
    payment_gateway: str
    gateway_transaction_id: str
    status: str
    amount: Decimal
    payment_details: Optional[Dict[str, Any]] = None

class PaymentCreate(PaymentBase):
    pass