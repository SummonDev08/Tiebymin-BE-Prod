# app/api/v1/endpoints/user_analysis_results.py
from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
import uuid

from app.schemas.user_analysis_result import (
    UserAnalysisResult,
    UserAnalysisResultCreate,
    UserAnalysisResultUpdate,
)
from app.repositories.user_analysis_result_repository import UserAnalysisResultRepository
from app.dependencies.dependencies import get_user_analysis_result_repository

# >>> dependency ringan yang hanya mengembalikan user_id dari JWT
# implementasinya contoh di bawah
from app.services.auth.token_service import get_current_user_id

router = APIRouter(prefix="/user-analysis-results", tags=["User Analysis Results"])

@router.post("/", response_model=UserAnalysisResult, status_code=status.HTTP_201_CREATED)
def create_user_analysis_result(
    result_data: UserAnalysisResultCreate,
    repo: UserAnalysisResultRepository = Depends(get_user_analysis_result_repository),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    # paksa owner = user dari token
    return repo.create(result_data, user_id=user_id)

@router.get("/", response_model=List[UserAnalysisResult])
def get_all_user_analysis_results(
    repo: UserAnalysisResultRepository = Depends(get_user_analysis_result_repository),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    return repo.get_all_by_user(user_id)

@router.get("/{result_id}", response_model=UserAnalysisResult)
def get_user_analysis_result_by_id(
    result_id: uuid.UUID,
    repo: UserAnalysisResultRepository = Depends(get_user_analysis_result_repository),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    db_result = repo.get_by_id_and_user(result_id, user_id)
    if db_result is None:
        raise HTTPException(status_code=404, detail="User analysis result not found")
    return db_result

@router.put("/{result_id}", response_model=UserAnalysisResult)
def update_user_analysis_result(
    result_id: uuid.UUID,
    result_data: UserAnalysisResultUpdate,
    repo: UserAnalysisResultRepository = Depends(get_user_analysis_result_repository),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    updated_result = repo.update(result_id, result_data, user_id=user_id)
    if updated_result is None:
        raise HTTPException(status_code=404, detail="User analysis result not found")
    return updated_result

@router.delete("/{result_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user_analysis_result(
    result_id: uuid.UUID,
    repo: UserAnalysisResultRepository = Depends(get_user_analysis_result_repository),
    user_id: uuid.UUID = Depends(get_current_user_id),
):
    if not repo.delete(result_id, user_id=user_id):
        raise HTTPException(status_code=404, detail="User analysis result not found")
    return
