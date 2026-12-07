import { FormEvent, useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { BaristaItem, InviteCreateResponse, StaffRole } from "../types";

export function AdminStaff() {
  const [staff, setStaff] = useState<BaristaItem[]>([]);
  const [name, setName] = useState("");
  const [role, setRole] = useState<StaffRole>("barista");
  const [invite, setInvite] = useState<InviteCreateResponse | null>(null);
  const [copied, setCopied] = useState(false);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadStaff = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setStaff(await api.getBaristas());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить список персонала");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStaff();
  }, [loadStaff]);

  const copyLink = async (url: string) => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  const handleCreateInvite = async (e: FormEvent) => {
    e.preventDefault();
    const clean = name.trim();
    if (!clean) return;
    setSubmitting(true);
    setError(null);
    try {
      const created = await api.createInvite(clean, role);
      setInvite(created);
      setName("");
      await copyLink(created.invite_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось создать приглашение");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDemote = async (person: BaristaItem) => {
    const label = person.barista_name || `ID ${person.telegram_id}`;
    const roleLabel = person.role === "admin" ? "администратора" : "бармена";
    if (!window.confirm(`Разжаловать ${roleLabel} «${label}» в обычного клиента?`)) {
      return;
    }
    setError(null);
    try {
      await api.demoteBarista(person.id);
      setStaff((prev) => prev.filter((item) => item.id !== person.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось разжаловать сотрудника");
    }
  };

  return (
    <>
      <section className="card">
        <h2 className="card-title">Пригласить сотрудника</h2>
        {error && <div className="alert alert-error">{error}</div>}

        <div className="sub-tabs" role="radiogroup" aria-label="Роль сотрудника">
          <button
            type="button"
            className={`sub-tab ${role === "barista" ? "active" : ""}`}
            onClick={() => setRole("barista")}
          >
            Бармен
          </button>
          <button
            type="button"
            className={`sub-tab ${role === "admin" ? "active" : ""}`}
            onClick={() => setRole("admin")}
          >
            Админ
          </button>
        </div>

        <form onSubmit={handleCreateInvite} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <label className="field-label">
            {role === "admin" ? "Имя администратора" : "Имя бармена"}
            <input
              type="text"
              className="input"
              maxLength={64}
              placeholder={role === "admin" ? "Например, Менеджер Алина" : "Например, Аня смена 1"}
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </label>
          <button type="submit" className="btn btn-primary" disabled={submitting || !name.trim()}>
            {submitting
              ? "Создаём ссылку..."
              : role === "admin"
                ? "Создать ссылку для админа"
                : "Создать ссылку для бармена"}
          </button>
        </form>

        {invite && (
          <div className="invite-box">
            <div>
              Одноразовая ссылка ({invite.role === "admin" ? "Админ" : "Бармен"}) для{" "}
              <b>{invite.barista_name}</b>:
            </div>
            <code>{invite.invite_url}</code>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => void copyLink(invite.invite_url)}
            >
              {copied ? "Скопировано ✓" : "Скопировать ссылку"}
            </button>
          </div>
        )}
      </section>

      <section className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h2 className="card-title">Команда</h2>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => void loadStaff()}
            disabled={loading}
          >
            Обновить
          </button>
        </div>

        {loading ? (
          <p className="muted">Загружаем...</p>
        ) : staff.length === 0 ? (
          <p className="muted">Пока нет сотрудников.</p>
        ) : (
          <div className="list">
            {staff.map((person) => (
              <div key={person.id} className="list-item">
                <div>
                  <div style={{ fontWeight: 700, display: "flex", alignItems: "center", gap: 6 }}>
                    <span>{person.barista_name || "Без имени"}</span>
                    <span className={`mini-badge ${person.role === "admin" ? "gold" : ""}`}>
                      {person.role === "admin" ? "Админ" : "Бармен"}
                    </span>
                  </div>
                  <div className="muted">TG ID: {person.telegram_id}</div>
                </div>
                {!person.is_protected && (
                  <button
                    type="button"
                    className="btn btn-danger btn-sm"
                    onClick={() => void handleDemote(person)}
                  >
                    Разжаловать
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    </>
  );
}
