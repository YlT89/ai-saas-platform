from sqlmodel import SQLModel
from typing import  List
from schemas.address_schemas import AddressPublic
from datetime import datetime
from pydantic import EmailStr, Field, field_validator
from typing import Optional
import re

# 用户名规则：3-20 位，只允许字母 / 数字 / 下划线
USERNAME_PATTERN = r"^[a-zA-Z0-9_]{3,20}$"


class UserBase(SQLModel):
    # Field 里的 min/max_length 会被 Pydantic 用来校验，建表时自动忽略
    username: str = Field(..., min_length=3, max_length=20)
    # 选填邮箱：不填就是 None
    email: Optional[EmailStr] = None

    @field_validator("username")
    @classmethod
    def check_username(cls, v: str) -> str:
        if not re.match(USERNAME_PATTERN, v):
            raise ValueError("用户名只能包含字母、数字、下划线，长度 3-20 位")
        return v


class UserCreate(UserBase):
    password: str = Field(..., min_length=6, max_length=32)

    @field_validator("password")
    @classmethod
    def check_password_length(cls, v: str) -> str:
        # 只校验长度，不强制大小写 / 特殊字符
        if not 6 <= len(v) <= 32:
            raise ValueError("密码长度必须在 6-32 位之间")
        return v

class UserUpdate(SQLModel):
    username: Optional[str] = None
    email: Optional[EmailStr] = None


class UserPublic(UserBase):
    id: int
    role: str
    disabled: bool
    create_time: datetime
    addresses: List[AddressPublic] = Field(default_factory=list)