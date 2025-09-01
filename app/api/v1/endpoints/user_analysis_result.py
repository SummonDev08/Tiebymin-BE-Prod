from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import List
import uuid

from app.schemas.user import User as UserSchema
from app.schemas.user_analysis_result import UserAnalysisResult, UserAnalysisResultCreate, UserAnalysisResultUpdate
from app.repositories.user_analysis_result_repository import UserAnalysisResultRepository
from app.dependencies.dependencies import get_user_analysis_result_repository
from app.api.v1.endpoints.auth import get_current_user

router = APIRouter(prefix="/user-analysis-results", tags=["User Analysis Results"])

@router.post("/", response_model=UserAnalysisResult, status_code=status.HTTP_201_CREATED)
def create_user_analysis_result(
    result_data: UserAnalysisResultCreate,
    current_user: UserSchema = Depends(get_current_user),
    repo: UserAnalysisResultRepository = Depends(get_user_analysis_result_repository)
):
    if hasattr(result_data, 'user_id'):
        result_data.user_id = current_user.id
    return repo.create(result_data)

@router.get("/", response_model=List[UserAnalysisResult])
def get_all_user_analysis_results(
    current_user: UserSchema = Depends(get_current_user),
    repo: UserAnalysisResultRepository = Depends(get_user_analysis_result_repository),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000)
):
    # Hanya ambil analysis results milik current_user
    return repo.get_by_user_id_paginated(
        user_id=current_user.id, 
        skip=skip, 
        limit=limit
    )

@router.get("/{result_id}", response_model=UserAnalysisResult)
def get_user_analysis_result_by_id(
    result_id: uuid.UUID,
    current_user: UserSchema = Depends(get_current_user),
    repo: UserAnalysisResultRepository = Depends(get_user_analysis_result_repository)
):
    db_result = repo.get_by_id(result_id)
    if db_result is None:
        raise HTTPException(status_code=404, detail="User analysis result not found")
    
    if db_result.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Access denied: You can only access your own analysis results"
        )
    
    return db_result

@router.put("/{result_id}", response_model=UserAnalysisResult)
def update_user_analysis_result(
    result_id: uuid.UUID,
    result_data: UserAnalysisResultUpdate,
    current_user: UserSchema = Depends(get_current_user),
    repo: UserAnalysisResultRepository = Depends(get_user_analysis_result_repository)
):
    existing_result = repo.get_by_id(result_id)
    if existing_result is None:
        raise HTTPException(status_code=404, detail="User analysis result not found")
    
    if existing_result.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You can only update your own analysis results"
        )
    
    updated_result = repo.update(result_id, result_data)
    if updated_result is None:
        raise HTTPException(status_code=404, detail="User analysis result not found")
    return updated_result

@router.delete("/{result_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user_analysis_result(
    result_id: uuid.UUID,
    current_user: UserSchema = Depends(get_current_user),
    repo: UserAnalysisResultRepository = Depends(get_user_analysis_result_repository)
):
    existing_result = repo.get_by_id(result_id)
    if existing_result is None:
        raise HTTPException(status_code=404, detail="User analysis result not found")
    
    if existing_result.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You can only delete your own analysis results"
        )
    
    if not repo.delete(result_id):
        raise HTTPException(status_code=404, detail="User analysis result not found")
    return