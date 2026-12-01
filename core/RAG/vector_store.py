import os
from langchain_redis import RedisVectorStore
from core.RAG.ai_config import get_embeddings, get_index_name

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6380/0")

def get_vector_store(kb_id: int) -> RedisVectorStore:
    """统一出口，以后 worklfow.py 里的检索也改成调它"""
    return RedisVectorStore(
        redis_url=REDIS_URL,
        index_name=get_index_name(kb_id),
        embeddings=get_embeddings(),
    )

def drop_kb_index(kb_id: int) -> None:
    """删库：索引 + 底下所有向量一起清"""
    try:
        # drop=True 才连文档一起删，少了这个参数索引没了文档还在
        get_vector_store(kb_id).index.delete(drop=True)
    except Exception as e:
        # 空库（索引压根没建）也走这里，属正常，绝不能阻塞 DB 删除
        print(f"[WARN] 清理索引 {get_index_name(kb_id)} 失败: {e}")