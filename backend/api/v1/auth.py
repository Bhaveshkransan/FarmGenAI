from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from backend.db.session import AsyncSessionLocal
from backend.repositories.user_repository import UserRepository
from backend.services.security import verify_password, create_access_token, get_current_user
from backend.core.security import DEMO_ACCOUNT_EMAILS, is_demo_auth_enabled
from backend.schemas.auth_model import SignupRequest, LoginRequest
from pydantic import BaseModel
import os

router = APIRouter()

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user: dict

@router.post("/register", response_model=TokenResponse)
@router.post("/signup", response_model=TokenResponse)
async def register(request: SignupRequest, db: AsyncSession = Depends(get_db)):
    repo = UserRepository(db)
    if await repo.get_by_email(request.email):
        raise HTTPException(status_code=400, detail="Email already registered")
    
    user = await repo.create(request)
    token = await create_access_token({"sub": user.id, "role": user.role})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id, 
            "email": user.email, 
            "role": user.role, 
            "full_name": user.full_name,
            "name": user.full_name,
            "buyer_persona": getattr(request, "buyer_persona", "food_processing"),
            "business_name": getattr(request, "business_name", user.full_name),
            "fssai_license": getattr(request, "fssai_license", ""),
            "gstin": getattr(request, "gstin", ""),
            "mandi_license": getattr(request, "mandi_license", ""),
            "processing_capacity": getattr(request, "processing_capacity", "")
        }
    }

@router.get("/config")
async def auth_config():
    return {
        "demo_auth_enabled": is_demo_auth_enabled(),
        "environment": os.getenv("ENVIRONMENT", "development"),
    }


@router.post("/login", response_model=TokenResponse)
async def login(request: LoginRequest, db: AsyncSession = Depends(get_db)):
    email_norm = (request.email or "").strip().lower()
    if email_norm in DEMO_ACCOUNT_EMAILS and not is_demo_auth_enabled():
        raise HTTPException(
            status_code=403,
            detail="Demo sign-in accounts are disabled in production. Use a registered account or set ALLOW_DEMO_AUTH=true for non-production testing.",
        )

    repo = UserRepository(db)
    user = await repo.get_by_email(request.email)
    
    pwd_hash = getattr(user, "password", None) or getattr(user, "hashed_password", "")
    if not user or not await verify_password(request.password, pwd_hash):
        raise HTTPException(status_code=400, detail="Invalid email or password")
        
    token = await create_access_token({"sub": user.id, "role": user.role})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "user_id": user.id,
            "email": user.email,
            "role": user.role,
            "full_name": user.full_name or "Buyer",
            "name": user.full_name or "Buyer",
            "buyer_persona": "food_processing",
            "business_name": user.full_name or "Agro Business",
            "fssai_license": "",
            "gstin": "",
            "mandi_license": "",
            "processing_capacity": ""
        }
    }

@router.post("/refresh")
async def refresh_token(current_user: dict = Depends(get_current_user)):
    user_id = current_user.get("user_id") or current_user.get("sub")
    role = current_user.get("role")
    if not user_id or not role:
        raise HTTPException(status_code=401, detail="Invalid token payload for refresh")
    token = await create_access_token({"sub": user_id, "role": role})
    return {"access_token": token, "token_type": "bearer"}

@router.post("/logout")
async def logout():
    return {"status": "success", "message": "Logged out successfully"}

@router.get("/me")
async def get_me(current_user: dict = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    user_id = current_user.get("user_id") or current_user.get("sub")
    repo = UserRepository(db)
    user = await repo.get_by_id(user_id) if hasattr(repo, "get_by_id") else None
    if user:
        return {
            "id": user.id,
            "user_id": user.id,
            "email": user.email,
            "role": user.role,
            "full_name": user.full_name,
        }
    return {
        "id": user_id,
        "user_id": user_id,
        "role": current_user.get("role"),
        "email": current_user.get("email"),
    }


