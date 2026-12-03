from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class GlobalSettings(BaseSettings):
    app: str = 'dev'
    db_url: str = 'sqlite:///./dev1.db'
    # 改成这样：
    cors_origins: str = "http://localhost:5173, http://127.0.0.1:5173, http://localhost:8501"
    redis_url: str = "redis://localhost:6379/0"
    secret_key: str     # 把这个写进环境变量，从环境变量中读
    token_expire_min: int = 120
    api_key: str = Field(..., min_length=3)     # deepseek
    dashscope_api_key: str = Field(..., min_length=3)   # 千问
    gaode_api_key: str = Field(..., min_length=3)   # 高德

    # 新增 LangSmith 追踪配置
    LANGCHAIN_TRACING_V2: str = "true"
    LANGCHAIN_API_KEY: str = ""
    LANGCHAIN_PROJECT: str = "ai-saas-platform"

    # 新增全局模型
    llm_model: str = "deepseek-chat"
    embedding_model: str = "text-embedding-v3"
    rerank_model: str = "gte-rerank-v2"
    deepseek_base_url: str = "https://api.deepseek.com"

    # openai 配置
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o"

    # 注意下面这俩如果不走代理或特殊路线，直接用官方默认即可，不用填 base_url 其实也行
    # anthropic 配置
    claude_api_key: str = ""
    claude_base_url: str = "https://api.anthropic.com"
    claude_model: str = "claude-3.5"

    # gemini 配置
    gemini_api_key: str = ""
    gemini_model: str = "gemini-1.5-pro"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding='utf-8',extra='ignore')

# 全局实例，所有的环境变量都从这里走，其它地方就不用到处导入了
settings = GlobalSettings()