import redis
import json
import numpy as np
from langchain_community.embeddings import DashScopeEmbeddings
from core.config import settings

class SemanticCache:
    def __init__(self):
        self.embeddings = DashScopeEmbeddings(model="text-embedding-v3", dashscope_api_key=settings.dashscope_api_key)
        # 直接用最原生的 redis 连
        self.r = redis.from_url(settings.redis_url, decode_responses=True)
        self.threshold = 0.90  # 余弦相似度，越接近 1 越相似

    def set(self, question: str, answer: str):
        try:
            # 直接算向量，存进原生的 Hash 里面
            vec = self.embeddings.embed_query(question)
            cache_key = f"semantic_cache:{hash(question)}"
            self.r.hset(cache_key, mapping={
                "question": question,
                "answer": answer,
                "vector": json.dumps(vec)
            })
            print("✅ 缓存写入原生 Hash 成功！")
        except Exception as e:
            print(f"❌ 写入失败: {e}")

    def get(self, question: str):
        try:
            vec = np.array(self.embeddings.embed_query(question))

            # 拉取所有缓存键
            keys = self.r.keys("semantic_cache:*")
            best_score = -1
            best_answer = None

            for k in keys:
                data = self.r.hgetall(k)
                if "vector" in data and "answer" in data:
                    cache_vec = np.array(json.loads(data["vector"]))
                    # 手写余弦相似度公式
                    score = np.dot(vec, cache_vec) / (np.linalg.norm(vec) * np.linalg.norm(cache_vec))
                    if score > best_score:
                        best_score = score
                        best_answer = data["answer"]

            print(f"📏 最高相似度得分: {best_score}")
            if best_score >= self.threshold:
                return best_answer
            return None
        except Exception as e:
            print(f"❌ 查询失败: {e}")
            return None