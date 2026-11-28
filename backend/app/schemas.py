from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field

class UserBase(BaseModel):
    email: str
    name: str

class UserRead(UserBase):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class DocumentCreate(BaseModel):
    title: str = "Untitled Document"
    content: Dict[str, Any] = Field(default_factory=lambda: {"type": "doc", "content": []})

class DocumentUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[Dict[str, Any]] = None

class DocumentRead(BaseModel):
    id: int
    title: str
    content: Dict[str, Any]
    owner_id: int
    owner_email: Optional[str] = None
    role: str  # "owner" | "editor" | "viewer"
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

class ShareCreate(BaseModel):
    email: str
    role: Literal["viewer", "editor"] = "viewer"

class ShareRead(BaseModel):
    id: int
    document_id: int
    user_id: int
    user_email: str
    role: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class DocumentListItem(BaseModel):
    id: int
    title: str
    updated_at: datetime
    owner_name: str
    owner_email: str
    role: str  # "owner" | "editor" | "viewer"

class DocumentListResponse(BaseModel):
    owned: List[DocumentListItem]
    shared: List[DocumentListItem]

class AccessEntry(BaseModel):
    user_id: int
    name: str
    email: str
    role: str  # "owner" | "editor" | "viewer"
