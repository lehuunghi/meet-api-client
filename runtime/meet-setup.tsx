import { useEffect, useState } from "react";
import { api, ApiError } from "./api";
import "./setup.css";

type SetupStatus = { initialized: boolean; available: boolean };

export function Setup() {
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [unlocked, setUnlocked] = useState(false);
  const [code, setCode] = useState(() => new URLSearchParams(location.hash.slice(1)).get("token") ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [school, setSchool] = useState({ slug: "", name: "", email: "", password: "" });

  useEffect(() => {
    if (location.hash) history.replaceState(null, "", location.pathname + location.search);
    const controller = new AbortController();
    const read = async () => {
      try {
        const current = await api<SetupStatus>("/setup/status", undefined, "GET", controller.signal);
        setStatus(current);
        if (!current.available || current.initialized) return;
        await api("/setup/settings", undefined, "GET", controller.signal);
        setUnlocked(true);
      } catch (err) {
        if (!controller.signal.aborted && !(err instanceof ApiError && err.status === 401)) {
          setError((err as Error).message);
        }
      }
    };
    void read();
    return () => controller.abort();
  }, []);

  async function submit(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) setUnlocked(false);
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="setup-page">
      <header className="setup-header">
        <a className="brand" href="/">Meet</a>
        <a href="/">Về đăng nhập →</a>
      </header>
      <div className="setup-content">
        <h1>Khởi tạo website</h1>
        {error && <div className="error" role="alert">{error}</div>}
        {status === null ? (
          error ? <button onClick={() => location.reload()}>Thử lại</button> : <p>Đang kiểm tra phiên quản trị…</p>
        ) : status.initialized ? (
          <section className="section">
            <h2>Đã khởi tạo</h2>
            <a href="/">Về đăng nhập →</a>
          </section>
        ) : !status.available ? (
          <section className="section"><p>Website chưa kết nối Meet API.</p></section>
        ) : !unlocked ? (
          <section className="section setup-unlock">
            <h2>Mở khóa cấu hình</h2>
            <p>Lấy mã trong Meet API → Website → Chi tiết → Tạo mã website.</p>
            <form onSubmit={event => {
              event.preventDefault();
              void submit(async () => {
                await api("/setup/unlock", { token: code.trim() });
                setCode("");
                setUnlocked(true);
              });
            }}>
              <label>
                Mã website
                <input type="password" autoComplete="off" value={code} onChange={event => setCode(event.target.value)} required />
              </label>
              <button disabled={busy}>Mở cấu hình</button>
            </form>
          </section>
        ) : (
          <section className="section">
            <h2>Tạo trường và tài khoản quản trị</h2>
            <p>Meet API quản lý SFU, ghi hình, thời hạn lưu và sao lưu R2.</p>
            <form onSubmit={event => {
              event.preventDefault();
              void submit(async () => {
                await api("/setup/settings", { school });
                setSchool(current => ({ ...current, password: "" }));
                setStatus({ initialized: true, available: false });
              });
            }}>
              <div className="setup-grid">
                <label>Mã trường
                  <input value={school.slug} onChange={event => setSchool({ ...school, slug: event.target.value })}
                    autoComplete="off" pattern="[a-z0-9][a-z0-9\\-]{1,79}" required />
                </label>
                <label>Tên trường
                  <input value={school.name} onChange={event => setSchool({ ...school, name: event.target.value })} required />
                </label>
                <label>Email admin
                  <input type="email" value={school.email} onChange={event => setSchool({ ...school, email: event.target.value })}
                    autoComplete="username" required />
                </label>
                <label>Mật khẩu admin mới
                  <input type="password" value={school.password} onChange={event => setSchool({ ...school, password: event.target.value })}
                    autoComplete="new-password" minLength={12} maxLength={72} required />
                </label>
              </div>
              <div className="setup-save"><button disabled={busy}>Khởi tạo trường</button></div>
            </form>
          </section>
        )}
      </div>
    </main>
  );
}
