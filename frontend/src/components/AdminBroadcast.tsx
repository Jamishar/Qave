import { ChangeEvent, FormEvent, useEffect, useState } from "react";
import { api } from "../api/client";

export function AdminBroadcast() {
  const [text, setText] = useState("");
  const [image, setImage] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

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
    if (file && file.size > 5 * 1024 * 1024) {
      setError("Размер изображения не должен превышать 5 МБ");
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
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось запустить рассылку");
    } finally {
      setSending(false);
    }
  };

  return (
    <section className="card">
      <h2 className="card-title">Рассылка пользователям</h2>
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
          Картинка (опционально, до 5 МБ)
          <input type="file" accept="image/*" onChange={handleFileChange} />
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
  );
}
