import { ChangeEvent, FormEvent, useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { AutoBroadcastSlot, BroadcastItem, BroadcastsPage } from "../types";

const HISTORY_PAGE_SIZE = 7;
const MAX_IMAGE_BYTES = 8 * 1024 * 1024;
const IMAGE_ACCEPT = "image/jpeg,image/png,image/webp,image/heic,image/heif,image/*";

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

interface Props {
  currentRole: "admin" | "director" | "manager";
}

type BroadcastSubTab = "manual" | "slots";

export function AdminBroadcast({ currentRole }: Props) {
  const isAdmin = currentRole === "admin" || currentRole === "director";
  const [subTab, setSubTab] = useState<BroadcastSubTab>("manual");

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

  // Редактирование (только admin)
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editText, setEditText] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);

  // Авто-слоты 08:00 / 12:00 / 18:00
  const [slots, setSlots] = useState<AutoBroadcastSlot[]>([]);
  const [slotFiles, setSlotFiles] = useState<Record<string, File | null>>({});
  const [slotClearImage, setSlotClearImage] = useState<Record<string, boolean>>({});
  const [loadingSlots, setLoadingSlots] = useState(false);
  const [savingSlot, setSavingSlot] = useState<string | null>(null);
  const [slotError, setSlotError] = useState<string | null>(null);
  const [slotNotice, setSlotNotice] = useState<string | null>(null);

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

  const loadSlots = useCallback(async () => {
    setLoadingSlots(true);
    setSlotError(null);
    try {
      setSlots(await api.getBroadcastSlots());
    } catch (err) {
      setSlotError(err instanceof Error ? err.message : "Не удалось загрузить авто-слоты");
    } finally {
      setLoadingSlots(false);
    }
  }, []);

  useEffect(() => {
    if (subTab === "manual") {
      void loadHistory();
    } else {
      void loadSlots();
    }
  }, [subTab, loadHistory, loadSlots]);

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

  const validateImageFile = (file: File | null): string | null => {
    if (!file) return null;
    if (!file.type.startsWith("image/")) {
      return "Можно выбрать только фотографию (JPG, PNG, WebP)";
    }
    if (file.size > MAX_IMAGE_BYTES) {
      return "Размер изображения не должен превышать 8 МБ";
    }
    return null;
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] || null;
    const validationErr = validateImageFile(file);
    if (validationErr) {
      setError(validationErr);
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

  const updateLocalSlot = (slotTime: string, patch: Partial<AutoBroadcastSlot>) => {
    setSlots((prev) =>
      prev.map((s) => (s.slot_time === slotTime ? { ...s, ...patch } : s))
    );
  };

  const handleSlotFileChange = (slotTime: string, e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] || null;
    const validationErr = validateImageFile(file);
    if (validationErr) {
      setSlotError(validationErr);
      e.target.value = "";
      return;
    }
    setSlotError(null);
    setSlotFiles((prev) => ({ ...prev, [slotTime]: file }));
    setSlotClearImage((prev) => ({ ...prev, [slotTime]: false }));
  };

  const handleSaveSlot = async (slot: AutoBroadcastSlot) => {
    setSavingSlot(slot.slot_time);
    setSlotError(null);
    setSlotNotice(null);
    try {
      const updated = await api.updateBroadcastSlot(slot.slot_time, {
        text: slot.text,
        isEnabled: slot.is_enabled,
        clearImage: Boolean(slotClearImage[slot.slot_time]),
        image: slotFiles[slot.slot_time] || null,
      });
      setSlots((prev) => prev.map((s) => (s.slot_time === updated.slot_time ? updated : s)));
      setSlotFiles((prev) => ({ ...prev, [slot.slot_time]: null }));
      setSlotClearImage((prev) => ({ ...prev, [slot.slot_time]: false }));
      setSlotNotice(`Авто-слот ${updated.slot_time} сохранён.`);
    } catch (err) {
      setSlotError(err instanceof Error ? err.message : "Не удалось сохранить слот");
    } finally {
      setSavingSlot(null);
    }
  };

  const total = history?.total ?? 0;

  return (
    <>
      <div className="sub-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={subTab === "manual"}
          className={`sub-tab ${subTab === "manual" ? "active" : ""}`}
          onClick={() => setSubTab("manual")}
        >
          Рассылка и история
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={subTab === "slots"}
          className={`sub-tab ${subTab === "slots" ? "active" : ""}`}
          onClick={() => setSubTab("slots")}
        >
          Авто-слоты (08/12/18)
        </button>
      </div>

      {subTab === "manual" ? (
        <>
          <section className="card">
            <h2 className="card-title">Новая рассылка</h2>
            <p className="muted">
              Сообщение уйдёт всем клиентам, которые не заблокировали бота. К посту автоматически добавится кнопка «Открыть карту» для учёта переходов.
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
                <input type="file" accept={IMAGE_ACCEPT} onChange={handleFileChange} />
              </label>

              {previewUrl && (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  <img src={previewUrl} alt="Предпросмотр" className="preview-img" />
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setImage(null)}
                  >
                    Убрать фото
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
              Показываются по 7 последних рассылок (всего: {total}).
              {isAdmin && " Редактирование и удаление в чатах доступны в течение 48 ч."}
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
                          {item.source_slot && (
                            <span className="mini-badge gold">⏰ {item.source_slot}</span>
                          )}
                          {item.has_image && <span className="mini-badge">📷 Фото</span>}
                        </div>
                      </div>

                      <div className="broadcast-meta">
                        <span>
                          Запустил: <b>{item.author_name}</b>
                        </span>
                        <div className="client-badges">
                          <span className="mini-badge">
                            {item.status === "sending" ? "Отправка..." : `✓ ${item.delivered_count}`}
                          </span>
                          <span className="mini-badge">✕ {item.blocked_count}</span>
                          <span className="mini-badge gold">👆 {item.clicks_count}</span>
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
                          {isAdmin && (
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
                          )}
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
      ) : (
        <section className="card">
          <h2 className="card-title">Авто-рассылки по времени</h2>
          <p className="muted">
            Включённые слоты автоматически уходят активным гостям каждый день по времени Ташкента (`Asia/Tashkent`).
          </p>

          {slotNotice && <div className="alert alert-success">{slotNotice}</div>}
          {slotError && <div className="alert alert-error">{slotError}</div>}

          {loadingSlots ? (
            <p className="muted">Загружаем слоты...</p>
          ) : (
            <div className="list">
              {slots.map((slot) => {
                const pendingFile = slotFiles[slot.slot_time];
                const willHaveImage =
                  Boolean(pendingFile) || (slot.has_image && !slotClearImage[slot.slot_time]);
                return (
                  <div key={slot.slot_time} className="broadcast-card">
                    <div className="toggle-row">
                      <div>
                        <div style={{ fontWeight: 700, fontSize: 16 }}>⏰ {slot.slot_time}</div>
                        {slot.updated_by_name && (
                          <div className="muted" style={{ fontSize: 11 }}>
                            Настроил: {slot.updated_by_name}
                          </div>
                        )}
                      </div>
                      <label className="toggle-label">
                        <input
                          type="checkbox"
                          checked={slot.is_enabled}
                          onChange={(e) =>
                            updateLocalSlot(slot.slot_time, { is_enabled: e.target.checked })
                          }
                        />
                        <span>{slot.is_enabled ? "Вкл" : "Выкл"}</span>
                      </label>
                    </div>

                    <label className="field-label">
                      Текст слота
                      <textarea
                        className="textarea"
                        style={{ minHeight: 82 }}
                        maxLength={willHaveImage ? 1024 : 4096}
                        placeholder="Текст сообщения для этого времени..."
                        value={slot.text}
                        onChange={(e) =>
                          updateLocalSlot(slot.slot_time, { text: e.target.value })
                        }
                      />
                    </label>

                    <label className="field-label">
                      Фото (до 8 МБ){willHaveImage ? " — прикреплено ✓" : ""}
                      <input
                        type="file"
                        accept={IMAGE_ACCEPT}
                        onChange={(e) => handleSlotFileChange(slot.slot_time, e)}
                      />
                    </label>

                    {willHaveImage && (
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => {
                          setSlotFiles((prev) => ({ ...prev, [slot.slot_time]: null }));
                          setSlotClearImage((prev) => ({ ...prev, [slot.slot_time]: true }));
                        }}
                      >
                        Убрать фото слота
                      </button>
                    )}

                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={savingSlot === slot.slot_time}
                      onClick={() => void handleSaveSlot(slot)}
                    >
                      {savingSlot === slot.slot_time ? "Сохраняем..." : `Сохранить ${slot.slot_time}`}
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      )}
    </>
  );
}
