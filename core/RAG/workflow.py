from typing import TypedDict
from langgraph.graph import StateGraph, END
from langchain_redis import RedisVectorStore
from langgraph.checkpoint.memory import MemorySaver

from core.RAG.rerank_app import rerank_text
from core.config import settings
from core.RAG.ai_config import get_embeddings, get_llm

# 实例化记忆存储器
memory = MemorySaver()

# 1. 定义真实状态（带上必要的参数）
class AgentState(TypedDict):
    question: str
    kb_id: int
    history: list
    context: str
    answer: str
    is_relevant: bool  # 质检员打分的标记
    rerank_score: float # 分数

# 2.质检节点
def check_relevance_node(state: AgentState):
    question = state.get("question", "")
    context = state.get("context", "")

    # 如果查库没查到，且是一句简短的话（或者纯打招呼），不报错，直接交给大模型自由回复
    if context == "知识库中暂无相关内容":
        if len(question) <= 15 and ("你好" in question or "在吗" in question):
            return {"is_relevant": True}  # 放行，让大模型去回答
        # 新增：Rerank 分数前置拦截，低分直接拒答，省一次 LLM 调用
        score = state.get("rerank_score", 1.0)  # 缺失默认 1.0，防止降级被误杀
        if score < 0.35:
            print(f"🚫 Rerank 低分拦截: {score:.3f} < 0.35")
            return {"is_relevant": False}

    # 让大模型判断资料和问题是否相关
    prompt = f"用户的提问是：{state['question']}\n检索的资料是：{state['context']}\n请问资料里包含能回答提问的内容吗？只回答 'YES' 或 'NO'，不要废话。"

    llm = get_llm()
    res = llm.invoke(prompt).content.strip().upper()

    # 如果包含NO，就触发拦截
    if "NO" in res:
        return {"is_relevant": False}
    return {"is_relevant": True}

# 2. 真实的查库+重排节点
def retrieve_node(state: AgentState):
    print(f"--- 正在查库: kb_{state['kb_id']} ---")
    # 在这里实例化，闭环
    vector_store = RedisVectorStore(
        redis_url=settings.redis_url,
        index_name=f"kb_index_{state['kb_id']}",
        embeddings=get_embeddings()  # 直接现用现取
    )
    retriever = vector_store.as_retriever(search_kwargs={"k": 15})
    docs = retriever.invoke(state["question"])


    # 提取文本
    doc_texts = [doc.page_content for doc in docs]

    # 调用 rerank 函数
    reranked_texts = rerank_text(state["question"], doc_texts)


    # 兼容处理：如果 reranked_texts 里面是是 [{"text": str, "score": float}]
    valid_texts = []
    top_score = 0.0
    for t in reranked_texts[:3]:
        valid_texts.append(t["text"])
        top_score = max(top_score, t["score"])  # 取最高分做判断基准

    top_context = "\n".join(valid_texts)
    return {
        "context": top_context or "知识库中暂无相关内容",
        "rerank_score": top_score,  # 带分回 Graph
    }

# 3. 定义直接回复节点
def direct_reply_node(state: AgentState):
    print("--- 正在直接回答 ---")
    return {"context": "无上下文，直接闲聊。"}

# 4. 路由判断
def route_question(state: AgentState):
    question = state["question"].strip()

    # 如果问题特别短（比如10个字以内），并且带“你好/在吗”，才算纯闲聊
    if len(question) <= 10 and ("你好" in question or "在吗" in question):
        return "direct_reply"

    # 其他所有情况（包括“你好，帮我查xxx”），全都去查库！
    return "retrieve"

# 5. 组装图
workflow = StateGraph(AgentState)

# 第一步：把现有的这 3 个节点“上户口”
workflow.add_node("retrieve", retrieve_node)
workflow.add_node("check_relevance", check_relevance_node)
workflow.add_node("direct_reply", direct_reply_node)

# 第二步：连线
# 1. 检索完 -> 去质检
workflow.add_edge("retrieve", "check_relevance")
# 2. 质检完 -> 不管过没过，图的任务都结束了，直接走 END 退回给路由
workflow.add_edge("check_relevance", END)
# 3. 废话节点 -> 结束
workflow.add_edge("direct_reply", END)

# 第三步：入口路由（判断是废话还是检索）
workflow.set_conditional_entry_point(route_question)

# 编译图时挂上记忆
rag_graph = workflow.compile(checkpointer=memory)