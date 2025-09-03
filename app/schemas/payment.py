import uuid
from pydantic import BaseModel, Field, EmailStr, HttpUrl
from typing import Optional, Dict, Any
from datetime import datetime
from decimal import Decimal

class PaymentBase(BaseModel):
    order_id: uuid.UUID
    payment_gateway: str = Field(..., example="midtrans")
    gateway_transaction_id: str
    status: str = Field(..., example="PENDING")
    amount: Decimal
    payment_details: Optional[Dict[str, Any]] = None

class PaymentCreate(PaymentBase):
    payer_email: EmailStr = Field(..., example="customer@example.com")
    description: str = Field(..., example="Pembayaran order #123")
    currency: str = Field(default="IDR", example="IDR")
    success_redirect_url: Optional[HttpUrl] = Field(
        None, example="https://tiebymin-ai.netlify.app/payment/success"
    )
    failure_redirect_url: Optional[HttpUrl] = Field(
        None, example="https://tiebymin-ai.netlify.app/payment/failed"
    )
    callback_url: Optional[HttpUrl] = Field(
        None, example="https://tiebymin-ai.netlify.app/payment/callback"
    )


class PaymentUpdate(BaseModel):
    status: Optional[str] = None
    paid_at: Optional[datetime] = None

class Payment(PaymentBase):
    id: uuid.UUID
    created_at: datetime
    paid_at: Optional[datetime] = None

    class Config:
        orm_mode = True