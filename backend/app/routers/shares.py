from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Document, DocumentShare, User
from app.schemas import AccessEntry, ShareCreate, ShareRead

router = APIRouter(prefix="/api/documents", tags=["sharing"])


def _get_owned_document(doc_id: int, current_user: User, db: Session) -> Document:
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if doc.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the document owner can manage sharing.",
        )
    return doc


@router.post("/{doc_id}/share", response_model=ShareRead)
def share_document(
    doc_id: int,
    payload: ShareCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _get_owned_document(doc_id, current_user, db)

    email = payload.email.strip().lower()
    target_user = db.query(User).filter(User.email == email).first()
    if not target_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No user found with email '{payload.email}'.",
        )

    if target_user.id == doc.owner_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot share a document with its own owner.",
        )

    share = (
        db.query(DocumentShare)
        .filter(DocumentShare.document_id == doc.id, DocumentShare.user_id == target_user.id)
        .first()
    )
    if share:
        share.role = payload.role
    else:
        share = DocumentShare(
            document_id=doc.id,
            user_id=target_user.id,
            role=payload.role,
        )
        db.add(share)

    db.commit()
    db.refresh(share)

    return ShareRead(
        id=share.id,
        document_id=share.document_id,
        user_id=share.user_id,
        user_email=target_user.email,
        role=share.role,
        created_at=share.created_at,
    )


@router.get("/{doc_id}/access", response_model=List[AccessEntry])
def get_document_access(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _get_owned_document(doc_id, current_user, db)

    entries = [
        AccessEntry(
            user_id=doc.owner.id,
            name=doc.owner.name,
            email=doc.owner.email,
            role="owner",
        )
    ]

    shares = (
        db.query(DocumentShare)
        .filter(DocumentShare.document_id == doc.id)
        .order_by(DocumentShare.created_at.asc())
        .all()
    )
    for share in shares:
        entries.append(
            AccessEntry(
                user_id=share.user.id,
                name=share.user.name,
                email=share.user.email,
                role=share.role,
            )
        )

    return entries
