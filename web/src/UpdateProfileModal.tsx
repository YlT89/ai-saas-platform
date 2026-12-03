import { useEffect, useState, type FormEvent } from "react";

type Props = {
  initialUsername: string; // 打开时预填的用户名
  initialEmail: string; // 打开时预填的邮箱
  onClose: () => void;
  // 提交：返回错误文字表示失败；返回 null 表示成功（成功后由父组件关闭弹窗）
  onSubmit: (username: string, email: string) => Promise<string | null>;
  onDeleteAccount?: () => void; // 可选：点「注销账号」时调用（父组件负责关本弹窗、开注销弹窗）
};

export default function UpdateProfileModal({
  initialUsername,
  initialEmail,
  onClose,
  onSubmit,
  onDeleteAccount,
}: Props) {
  const [username, setUsername] = useState(initialUsername);
  const [email, setEmail] = useState(initialEmail);
  const [saving, setSaving] = useState(false); // 保存中
  const [error, setError] = useState(""); // 校验或后端返回的错误
  console.log("onDeleteAccount =", onDeleteAccount);
  // 按 Esc 关闭弹窗（保存中不允许关）
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !saving) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [saving, onClose]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (saving) return;
    const u = username.trim();
    const m = email.trim();
    // 前端校验：留空直接拦下，不发请求
    if (!u || !m) {
      setError("用户名和邮箱都不能为空");
      return;
    }
    if (!/^\S+@\S+\.\S+$/.test(m)) {
      setError("邮箱格式不正确");
      return;
    }
    setError("");
    setSaving(true);
    let err: string | null;
    try {
      err = await onSubmit(u, m);
    } catch {
      err = "修改失败，请稍后再试";
    }
    // 成功时父组件会把本弹窗关掉（卸载），所以这里只处理失败
    if (err) {
      setError(err);
      setSaving(false);
    }
  }

  return (
    // 点遮罩关闭；用 onMouseDown 而不是 onClick，避免在输入框里拖选文字、松手落在遮罩上时误关
    <div
      className="modal-mask"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget && !saving) onClose();
      }}
    >
      {/* noValidate：关掉浏览器自带的邮箱气泡提示，统一用我们自己的红字 */}
      <form className="modal-card" onSubmit={handleSubmit} noValidate>
        <h3 className="modal-title">修改资料</h3>

        <label className="modal-field">
          <span>用户名</span>
          <input
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            disabled={saving}
            autoFocus
          />
        </label>

        <label className="modal-field">
          <span>邮箱</span>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            disabled={saving}
          />
        </label>

        {error && <p className="error">{error}</p>}

        <div className="modal-actions modal-actions-split">
          {/* 左下角：红色小字入口，只有父组件传了回调才显示 */}
          {onDeleteAccount && (
            <button
              type="button"
              className="modal-link-danger"
              onClick={onDeleteAccount}
              disabled={saving}
            >
              注销账号
            </button>
          )}
          {/* 右侧：取消 / 保存 */}
          <div className="modal-actions-group">
            <button
              type="button"
              className="modal-btn"
              onClick={onClose}
              disabled={saving}
            >
              取消
            </button>
            <button
              type="submit"
              className="modal-btn modal-btn-primary"
              disabled={saving}
            >
              {saving ? "保存中..." : "保存"}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}
