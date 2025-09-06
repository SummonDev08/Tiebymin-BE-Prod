import uuid
from pydantic import BaseModel, Field, EmailStr
from decimal import Decimal

class GuestCustomerDetails(BaseModel):
    first_name: str = Field(..., example="Budi")
    last_name: str = Field(..., example="Pratama")
    email: EmailStr = Field(..., example="budi.pra@example.com")
    phone: str = Field(..., example="08123456789")

class AnalysisInput(BaseModel):
    tinggi_badan: float
    berat_badan: float
    umur: int
    body_shape_id: uuid.UUID

class GuestUserCreateWithData(BaseModel):
    customer_details: GuestCustomerDetails
    analysis_input: AnalysisInput
    amount: Decimal = Field(..., example=50000.00)