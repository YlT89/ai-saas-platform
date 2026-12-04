# AI-SaaS-Platform v1.0.0 (生产级多租户 RAG 系统)
> ⚠️ 本项目已冻结。当前版本实现了完整的核心闭环，后续进入维护模式。


一个生产级可用的多租户 RAG（检索增强生成）问答平台：支持文档上传、异步向量化、语义检索 + 重排序、防幻觉质检、SSE 流式输出与多轮对话记忆。

> 从零手写完整闭环，不使用 LangChain 的 Agent / Chain 黑盒。检索链路、质检拦截、缓存策略全部显式可控。

![演示](./docs/yanshi.gif)

**仓库地址**

- Gitee（主推）：https://gitee.com/ylt89/ai-saas-platform
- GitHub 镜像：https://github.com/YlT89/ai-saas-platform

---

## 目录

- [核心特性](#核心特性)
- [效果演示](#效果演示)
- [系统架构](#系统架构)
- [RAG 链路详解](#rag-链路详解)
- [技术栈](#技术栈)
- [目录结构](#目录结构)
- [快速开始](#快速开始)
- [环境变量](#环境变量)
- [API 一览](#api-一览)
- [评测结果](#评测结果)
- [工程亮点](#工程亮点)
- [Roadmap](#roadmap)

---

## 核心特性

### 检索与生成
- **多租户物理隔离**：每个知识库独立 Redis 向量索引 `kb_index_{kb_id}`，跨库数据不可能串味
- **两阶段检索**：Redis 向量粗排 `k=15` → 阿里百炼 `gte-rerank-v2` 精排 `top 3`
- **双层降级**：Rerank 接口异常 / 网络超时 → 自动回退原始检索结果，主链路永不因此中断
- **防幻觉质检**：LangGraph 节点 `check_relevance` 用 LLM 二次判定上下文相关性，不相关直接 400 拦截，**绝不进入生成阶段**
- **Rerank 分数反哺**：精排得分 `< 0.35` 前置拦截，省一次 LLM 调用；降级分支给 `1.0` 白名单，避免接口故障导致误杀

### 对话
- **SSE 流式输出**：首字秒出，前后端全程流式，无「洪水泄压」式整段吐出
- **多轮记忆**：LangGraph `MemorySaver` + `thread_id = user_{id}_kb_{kb_id}`，天然按用户/知识库隔离
- **条件路由**：闲聊走 `direct_reply`，实质问题走 `retrieve`，避免对着问候语跑一遍检索
- **历史净化**：只保留相邻 `user + assistant` 成对消息，窗口限最近 4 轮，根治上下文污染型「跑题」幻觉

### 工程
- **语义缓存**：`md5(question)` 稳定 key + `kb:{kb_id}:user:{user_id}:` 租户前缀 + 3600s TTL，命中即假流式秒回
- **异步向量化**：Celery + Redis 队列后台切分入库，前端凭 `task_id` 轮询状态
- **单文档粒度管理**：每个 chunk 打 `doc_id` 元数据，支持精确删除单个文档并同步清理向量与缓存
- **多 Provider 模型工厂**：`get_llm()` 一行切换 DeepSeek / OpenAI / Anthropic / Gemini，懒加载不装不报错
- **安全**：JWT 鉴权、`bcrypt_sha256` 哈希、防时序攻击假哈希校验、slowapi 限流、IDOR 水平越权校验
- **可观测性**：LangSmith 全链路追踪（P50 0.7s / P99 2.5s）
- **评测体系**：RAGAS 自动打分（faithfulness / answer_relevancy / context_precision / context_recall）

---

## 效果演示

### 1. 注册与登录鉴权

<!-- GIF: 注册查重 → 登录 → JWT 持久化 -->
> 📽 待放入：`docs/gifs/auth.gif`

### 2. 文档上传与异步向量化

<!-- GIF: 建库 → 上传 → 轮询 PENDING→SUCCESS -->
> 📽 待放入：`docs/gifs/upload.gif`

### 3. 流式问答与语义缓存

<!-- GIF: 提问 → 打字机流式输出 → 同问题二次提问秒回 -->
> 📽 待放入：`docs/gifs/chat-stream.gif`

### 4. 防幻觉拦截（核心亮点）

<!-- GIF: 问知识库没有的内容 → 400 拒绝回答 -->
> 📽 待放入：`docs/gifs/anti-hallucination.gif`

### 5. 文档管理与删除闭环

<!-- GIF: 文档列表 → 二次确认删除 → 同一问题从「能答」变「拦截」 -->
> 📽 待放入：`docs/gifs/doc-delete.gif`

---

## 系统架构

```
┌──────────────────────────────────────────────────────────────┐
│                     React 18 + TS + Vite (nginx)             │
└───────────────────────────┬──────────────────────────────────┘
                            │ HTTP / SSE
┌───────────────────────────▼──────────────────────────────────┐
│                        FastAPI Backend                       │
│  ┌─────────────┬─────────────┬─────────────┬──────────────┐  │
│  │ auth_routers│ user_routers│  kb_routers │ chat_routers │  │
│  └─────────────┴─────────────┴─────────────┴──────────────┘  │
│         │              │            │             │          │
│    core/security  crud/*.py    LangGraph     semantic_cache  │
└─────┬─────────────────┬─────────────┬──────────────┬─────────┘
      │                 │             │              │
┌─────▼──────┐   ┌──────▼──────┐ ┌────▼──────┐ ┌─────▼──────┐
│  SQLite    │   │   Celery    │ │  Rerank   │ │   Redis    │
│ (SQLModel) │   │   Worker    │ │ (百炼 API)│ │ 向量 + 缓存 │
└────────────┘   └──────┬──────┘ └───────────┘ └────────────┘
                        │
                  ┌─────▼──────┐
                  │  切分 +    │
                  │  Embedding │
                  │  写入索引  │
                  └────────────┘
```

**四个容器**：`backend` / `worker` / `redis` / `frontend`，全部 `restart: always` + healthcheck。

---

## RAG 链路详解

这是本项目最值得看的部分。一条完整问答请求的生命周期：

```
用户提问
   │
   ├─→ ① 语义缓存命中？ ──命中──→ fake_stream() 假流式秒回 ⚡
   │        │未命中
   │        ▼
   ├─→ ② LangGraph 条件入口 route_question
   │        │
   │        ├─ 闲聊/问候 ──→ direct_reply ──→ END
   │        │
   │        └─ 实质问题 ──→ retrieve
   │                              │
   │                              ▼
   │                   ③ Redis 向量粗排 k=15
   │                              │
   │                              ▼
   │                   ④ gte-rerank-v2 精排 top3
   │                      （异常 → 回退原序，score=1.0）
   │                              │
   │                              ▼
   │                   ⑤ check_relevance 质检节点
   │                      ├─ rerank_score < 0.35 → is_relevant=False
   │                      └─ LLM 二次判定 is_relevant=False
   │                              │
   │                     ┌────────┴────────┐
   │                  不相关              相关
   │                     │                 │
   │                     ▼                 ▼
   │              HTTP 400 拦截     拼接 top_context
   │              （落一条助手拒答   交回路由层
   │                消息保持历史交替   流式生成）
   │
   └─→ ⑥ SSE 逐帧推送 → 前端打字机渲染 → 落库
```

**设计取舍说明**

| 决策 | 理由 |
|---|---|
| 云端不跑本地 Rerank 模型 | 云服务器内存吃紧，重排走 API 方案 |
| Rerank 阈值不做量化标定 | 个人项目无真实用户查询分布，静态经验值 0.35 足够；有真实流量后再迭代 |
| 质检节点不直接生成 | 质检与生成职责分离，拦截时不浪费一次大模型调用 |
| 语义缓存不旁路质检 | 跨库提问验证过：缓存未命中时仍走完整链路，缓存 key 带租户前缀 |

---

## 技术栈

| 层次 | 技术 |
|---|---|
| Web 框架 | FastAPI + Uvicorn |
| ORM / 模型 | SQLModel（SQLAlchemy + Pydantic） |
| 数据库 | SQLite（开发/单体部署）；可平滑迁移 PostgreSQL / MySQL |
| 向量库 | Redis Stack（RediSearch） |
| 异步任务 | Celery + Redis Broker |
| LLM 编排 | LangGraph（StateGraph + MemorySaver） |
| LLM SDK | LangChain Core + OpenAI 兼容协议 |
| Embedding | 阿里百炼 `text-embedding-v3` |
| Rerank | 阿里百炼 `gte-rerank-v2` |
| 前端 | React 18 + TypeScript + Vite + 原生 CSS |
| 可观测 | LangSmith |
| 评测 | RAGAS |
| 部署 | Docker Compose |

---

## 目录结构

> 按实际仓库结构调整；文件名不同以仓库为准。

```
ai-saas-platform/
├── main.py                    # FastAPI 入口 + CORS + 路由注册
├── core/
│   ├── config.py              # 全部模型名 / 密钥 / 配置集中于此
│   ├── security.py            # 密码哈希 + 防时序攻击
│   ├── auth.py                # get_current_user / get_active_user
│   ├── llm_factory.py         # 多 Provider 模型工厂（懒加载）
│   ├── ai_config.py           # Prompt 模板 + 索引名生成
│   ├── semantic_cache.py      # 语义缓存（租户隔离 + TTL）
│   ├── rerank_app.py          # Rerank 封装 + 降级
│   └── RAG/
│       ├── celery_app.py      # Celery 实例
│       ├── tasks.py           # 切分、向量化、写索引
│       └── graph.py           # LangGraph 工作流定义
├── models/                    # SQLModel 表定义（User / KB / Document / ChatMessage）
├── schemas/                   # 请求响应 Pydantic 模型
├── crud/                      # 数据访问层（kb_crud / chat_crud / user_crud）
├── routers/                   # 路由层，零 SQL
├── eval/                      # RAGAS 评测（dataset.json + run_eval.py）
├── web/                       # React 前端
├── docs/                      # 评测报告 / 截图 / GIF
├── tests/                     # 轻量单测
├── Dockerfile
└── docker-compose.yml
```

**分层纪律**：`routers` → `crud` → `models`，路由层禁止出现 `db.query`。

---

## 快速开始

### 方式一：本地开发（推荐用于调试）

```bash
# 1. 克隆
git clone https://gitee.com/ylt89/ai-saas-platform.git
cd ai-saas-platform

# 2. 虚拟环境（务必 Python 3.12，AI 生态兼容性最佳）
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux / macOS

# 3. 依赖（锁版本 + 国内镜像 + 只装 wheel，避免源码编译卡死）
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple --only-binary=:all:

# 4. 准备 Redis Stack（需带 RediSearch 模块）
docker run -d --name saas-redis-local -p 6379:6379 \
  -e REDIS_ARGS="--appendonly yes --protected-mode no --maxmemory 512mb --maxmemory-policy volatile-lru" \
  redis/redis-stack-server:latest

# 5. 配置环境变量
copy .env.example .env   # 然后填入 API Key

# 6. 启动后端 / Worker / 前端
uvicorn main:app --reload --port 8000
celery -A core.RAG.celery_app.celery_app worker --loglevel=info --pool=solo   # Windows 需 --pool=solo
cd web && npm install && npm run dev
```

访问 `http://localhost:5173`（前端） · `http://localhost:8000/docs`（接口文档）

### 方式二：Docker Compose 一键部署

```bash
cp .env.example .env    # 填入 API Key
docker compose up -d --build
docker compose ps       # 确认 4 个容器均为 healthy
```

访问 `http://<服务器IP>:8501`

**部署要点**

- 数据持久化：`./data:/app/data`（SQLite）+ `./uploads:/app/uploads`（原始文件）
- Redis 内存护栏：`--maxmemory 512mb --maxmemory-policy volatile-lru`
  - 必须用 `volatile-lru` 而非 `allkeys-lru`：RediSearch 索引底层 key 无 TTL，后者可能驱逐它导致索引损坏
- 容器间通信走服务名（`http://backend:8000`），后端端口不对公网暴露
- 安全组只放行前端端口 + SSH

---

## 环境变量

| 变量 | 说明 | 示例 |
|---|---|---|
| `DB_URL` | 数据库连接串 | `sqlite:///./dev1.db` |
| `REDIS_URL` | Redis 连接串（向量库 + 缓存） | `redis://localhost:6379/0` |
| `CELERY_REDIS_URL` | Celery Broker | `redis://localhost:6379/1` |
| `SECRET_KEY` | JWT 签名密钥 | 随机长字符串 |
| `API_KEY` | 默认 LLM Provider Key | `sk-...` |
| `API_BASE_URL` | LLM 接口地址 | `https://api.deepseek.com` |
| `DASHSCOPE_API_KEY` | 百炼 Embedding / Rerank Key | `sk-...` |
| `LANGCHAIN_TRACING_V2` | 是否上报 LangSmith trace | `true` / `false` |
| `LANGCHAIN_API_KEY` | LangSmith Key | `lsv2_...` |

> `LANGCHAIN_TRACING_V2=true` 只是上报开关，不消耗大模型 Token、不后台空转，只有真实请求才产生记录。

---

## API 一览

完整契约以 `http://localhost:8000/openapi.json` 为准。

### 鉴权

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/auth/register` | 注册（JSON） |
| POST | `/api/auth/login` | 登录（**form-urlencoded**），返回 JWT |
| GET | `/api/user/me` | 当前用户信息 |
| PUT | `/api/user/update` | 修改资料 |
| DELETE | `/api/user/del/{uid}` | 注销账号（校验本人） |

### 知识库

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/kb/list` | 当前用户的知识库列表 |
| POST | `/api/kb/create` | 新建知识库 |
| DELETE | `/api/kb/{kb_id}` | 删除整库（索引 + 缓存 + 记录） |
| POST | `/api/kb/{kb_id}/upload` | 上传文档，返回 `task_id` |
| GET | `/api/kb/{kb_id}/task/{task_id}/status` | 轮询向量化状态 |
| GET | `/api/kb/{kb_id}/docs` | 文档列表 |
| DELETE | `/api/kb/{kb_id}/doc/{doc_id}` | 删除单个文档 |

### 对话（SSE）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/chat/ask` | 通用对话 |
| POST | `/api/kb/{kb_id}/chat` | RAG 知识库问答（400 = 质检拦截） |
| GET | `/api/chat/messages` | 通用模式历史消息 |
| GET | `/api/kb/{kb_id}/messages` | RAG 模式历史消息 |

**SSE 帧格式**

```
data: {"text": "片段内容"}

data: [DONE]
```

后端统一用 `json.dumps` 包装，换行符被转义，从机制上杜绝「前端只显示前几个字」的断帧问题。

---

## 评测结果

使用 RAGAS 对检索 + 生成全链路自动打分，裁判模型 `deepseek-chat`，数据集见 `eval/dataset.json`。

### 基线轮（知识库无对应内容）

| 指标 | 分数 | 说明 |
|---|---|---|
| faithfulness | nan | 触发质检拦截，未进入生成 |
| answer_relevancy | 0.0 | 拒答 |
| context_precision | 0.3333 | — |
| context_recall | 0.3333 | — |

> 这组「难看」的数据其实是**正向证据**：知识库确实没有相关内容，防幻觉节点正确拦截，没有编造答案。

### 变种轮（知识库有对应内容）

| 指标 | 分数 |
|---|---|
| answer_relevancy | **0.9362** |

详细报告见 [`docs/RAG_Evaluation_Report.md`](docs/RAG_Evaluation_Report.md)。

---

## 工程亮点

这些是踩过坑之后沉淀下来的真实设计决策，不是简历话术。

**检索层**
- Rerank 双层降级：`status_code != 200` 与网络异常统一 `return documents`，主链路不因第三方接口波动而崩
- 删除向量不用索引查询：`index_schema` 未显式配置时 metadata 全按 TEXT 建索引，NUMERIC 范围语法查不到 → 改为 `scan` 遍历底层 Hash + `hget` 精准比对物理删除
- 删文档必须同时清语义缓存，否则「删了还能答」

**缓存层**
- key 用 `hashlib.md5` 而非内置 `hash()`：后者受 `PYTHONHASHSEED` 影响，进程重启即全量失效
- key 带 `kb_id` + `user_id` 前缀：杜绝跨库跨用户串答案（数据越权）
- 用 `scan_iter` 而非 `keys`：避免全量扫描阻塞 Redis
- `volatile-lru` 而非 `allkeys-lru`：保护无 TTL 的向量索引不被驱逐

**上下文治理**
- 历史消息成对清洗（仅保留相邻 `user + assistant`）+ 窗口限制（最近 4 轮）
- 400 拦截时补落一条助手拒答消息，保证历史严格交替，防止下一轮模型「强行接话」

**安全**
- `CryptContext(schemes=["bcrypt_sha256", "bcrypt", "pbkdf2_sha256"])`，兼容历史哈希平滑升级
- 模块加载时动态生成 `DUMMY_HASH`，用户不存在时也跑一次 `verify`，消除响应时间侧信道
- 所有涉私接口先校验资源归属再操作，堵住 IDOR 水平越权
- 路由层零 SQL，敏感操作统一经 `crud` 层

**可观测**
- LangSmith 追踪：P50 0.7s / P99 2.5s，模型调用耗时占比可视化
- 每请求日志含阶段耗时，能区分「业务 404」与「路由 404」

---

## Roadmap

- [x] 多租户知识库 + 向量物理隔离
- [x] Celery 异步切分向量化 + 任务轮询
- [x] SSE 流式输出（前后端全链路）
- [x] LangGraph 条件路由 + 防幻觉质检
- [x] Rerank 精排 + 分数反哺质检
- [x] 语义缓存（租户隔离 + TTL + 删库失效）
- [x] 单文档删除闭环
- [x] LangSmith 可观测性
- [x] RAGAS 评测体系
- [x] React 前端全功能对接
- [ ] HTTPS 交付收口（Cloudflare Tunnel）
- [ ] 本地模型部署实验（Ollama + Qwen）
- [ ] 手写 mini-RAG（脱离框架，200 行复现核心链路）

---

## License

MIT




