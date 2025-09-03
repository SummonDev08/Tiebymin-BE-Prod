from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from app.schemas.payment import Payment, PaymentCreate, PaymentUpdate
from app.repositories.payment_repository import PaymentRepository

router = APIRouter(prefix="/payments", tags=["Payments"])

def get_payment_repo() -> PaymentRepository:
    return PaymentRepository()

@router.post("/", response_model=Payment, status_code=status.HTTP_201_CREATED)
def create_payment(
    payment_data: PaymentCreate,
    repo: PaymentRepository = Depends(get_payment_repo),
):
    created = repo.create(payment_data)  # pastikan ini mengembalikan schema Payment/ORM yg bisa diserialisasi
    return created
