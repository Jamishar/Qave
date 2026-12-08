import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Request, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.admin import router as admin_router
from app.api.barista import router as barista_router
from app.api.client import router as client_router
from app.bot.bot import get_bot, get_dispatcher
from app.config import get_settings
from app.database import async_session_maker, engine
from app.services.broadcast import auto_slots_scheduler_loop
from app.services.reminders import reminder_scheduler_loop

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    bot = get_bot()
    dp = get_dispatcher()
    polling_task: asyncio.Task | None = None
    reminder_task: asyncio.Task | None = None
    slots_task: asyncio.Task | None = None

    if bot is not None:
        if settings.webhook_url:
            webhook_endpoint = f"{settings.webhook_url.rstrip('/')}/webhook/telegram"
            logger.info("Setting Telegram webhook: %s", webhook_endpoint)
            await bot.set_webhook(
                url=webhook_endpoint,
                secret_token=settings.safe_webhook_secret,
                drop_pending_updates=False,
            )
        else:
            logger.info("Starting Telegram bot in long-polling mode")
            await bot.delete_webhook(drop_pending_updates=False)
            polling_task = asyncio.create_task(
                dp.start_polling(bot, handle_signals=False)
            )
        reminder_task = asyncio.create_task(
            reminder_scheduler_loop(bot, async_session_maker, settings.tz)
        )
        slots_task = asyncio.create_task(
            auto_slots_scheduler_loop(bot, async_session_maker, settings.tz, settings.webapp_url)
        )
    else:
        logger.warning("BOT_TOKEN is empty — Telegram bot disabled")

    try:
        yield
    finally:
        for task in (slots_task, reminder_task, polling_task):
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        if bot is not None:
            await bot.session.close()
        await engine.dispose()


app = FastAPI(
    title="Coffee Loyalty Mini App API",
    lifespan=lifespan,
)

app.include_router(client_router)
app.include_router(barista_router)
app.include_router(admin_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/webhook/telegram")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    settings = get_settings()
    if (
        settings.safe_webhook_secret
        and x_telegram_bot_api_secret_token != settings.safe_webhook_secret
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid webhook secret")

    bot = get_bot()
    if bot is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Bot not configured")

    data = await request.json()
    update = Update.model_validate(data)
    dp = get_dispatcher()
    await dp.feed_update(bot, update)
    return {"ok": True}


# Раздача собранного Mini App (SPA)
_settings = get_settings()
_static_path = Path(_settings.static_dir).resolve()
_assets_path = _static_path / "assets"

if _assets_path.is_dir():
    app.mount("/assets", StaticFiles(directory=str(_assets_path)), name="assets")


@app.get("/{full_path:path}")
async def serve_spa(full_path: str):
    if full_path.startswith("api/") or full_path.startswith("webhook/"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    if _static_path.is_dir():
        candidate = (_static_path / full_path).resolve()
        if full_path and candidate.is_file() and _static_path in candidate.parents:
            return FileResponse(candidate)
        index_file = _static_path / "index.html"
        if index_file.is_file():
            return FileResponse(
                index_file,
                headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
            )

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Frontend build not found. Run `npm run build` inside frontend/.",
    )
