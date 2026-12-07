from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from app.bot.handlers import router as bot_router
from app.config import get_settings

_bot: Bot | None = None
_dp: Dispatcher | None = None


def get_bot() -> Bot | None:
    global _bot
    settings = get_settings()
    if not settings.bot_token:
        return None
    if _bot is None:
        _bot = Bot(
            token=settings.bot_token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
    return _bot


def get_dispatcher() -> Dispatcher:
    global _dp
    if _dp is None:
        _dp = Dispatcher()
        _dp.include_router(bot_router)
    return _dp
