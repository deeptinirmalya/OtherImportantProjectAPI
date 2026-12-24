from fastapi import APIRouter

from api.telegramAttendenceBot.admin.router import auth_router
from api.telegramAttendenceBot.bot.router import bot_router


telegram_attendence_bot_router = APIRouter(
    prefix="/telegram-attendence-bot",
)

telegram_attendence_bot_router.include_router(auth_router, prefix="/admin")
telegram_attendence_bot_router.include_router(bot_router, prefix="/bot")