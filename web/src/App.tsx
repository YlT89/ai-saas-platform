import { useCallback, useEffect, useRef, useState } from "react";
import "./App.css";
import "./styles/tokens.css";
import { API } from "./api";
import thinkingAvatar from "./assets/thinking-avatar.png";
import UpdateProfileModal from "./UpdateProfileModal";
import RegisterForm from "./RegisterForm";
import DeleteAccountModal from "./DeleteAccountModal";

// 统一生成带 token 的请求头
function authHeaders() {
  return { Authorization: `Bearer ${localStorage.getItem("my_token")}` };
}

type Msg = { id: number; role: "user" | "assistant"; text: string };

// 读取后端错误：优先取 detail 字符串，否则按状态码给兜底文案
async function readErrorMessage(
  res: Response,
  fallback400 = "知识库中未找到相关内容",
): Promise<string> {
  let detail: unknown = null;
  try {
    detail = JSON.parse(await res.text()).detail;
  } catch {
    /* 响应体不是 JSON，忽略 */
  }
  if (typeof detail === "string" && detail) return detail;
  if (res.status === 400) return fallback400;
  if (res.status === 422) return "请求参数有误";
  if (res.status === 429) return "请求太频繁，请稍后再试";
  return `请求失败（${res.status}）`;
}

// 轮询任务状态：SUCCESS 正常返回，FAILURE/超时/异常都抛错，由调用方显示
async function pollTask(kbId: number, taskId: string) {
  for (let i = 0; i < 20; i++) {
    await new Promise((r) => setTimeout(r, 1500)); // 每 1.5 秒查一次
    const res = await fetch(`${API}/api/kb/${kbId}/task/${taskId}/status`, {
      headers: authHeaders(),
    });
    if (!res.ok)
      throw new Error(await readErrorMessage(res, "查询解析状态失败"));
    const json = await res.json();
    const status = json.data?.status ?? json.status; // 兼容：在最外层或 data 里
    if (status === "SUCCESS") return;
    if (status === "FAILURE") throw new Error("上传失败：文档解析未成功");
    if (status !== "PENDING") {
      console.log("【task status 返回】", json); // 认不出状态时，把返回体打印出来
      throw new Error("无法识别任务状态");
    }
    // PENDING：继续下一轮
  }
  throw new Error("解析超时，请稍后刷新页面查看文档");
}

// 退出登录：清 token 并刷新页面，自然回到登录页
function logout() {
  localStorage.removeItem("my_token");
  window.location.reload();
}

// 注册：POST /api/auth/register；注册不需要 token，所以不带 Authorization
// 返回错误文字表示失败，返回 null 表示成功
async function registerRequest(
  username: string,
  email: string,
  password: string,
): Promise<string | null> {
  try {
    const res = await fetch(`${API}/api/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      // 邮箱选填：没填就不发这个字段（发空字符串会被后端 EmailStr 判为 422）
      body: JSON.stringify(
        email ? { username, email, password } : { username, password },
      ),
    });
    let json: any = null;
    try {
      json = await res.json();
    } catch {
      /* 响应体不是 JSON */
    }
    // HTTP 状态不对，或者 body 里的 code 不是 200，都算失败
    if (!res.ok || (typeof json?.code === "number" && json.code !== 200)) {
      // 优先读 msg（如「用户名已存在」），读不到再读 detail 兜底
      if (typeof json?.msg === "string" && json.msg) return json.msg;
      if (typeof json?.detail === "string" && json.detail) return json.detail;
      if (res.status === 422) return "字段格式不正确，请检查邮箱格式";
      return `注册失败（${res.status}）`;
    }
    return null;
  } catch {
    return "无法连接后端，请确认后端已启动";
  }
}

// ---------- 登录页 ----------
function Login({ onSuccess }: { onSuccess: () => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [mode, setMode] = useState<"login" | "register">("login"); // 当前显示登录还是注册
  const [notice, setNotice] = useState(""); // 注册成功后的绿色提示
  const passwordRef = useRef<HTMLInputElement>(null); // 注册成功回到登录页后，让密码框获得焦点

  // 注册成功切回登录页后，自动聚焦到密码框
  useEffect(() => {
    if (mode === "login" && notice) passwordRef.current?.focus();
  }, [mode, notice]);

  // 注册：成功后把用户名填进登录框，清空密码，切回登录页并显示绿色提示
  async function handleRegister(
    u: string,
    m: string,
    p: string,
  ): Promise<string | null> {
    const err = await registerRequest(u, m, p);
    if (err) return err; // 失败：错误文字交给注册表单显示
    setUsername(u);
    setPassword("");
    setError("");
    setNotice("注册成功！请输入密码登录");
    setMode("login");
    return null;
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setNotice(""); // 开始登录时清掉注册成功的提示，避免和错误提示同时出现
    setError("");
    setLoading(true);
    try {
      // 登录接口要求表单格式，用 URLSearchParams 构造
      const res = await fetch(`${API}/api/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({ username, password }),
      });
      if (!res.ok) {
        setError("用户名或密码错误");
        return;
      }
      const data = await res.json();
      localStorage.setItem("my_token", data.access_token);
      onSuccess();
    } catch {
      setError("无法连接后端，请确认 8000 端口已启动");
    } finally {
      setLoading(false);
    }
  }

  // 注册模式：直接显示注册表单
  if (mode === "register") {
    return (
      <RegisterForm
        onSubmit={handleRegister}
        onBackToLogin={() => setMode("login")}
      />
    );
  }

  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={handleSubmit}>
        <h2>登录</h2>
        <input
          placeholder="用户名"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
        />
        <input
          type="password"
          placeholder="密码"
          ref={passwordRef}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        {notice && <p className="success">{notice}</p>}
        {error && <p className="error">{error}</p>}
        <button type="submit" disabled={loading}>
          {loading ? "登录中..." : "登录"}
        </button>
        <p className="switch-tip">
          兄弟你居然还没有账号？
          <button
            type="button"
            className="link-btn"
            onClick={() => {
              setMode("register");
              setError("");
              setNotice("");
            }}
          >
            去注册
          </button>
        </p>
      </form>
    </div>
  );
}

// ---------- 侧边栏宽度 / 收起状态（localStorage key 不要和 my_token 冲突）----------
const SB_WIDTH_KEY = "ui_sidebar_width";
const SB_COLLAPSED_KEY = "ui_sidebar_collapsed";
const SB_MIN = 200;
const SB_DEFAULT = 260;

// 最大宽度：不超过 420，且保证聊天区至少还有 360px
function maxSidebarWidth() {
  return Math.max(SB_MIN, Math.min(420, window.innerWidth - 360));
}
// 把宽度限制在 [200, 最大值] 之间
function clampWidth(w: number) {
  return Math.min(maxSidebarWidth(), Math.max(SB_MIN, w));
}
// 读取上次保存的宽度；读不到或出错就用默认值
function loadWidth() {
  try {
    const n = Number(localStorage.getItem(SB_WIDTH_KEY));
    return clampWidth(n > 0 ? n : SB_DEFAULT);
  } catch {
    return SB_DEFAULT;
  }
}
function loadCollapsed() {
  try {
    return localStorage.getItem(SB_COLLAPSED_KEY) === "1";
  } catch {
    return false;
  }
}

// ---------- 主界面 ----------
function Home() {
  const [username, setUsername] = useState("加载中...");
  const [email, setEmail] = useState<string | null>(null); // 当前邮箱；null 表示 /me 还没拿到
  const [showProfile, setShowProfile] = useState(false); // 「修改资料」弹窗开关
  const [userId, setUserId] = useState<number | null>(null); // 当前用户 id，注销时要用
  const [showDelete, setShowDelete] = useState(false); // 「注销账号」弹窗开关
  const [kbList, setKbList] = useState<any[]>([]); // 知识库列表
  const [selectedKbId, setSelectedKbId] = useState<number | null>(null); // 当前选中的库
  const [kbLoading, setKbLoading] = useState(true);
  const [messages, setMessages] = useState<Msg[]>([]); // 对话消息
  const [input, setInput] = useState(""); // 输入框内容
  const [isStreaming, setIsStreaming] = useState(false); // 流式中
  const [error, setError] = useState(""); // 知识库加载失败 / 对话错误，共用一个
  const [creating, setCreating] = useState(false); // 新建中
  const [createError, setCreateError] = useState(""); // 新建失败提示（侧边栏下方）
  const [docs, setDocs] = useState<any[]>([]); // 当前库的文档列表
  const [docsLoading, setDocsLoading] = useState(false);
  const [docsError, setDocsError] = useState("");
  const [uploading, setUploading] = useState(false); // 上传 + 解析中
  const [uploadTip, setUploadTip] = useState(""); // 上传成功提示
  const [uploadError, setUploadError] = useState(""); // 上传失败提示
  const [docsReload, setDocsReload] = useState(0); // 每加 1，文档列表重新拉一次
  const [deleting, setDeleting] = useState(false); // 删除请求进行中（文档/知识库共用）
  const [docDeleteError, setDocDeleteError] = useState(""); // 删除文档失败提示
  const [kbDeleteError, setKbDeleteError] = useState(""); // 删除知识库失败提示
  const [isThinking, setIsThinking] = useState(false); // 已发送、等待第一个分片
  const [confirmDocId, setConfirmDocId] = useState<number | null>(null); // 正在「确认删除」的文档 id
  const [chatMode, setChatMode] = useState<"rag" | "general">("rag"); // 对话模式
  const [sidebarWidth, setSidebarWidth] = useState(loadWidth); // 侧边栏宽度
  const [collapsed, setCollapsed] = useState(loadCollapsed); // 是否收起
  const [dragging, setDragging] = useState(false); // 拖拽中：用来关过渡、高亮分隔条
  const draggingRef = useRef(false); // 拖拽中标志（给 window 上的事件读）
  const listRef = useRef<HTMLDivElement>(null); // 消息列表容器，用于滚到底部

  // 消息变化或「思考中」出现/消失时，滚到消息列表底部
  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, isThinking]);

  // 拉取知识库列表（初次加载和新建后刷新共用）；成功返回数组，失败返回 null
  const loadKbList = useCallback(async (): Promise<any[] | null> => {
    try {
      const res = await fetch(`${API}/api/kb/list`, { headers: authHeaders() });
      if (res.status === 401 || res.status === 403) {
        logout();
        return null;
      }
      if (!res.ok) throw new Error("请求失败");
      const json = await res.json();
      const list = Array.isArray(json) ? json : json.data; // 兼容：数组，或包在 data 里
      const arr = Array.isArray(list) ? list : [];
      setKbList(arr);
      return arr;
    } catch {
      setError("知识库加载失败");
      return null;
    }
  }, []);

  // 挂载时：当前用户 + 知识库列表（自动选中第一个）
  useEffect(() => {
    fetch(`${API}/api/user/me`, { headers: authHeaders() })
      .then(async (res) => {
        if (res.status === 401 || res.status === 403) {
          logout();
          return;
        }
        if (!res.ok) throw new Error("请求失败");
        const data = await res.json();
        setUsername(data.data?.username ?? "未知用户");
        setEmail(data.data?.email ?? "");
        setUserId(data.data?.id ?? null);
      })
      .catch(() => setUsername("获取失败"));

    loadKbList()
      .then((arr) => {
        if (arr && arr.length > 0) setSelectedKbId((cur) => cur ?? arr[0].id);
      })
      .finally(() => setKbLoading(false));
  }, [loadKbList]);

  // 选中的知识库变化时：拉取该库的文档列表
  useEffect(() => {
    if (selectedKbId === null) return;
    let cancelled = false; // 切库太快时，丢弃旧请求的结果，避免串库
    setDocsLoading(true);
    setDocsError("");
    setDocDeleteError(""); // 切库时清掉上一个库的删除错误
    fetch(`${API}/api/kb/${selectedKbId}/docs`, { headers: authHeaders() })
      .then(async (res) => {
        if (!res.ok) {
          if (!cancelled) setDocsError(await readErrorMessage(res)); // 404/401 等：显示错误，不静默
          return;
        }
        const json = await res.json();
        const list = Array.isArray(json) ? json : json.data;
        if (!cancelled) setDocs(Array.isArray(list) ? list : []);
      })
      .catch(() => {
        if (!cancelled)
          setDocsError("文档列表加载失败，请检查后端是否正常运行");
      })
      .finally(() => {
        if (!cancelled) setDocsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedKbId, docsReload]);

  // 历史消息回填：切换知识库或对话模式时，拉取最近 20 条
  useEffect(() => {
    // RAG 模式必须先选库；通用模式不需要
    if (chatMode === "rag" && selectedKbId === null) return;
    let cancelled = false; // 切库/切模式太快时，丢弃旧请求的结果，防止串库
    const url =
      chatMode === "rag"
        ? `${API}/api/kb/${selectedKbId}/messages?limit=20`
        : `${API}/api/chat/messages?limit=20`;

    fetch(url, { headers: authHeaders() })
      .then(async (res) => {
        if (cancelled) return;
        if (res.status === 401) {
          logout(); // 403 可能是越权访问，不退出登录，只显示错误
          return;
        }
        if (!res.ok) {
          const msg = await readErrorMessage(res, "历史消息加载失败");
          if (!cancelled) setError(msg);
          return;
        }
        const json = await res.json();
        if (cancelled) return;
        const list = Array.isArray(json) ? json : json.data; // 兼容：数组，或包在 data 里
        if (!Array.isArray(list)) return;
        // 历史消息 id 用负数，不会和发送时用 Date.now() 生成的 id 重复
        const history: Msg[] = list.map((m: any, i: number) => ({
          id: -(i + 1),
          role: m.role === "user" ? "user" : "assistant",
          text: String(m.content ?? ""),
        }));
        // 如果加载期间用户已经发了消息，就不覆盖，避免把新消息冲掉
        setMessages((prev) => (prev.length > 0 ? prev : history));
      })
      .catch(() => {
        if (!cancelled) setError("历史消息加载失败，请检查后端是否正常运行");
      });

    return () => {
      cancelled = true;
    };
  }, [selectedKbId, chatMode]);

  // 新建知识库：prompt 输入名称 → POST create → 刷新列表 → 选中新库
  async function createKb() {
    const name = window.prompt("请输入新知识库名称")?.trim();
    if (!name) return; // 点了取消或名称为空，不处理
    setCreating(true);
    setCreateError("");
    try {
      const res = await fetch(`${API}/api/kb/create`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ name }),
      });
      if (!res.ok) {
        setCreateError(await readErrorMessage(res, "新建失败，请检查名称"));
        return;
      }
      // 成功：重新拉列表（和初次加载用同一个函数）
      const arr = await loadKbList();
      if (arr) {
        const nameOf = (k: any) => k.name ?? k.kb_name ?? k.title;
        // 同名时取 id 最大的，也就是最新建的那个
        const created = arr
          .filter((k) => nameOf(k) === name)
          .sort((a, b) => b.id - a.id)[0];
        if (created) {
          setSelectedKbId(created.id);
          setMessages([]); // 切库清空消息，防止串库
          setError("");
        }
      }
    } catch {
      setCreateError("新建失败，请检查后端是否正常运行");
    } finally {
      setCreating(false);
    }
  }

  // 上传文档：FormData → POST upload → 拿 task_id → 轮询 → 刷新文档列表
  async function uploadFile(file: File) {
    if (selectedKbId === null || uploading) return;
    const kbId = selectedKbId; // 记住上传时的库，中途切库也不会串库
    setUploading(true);
    setUploadTip("");
    setUploadError("");
    try {
      const form = new FormData();
      form.append("file", file);
      // 注意：这里绝对不能手动设置 Content-Type，浏览器会自动带上 boundary
      const res = await fetch(`${API}/api/kb/${kbId}/upload`, {
        method: "POST",
        headers: authHeaders(),
        body: form,
      });
      if (!res.ok) {
        setUploadError(await readErrorMessage(res, "上传失败，请检查文件"));
        return;
      }
      const json = await res.json();
      console.log("【upload 返回】", json); // 核对字段名用，确认后可以删掉
      const taskId = json.data?.task_id ?? json.task_id;
      if (!taskId) throw new Error("后端没有返回 task_id");

      await pollTask(kbId, taskId); // SUCCESS 才会往下走
      setUploadTip(`上传成功：${file.name}`);
      setDocsReload((n) => n + 1); // 触发文档列表重新拉取
    } catch (e) {
      // TypeError 是网络层错误（后端没启动等），其余是上面主动抛出的中文提示
      setUploadError(
        e instanceof Error && !(e instanceof TypeError)
          ? e.message
          : "上传失败，请检查后端是否正常运行",
      );
    } finally {
      setUploading(false);
    }
  }

  // 删除单个文档：行内已经二次确认过，这里直接 DELETE → 刷新文档列表
  async function deleteDoc(doc: any) {
    if (selectedKbId === null || deleting) return;
    if (doc.id == null) {
      setDocDeleteError("文档缺少 id，无法删除");
      return;
    }
    const kbId = selectedKbId;
    setDeleting(true);
    setDocDeleteError("");
    try {
      const res = await fetch(`${API}/api/kb/${kbId}/doc/${doc.id}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
      if (!res.ok) {
        setDocDeleteError(await readErrorMessage(res, "删除失败"));
        return;
      }
      setDocsReload((n) => n + 1); // 触发文档列表重新拉取
    } catch {
      setDocDeleteError("删除失败，请检查后端是否正常运行");
    } finally {
      setDeleting(false);
      setConfirmDocId(null); // 成功失败都退出「确认删除」状态，失败原因显示在文档区下方
    }
  }

  // 删除整个知识库：确认 → DELETE → 刷新列表 → 选中第一个（没有则 null）→ 清空消息
  async function deleteKb() {
    if (selectedKbId === null || deleting) return;
    const kbId = selectedKbId;
    const kb = kbList.find((k) => k.id === kbId);
    const name = kb?.name ?? kb?.kb_name ?? kb?.title ?? "未命名";
    if (!window.confirm(`确定删除知识库「${name}」？此操作不可恢复！`)) return;
    setDeleting(true);
    setKbDeleteError("");
    try {
      const res = await fetch(`${API}/api/kb/${kbId}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
      if (!res.ok) {
        setKbDeleteError(await readErrorMessage(res, "删除失败"));
        return;
      }
      setError("");
      // 重新拉列表；万一拉取失败，就在本地把已删除的库去掉兜底
      const arr = (await loadKbList()) ?? kbList.filter((k) => k.id !== kbId);
      setKbList(arr);
      setSelectedKbId(arr.length > 0 ? arr[0].id : null);
      setMessages([]); // 切库清空消息，防止串库
    } catch {
      setKbDeleteError("删除失败，请检查后端是否正常运行");
    } finally {
      setDeleting(false);
    }
  }

  // 窗口缩小时，重新限制侧边栏宽度，保证聊天区不被挤没
  useEffect(() => {
    const onResize = () => setSidebarWidth((w) => clampWidth(w));
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  // 开始拖拽：mousemove / mouseup 绑在 window 上，拖得再快也不会丢事件
  function startDrag(e: React.MouseEvent) {
    e.preventDefault(); // 防止浏览器开始选中文字
    // 侧边栏左边缘的位置，鼠标 x 减去它就是新宽度
    const left = (
      e.currentTarget.previousElementSibling as HTMLElement
    ).getBoundingClientRect().left;
    draggingRef.current = true;
    setDragging(true);
    document.body.style.cursor = "col-resize"; // 拖拽中整页都是调宽光标
    document.body.style.userSelect = "none"; // 禁止选中文字
    let latest = sidebarWidth;

    const onMove = (ev: MouseEvent) => {
      if (!draggingRef.current) return;
      latest = clampWidth(ev.clientX - left);
      setSidebarWidth(latest);
    };
    const onUp = () => {
      draggingRef.current = false;
      setDragging(false);
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
      window.removeEventListener("mousemove", onMove); // 解绑
      window.removeEventListener("mouseup", onUp);
      try {
        localStorage.setItem(SB_WIDTH_KEY, String(latest)); // 松手时才保存，不是每次移动都存
      } catch {
        /* 存不了就算了 */
      }
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  }

  // 收起 / 展开，并记住状态
  function toggleSidebar() {
    const next = !collapsed;
    setCollapsed(next);
    try {
      localStorage.setItem(SB_COLLAPSED_KEY, next ? "1" : "0");
    } catch {
      /* 存不了就算了 */
    }
  }

  // 切换对话模式：清空消息，避免两种模式的上下文混在一起
  function switchMode(mode: "rag" | "general") {
    if (mode === chatMode || isStreaming) return;
    setChatMode(mode);
    setMessages([]);
    setError("");
  }

  // 修改资料：PUT /api/user/update；返回错误文字表示失败，返回 null 表示成功
  async function saveProfile(
    newUsername: string,
    newEmail: string,
  ): Promise<string | null> {
    try {
      const res = await fetch(`${API}/api/user/update`, {
        method: "PUT",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ username: newUsername, email: newEmail }),
      });
      if (res.status === 401) {
        logout(); // token 失效：清 token 回登录页
        return null;
      }
      // 后端统一格式 { code, msg, data }
      let json: any = null;
      try {
        json = await res.json();
      } catch {
        /* 响应体不是 JSON */
      }
      // HTTP 状态不对，或者 body 里的 code 不是 200，都算失败
      if (!res.ok || (typeof json?.code === "number" && json.code !== 200)) {
        // 优先读 msg（如「用户名已存在」），读不到再读 detail 兜底
        if (typeof json?.msg === "string" && json.msg) return json.msg;
        if (typeof json?.detail === "string" && json.detail) return json.detail;
        return `修改失败（${res.status}）`;
      }
      // 成功：用返回的新值刷新顶部显示；返回里没有就用提交的值
      setUsername(json?.data?.username ?? newUsername);
      setEmail(json?.data?.email ?? newEmail);
      setShowProfile(false);
      setTimeout(() => alert("修改成功"), 0); // 放到下一个时间片，让弹窗先关掉再弹提示
      return null;
    } catch {
      return "修改失败，请检查后端是否正常运行";
    }
  }

  // 注销账号：DELETE /api/user/del/{uid}；返回错误文字表示失败，返回 null 表示成功
  async function deleteAccount(): Promise<string | null> {
    if (userId === null) return "用户信息还没加载完，请稍后再试";
    try {
      const res = await fetch(`${API}/api/user/del/${userId}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
      if (res.status === 401) {
        logout(); // token 失效，直接回登录页
        return null;
      }
      let json: any = null;
      try {
        json = await res.json();
      } catch {
        /* 响应体不是 JSON（比如 204 无内容） */
      }
      // HTTP 状态不对，或者 body 里的 code 不是 200，都算失败
      if (!res.ok || (typeof json?.code === "number" && json.code !== 200)) {
        if (typeof json?.msg === "string" && json.msg) return json.msg;
        if (typeof json?.detail === "string" && json.detail) return json.detail;
        return `注销失败（${res.status}）`;
      }
      // 成功：提示后清 token 并刷新页面，回到登录页
      alert("账号已注销");
      logout();
      return null;
    } catch {
      return "注销失败，请检查后端是否正常运行";
    }
  }

  async function sendMessage() {
    const question = input.trim();
    if (isStreaming || !question) return;
    // RAG 模式必须先选知识库，绝不发空 kb_id 的请求
    if (chatMode === "rag" && selectedKbId === null) {
      setError("请先选择知识库");
      return;
    }
    // 按模式分流：RAG 走知识库对话，通用走 /api/chat/ask；下面的 SSE 解析两个模式共用
    const url =
      chatMode === "rag"
        ? `${API}/api/kb/${selectedKbId}/chat`
        : `${API}/api/chat/ask`;

    // 推入用户消息 + 一条空的 assistant 占位消息
    const aiId = Date.now();
    setMessages((prev) => [
      ...prev,
      { id: aiId - 1, role: "user", text: question },
      { id: aiId, role: "assistant", text: "" },
    ]);
    setInput("");
    setIsStreaming(true);
    setIsThinking(true); // 发送后立即显示「思考中」
    setError("");

    try {
      const res = await fetch(url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${localStorage.getItem("my_token")}`,
        },
        body: JSON.stringify({ question }),
      });
      if (res.status === 401 || res.status === 403) {
        logout();
        return;
      }
      // 非 2xx：读后端的错误信息，不能当流处理
      if (!res.ok) {
        setError(
          await readErrorMessage(
            res,
            chatMode === "general" ? "请求失败（400）" : undefined,
          ),
        );
        return;
      }
      if (!res.body) throw new Error("无响应体");

      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = ""; // 跨 chunk 拼接的缓冲区

      outer: while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        // stream:true 让被切断的中文字节留到下一块再解码；顺手兼容 \r\n
        buffer = (buffer + decoder.decode(value, { stream: true })).replace(
          /\r\n/g,
          "\n",
        );
        // 按 \n\n 切分，最后一段（可能不完整）放回 buffer
        const frames = buffer.split("\n\n");
        buffer = frames.pop() ?? "";

        for (const frame of frames) {
          const line = frame.trim();
          if (!line.startsWith("data: ")) continue;
          const payload = line.slice(6);
          if (payload === "[DONE]") break outer; // 跳出外层 while
          try {
            const text = JSON.parse(payload).text;
            if (typeof text === "string") {
              if (text) setIsThinking(false); // 收到第一个有内容的分片，关闭「思考中」（重复调用无副作用）
              // 函数式更新，立即追加，实现打字机效果
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === aiId ? { ...m, text: m.text + text } : m,
                ),
              );
            }
          } catch {
            continue; // 脏帧直接吞掉
          }
        }
      }
      reader.cancel(); // 结束后释放连接
    } catch {
      setError("请求失败，请检查后端是否正常运行");
    } finally {
      setIsStreaming(false);
      setIsThinking(false); // 所有出错分支（400、网络异常等）和正常结束都会经过这里
      // 出错或被拦截时 AI 气泡还是空的，把它删掉
      setMessages((prev) =>
        prev.filter((m) => !(m.id === aiId && m.text === "")),
      );
    }
  }

  return (
    <div className="home">
      <header className="topbar">
        <div className="topbar-left">
          <button
            className="toggle-btn"
            onClick={toggleSidebar}
            title={collapsed ? "展开侧边栏" : "收起侧边栏"}
          >
            ☰
          </button>
          <span>当前用户：{username}</span>
        </div>
        <div className="topbar-right">
          <button
            className="logout-btn"
            onClick={() => setShowProfile(true)}
            disabled={email === null}
          >
            修改资料
          </button>
          <button className="logout-btn" onClick={logout}>
            退出登录
          </button>
        </div>
      </header>
      {showProfile && email !== null && (
        <UpdateProfileModal
          initialUsername={username}
          initialEmail={email}
          onClose={() => setShowProfile(false)}
          onSubmit={saveProfile}
          // userId 还没拿到时传 undefined，弹窗里就不显示「注销账号」入口
          onDeleteAccount={
            userId !== null
              ? () => {
                  setShowProfile(false); // 先关掉修改资料
                  setShowDelete(true); // 再打开注销确认
                }
              : undefined
          }
        />
      )}
      {showDelete && (
        <DeleteAccountModal
          onClose={() => setShowDelete(false)}
          onSubmit={deleteAccount}
        />
      )}
      <div className="body">
        <aside
          className={`sidebar${collapsed ? " sidebar-collapsed" : ""}${dragging ? " sidebar-dragging" : ""}`}
          style={{ width: collapsed ? 0 : sidebarWidth }}
        >
          <div className="sidebar-inner" style={{ width: sidebarWidth }}>
            <div className="mode-switch">
              <button
                className={`mode-btn${chatMode === "rag" ? " mode-btn-active" : ""}`}
                disabled={isStreaming}
                onClick={() => switchMode("rag")}
              >
                知识库问答
              </button>
              <button
                className={`mode-btn${chatMode === "general" ? " mode-btn-active" : ""}`}
                disabled={isStreaming}
                onClick={() => switchMode("general")}
              >
                通用对话
              </button>
            </div>
            <div className="sidebar-title">知识库</div>
            <div
              className={`kb-list${chatMode === "general" ? " kb-list-disabled" : ""}`}
            >
              {kbLoading && <p className="hint">加载中...</p>}
              {!kbLoading && kbList.length === 0 && (
                <p className="hint">暂无知识库</p>
              )}
              {kbList.map((kb, i) => (
                <div
                  key={kb.id ?? i}
                  className={`kb-item row-between${kb.id === selectedKbId ? " kb-item-active" : ""}`}
                  onClick={() => {
                    setSelectedKbId(kb.id);
                    setMessages([]); // 切库必须清空，防止串库
                    setError("");
                    setKbDeleteError("");
                  }}
                >
                  <span className="ellipsis">
                    {kb.name ?? kb.kb_name ?? kb.title ?? "(未命名)"}
                  </span>
                  {kb.id === selectedKbId && (
                    <button
                      className="mini-btn"
                      title="删除知识库"
                      disabled={deleting}
                      onClick={(e) => {
                        e.stopPropagation(); // 防止冒泡触发上面的「切换知识库」
                        deleteKb();
                      }}
                    >
                      删库
                    </button>
                  )}
                </div>
              ))}
            </div>
            {kbDeleteError && (
              <p className="error side-note">{kbDeleteError}</p>
            )}
            <div className="upload-area">
              <label
                className={`upload-btn${selectedKbId === null || uploading ? " upload-btn-disabled" : ""}`}
              >
                + 上传文档
                <input
                  type="file"
                  hidden
                  disabled={selectedKbId === null || uploading}
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    e.target.value = ""; // 清空，这样再选同一个文件也能触发
                    if (file) uploadFile(file);
                  }}
                />
              </label>
              {uploading && <p className="hint side-note">解析中...</p>}
              {uploadTip && <p className="hint side-note">{uploadTip}</p>}
              {uploadError && <p className="error side-note">{uploadError}</p>}
            </div>
            {selectedKbId !== null && (
              <div className="doc-section">
                <div className="doc-title">文档</div>
                {docsLoading && <p className="hint">加载中...</p>}
                {docsError && <p className="error">{docsError}</p>}
                {!docsLoading && !docsError && docs.length === 0 && (
                  <p className="hint">暂无文档</p>
                )}
                {!docsLoading &&
                  !docsError &&
                  docs.map((d, i) => (
                    <div className="doc-item row-between" key={d.id ?? i}>
                      <span className="ellipsis" title={d.filename}>
                        {d.filename}
                      </span>
                      {confirmDocId !== null && confirmDocId === d.id ? (
                        <span className="confirm-group">
                          <button
                            className="mini-btn mini-btn-danger"
                            disabled={deleting}
                            onClick={(e) => {
                              e.stopPropagation();
                              deleteDoc(d); // 确认：发 DELETE
                            }}
                          >
                            确认删除
                          </button>
                          <button
                            className="mini-btn"
                            disabled={deleting}
                            onClick={(e) => {
                              e.stopPropagation();
                              setConfirmDocId(null); // 取消：只退出确认状态
                            }}
                          >
                            取消
                          </button>
                        </span>
                      ) : (
                        <button
                          className="mini-btn"
                          title="删除文档"
                          disabled={deleting}
                          onClick={(e) => {
                            e.stopPropagation();
                            setConfirmDocId(d.id); // 只进入确认状态，不发请求
                          }}
                        >
                          ×
                        </button>
                      )}
                    </div>
                  ))}
              </div>
            )}
            {docDeleteError && (
              <p className="error side-note">{docDeleteError}</p>
            )}
            <button
              className="new-kb-btn"
              onClick={createKb}
              disabled={creating}
            >
              {creating ? "创建中..." : "+ 新建知识库"}
            </button>
            {createError && <p className="error side-note">{createError}</p>}
          </div>
        </aside>
        <div
          className={`resizer${collapsed ? " resizer-hidden" : ""}${dragging ? " resizer-active" : ""}`}
          onMouseDown={startDrag}
        />
        <main className="chat">
          <div className="msg-list" ref={listRef}>
            <div className="chat-inner">
              {messages
                // 思考中时 AI 气泡还是空的，先不渲染，避免出现一个空白卡片
                .filter((m) => !(m.role === "assistant" && m.text === ""))
                .map((m) => (
                  <div
                    key={m.id}
                    className={`msg ${m.role === "user" ? "msg-user" : "msg-ai"}`}
                  >
                    {m.text}
                  </div>
                ))}
              {isThinking && (
                <div className="thinking">
                  <img
                    className="thinking-avatar"
                    src={thinkingAvatar}
                    alt=""
                  />
                  {chatMode === "rag" ? "正在检索知识库…" : "正在思考…"}
                </div>
              )}
            </div>
          </div>
          <div className="chat-notes">
            <div className="chat-inner">
              {error && <p className="chat-error">{error}</p>}
              {chatMode === "rag" && selectedKbId === null && (
                <p className="chat-hint">请先选择知识库</p>
              )}
            </div>
          </div>
          <div className="input-bar">
            <div className="chat-inner">
              <textarea
                className="chat-input"
                rows={1}
                placeholder="输入你的问题..."
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  // Enter 发送，Shift+Enter 换行；isComposing 避免中文输入法选词时误发送
                  if (
                    e.key === "Enter" &&
                    !e.shiftKey &&
                    !e.nativeEvent.isComposing
                  ) {
                    e.preventDefault();
                    sendMessage();
                  }
                }}
              />
              <button
                className="send-btn"
                onClick={sendMessage}
                disabled={isStreaming}
              >
                {isStreaming ? "生成中..." : "发送"}
              </button>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}

// ---------- 根组件 ----------
export default function App() {
  const [loggedIn, setLoggedIn] = useState(!!localStorage.getItem("my_token"));
  return loggedIn ? <Home /> : <Login onSuccess={() => setLoggedIn(true)} />;
}
