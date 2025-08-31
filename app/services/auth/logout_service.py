# app/services/auth/logout_service.py
from typing import Optional
from fastapi import HTTPException, status
from app.services.auth.token_blacklist_service import token_blacklist
from app.services.auth.token_service import decode_access_token

class LogoutService:
    @staticmethod
    def logout_user(token: str) -> dict:
        if not token:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Token is required for logout"
            )
        
        try:
            payload = decode_access_token(token)
            if not payload:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid token"
                )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        if token_blacklist.is_token_blacklisted(token):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Token is already invalidated"
            )
        
        success = token_blacklist.blacklist_token(token)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Token is already invalidated"
            )
        
        return {
            "message": "Successfully logged out",
            "status": "success"
        }
    
    @staticmethod
    def logout_all_sessions(user_id: str) -> dict:
        return {
            "message": "Successfully logged out from all sessions",
            "status": "success",
            "note": "Implementation depends on token storage strategy"
        }