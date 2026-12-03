import os
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Request, status, Query
from sqlmodel import Session, select
import shutil
from typing import List
import json
from pydantic import BaseModel

from db.session import get_db
from models.user import User
from models.kb import KB
from schemas.kb_schemas import KBCreate, KBPublic
from dependencies.auth import  get_active_user
from crud.kb_crud import kb_crud
from schemas.chat_schemas import ChatRequest
from core.RAG.ai_config import get_llm, prompt_template
from core.RAG.tasks import process_document_task
from celery.result import AsyncResult
from core.RAG.celery_app import celery_app
from models.chat import ChatMessage
from fastapi.responses import StreamingResponse
from core.limiter import limiter
from core.RAG.workflow import rag_graph
from core.RAG.semantic_cache import SemanticCache
from core.RAG.vector_store import drop_kb_index
from models.document import Document
from services.document_service import purge_document
from crud.chat_crud import get_recent_messages

semantic_cache = SemanticCache()

cache = SemanticCache()

kb_router = APIRouter(prefix="/kb", tags=["知识库管理"])

os.makedirs("./uploads", exist_ok=True) # 自动创建文件夹（如果不存在的话）

# 响应模型
class MessageOut(BaseModel):
    role: str
    content: str

# 映射表（关键：把库里的 role_type 转成前端熟悉的 role）
ROLE_MAP = {"user": "user", "human": "user", "assistant": "assistant", "ai": "assistant"}

@kb_router.get("/{kb_id}/messages", response_model=list[MessageOut])
def list_messages(
    kb_id: int,
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user = Depends(get_active_user)
):
    # 1. IDOR 校验：先查库归属，防越权
    kb = kb_crud.get_by_id_and_user(db, kb_id, current_user.id)
    if not kb:
        raise HTTPException(status_code=403, detail="无权访问该知识库")

    # 2. 拿数据
    msgs = get_recent_messages(db, kb_id, current_user.id, limit)

    # 3. 格式转换，吐给前端
    return [
        {"role": ROLE_MAP.get(m.role_type, "assistant"), "content": m.content}
        for m in msgs
    ]

# ==========================================
# 获取当前用户的知识库列表
# ==========================================
@kb_router.get("/list", response_model=List[KBPublic])
def list_kbs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_active_user)
):
    # 路由只负责调 CRUD，不碰 SQL
    return kb_crud.list_by_user(db, current_user.id)

# 获取当前知识库内的列表
@kb_router.get("/{kb_id}/docs", response_model=list[Document])
def list_documents(
    kb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_active_user) # 顺手加上鉴权
):
    # 顺便验证一下是不是当前用户的库
    kb = kb_crud.get_by_id_and_user(db, kb_id, current_user.id)
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在或无权操作")

    return kb_crud.get_documents(db, kb_id)


# 删库
@kb_router.delete("/{kb_id}")
def delete_kb(
    kb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_active_user),
):
    kb = kb_crud.get_by_id_and_user(db, kb_id, current_user.id)  # 归属校验，防越权删别人库
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在或无权操作")

    drop_kb_index(kb_id)      # 1. 先清向量（幂等）
    semantic_cache.clear_cache_by_kb(kb_id)
    kb_crud.delete(db, kb.id)    # 2. 再删 DB（含 chat_message 级联）
    return {"msg": "已删除"}

# 单文档删除
@kb_router.delete("/{kb_id}/doc/{doc_id}")
def delete_document(
    kb_id: int,
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_active_user)
):
    # 先验证这个知识库是不是当前用户的
    kb = kb_crud.get_by_id_and_user(db, kb_id, current_user.id)
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在或无权操作")

    # 再删 MySQL 记录
    doc = kb_crud.get_document(db, doc_id)
    if not doc or doc.kb_id != kb_id:
        raise HTTPException(status_code=404, detail="文档不存在")
    db.delete(doc)
    db.commit()

    # 最后暴力清库
    purge_document(kb_id, doc_id)

    return {"msg": "删除成功"}


# ==========================================
# 1. 创建知识库
# ==========================================
@kb_router.post("/create", response_model=KBPublic, status_code=status.HTTP_201_CREATED)
def create_kb(
        kb_in: KBCreate,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_active_user)
):
    # 查重
    existing_kb = kb_crud.get_by_name_and_user(db, kb_in.name, current_user.id)
    if existing_kb:
        raise HTTPException(status_code=400, detail="您已经创建过同名的知识库了")

    db_kb = KB(name=kb_in.name, user_id=current_user.id)
    db.add(db_kb)
    db.commit()
    db.refresh(db_kb)
    return db_kb


# ==========================================
# 2. 上传文件并存入向量库
# ==========================================
@kb_router.post("/{kb_id}/upload")
async def upload_kb(
        kb_id: int,
        file: UploadFile = File(...),  # 接收用户上传的文件
        # File(...)、Field(...)、Query(...)、Body(...)，加上 ... 都代表“必填”。

        db: Session = Depends(get_db),
        current_user: User = Depends(get_active_user),

):
    # 验证知识库是否属于当前用户
    kb = db.get(KB, kb_id)
    if not kb or kb.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="知识库不存在或无权限")

    # 先查有没有同名文档
    existing = kb_crud.get_by_filename(db, kb_id, file.filename)

    # 如果有，先干掉它的向量、缓存和数据库记录
    if existing:
        purge_document(kb_id, existing.id)
        db.delete(existing)
        db.commit()
        print(f"🔄 覆盖同名文档: {file.filename}")

    # 读取上传的文件内容
    # 1. 把文件存到本地临时目录
    os.makedirs("uploads", exist_ok=True)
    file_path = f"uploads/{kb_id}_{file.filename}"
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # 先在 MySQL 里建一条文档记录，拿到 doc_id
    new_doc = Document(filename=file.filename, kb_id=kb_id)
    db.add(new_doc)
    db.commit()
    db.refresh(new_doc)

    # 2. 把 doc_id 传给 Celery，派发给 Celery 后台处理（注意这里加了 .delay）
    task = process_document_task.delay(file_path, kb_id, new_doc.id)

    # 3. 直接返回，不用等它处理完！
    return {"msg": "文件已上传，正在后台排队处理，请稍后刷新查看进度", 'task_id': task.id}  # 把这个任务的唯一 ID 给前端

# 进度接口
@kb_router.get("/{kb_id}/task/{task_id}/status")
async def get_task_status(
        kb_id: int,
        task_id: str,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_active_user)
):
    # 核心：先查库，确保这个知识库是当前用户的！
    kb = db.get(KB, kb_id)
    if not kb or kb.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权访问此知识库")

    # 校验通过后，再去查 Celery 状态
    task_result = AsyncResult(task_id, app=celery_app)

    # 状态可能是：PENDING(排队中), STARTED(执行中), SUCCESS(成功), FAILURE(失败)
    if task_result.state == 'SUCCESS':
        return {"status": "SUCCESS", "result": task_result.result}
    elif task_result.state == 'FAILURE':
        return {"status": "FAILURE", "error": str(task_result.info)}
    else:
        return {"status": task_result.state}

# ==========================================
# 3. 进行 RAG 提问
# ==========================================
@kb_router.post("/{kb_id}/chat")
@limiter.limit("5/minute")
async def chat_kb(
        request: Request,
        kb_id: int,
        req: ChatRequest,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_active_user),
        llm=Depends(get_llm),  # 用依赖注入拿实例
):
    kb = db.get(KB, kb_id)
    if not kb or kb.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="知识库不存在或无权限")

    db.add(ChatMessage(
        user_id=current_user.id,
        role_type="user",
        content=req.question,
        kb_id=kb_id  # RAG 模式绑库
    ))
    db.commit()

    history_records = db.exec(
        select(ChatMessage)
        .where(ChatMessage.user_id == current_user.id)
        .where(ChatMessage.kb_id == kb_id)  # 严格锁死当前知识库
        .order_by(ChatMessage.create_time.desc())
        .limit(4)
    ).all()

    # 核心净化：把 SQL 对象转成纯字典，喂给 LangGraph
    history_data = [
        {"role": msg.role_type, "content": msg.content}
        for msg in history_records
    ]

    # 1. 构造初始状态
    initial_state = {
        "question": req.question,
        "kb_id": kb_id,
        "history": history_data
    }

    # ⚡ 缓存拦截：在这里查
    cached_ans =semantic_cache.get(kb_id, current_user.id, req.question)
    if cached_ans:
        # 命中缓存，直接伪造一个SSE流返回去，跳过下面所有的图执行
        async def fake_stream():
            yield f"data: {json.dumps({'text': cached_ans}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(fake_stream(), media_type="text/event-stream")

    # 2. 执行图
    config = {"configurable": {"thread_id": f"user_{current_user.id}_kb_{kb_id}"}}  # 每个用户+库，独立记忆
    result = await rag_graph.ainvoke(initial_state, config=config)


    # 3. 拿结果（取图里返回的 context）
    # 先判断质检有没有被拦截
    if not result.get("is_relevant", False):
        # 新增：把这次拒答也落库，让历史保持 user→assistant 成对结构
        reject_msg = ChatMessage(
            user_id=current_user.id,
            role_type="assistant",
            content="抱歉，知识库中未找到与该问题相关的内容。",
            kb_id=kb_id,
        )
        db.add(reject_msg)
        db.commit()
        raise HTTPException(status_code=400, detail="抱歉，知识库中未找到与该问题相关的内容。")

    # 没有被拦截再接着走
    context_text = result["context"]

    async def stream_generator():
        full_ai_response = ""
        try:
            # 1. 在这里重组 system_prompt（利用查回来的 context_text）
            system_prompt = prompt_template.format(context=context_text)

            # 2. 组装 messages：系统提示词 + 配对清洗后的历史 + 当前提问
            messages = [{"role": "system", "content": system_prompt}]

            # 只保留完整的 user→assistant 对，丢掉被拦断的哑炮
            clean = []
            for i in range(len(history_records) - 1):
                if history_records[i].role_type == "user" and history_records[i + 1].role_type == "assistant":
                    clean.extend([history_records[i], history_records[i + 1]])

            # 只取最近 4 轮（8 条），防止 token 无限膨胀
            for msg in clean[-8:]:
                messages.append({"role": msg.role_type, "content": msg.content})

            messages.append({"role": "user", "content": req.question})

            # 3. 把整装待发的 messages 传给大模型
            async for chunk in llm.astream(messages):
                content = chunk.content
                if content:
                    full_ai_response += content
                    yield f"data: {json.dumps({'text': content}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'text': f'[ERROR] {str(e)}'}, ensure_ascii=False)}\n\n"
        finally:
            yield "data: [DONE]\n\n"
            if full_ai_response:
                # 写缓存：把问答存入语义缓存
                semantic_cache.set(kb_id, current_user.id, req.question, full_ai_response)

                ai_msg = ChatMessage(
                    user_id=current_user.id,
                    role_type="assistant",
                    content=full_ai_response,
                    kb_id=kb_id  # 把AI回复也归入当前知识库
                )
                db.add(ai_msg)
                db.commit()

    return StreamingResponse(stream_generator(), media_type="text/event-stream")