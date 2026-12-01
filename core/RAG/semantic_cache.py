import redis
import json
import numpy as np
import hashlib
from core.RAG.ai_config import get_embeddings
from core.config import settings

class SemanticCache:
    def __init__(self):
        self.embeddings = get_embeddings()
        # 直接用最原生的 redis 连
        self.r = redis.from_url(settings.redis_url, decode_responses=True)
        self.threshold = 0.90  # 余弦相似度，越接近 1 越相似

    def _key(self, kb_id: int, user_id: int, question: str) -> str:
        """租户前缀 + 稳定 hash：重启后同一问题能命中同一条缓存"""
        h = hashlib.md5(question.encode("utf-8")).hexdigest()
        return f"kb:{kb_id}:user:{user_id}:{h}"

    def set(self, kb_id: int, user_id: int, question: str, answer: str):
        try:
            # 直接算向量，存进原生的 Hash 里面
            vec = self.embeddings.embed_query(question)
            key = self._key(kb_id, user_id, question)
            self.r.hset(key, mapping={
                "question": question,
                "answer": answer,
                "vector": json.dumps(vec)
            })
            self.r.expire(key, 3600)
            print("✅ 缓存写入原生 Hash 成功！")
        except Exception as e:
            print(f"❌ 写入失败: {e}")

    def get(self, kb_id: int, user_id: int, question: str):
        try:
            vec = np.array(self.embeddings.embed_query(question))

            pattern = f"kb:{kb_id}:user:{user_id}:*"
            best_score, best_answer = -1, None
            for k in self.r.scan_iter(match=pattern):
                data = self.r.hgetall(k)
                if "vector" in data:
                    cache_vec = np.array(json.loads(data["vector"]))
                    score = np.dot(vec, cache_vec) / (
                            np.linalg.norm(vec) * np.linalg.norm(cache_vec)
                    )
                    if score > best_score:
                        best_score, best_answer = score, data["answer"]
            if best_score >= self.threshold:
                return best_answer
            return None
        except Exception as e:
            print(f"❌ 查询失败: {e}")
            return None

    def clear_cache_by_kb(self, kb_id: int) -> int:
        """删库时调：扫掉这个库所有用户的缓存"""
        n = 0
        for k in self.r.scan_iter(match=f"kb:{kb_id}:*"):
            n += self.r.delete(k)
        return n