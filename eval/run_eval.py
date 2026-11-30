import sys
import types
import pydantic.v1     # 导入真正的 pydantic v1 兼容层
import json

# 【防坑补丁】RAGAS 强依赖了老版谷歌 VertexAI，但咱们根本不用它，这里伪造一个模块骗过它
fake_vertex_mod = types.ModuleType("langchain_community.chat_models.vertexai")
fake_vertex_mod.ChatVertexAI = object
sys.modules["langchain_community.chat_models.vertexai"] = fake_vertex_mod

# 防坑补丁 2：两套路径都要骗，langchain_core 和 langchain 都要指向 pydantic.v1
sys.modules['langchain_core.pydantic_v1'] = pydantic.v1
sys.modules['langchain.pydantic_v1'] = pydantic.v1

import os
from dotenv import load_dotenv
load_dotenv()

# 1.引入模型
from langchain_community.embeddings import DashScopeEmbeddings
from core.config import settings
from langchain_openai import ChatOpenAI

# 2.引入 RAGAS
from ragas import evaluate
from ragas.metrics import (
    faithfulness,
    answer_relevancy,
    context_precision,
    context_recall
)
from datasets import Dataset
from ragas.metrics import AnswerRelevancy

answer_relevancy_metric = AnswerRelevancy(
    strictness=1, # 强制 DeepSeek 只生成1个问题，绕过 API 限制
    name="answer_relevancy"
)


# 初始化百炼的模型（RAGAS 测评也需要大模型和向量模型去算分）
# 弃用 qwen-turbo，换成 DeepSeek 来做评测裁判
llm = ChatOpenAI(
    model="deepseek-chat",
    api_key=settings.api_key,
    base_url="https://api.deepseek.com",
    max_retries=5 # 加个重试兜底
)
embeddings = DashScopeEmbeddings(model="text-embedding-v3", dashscope_api_key=settings.dashscope_api_key)

# 1. 引入你主项目里的真实 RAG 检索逻辑 (路径你按实际改)
from core.RAG.workflow import retrieve_node
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage

# 2. 准备测试问题和标准答案（你可以自己改，在json那个文件里）
# 读取外部 dataset.json
with open("eval/dataset.json", "r", encoding="utf-8") as f:
    eval_data = json.load(f)

real_questions = [item["question"] for item in eval_data]
real_ground_truths = [item["ground_truth"] for item in eval_data]

# 3. 真实调用：拿 Context + 生成 Answer
real_contexts = []
real_answers = []

# 把这里改成手动给模型喂假数据
# real_answers = [
#     "系统支持图片和音频的多模态上传。", # 伪造一句假话，上下文里根本没有
#     "防幻觉失败会直接返回 500 错误码。"  # 伪造一句假话，上下文里根本没这回事
# ]
#
# real_contexts = [
#     ["前端通过 API 与后端进行数据交互，支持 SSE 流式输出。"],
#     ["系统采用 Redis 存储，防幻觉如果失败会返回 400 拦截。"]
# ]

gen_llm = ChatOpenAI(model="deepseek-chat", api_key=settings.api_key, base_url="https://api.deepseek.com")

print("正在跑真实的 RAG 检索与生成...")
for q, truth in zip(real_questions, real_ground_truths):
    # ① 跑真实的检索节点（注意传入 kb_id，你测试库里得真有这个知识库）
    # 假设你测试用的知识库 ID 是 1
    fake_state = {"question": q, "kb_id": 1}
    try:
        result = retrieve_node(fake_state)
        context_str = result.get("context", "")
    except Exception as e:
        print(f"检索报错，请检查本地 Redis 是否启动: {e}")
        context_str = "知识库中暂无相关内容"

    real_contexts.append([context_str])

    # ② 把检索到的 context 喂给大模型，让它生成真实回答
    prompt = f"""
    你是一个严谨的助手。请严格根据以下上下文回答问题。
    如果上下文里没有答案，你只能回答“知识库中暂无相关内容”，绝不允许自己编造。
    上下文：{context_str}
    问题：{q}
    """
    msg = gen_llm.invoke([HumanMessage(content=prompt)])
    real_answers.append(msg.content)

    print(f"✅ 问题: {q}\n📝 检索到: {context_str[:20]}...\n🤖 回答: {msg.content[:20]}...\n")

# 4. 组装成 RAGAS 需要的 Dataset
real_dataset = Dataset.from_dict({
    "question": real_questions,
    "answer": real_answers,
    "contexts": real_contexts,
    "ground_truth": real_ground_truths
})

# 5. 开测
print("\n开始评测真实数据...")
result = evaluate(
    dataset=real_dataset,
    metrics=[
        faithfulness,   # 测幻觉
        answer_relevancy_metric,   # 答案相关性
        context_precision,  # 上下文精确率
        context_recall  # 上下文召回率
    ],
    llm=llm,
    embeddings=embeddings,
)
print(f"\n💡 真实业务评测结果: {result}")