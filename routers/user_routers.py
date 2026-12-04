from fastapi import APIRouter, Depends, Query
from sqlmodel import Session, select
from sqlalchemy.orm import selectinload
from db.session import get_db
from dependencies.auth import get_active_user
from models.user import User
from schemas.user_schemas import UserPublic, UserUpdate
from crud.user_crud import user_crud
from core.response import ApiResp, PageData, success_resp, fail_resp
from sqlalchemy import func
from starlette.exceptions import HTTPException
from models.chat import ChatMessage
from services.document_service import semantic_cache
from core.RAG.vector_store import drop_kb_index
from crud.kb_crud import kb_crud

user_router = APIRouter(prefix='/user', tags=['用户管理'], dependencies=[Depends(get_active_user)])

@user_router.delete("/del/{uid}")
def del_user(uid: int, db: Session = Depends(get_db), current_user: User = Depends(get_active_user)):
    if uid != current_user.id:
        raise HTTPException(status_code=403, detail="无权删除他人账号")

    # 1. 先清理外部资源（Redis / 缓存），加异常捕获，就算 Redis 挂了也绝不阻碍数据库删除！
    try:
        for kb in kb_crud.list_by_user(db, uid):
            drop_kb_index(kb.id)
            semantic_cache.clear_cache_by_kb(kb.id)
    except Exception as e:
        print(f"⚠️ 注销时清理Redis异常，已跳过: {e}")

    # 2. 硬核删库：直接走 SQL 批量删除，不走 ORM 遍历（快且不会漏）
    try:
        from models import ChatMessage, KB, Document

        kb_ids = [kb.id for kb in kb_crud.list_by_user(db, uid)]

        # 删聊天记录
        db.query(ChatMessage).filter(ChatMessage.user_id == uid).delete(synchronize_session=False)

        # 删文档 (如果有关联的库)
        if kb_ids:
            db.query(Document).filter(Document.kb_id.in_(kb_ids)).delete(synchronize_session=False)

        # 删知识库
        db.query(KB).filter(KB.user_id == uid).delete(synchronize_session=False)

        # 删用户
        db.delete(current_user)
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"注销清理失败: {str(e)}")

    return success_resp(msg="账号注销成功")

# 获取当前用户信息，不需要分页参数
@user_router.get("/me", response_model=ApiResp[UserPublic])
def get_my_info(user: User = Depends(get_active_user)):
    return success_resp(user)

# 获取用户列表，带分页参数
@user_router.get("/list", response_model=ApiResp[PageData[UserPublic]])
def list_user(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, le=50),
    db: Session = Depends(get_db)
):
    stmt = select(User).options(selectinload(User.addresses))
    offset = (page - 1) * page_size
    items =db.exec(stmt.offset(offset).limit(page_size)).all()
    total = db.exec(select(func.count(User.id))).one()
    page_data = PageData(page=page, page_size=page_size, total=total, items=items)
    return success_resp(page_data)

# 修改个人信息
@user_router.put('/update', response_model=ApiResp[UserPublic])
def update_user(
        update_in: UserUpdate,
        user: User = Depends(get_active_user),
        db: Session = Depends(get_db),
):
    update_data = update_in.model_dump(exclude_unset=True)
    new_user = user_crud.update(db, user, update_data)
    return success_resp(new_user)

# 删除账号
@user_router.delete('/del/{uid}', response_model=ApiResp)
def del_user(uid: int, db: Session = Depends(get_db),current_user: User = Depends(get_active_user)):
    if uid != current_user.id:
        raise HTTPException(status_code=403, detail="无权删除他人账号")
    obj = user_crud.delete(db,uid)
    if not obj:
        return fail_resp('用户不存在', 404)
    return success_resp(msg='恭喜去世')