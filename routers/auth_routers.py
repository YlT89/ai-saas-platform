from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlmodel import Session
from core.response import ApiResp, success_resp

from db.session import get_db
from core.security import get_password_hash, verify_password, DUMMY_HASH
from schemas.user_schemas import UserCreate
from crud.user_crud import user_crud
from dependencies.auth import create_token
from models import User


auth_router = APIRouter(prefix='/auth', tags=['登录注册'])

@auth_router.post('/register', response_model=ApiResp, summary="用户注册")
def register(user_in: UserCreate, db: Session = Depends(get_db)):
    if user_crud.get_by_username(db, user_in.username):
        raise HTTPException(status_code=400, detail='用户已存在')

    # 2. 顺手把邮箱查重补上（新增这几行）
    if user_in.email:
        # 如果前端真的传了邮箱，才去查重
        existing_email = db.query(User).filter(User.email == user_in.email).first()
        if existing_email:
            raise HTTPException(status_code=400, detail='该邮箱已被注册')

    # 统一使用 get_password_hash
    hash_pwd = get_password_hash(user_in.password)

    user_data = user_in.model_dump(exclude={"password"})
    user_data["hashed_password"] = hash_pwd

    db_user = user_crud.create(db, user_data)
    return success_resp(msg="注册成功", data={"username": db_user.username})

@auth_router.post('/login', summary="登录获取Token")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = user_crud.get_by_username(db, form_data.username)

    if not user:
        # 用动态生成的 DUMMY_HASH 做假校验，防止黑客通过响应时间猜用户名
        verify_password(form_data.password, DUMMY_HASH)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_token({'sub': user.username})
    return {'access_token': token, 'token_type': 'bearer'}