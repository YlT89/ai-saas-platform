# AI-SaaS-Platform v1.0.0 (生产级多租户 RAG 系统)
> ⚠️ 本项目已冻结。当前版本实现了完整的核心闭环，后续进入维护模式。

![项目演示](docs/流程.gif)

本项目是一个基于 **FastAPI + LangChain + LangGraph + Streamlit** 构建的完整企业级 AI SaaS 平台。从最初的基础分层脚手架，逐步演进为具备**多租户物理隔离、Agentic RAG 闭环、异步任务队列、语义缓存降本**的生产级应用。

## 🛠️ 核心技术栈

*   **Web 框架**: FastAPI (高性能异步 Web 框架)
*   **前端交互**: Streamlit (SSE 流式打字机输出、文件上传交互)
*   **数据校验**: Pydantic V2 (强类型校验与 DTO 转换)
*   **数据库 ORM**: SQLModel + SQLite (支持连接池与多租户数据隔离)
*   **大模型工作流**: **LangGraph** (状态机编排、条件路由、记忆持久化)
*   **向量检索 (RAG)**: **Redis Stack** (物理隔离多租户索引) + DashScope Embeddings
*   **精排与防幻觉**: 阿里百炼 **gte-rerank-v2 API** + 原生语义缓存 + LLM 质检拦截
*   **异步任务**: Celery + Redis (处理文档解析与向量化，拒绝前端阻塞)
*   **容器化部署**: Docker + Docker Compose (多容器一键编排、健康检查、自动重启)
*   **大模型统一抽象**：`llm_factory` 懒加载工厂，一套代码无缝切换 DeepSeek / OpenAI / Gemini 等 Provider。
*   **网络与代理适配**：针对国内云端环境与海外 API 隔离，提供内网安全与代理穿透方案。

## 🏗️ 项目架构概览

采用标准的微服务分层架构，严格区分职责：

```text
ai-saas-platform/
├── core/                 # 核心配置层
│   ├── RAG/              # RAG 核心逻辑
│   │   ├── workflow.py   # LangGraph 状态机定义（检索、质检、路由节点）
│   │   ├── rerank_app.py # 阿里百炼 Rerank 精排封装（双层异常降级）
│   │   ├── semantic_cache.py # 原生 Redis 语义缓存（降本增效）
│   │   ├── ai_config.py  # 大模型与 Embedding 配置
│   │   └── tasks.py      # Celery 异步切分任务
│   ├── config.py         # Pydantic-settings 全局环境变量配置
│   ├── exceptions.py     # 全局异常拦截，统一 JSON 返回格式
│   ├── middlewares.py    # 跨域与请求日志中间件
│   └── response.py       # 统一响应模型
├── crud/                 # 数据访问层 (基于泛型的通用 CRUD 封装)
├── db/                   # 数据库与会话引擎配置
├── dependencies/         # 全局依赖注入 (JWT 鉴权守卫)
├── models/               # 数据库实体 (User, KB, ChatMessage 等)
├── routers/              # API 路由层 (Auth, User, KB, Chat)
├── schemas/              # DTO 数据校验模型
├── tests/                # Pytest & RAGAS 自动化评测
├── ui.py                 # Streamlit 前端交互页面
└── docker-compose.yml    # 多容器一键编排 (Redis, Backend, Worker, Frontend)
✨ 核心功能亮点
Agentic RAG 闭环工作流 (LangGraph)：彻底抛弃传统死板检索，采用 LangGraph 构建 路由 -> 检索 -> 质检 -> 生成 的状态机。结合 MemorySaver 按 thread_id (基于用户和知识库) 实现多轮对话上下文隔离。
防幻觉拦截机制：在 Graph 中引入 check_relevance 节点，大模型判断检索内容与问题无关时直接拦截并返回 400，绝不把无根据的瞎编回答传给前端。
双层降级 Rerank 精排链路：Redis 拉取 k=15 粗排结果，接入阿里百炼 gte-rerank-v2 提取前 3 精排。封装了网络异常与状态码异常的双层降级保护，保证主链路高可用。
原生语义缓存 (Semantic Cache)：弃用过度封装的组件，手写 numpy 余弦相似度算法 + 原生 Redis Hash 存储，实现毫秒级相似问题命中返回，大幅降低 Token 成本。
多租户物理隔离的 RAG：用户上传的文档经过异步切分后，存入以 kb_index_{kb_id} 命名的独立 Redis 索引中，彻底杜绝数据串台。
Celery 异步处理管道：大文件上传后即刻返回 task_id，后台 Worker 默默进行文档解析、分块与向量化，前端通过轮询实时展示解析进度。
基于 SSE 的流式对话：支持打字机效果的 AI 回复，并在流式输出的同时，将用户提问和 AI 完整回答落库保存。
生产级容器编排：通过 docker-compose 编排 4 个独立容器，并配置 healthcheck 与 restart: always，实现故障自愈与服务自启。
🧪 评测与质量保证 (RAGAS)
引入了 RAGAS 评测框架，对系统进行自动化评测，量化 faithfulness (忠实度) 等核心指标。
通过自动化测试脚本跑出系统性数据，将“防幻觉”从主观感觉变成了可量化的工程指标。
🚀 快速启动 (Docker 部署)
克隆代码并配置环境变量：
git clone <你的仓库地址>
cd ai-saas-platform
# 复制并填写你的真实 API Key (DashScope / DeepSeek)
cp .env.example .env 
nano .env
一键构建并启动所有服务：
sudo docker compose up -d --build
访问应用：
前端交互界面: http://<服务器公网IP>:8501
后端 API 文档: http://<服务器公网IP>:8000/docs
🗺️ 未来演进路线 (Roadmap)
 接入 LangSmith / OpenTelemetry 可观测性追踪（节点耗时、Token 消耗可视化）。
 增强语义缓存的后台定时淘汰机制 (LRU)。
 探索多 Agent 协同、长期记忆（Mem0/LangMem）扩展。
 将 SQLite 替换为 PostgreSQL，提升高并发下的数据库性能。
⭐ 如果觉得这个架构对你有帮助，欢迎点个 Star！




