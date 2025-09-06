import uuid
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, Dict, Any
from datetime import datetime
from decimal import Decimal

class OrderBase(BaseModel):
    user_id: uuid.UUID
    analysis_result_id: Optional[uuid.UUID] = None
    status: str = Field(..., example="AWAITING_PAYMENT")
    original_amount: Decimal
    discount_amount: Decimal = Field(0)
    final_amount: Decimal
    input_data: Optional[Dict[str, Any]] = None

class OrderCreate(OrderBase):
    pass

class OrderUpdate(BaseModel):
    analysis_result_id: Optional[uuid.UUID] = None
    status: Optional[str] = None

class Order(OrderBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)