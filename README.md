# ☕ Карта лояльности кофейни (Telegram Bot + Mini App)

Система лояльности для кофейни: **за каждые 5 купленных кофе — 6-й бесплатно**.
Весь интерфейс для клиента, бармена и админа находится внутри **Telegram Mini App**, а бот отвечает за `/start`, активацию инвайтов барменов и доставку уведомлений/рассылок.

## Структура проекта

```text
COFFE_BOT/
├── backend/              # FastAPI + aiogram 3 + SQLAlchemy + Alembic + pytest
│   ├── app/
│   │   ├── api/          # REST API (client, barista, admin)
│   │   ├── bot/          # Telegram-бот (/start, инвайты)
│   │   └── services/     # Лояльность, пуши, рассылка
│   ├── alembic/          # Миграции PostgreSQL
│   └── tests/            # Автотесты
├── frontend/             # React + Vite + TypeScript + @twa-dev/sdk
├── docs/                 # Дополнительные заметки и инструкции
├── Dockerfile            # Multi-stage сборка (фронт + бэкенд)
├── docker-compose.yml    # PostgreSQL 16 + сервис приложения
├── render.yaml           # Blueprint для Render.com
└── .env.example          # Шаблон переменных окружения
```

---

## Быстрый первый локальный запуск (с тестом на телефоне)

### 1. Создай бота в `@BotFather`
1. Открой `@BotFather` → `/newbot` → задай имя и `username`, скопируй `BOT_TOKEN`.
2. Узнай свой `telegram_id` (например, через `@userinfobot`) — он станет первым админом.

### 2. Настрой `.env`
Скопируй `.env.example` в `.env` (если ещё не создан) и заполни:

```env
BOT_TOKEN=123456789:твой_токен_от_BotFather
ADMIN_TELEGRAM_IDS=твой_telegram_id
COFFEE_SHOP_NAME=Название кофейни
TIMEZONE=Asia/Yekaterinburg
```

### 3. Подними HTTPS-туннель `cloudflared`
Mini App в Telegram работает только по HTTPS. Запусти в отдельном терминале:

```bash
cloudflared tunnel --url http://localhost:8000
```

Скопируй выданный адрес вида `https://xxxx-xxxx.trycloudflare.com`:
1. Вставь его в `.env` в поле `WEBAPP_URL=https://xxxx-xxxx.trycloudflare.com` (поле `WEBHOOK_URL` оставь пустым — локально бот работает через polling).
2. Опционально: в `@BotFather` → `/mybots` → твой бот → **Bot Settings → Menu Button** → вставь этот же URL, чтобы кнопка открытия карты была всегда рядом с полем ввода.

### 4. Запусти проект через Docker
Открой **Docker Desktop** и выполни в корне проекта:

```bash
docker-compose up --build
```

Контейнер сам:
- соберёт фронтенд Mini App,
- поднимет PostgreSQL 16,
- применит миграции `alembic upgrade head`,
- запустит FastAPI + Telegram-бота на `http://localhost:8000`.

Теперь открой своего бота в Telegram, нажми `/start` → **«☕ Открыть карту»** и проверь все роли (у админа сразу доступны вкладки **Админка**, **Сканер** и **Моя карта**).

---

## Запуск автотестов

```bash
cd backend
.venv/bin/pytest -v
```

---

## Деплой на Render.com

1. Залей репозиторий на GitHub.
2. В Render.com выбери **New → Blueprint** и подключи репозиторий — подхватится `render.yaml`.
3. В переменных окружения сервиса заполни:
   - `BOT_TOKEN`
   - `ADMIN_TELEGRAM_IDS`
   - `WEBAPP_URL` = `https://<твой-сервис>.onrender.com`
   - `WEBHOOK_URL` = `https://<твой-сервис>.onrender.com`
4. После деплоя обнови URL кнопки в `@BotFather`.
5. Для боевого запуска переключи в Render (или в `render.yaml`):
   - Web Service: `free` → `starter` ($7/мес)
   - PostgreSQL: `free` → `basic-256mb` ($6/мес)
# Qave
