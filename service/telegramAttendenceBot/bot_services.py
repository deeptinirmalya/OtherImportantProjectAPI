from core.config import settings
import httpx
import asyncio


BOT_TOKEN = settings.TELEGRAM_BOT_TOKEN
TELEGRAM_API = f"https://api.telegram.org/bot{BOT_TOKEN}"



async def identify_update(update: dict):
    if "callback_query" in update:

        callback = update["callback_query"]
        chat_id = callback["message"]["chat"]["id"]
        user_id = callback["from"]["id"]
        user_name = callback["from"].get("username") if  callback["from"].get("username") != None else callback["from"].get("first_name")
        callback_id = callback["id"]
        callback_data = callback.get("data")

        return {
            "type": "callback",
            "chat_id": chat_id,
            "user_id": user_id,
            "user_name": user_name,
            "callback_id": callback_id,
            "callback_data": callback_data,
            "message": None,
            "user_message":None
        }

    elif "message" in update:

        message = update["message"]
        chat_id = message["chat"]["id"]
        user_id = message["from"]["id"]
        user_name = message["from"].get("username") if message["from"].get("username") != None else message["from"].get("first_name")
        user_message = message.get("text")

        # Extract option ID from replied bot question
        # option_id = extract_option(message)

        return {
            "type": "message",
            "chat_id": chat_id,
            "user_id": user_id,
            "user_name": user_name,
            "callback_id": None,
            "message": message,
            "user_message": user_message
        }


    return {
        "type": "unknown",
        "chat_id": None,
        "user_id": None,
        "user_name": None,
        "first_name": None,
        "last_name": None,
        "callback_id": None,
        "callback_data": None,
        "message": None,
    }




async def telegram_request(method: str, payload: dict):

    async with httpx.AsyncClient(timeout=20) as client:

        response = await client.post(
            f"{TELEGRAM_API}/{method}",
            json=payload
        )

        response.raise_for_status()

        result = response.json()

        if not result.get("ok"):
            raise Exception(result.get("description", "Telegram API error"))

        return result["result"]






async def send_options(chat_id: int, text: str):

    keyboard = {
        "inline_keyboard": [
            [
                {
                    "text": "📃 CURRENT ATTENDANCE %",
                    "callback_data": "CURRENT_ATTENDANCE"
                }
            ],
            [
                {
                    "text": "📑 CYCLE TEST MARKS",
                    "callback_data": "CYCLE_TEST_MARKS"
                }
            ],
            [
                {
                    "text": "📊 SEMESTER MARKS",
                    "callback_data": "SEMESTER_MARKS"
                }
            ],
            [
                {
                    "text": "📱 MOBILE NUMBER",
                    "callback_data": "MOBILE_NUMBER"
                }
            ],
            [
                {
                    "text": "📍 ADDRESS",
                    "callback_data": "ADDRESS"
                }
            ],
            [
                {
                    "text": "🔖 ADD EMAIL FOR NOTIFICATIONS",
                    "callback_data": "ADD_EMAIL"
                }
            ],
            [
                {
                    "text": "🏃‍♂️ SEE STATUS OF REQUESTS",
                    "callback_data": "REQUEST_STATUS"
                }
            ]
        ]
    }

    return await telegram_request(
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": text,
            "reply_markup": keyboard
        }
    )



async def animation(chat_id: int, type):
    return await telegram_request(
        "sendChatAction",
        {
            "chat_id": chat_id,
            "action": type
        }
    )


async def remove_callbacks(chat_id: int, message_id: int):
    return await telegram_request(
        "editMessageReplyMarkup",
        {
            "chat_id": chat_id,
            "message_id": message_id,
            "reply_markup": {
                "inline_keyboard": []
            }
        }
    )

async def answer_callback(callback_id: str, text: str = None):
    payload = {
        "callback_query_id": callback_id
    }

    if text:
        payload["text"] = text

    return await telegram_request(
        "answerCallbackQuery",
        payload
    )


async def send_text(chat_id: int, text: str):

    return await telegram_request(
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML"
        }
    )


async def send_to_multiple(chat_ids: list[int], text: str):
    tasks = [
        send_text(chat_id, text)
        for chat_id in chat_ids
    ]

    return await asyncio.gather(*tasks, return_exceptions=True)