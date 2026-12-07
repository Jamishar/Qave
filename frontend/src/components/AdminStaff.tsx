import { FormEvent, useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { BaristaItem, InviteCreateResponse } from "../types";

export function AdminStaff() {
  const [baristas, setBaristas] = useState<BaristaItem[]>([]);
  const [baristaName, setBaristaName] = useState("");
  const [invite, setInvite] = useState<InviteCreateResponse | null>(null);
  const [copied, setCopied] = useState(false);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadBaristas = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setBaristas(await api.getBaristas());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить список барменов");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadBaristas();
  }, [loadBaristas]);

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
    const clean = baristaName.trim();
    if (!clean) return;
    setSubmitting(true);
    setError(null);
    try {
      const created = await api.createInvite(clean);
      setInvite(created);
      setBaristaName("");
      await copyLink(created.invite_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось создать приглашение");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDemote = async (barista: BaristaItem) => {
    const label = barista.barista_name || `ID ${barista.telegram_id}`;
    if (!window.confirm(`Разжаловать бармена «${label}» в обычного клиента?`)) {
      return;
    }
    setError(null);
    try {
      await api.demoteBarista(barista.id);
      setBaristas((prev) => prev.filter((item) => item.id !== barista.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось разжаловать бармена");
    }
  };

  return (
    <>
      <section className="card">
        <h2 className="card-title">Добавить бармена</h2>
        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleCreateInvite} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <label className="field-label">
            Имя бармена
            <input
              type="text"
              className="input"
              maxLength={64}
              placeholder="Например, Аня смена 1"
              value={baristaName}
              onChange={(e) => setBaristaName(e.target.value)}
              required
            />
          </label>
          <button type="submit" className="btn btn-primary" disabled={submitting || !baristaName.trim()}>
            {submitting ? "Создаём ссылку..." : "Создать инвайт-ссылку"}
          </button>
        </form>

        {invite && (
          <div className="invite-box">
            <div>
              Одноразовая ссылка для <b>{invite.barista_name}</b>:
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
          <h2 className="card-title">Бедолаги</h2>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => void loadBaristas()}
            disabled={loading}
          >
            Обновить
          </button>
        </div>

        {loading ? (
          <p className="muted">Загружаем...</p>
        ) : baristas.length === 0 ? (
          <p className="muted">Пока нет назначенных барменов.</p>
        ) : (
          <div className="list">
            {baristas.map((barista) => (
              <div key={barista.id} className="list-item">
                <div>
                  <div style={{ fontWeight: 700 }}>{barista.barista_name || "Без имени"}</div>
                  <div className="muted">TG ID: {barista.telegram_id}</div>
                </div>
                <button
                  type="button"
                  className="btn btn-danger btn-sm"
                  onClick={() => void handleDemote(barista)}
                >
                  Разжаловать
                </button>
              </div>
            ))}
          </div>
        )}
      </section>
    </>
  );
}
