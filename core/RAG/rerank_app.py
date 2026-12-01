# pip install dashscope -i https://pypi.tuna.tsinghua.edu.cn/simple
import dashscope
from http import HTTPStatus
from core.config import settings


def rerank_text(query: str, documents: list[str]) -> list[str]:
    """调用 API 对文档进行重排，返回重排后的文档列表"""
    if not documents:
        return []

    try:
        resp = dashscope.TextReRank.call(
            model=settings.rerank_model,
            api_key=settings.dashscope_api_key,
            query=query,
            documents=documents,
            top_n=3,    # 只返回得分最高的三个
        )

        if resp.status_code == HTTPStatus.OK:
            # resp.output.results 里面按得分高低排好了
            results = resp.output.results
            return [{"text": documents[item.index], "score": item.relevance_score} for item in results]
        else:
            print(f"❌ Rerank 接口报错, 状态码: {resp.status_code}")
            return [{"text": doc, "score": 1.0} for doc in documents]
    except Exception as e:
        print(f"❌ Rerank 网络异常, 降级处理: {e}")
        return [{"text": doc, "score": 1.0} for doc in documents]