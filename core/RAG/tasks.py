# 注意这个文件需要双开终端
from core.RAG.celery_app import celery_app
from core.RAG.ai_config import get_embeddings, get_index_name

from langchain_community.document_loaders import TextLoader, PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_redis import RedisVectorStore
import os

@celery_app.task
def process_document_task(file_path: str, kb_id: int, doc_id: int):
    """后台默默处理文档的苦力任务"""
    print(f'让我瞅瞅都是啥文件： {file_path}, 属于知识库 {kb_id}')

    try:
        # 1、苦力负责判断文件类型并加载
        ext = os.path.splitext(file_path)[1].lower()
        if ext == '.pdf':
            loader = PyPDFLoader(file_path)
        elif ext == '.txt':
            # 先试 utf-8，遇到 GBK 异常再退回
            try:
                loader = TextLoader(file_path, encoding='utf-8')
                loader.load()  # 试探性调用，触发异常
            except UnicodeDecodeError:
                loader = TextLoader(file_path, encoding='gbk')
        else:
            print(f'不太支持哦: {file_path}')
            return

        # 统一在这里执行加载
        docs = loader.load()


        # 2、切分
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=300,
            chunk_overlap=50,
            length_function=len,
            separators=["\n\n", "\n", "。", "！", "？", "，", " ", ""]  # 优先按段落、句号切，最后才是按字切
        )
        texts = text_splitter.split_documents(docs)

        # 3、向量化入库
        embeddings = get_embeddings()
        index_name = get_index_name(kb_id)

        # 先实例化
        vector_store = RedisVectorStore(
            # 向量库固定用 0 号库，与 Celery broker（1 号库）分开
            # 强制从环境变量读取，不设死默认值，防止串台
            redis_url=os.getenv("REDIS_URL", "redis://localhost:6380/0"),
            index_name=index_name,
            embeddings=embeddings,
        )

        # 在 add_documents 之前，遍历给每个 chunk 打标签
        for text in texts:
            text.metadata["doc_id"] = doc_id
            text.metadata["source"] = os.path.basename(file_path)

        # 使用 add_documents，如果索引不存在它会自动建；存在就直接追加
        vector_store.add_documents(documents=texts)

        print(f"【DEBUG】切分出的文档块数：{len(texts)}")
        print(f'你的知识库 {kb_id} 的文档 {file_path} 处理好了')
    except Exception as err:
        print(f'哎呀~处理文件 {file_path} 的时候走神了: {str(err)}')
    finally:
        # 处理完文件就直接清理本地临时文件
        if os.path.exists(file_path):
            os.remove(file_path)
            print(f'好了我干完活了 {file_path} 该下班了')
