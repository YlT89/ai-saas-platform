from sqlmodel import SQLModel, Field
from typing import Optional
from datetime import datetime, timezone

class Document(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    filename: str = Field(description="原始文件名")
    kb_id: int = Field(foreign_key="kb.id")
    create_time: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))