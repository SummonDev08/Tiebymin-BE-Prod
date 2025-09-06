import os
from typing import Optional, List, Union, Any
from pydantic import AnyHttpUrl, field_validator, ValidationInfo, ConfigDict
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseSettings):
    # ======================
    # Project Information
    # ======================
    API_V1_STR: str = "/v1"
    PROJECT_NAME: str = "Tiebymin BE V2 - Production"
    ENVIRONMENT: str = "development"

    # ======================
    # Database (PostgreSQL)
    # ======================
    DATABASE_URL: str

    # ======================
    # Auth / JWT
    # ======================
    SECRET_KEY: str = "change-this-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    # ======================
    # Google OAuth
    # ======================
    GOOGLE_CLIENT_ID: Optional[str] = None
    GOOGLE_CLIENT_SECRET: Optional[str] = None
    GOOGLE_REDIRECT_URI: Optional[str] = None
    GOOGLE_POST_LOGIN_REDIRECT: str = "http://localhost:3000"

    # ======================
    # Object Storage (S3/MinIO)
    # ======================
    S3_ENDPOINT_URL: str
    S3_ACCESS_KEY: str
    S3_SECRET_KEY: str
    S3_BUCKET: str = "user-photos"
    S3_REGION: str = "auto"

    # ======================
    # Midtrans Payment Gateway
    # ======================
    MIDTRANS_IS_PRODUCTION: bool = False
    MIDTRANS_SERVER_KEY: str
    MIDTRANS_CLIENT_KEY: str
    
    # ======================
    # Models / Misc
    # ======================
    MODEL_LANDMARK_PATH: Optional[str] = None
    PUBLIC_BASE_URL: Optional[AnyHttpUrl] = None

    # ======================
    # CORS
    # ======================
    BACKEND_CORS_ORIGINS: List[AnyHttpUrl] = []

    @field_validator("BACKEND_CORS_ORIGINS", mode='before')
    @classmethod
    def assemble_cors_origins(cls, v: Any) -> Union[List[str], str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, list):
            return v
        return []

    @field_validator("GOOGLE_REDIRECT_URI", mode='before')
    @classmethod
    def build_google_redirect_uri(cls, v: Optional[str], info: ValidationInfo) -> str:
        if v:
            return v
        
        public_base = info.data.get("PUBLIC_BASE_URL")
        api_v1 = info.data.get("API_V1_STR", "/v1")
        
        if public_base:
            base_url = str(public_base).rstrip("/")
            return f"{base_url}{api_v1}/auth/google/callback"
            
        return "http://localhost:8000/v1/auth/google/callback"

    model_config = ConfigDict(case_sensitive=True, env_file=".env")


settings = Settings()