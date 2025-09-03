from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from typing import List
import uuid

from app.schemas.payment import Payment, PaymentCreate, PaymentUpdate
from app.repositories.payment_repository import PaymentRepository

router = APIRouter(prefix="/payments", tags=["Payments"])

@router.post("/", response_model=Payment, status_code=status.HTTP_200_OK)
def create_payment(
    payment_data: PaymentCreate,
    repo: PaymentRepository
):
    repo.create(payment_data)
    return RedirectResponse("https://checkout-staging.xendit.co/od/abrahamgregorius")

