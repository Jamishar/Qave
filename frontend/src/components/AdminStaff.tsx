import { FormEvent, useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { BaristaItem, InviteCreateResponse, StaffRole } from "../types";

interface Props {
  currentRole: "admin" | "director" | "manager";
}

const ROLE_LABELS: Record<StaffRole, string> = {
  barista: "Бармен",
  manager: "Менеджер",
  director: "Директор",
  admin: "Админ",
};

const ROLE_GENITIVE: Record<StaffRole, string> = {
  barista: "бармена",
  manager: "менеджера",
  director: "директора",
  admin: "администратора",
};

export function AdminStaff({ currentRole }: Props) {
  const isAdmin = currentRole === "admin";
  const isDirector = currentRole === "director";
  const allowedInviteRoles: StaffRole[] = isAdmin
    ? ["barista", "manager", "director", "admin"]
    : isDirector
      ? ["barista", "manager"]
      : ["barista"];
  const [staff, setStaff] = useState<BaristaItem[]>([]);
  const [name, setName] = useState("");
  const [role, setRole] = useState<StaffRole>("barista");
  const [invite, setInvite] = useState<InviteCreateResponse | null>(null);
  const [copied, setCopied] = useState(false);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [editingId, setEditingId] = useState<number | null>(null);
  const [editingName, setEditingName] = useState("");
  const [savingRename, setSavingRename] = useState(false);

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
    const targetRole: StaffRole = allowedInviteRoles.includes(role) ? role : "barista";
    setSubmitting(true);
    setError(null);
    try {
      const created = await api.createInvite(clean, targetRole);
      setInvite(created);
      setName("");
      await copyLink(created.invite_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось создать приглашение");
    } finally {
      setSubmitting(false);
    }
  };

  const startRename = (person: BaristaItem) => {
    setEditingId(person.id);
    setEditingName(person.barista_name || "");
    setError(null);
  };

  const handleSaveRename = async (userId: number) => {
    const clean = editingName.trim();
    if (!clean) return;
    setSavingRename(true);
    setError(null);
    try {
      const updated = await api.renameBarista(userId, clean);
      setStaff((prev) => prev.map((item) => (item.id === userId ? updated : item)));
      setEditingId(null);
      setEditingName("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось переименовать сотрудника");
    } finally {
      setSavingRename(false);
    }
  };

  const handleDemote = async (person: BaristaItem) => {
    const label = person.barista_name || `ID ${person.telegram_id}`;
    if (!window.confirm(`Разжаловать ${ROLE_GENITIVE[person.role]} «${label}» в обычного клиента?`)) {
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

  const activeRole: StaffRole = allowedInviteRoles.includes(role) ? role : "barista";

  return (
    <>
      <section className="card">
        <h2 className="card-title">
          {allowedInviteRoles.length > 1 ? "Пригласить сотрудника" : "Пригласить бармена"}
        </h2>
        {error && <div className="alert alert-error">{error}</div>}

        {allowedInviteRoles.length > 1 && (
          <div className="chip-row" role="radiogroup" aria-label="Роль сотрудника">
            {allowedInviteRoles.map((r) => (
              <button
                key={r}
                type="button"
                className={`chip ${activeRole === r ? "active" : ""}`}
                onClick={() => setRole(r)}
              >
                {ROLE_LABELS[r]}
              </button>
            ))}
          </div>
        )}

        <form onSubmit={handleCreateInvite} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <label className="field-label">
            {`Имя ${ROLE_GENITIVE[activeRole]}`}
            <input
              type="text"
              className="input"
              maxLength={64}
              placeholder={
                activeRole === "admin"
                  ? "Например, Владелец Влад"
                  : activeRole === "director"
                    ? "Например, Директор Тимур"
                    : activeRole === "manager"
                      ? "Например, Менеджер Алина"
                      : "Например, Аня смена 1"
              }
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </label>
          <button type="submit" className="btn btn-primary" disabled={submitting || !name.trim()}>
            {submitting
              ? "Создаём ссылку..."
              : `Создать ссылку для ${ROLE_GENITIVE[activeRole]}`}
          </button>
        </form>

        {invite && (
          <div className="invite-box">
            <div>
              Одноразовая ссылка ({ROLE_LABELS[invite.role]}) для <b>{invite.barista_name}</b>:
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
          <h2 className="card-title">{isAdmin || isDirector ? "Команда" : "Текущие сотрудники"}</h2>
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
            {staff.map((person) => {
              const isEditing = editingId === person.id;
              return (
                <div key={person.id} className="list-item" style={{ flexWrap: "wrap", gap: 8 }}>
                  <div style={{ flex: 1, minWidth: 160 }}>
                    {isEditing ? (
                      <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                        <input
                          type="text"
                          className="input"
                          maxLength={64}
                          value={editingName}
                          onChange={(e) => setEditingName(e.target.value)}
                          style={{ padding: "6px 8px" }}
                        />
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          disabled={savingRename || !editingName.trim()}
                          onClick={() => void handleSaveRename(person.id)}
                        >
                          Ок
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => setEditingId(null)}
                        >
                          ✕
                        </button>
                      </div>
                    ) : (
                      <div style={{ fontWeight: 700, display: "flex", alignItems: "center", gap: 6 }}>
                        <span>{person.barista_name || "Без имени"}</span>
                        <span
                          className={`mini-badge ${
                            person.role === "admin" || person.role === "director" ? "gold" : ""
                          }`}
                        >
                          {ROLE_LABELS[person.role]}
                        </span>
                      </div>
                    )}
                    <div className="muted">TG ID: {person.telegram_id}</div>
                  </div>
                  {!isEditing && (
                    <div style={{ display: "flex", gap: 6 }}>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => startRename(person)}
                      >
                        Имя
                      </button>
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
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>
    </>
  );
}
