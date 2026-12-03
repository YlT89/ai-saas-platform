import redis
from core.config import settings
from core.RAG.vector_store import  get_index_name
from core.RAG.semantic_cache import SemanticCache

semantic_cache = SemanticCache()

def purge_document(kb_id: int, doc_id: int):
    """物理删除指定文档的所有向量 chunk，并清空该库语义缓存"""
    try:
        r = redis.from_url(settings.redis_url, decode_responses=True)
        index_name = get_index_name(kb_id)

        keys_to_delete = []
        # 遍历这个库下的所有向量 key（形如 kb_index_3:xxxxx）
        cursor = 0
        while True:
            cursor, keys = r.scan(cursor=cursor, match=f"{index_name}:*", count=1000)
            for key in keys:
                # 直接看这条向量底层的 doc_id 是不是我们要删的
                if r.hget(key, "doc_id") == str(doc_id):
                    keys_to_delete.append(key)
            if cursor == 0:
                break

        if keys_to_delete:
            r.delete(*keys_to_delete)
            print(f"✅ 成功删除 {len(keys_to_delete)} 个向量块")

    except Exception as e:
        print(f"❌ 删向量失败: {e}")

    # 3. 顺手清空缓存（防止旧答案诈尸秒回！）
    semantic_cache.clear_cache_by_kb(kb_id)