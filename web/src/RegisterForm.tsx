import { useState, type FormEvent, type ReactNode } from "react";

// ---------- 注册规则：和后端保持一致，以后改规则只改这里 ----------
const RULES = {
  username: {
    min: 3,
    max: 20,
    pattern: /^[A-Za-z0-9_]+$/, // 只允许字母、数字、下划线，大小写敏感
    hint: "3-20 位，仅限字母、数字、下划线，区分大小写",
  },
  password: { min: 6, max: 32, hint: "6-32 位" },
  email: {
    pattern: /^[^\s@]+@[^\s@]+\.[^\s@]+$/, // 基础格式；后端用 EmailStr 严格校验
    hint: "选填，格式如 name@example.com",
  },
};

// 按字符个数算长度（[...s] 按码点拆分，和后端 Python 的 len 一致）
const len = (s: string) => [...s].length;

// 一个表单项：输入框 + 下面一行规则小字（不符合时变红）
function Field({
  hint,
  bad,
  children,
}: {
  hint: string;
  bad: boolean;
  children: ReactNode;
}) {
  return (
    <div className="field">
      {children}
      <p className={`field-hint${bad ? " field-hint-bad" : ""}`}>{hint}</p>
    </div>
  );
}

type Props = {
  // 提交：返回错误文字表示失败；返回 null 表示成功（成功后由父组件切回登录页）
  // 邮箱没填时传空字符串
  onSubmit: (
    username: string,
    email: string,
    password: string,
  ) => Promise<string | null>;
  onBackToLogin: () => void;
};

export default function RegisterForm({ onSubmit, onBackToLogin }: Props) {
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState(""); // 确认密码：只在前端比对，不发给后端
  const [tried, setTried] = useState(false); // 点过提交后，空的必填项也标红
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(""); // 后端返回的错误（如「用户名已存在」）

  // ---------- 实时校验（每次输入都会重新算）----------
  const m = email.trim();
  const userOk =
    len(username) >= RULES.username.min &&
    len(username) <= RULES.username.max &&
    RULES.username.pattern.test(username);
  const emailOk = m === "" || RULES.email.pattern.test(m); // 选填：空的不拦
  const passOk =
    len(password) >= RULES.password.min && len(password) <= RULES.password.max;
  const confirmOk = confirm === password;
  const formOk = userOk && emailOk && passOk && confirmOk;

  // 标红条件：输入过内容且不合格；或者点过提交后仍不合格（邮箱为空永远不标红）
  const show = (v: string) => v !== "" || tried;
  const userBad = show(username) && !userOk;
  const emailBad = m !== "" && !emailOk;
  const passBad = show(password) && !passOk;
  const confirmBad = show(confirm) && !confirmOk;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (submitting) return;
    setTried(true);
    if (!formOk) return; // 不合格：红字提示已经在界面上，不发请求
    setError("");
    setSubmitting(true);
    let err: string | null;
    try {
      err = await onSubmit(username, m, password);
    } catch {
      err = "注册失败，请稍后再试";
    }
    // 成功时父组件会切回登录页（本组件卸载），所以这里只处理失败
    if (err) {
      setError(err);
      setSubmitting(false);
    }
  }

  return (
    // 自带 login-wrap，父组件在注册模式下直接返回本组件即可
    <div className="login-wrap">
      {/* noValidate：关掉浏览器自带的邮箱气泡提示，统一用我们自己的提示 */}
      <form className="login-card" onSubmit={handleSubmit} noValidate>
        <h2>注册</h2>

        <Field hint={RULES.username.hint} bad={userBad}>
          <input
            placeholder="用户名"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            aria-invalid={userBad}
            disabled={submitting}
            autoFocus
          />
        </Field>

        <Field hint={RULES.email.hint} bad={emailBad}>
          <input
            type="email"
            placeholder="邮箱（选填）"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            aria-invalid={emailBad}
            disabled={submitting}
          />
        </Field>

        <Field hint={RULES.password.hint} bad={passBad}>
          <input
            type="password"
            placeholder="密码"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            aria-invalid={passBad}
            disabled={submitting}
            autoComplete="new-password"
          />
        </Field>

        <Field hint="再输入一次密码，需与上面一致" bad={confirmBad}>
          <input
            type="password"
            placeholder="确认密码"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            aria-invalid={confirmBad}
            disabled={submitting}
            autoComplete="new-password"
          />
        </Field>

        {/* 点过提交且还有不合格项时显示；改对后自动消失 */}
        {tried && !formOk && <p className="error">请按提示修改标红的项</p>}
        {/* 后端兜底：重名等前端判断不了的错误，显示后端返回的 msg */}
        {error && <p className="error">{error}</p>}

        <button type="submit" disabled={submitting}>
          {submitting ? "注册中..." : "注册"}
        </button>
        <p className="switch-tip">
          已有账号？
          <button
            type="button"
            className="link-btn"
            onClick={onBackToLogin}
            disabled={submitting}
          >
            去登录
          </button>
        </p>
      </form>
    </div>
  );
}
