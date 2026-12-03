from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlmodel import Session ,select
import tiktoken
import json
from langchain_classic.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from fastapi import Request
from pydantic import BaseModel
from langchain_core.messages import HumanMessage, AIMessage


# 导入项目内的依赖
from db.session import get_db
from dependencies.auth import get_active_user
from models.user import User
from models.chat import ChatMessage
from schemas.chat_schemas import ChatRequest
from core.config import settings
from core.Tookls.weather import get_weather
from core.limiter import limiter
from core.RAG.ai_config import get_llm
from crud.chat_crud import get_recent_messages

class MessageOut(BaseModel):
    role: str
    content: str

ROLE_MAP = {"user": "user", "human": "user", "assistant": "assistant", "ai": "assistant"}



# 对了，记得前端输入的时候不要在JSON字符串里加“”
def truncate_messages(messages: list, max_tokens: int = 3000):
    """从最老的消息开始删，直到总 Token 数小于限制"""
    encoding = tiktoken.get_encoding("cl100k_base")
    total_tokens = sum(len(encoding.encode(msg["content"])) for msg in messages)

    # 只要超了，就从最早的开始剔除（保留第一条 System Prompt）
    while total_tokens > max_tokens and len(messages) > 1:
        removed_msg = messages.pop(1)  # 索引0通常是System人设，不能删，所以从1开始删
        total_tokens -= len(encoding.encode(removed_msg["content"]))
    return messages



# 1、初始化大模型客户端 (使用 DeepSeek)
api_key = settings.api_key
if not api_key:
    raise ValueError("请在 .env 中配置 API_KEY")      # 记得这个和.env里面的要一致
client = get_llm()


chat_router = APIRouter(prefix="/chat", tags=["AI 对话"])

# 直接固定拉通用记录
@chat_router.get("/messages", response_model=list[MessageOut])
def list_general_messages(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user = Depends(get_active_user)
):
    msgs = get_recent_messages(db, None, current_user.id, limit)

    return [
        {"role": ROLE_MAP.get(m.role_type, "assistant"), "content": m.content}
        for m in msgs
    ]


@chat_router.post("/ask")
@limiter.limit("5/minute")  # 每个IP最多五分钟
async def chat_with_ai(
        request: Request,
        req: ChatRequest,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_active_user)  # 鉴权：只允许登录用户提问
):
    # 1、请求进来自动落一条 user 消息（流式生成前必须提交，保证历史配对）
    db.add(ChatMessage(
        user_id=current_user.id,
        role_type="user",
        content=req.question,
        kb_id=None  # 通用模式
    ))
    db.commit()

    # 2、查历史记录（查出来后，第一条必定是刚才存的当前问题）
    history_records = db.exec(
        select(ChatMessage)
        .where(ChatMessage.user_id == current_user.id)
        .where(ChatMessage.kb_id.is_(None))  # 只捞通用对话，隔离 RAG
        .order_by(ChatMessage.create_time.desc())
        .limit(9)
    ).all()

    # 核心防重：降序排出来的第一条是当前问题，剔除它去重！
    if history_records and history_records[0].content == req.question:
        history_records.pop(0)

    # 严格反转成时间正序（早 -> 晚）
    history_records.reverse()

    # 3、构造 LangChain 标准消息对象（严格过滤！）
    chat_history = []
    for msg in history_records:
        if not msg.content or not msg.content.strip():
            continue  # 1. 过滤空消息
        if msg.role_type == "user":
            chat_history.append(HumanMessage(content=msg.content.strip()))
        elif msg.role_type == "assistant":
            chat_history.append(AIMessage(content=msg.content.strip()))
        # 如果遇到不是 user/assistant 的脏数据，直接丢弃不 append

    # 4、定义工具和提示词模板
    tools = [get_weather]
    prompt = ChatPromptTemplate.from_messages([
        ("system",
         "你是一个得力的助手。请用自然流畅的中文回答。**严禁结巴，严禁重复字词（例如“我我”、“这这”），严禁照抄用户的话，严禁输出乱码。**"),
        # 加铁律
        MessagesPlaceholder(variable_name="chat_history"),
        ("human", "{input}"),
        MessagesPlaceholder(variable_name="agent_scratchpad"),
    ])

    # 5、创建 Agent 和执行器
    agent = create_tool_calling_agent(client, tools, prompt)
    agent_executor = AgentExecutor(agent=agent, tools=tools, prompt=prompt)

    # 6、定义同步生成器（SSE）
    def _sse(**kwargs) -> str:
        return f"data: {json.dumps(kwargs, ensure_ascii=False)}\n\n"

    async def stream_generator():
        full_ai_response = ""
        try:
            # 注意这里：必须同时把 input 和 chat_history 传进去！
            async for event in agent_executor.astream_events(
                    input={"input": req.question, "chat_history": chat_history},
                    version="v2"  # v1 已废弃，改 v2，能极大减少重复截断问题
            ):
                kind = event["event"]
                if kind == "on_chat_model_stream":
                    content = event["data"]["chunk"].content
                    if content:
                        full_ai_response += content
                        yield _sse(text=content)

                elif kind == "on_tool_start":
                    yield _sse(text=f"\n[调用工具: {event['name']}]\n")

        except Exception as e:
            yield _sse(text=f"[ERROR] {str(e)}")
            full_ai_response = "抱歉，生成回复时出错了。"

        finally:
            yield "data: [DONE]\n\n"  # 特殊标记，前端要 break
            # 10、核心：无论流式是否报错，结束时都把 AI 的完整回答存入数据库
            if full_ai_response:
                ai_msg = ChatMessage(
                    user_id=current_user.id,
                    role_type="assistant",
                    content=full_ai_response
                )
                db.add(ai_msg)
                db.commit()

    # 11、返回流式响应
    return StreamingResponse(
        stream_generator(),
        media_type="text/event-stream"
    )



