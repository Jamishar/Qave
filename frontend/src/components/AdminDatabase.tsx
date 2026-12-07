import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { AdminUsersPage } from "../types";

const PAGE_SIZE = 50;

const ROLE_LABELS: Record<string, string> = {
  client: "Клиент",
  barista: "Бармен",
  admin: "Админ",
};

interface Props {
  onBack: () => void;
}

export function AdminDatabase({ onBack }: Props) {
  const [page, setPage] = useState<AdminUsersPage | null>(null);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async (nextOffset: number) => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getUsers(PAGE_SIZE, nextOffset);
      setPage(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить базу данных");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(offset);
  }, [load, offset]);

  const handleExport = async () => {
    setExporting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.exportUsers();
      setNotice(res.message || "Файл отправлен в чат с ботом");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось выгрузить базу");
    } finally {
      setExporting(false);
    }
  };

  const total = page?.total ?? 0;
  const from = total === 0 ? 0 : offset + 1;
  const to = Math.min(offset + PAGE_SIZE, total);
  const hasPrev = offset > 0;
  const hasNext = offset + PAGE_SIZE < total;

  return (
    <section className="card">
      <div className="db-header">
        <button type="button" className="btn btn-secondary btn-sm" onClick={onBack}>
          ← Назад
        </button>
        <h2 className="card-title">База данных</h2>
        <button
          type="button"
          className="btn btn-primary btn-sm"
          disabled={exporting}
          onClick={() => void handleExport()}
        >
          {exporting ? "..." : "Выгрузить"}
        </button>
      </div>

      {notice && <div className="alert alert-success">{notice}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      <p className="muted">
        {loading ? "Загружаем..." : `Показано ${from}–${to} из ${total}`}
      </p>

      {page && page.items.length === 0 ? (
        <p className="muted">Пользователей пока нет.</p>
      ) : (
        <div className="list">
          {page?.items.map((u) => (
            <div key={u.id} className="list-item" style={{ alignItems: "flex-start" }}>
              <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                <div style={{ fontWeight: 700, fontSize: 14 }}>
                  TG ID: {u.telegram_id}
                </div>
                <div className="db-user-meta">
                  <span>{ROLE_LABELS[u.role] || u.role}</span>
                  {u.barista_name && <span>• {u.barista_name}</span>}
                  <span>• Штампы: {u.stamps_count}/5</span>
                  <span>• Кофе: {u.free_coffees}</span>
                </div>
              </div>
              <span className={`db-status ${u.is_blocked ? "blocked" : "active"}`}>
                {u.is_blocked ? "Блок" : "Активен"}
              </span>
            </div>
          ))}
        </div>
      )}

      {total > PAGE_SIZE && (
        <div className="pagination-row">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={!hasPrev || loading}
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
          >
            ← Пред. 50
          </button>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={!hasNext || loading}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          >
            След. 50 →
          </button>
        </div>
      )}
    </section>
  );
}
