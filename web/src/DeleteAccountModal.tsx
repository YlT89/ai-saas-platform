import { useEffect, useState, type FormEvent } from "react";

// 需要用户手动输入的确认文字
const CONFIRM_PHRASE = "确认注销";

type Props = {
  onClose: () => void;
  // 提交：返回错误文字表示失败；返回 null 表示成功（成功后页面会回到登录页）
  onSubmit: () => Promise<string | null>;
};

export default function DeleteAccountModal({ onClose, onSubmit }: Props) {
  const [text, setText] = useState(""); // 用户输入的确认文字
  const [deleting, setDeleting] = useState(false); // 注销请求进行中
  const [error, setError] = useState("");

  // 输入内容（去掉首尾空格）和指定文字完全一致，才允许提交
  const matched = text.trim() === CONFIRM_PHRASE;

  // 按 Esc 关闭（注销中不允许关）
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !deleting) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [deleting, onClose]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    // 双重保险：没输对或正在注销，直接返回（Enter 键也走这里）
    if (!matched || deleting) return;
    setError("");
    setDeleting(true);
    let err: string | null;
    try {
      err = await onSubmit();
    } catch {
      err = "注销失败，请稍后再试";
    }
    // 成功时页面会刷新回登录页，所以这里只处理失败
    if (err) {
      setError(err);
      setDeleting(false);
    }
  }

  return (
    // 点遮罩关闭；用 onMouseDown 避免在输入框里拖选文字时误关
    <div
      className="modal-mask"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget && !deleting) onClose();
      }}
    >
      <form className="modal-card" onSubmit={handleSubmit} noValidate>
        <h3 className="modal-title">注销账号</h3>

        {/* 警告文案 */}
        <p className="modal-hint">
          此操作不可恢复。注销后，名下关联的知识库和文档可能不再可用。
        </p>

        <label className="modal-field">
          <span>请输入「{CONFIRM_PHRASE}」以继续</span>
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={CONFIRM_PHRASE}
            disabled={deleting}
            autoComplete="off"
            autoFocus
          />
        </label>

        {error && <p className="error">{error}</p>}

        <div className="modal-actions">
          <button
            type="button"
            className="modal-btn"
            onClick={onClose}
            disabled={deleting}
          >
            取消
          </button>
          {/* 输入不一致时一直是灰的，点不了 */}
          <button
            type="submit"
            className="modal-btn modal-btn-danger"
            disabled={!matched || deleting}
          >
            {deleting ? "注销中..." : "确认注销"}
          </button>
        </div>
      </form>
    </div>
  );
}
