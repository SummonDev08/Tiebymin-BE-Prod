import uuid
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, Dict, Any
from datetime import datetime
from decimal import Decimal

class PaymentBase(BaseModel):
    order_id: uuid.UUID
    payment_gateway: str = Field(..., example="midtrans")
    gateway_transaction_id: str = Field(..., example="a1b2c3d4-e5f6-g7h8-i9j0-k1l2m3n4o5p6")
    status: str = Field(..., example="PENDING")
    amount: Decimal
    payment_details: Optional[Dict[str, Any]] = None

class PaymentCreate(PaymentBase):
    pass

class PaymentUpdate(BaseModel):
    status: Optional[str] = None
    paid_at: Optional[datetime] = None

class Payment(PaymentBase):
    id: uuid.UUID
    created_at: datetime
    paid_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)