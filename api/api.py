from fastapi import APIRouter
from api.telegramAttendenceBot.routers import telegram_attendence_bot_router

api_router = APIRouter()

api_router.include_router(telegram_attendence_bot_router)
