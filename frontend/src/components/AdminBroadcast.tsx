import { ChangeEvent, FormEvent, useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { BroadcastItem, BroadcastsPage } from "../types";

const HISTORY_PAGE_SIZE = 7;

function formatDateTime(iso: string): string {
  const dt = new Date(iso);
  return dt.toLocaleString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function AdminBroadcast() {
  // Новая рассылка
  const [text, setText] = useState("");
  const [image, setImage] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // История рассылок (7 последних + фильтр с N по N)
  const [history, setHistory] = useState<BroadcastsPage | null>(null);
  const [offset, setOffset] = useState(0);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [historyNotice, setHistoryNotice] = useState<string | null>(null);

  // Редактирование
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editText, setEditText] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);

  const loadHistory = useCallback(async () => {
    setLoadingHistory(true);
    setHistoryError(null);
    try {
      const data = await api.getBroadcasts(HISTORY_PAGE_SIZE, offset, dateFrom, dateTo);
      setHistory(data);
    } catch (err) {
      setHistoryError(err instanceof Error ? err.message : "Не удалось загрузить историю");
    } finally {
      setLoadingHistory(false);
    }
  }, [offset, dateFrom, dateTo]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  useEffect(() => {
    if (!image) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(image);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [image]);

  const maxLength = image ? 1024 : 4096;

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] || null;
    if (file && !file.type.startsWith("image/")) {
      setError("Можно выбрать только фотографию (JPG, PNG, WebP)");
      setImage(null);
      e.target.value = "";
      return;
    }
    if (file && file.size > 8 * 1024 * 1024) {
      setError("Размер изображения не должен превышать 8 МБ");
      setImage(null);
      e.target.value = "";
      return;
    }
    setError(null);
    setImage(file);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!text.trim() && !image) {
      setError("Введите текст или выберите изображение");
      return;
    }
    if (!window.confirm("Отправить рассылку всем активным пользователям?")) {
      return;
    }

    setSending(true);
    setError(null);
    setSuccess(null);
    try {
      const res = await api.sendBroadcast(text.trim(), image);
      setSuccess(`${res.message}. Отчёт придёт в чат бота.`);
      setText("");
      setImage(null);
      setOffset(0);
      void loadHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось запустить рассылку");
    } finally {
      setSending(false);
    }
  };

  const startEdit = (item: BroadcastItem) => {
    setEditingId(item.id);
    setEditText(item.text);
    setHistoryError(null);
    setHistoryNotice(null);
  };

  const handleSaveEdit = async (item: BroadcastItem) => {
    const clean = editText.trim();
    if (!item.has_image && !clean) {
      setHistoryError("Текст сообщения не может быть пустым");
      return;
    }
    setSavingEdit(true);
    setHistoryError(null);
    try {
      const updated = await api.editBroadcast(item.id, clean);
      setHistory((prev) =>
        prev
          ? {
              ...prev,
              items: prev.items.map((row) => (row.id === updated.id ? updated : row)),
            }
          : prev
      );
      setEditingId(null);
      setHistoryNotice("Изменение запущено — сообщения в чатах обновятся в фоне.");
    } catch (err) {
      setHistoryError(err instanceof Error ? err.message : "Не удалось изменить рассылку");
    } finally {
      setSavingEdit(false);
    }
  };

  const handleDelete = async (item: BroadcastItem) => {
    if (!window.confirm(`Удалить рассылку #${item.id} из чатов клиентов и из истории?`)) {
      return;
    }
    setHistoryError(null);
    setHistoryNotice(null);
    try {
      await api.deleteBroadcast(item.id);
      setHistoryNotice(`Рассылка #${item.id} удаляется из чатов клиентов.`);
      void loadHistory();
    } catch (err) {
      setHistoryError(err instanceof Error ? err.message : "Не удалось удалить рассылку");
    }
  };

  const total = history?.total ?? 0;

  return (
    <>
      <section className="card">
        <h2 className="card-title">Новая рассылка</h2>
        <p className="muted">
          Сообщение уйдёт всем клиентам, которые не заблокировали бота. По окончании в чат бота придёт отчёт.
        </p>

        {error && <div className="alert alert-error">{error}</div>}
        {success && <div className="alert alert-success">{success}</div>}

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <label className="field-label">
            Текст сообщения ({text.length} / {maxLength})
            <textarea
              className="textarea"
              maxLength={maxLength}
              placeholder="Например: Сегодня двойные бонусы на сезонный раф!"
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
          </label>

          <label className="field-label">
            Фото (опционально, до 8 МБ)
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp,image/heic,image/heif,image/*"
              onChange={handleFileChange}
            />
          </label>

          {previewUrl && (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <img src={previewUrl} alt="Предпросмотр" className="preview-img" />
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setImage(null)}
              >
                Убрать картинку
              </button>
            </div>
          )}

          <button
            type="submit"
            className="btn btn-primary"
            disabled={sending || (!text.trim() && !image)}
          >
            {sending ? "Запускаем..." : "Отправить всем"}
          </button>
        </form>
      </section>

      <section className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h2 className="card-title">История рассылок</h2>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => void loadHistory()}
            disabled={loadingHistory}
          >
            Обновить
          </button>
        </div>

        <div className="date-range-row">
          <label className="field-label">
            С даты
            <input
              type="date"
              className="input"
              value={dateFrom}
              onChange={(e) => {
                setDateFrom(e.target.value);
                setOffset(0);
              }}
            />
          </label>
          <label className="field-label">
            По дату
            <input
              type="date"
              className="input"
              value={dateTo}
              onChange={(e) => {
                setDateTo(e.target.value);
                setOffset(0);
              }}
            />
          </label>
        </div>

        {(dateFrom || dateTo) && (
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => {
              setDateFrom("");
              setDateTo("");
              setOffset(0);
            }}
          >
            Сбросить фильтр дат
          </button>
        )}

        <p className="muted">
          Показываются по 7 последних рассылок (всего: {total}). Telegram позволяет удалять и менять сообщения в чатах в течение 48 ч.
        </p>

        {historyNotice && <div className="alert alert-success">{historyNotice}</div>}
        {historyError && <div className="alert alert-error">{historyError}</div>}

        {loadingHistory ? (
          <p className="muted">Загружаем историю...</p>
        ) : !history || history.items.length === 0 ? (
          <p className="muted">Рассылок за выбранный период нет.</p>
        ) : (
          <div className="list">
            {history.items.map((item) => {
              const isEditing = editingId === item.id;
              const editMax = item.has_image ? 1024 : 4096;
              return (
                <div key={item.id} className="broadcast-card">
                  <div className="broadcast-meta">
                    <span>
                      <b>#{item.id}</b> • {formatDateTime(item.created_at)}
                    </span>
                    <div className="client-badges">
                      {item.has_image && <span className="mini-badge">📷 Фото</span>}
                      <span className="mini-badge">
                        {item.status === "sending"
                          ? "Отправка..."
                          : `✓ ${item.delivered_count}`}
                      </span>
                    </div>
                  </div>

                  {isEditing ? (
                    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                      <textarea
                        className="textarea"
                        maxLength={editMax}
                        value={editText}
                        onChange={(e) => setEditText(e.target.value)}
                      />
                      <div className="broadcast-actions">
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          disabled={savingEdit}
                          onClick={() => void handleSaveEdit(item)}
                        >
                          {savingEdit ? "Сохраняем..." : "Сохранить"}
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          disabled={savingEdit}
                          onClick={() => setEditingId(null)}
                        >
                          Отмена
                        </button>
                      </div>
                    </div>
                  ) : (
                    <>
                      <div className="broadcast-text">
                        {item.text || <span className="muted">(без текста, только фото)</span>}
                      </div>
                      {item.updated_at && (
                        <div className="muted" style={{ fontSize: 11 }}>
                          Изменено: {formatDateTime(item.updated_at)}
                        </div>
                      )}
                      <div className="broadcast-actions">
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => startEdit(item)}
                        >
                          Изменить
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() => void handleDelete(item)}
                        >
                          Удалить
                        </button>
                      </div>
                    </>
                  )}
                </div>
              );
            })}
          </div>
        )}

        {total > HISTORY_PAGE_SIZE && (
          <div className="pagination-row">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={offset === 0 || loadingHistory}
              onClick={() => setOffset(Math.max(0, offset - HISTORY_PAGE_SIZE))}
            >
              ← Пред. 7
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={offset + HISTORY_PAGE_SIZE >= total || loadingHistory}
              onClick={() => setOffset(offset + HISTORY_PAGE_SIZE)}
            >
              След. 7 →
            </button>
          </div>
        )}
      </section>
    </>
  );
}
