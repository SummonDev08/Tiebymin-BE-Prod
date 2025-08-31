# app/services/auth/token_blacklist_service.py
from datetime import datetime, timezone
from typing import Set, Optional
import jwt
from app.core.config import settings

class TokenBlacklistService:
    def __init__(self):
        self._blacklisted_tokens: Set[str] = set()
        self._blacklisted_jti: Set[str] = set() 
    
    def blacklist_token(self, token: str) -> bool:
        if token in self._blacklisted_tokens:
            return False
        
        try:
            payload = jwt.decode(
                token, 
                settings.SECRET_KEY, 
                algorithms=[settings.ALGORITHM],
                options={"verify_exp": False}
            )
            if "jti" in payload:
                self._blacklisted_jti.add(payload["jti"])
        except jwt.InvalidTokenError:
            pass
        
        self._blacklisted_tokens.add(token)
        return True
    
    def is_token_blacklisted(self, token: str) -> bool:
        if token in self._blacklisted_tokens:
            return True
        
        try:
            payload = jwt.decode(
                token, 
                settings.SECRET_KEY, 
                algorithms=[settings.ALGORITHM],
                options={"verify_exp": False}
            )
            if "jti" in payload and payload["jti"] in self._blacklisted_jti:
                return True
        except jwt.InvalidTokenError:
            return False
        
        return False
    
    def cleanup_expired_tokens(self):
        current_time = datetime.now(timezone.utc)
        tokens_to_remove = set()
        
        for token in self._blacklisted_tokens.copy():
            try:
                payload = jwt.decode(
                    token, 
                    settings.SECRET_KEY, 
                    algorithms=[settings.ALGORITHM],
                    options={"verify_exp": False}
                )
                exp_timestamp = payload.get("exp")
                if exp_timestamp:
                    exp_datetime = datetime.fromtimestamp(exp_timestamp, timezone.utc)
                    if exp_datetime < current_time:
                        tokens_to_remove.add(token)
                        # Also remove from JTI blacklist
                        if "jti" in payload:
                            self._blacklisted_jti.discard(payload["jti"])
            except jwt.InvalidTokenError:
                tokens_to_remove.add(token)
        
        self._blacklisted_tokens -= tokens_to_remove
        return len(tokens_to_remove)

token_blacklist = TokenBlacklistService()