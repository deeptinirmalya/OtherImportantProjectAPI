from datetime import timezone, datetime
import httpx
import hashlib
from core.config import settings
from pushbullet import Pushbullet
from worker.task import deliver_mail

from sqlalchemy import select

from db.models.telegramAttendenceBot.base import TelegramAttendanceUser

BOT_TOKEN = settings.TELEGRAM_BOT_TOKEN
TELEGRAM_API = f"https://api.telegram.org/bot{BOT_TOKEN}"

def get_now_utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)

def get_now_utc_formated() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def ensure_aware(dt):
    if dt and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def generate_fingerprint(ip: str, user_agent: str) -> str:
    data = f"{ip}|{user_agent}"
    return hashlib.sha256(data.encode()).hexdigest()

def send_telegram_message(chat_id: int, message: str):

    response = httpx.post(
        f"{TELEGRAM_API}/sendMessage",
        json={
            "chat_id": chat_id,
            "text": message
        },
        timeout=15
    )

    response.raise_for_status()

    return response.json()



ACCESS_TOKEN = settings.PUSHBULLET_AUTH_KEY
pb = Pushbullet(ACCESS_TOKEN)
def send_pushbullet(title, message):
    push = pb.push_note(title, message)
    return push

async def notify_user(db, user_id, subject, msg):
    # user_email = db.execute(
    #     select(TelegramAttendanceUser.email).where(
    #         TelegramAttendanceUser.id == user_id
    #     )
    # ).scalar_one_or_none()

    # if not user_email:
    #     return True

    # await deliver_mail("😇BUDDY", subject, msg, [user_email])
    return True
