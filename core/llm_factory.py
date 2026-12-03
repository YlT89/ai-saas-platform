from core.config import settings

def get_llm(provider: str = "deepseek"):
    """统一大模型工厂，懒加载机制，不用的包不用装也不会报错"""

    if provider == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url
        )

    elif provider == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(
            model=settings.claude_model,
            api_key=settings.claude_api_key
            # base_url 默认就是官方，不用填，除非你走代理
        )

    elif provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            google_api_key=settings.gemini_api_key
        )

    else: # 默认走 DeepSeek
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=settings.llm_model,
            api_key=settings.api_key, # 👈 修正了你刚才写错的 ds_api_key
            base_url=settings.deepseek_base_url
        )