"""Authentication and RBAC endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.schemas import LoginRequest, RegisterRequest
from app.core.security import (
    ROLES,
    create_access_token,
    get_current_user,
    hash_password,
    record_audit,
    verify_password,
)
from app.db.models import User
from app.db.session import get_db

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")

    token = create_access_token(subject=user.id, role=user.role, email=user.email, full_name=user.full_name)
    record_audit(db, "user_login", "user", user.id, user.email, user.role, ip_address=request.client.host if request.client else None)
    db.commit()
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
        },
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    # Public self-registration is restricted to Incident Reporter role for least-privilege security
    role = "Incident Reporter"
    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=role,
    )
    db.add(user)
    db.flush()
    record_audit(db, "user_registered", "user", user.id, user.email, role)
    db.commit()
    token = create_access_token(subject=user.id, role=user.role, email=user.email, full_name=user.full_name)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role},
    }


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "available_roles": ROLES,
    }


@router.get("/demo-accounts")
def demo_accounts():
    """List synthetic demo accounts for hackathon testing (no secrets leaked beyond documented dev creds)."""
    return {
        "note": "Synthetic local demo accounts for OpsNexa Era hackathon testing.",
        "accounts": [
            {"email": "admin@opsnexa.local", "role": "Administrator", "name": "Elena Vance"},
            {"email": "manager@opsnexa.local", "role": "Operations Manager", "name": "Marcus Chen"},
            {"email": "engineer@opsnexa.local", "role": "Operations Engineer", "name": "Priya Nair"},
            {"email": "developer@opsnexa.local", "role": "Developer", "name": "Liam O'Connor"},
            {"email": "reporter@opsnexa.local", "role": "Incident Reporter", "name": "Sofia Reyes"},
        ],
    }
