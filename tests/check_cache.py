from dotenv import load_dotenv
load_dotenv()
from core.RAG.semantic_cache import SemanticCache

c = SemanticCache()
c.set("系统用了什么数据库？", "系统用了 Redis 向量数据库。")

# 用完全不同的问法试试
ans = c.get("你们系统用的数据库是啥？")
print("匹配到的答案：", ans)