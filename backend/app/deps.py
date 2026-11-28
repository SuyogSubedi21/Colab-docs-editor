from typing import Optional
from fastapi import Header, HTTPException, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User

def get_current_user_id(x_user_id: Optional[str] = Header(None, alias="X-User-Id")) -> int:
    if not x_user_id:
        raise HTTPException(
            status_code=401,
            detail="Missing X-User-Id header. Please switch or select an active user."
        )
    try:
        return int(x_user_id)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid X-User-Id header. Must be an integer user ID."
        )

def get_current_user(
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db)
) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail=f"User with ID {user_id} does not exist.")
    return user
