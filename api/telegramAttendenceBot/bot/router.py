from fastapi import APIRouter, Depends, HTTPException, Request, Header
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from datetime import timedelta, timezone
import re

from worker.task import pushbullet_notification
from core.config import settings
from service.telegramAttendenceBot import bot_services, academic_services
from utils import util
from db.session import get_telegramAttendenceBot_db
from db.models.telegramAttendenceBot.base import (
    TelegramAttendanceUser,
    Request as AttendanceRequest,
    RequestStatus,
)

bot_router = APIRouter()

BOT_TOKEN = settings.TELEGRAM_BOT_TOKEN
TELEGRAM_API = f"https://api.telegram.org/bot{BOT_TOKEN}"

def validate_roll_number(value):
    if not isinstance(value, str):
        return False
    value = value.strip()
    return re.fullmatch(r"[0-9]{2}[A-Za-z]+[0-9]{3}", value) is not None

async def send_question(chat_id: int, option: str, question: str):

    question = (
        f"{question}.\n"
        f"\u2063[OPTION:{option}]\u2063"
    )

    await bot_services.telegram_request(
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": question,
            "reply_markup": {
                "force_reply": True
            }
        }
    )

def extract_option(message: dict):

    reply = message.get("reply_to_message")

    if not reply:
        return None

    reply_text = reply.get("text", "")

    match = re.search(
        r"\[OPTION:(CURRENT_ATTENDANCE|CYCLE_TEST_MARKS|SEMESTER_MARKS|MOBILE_NUMBER|ADDRESS|ADD_EMAIL)\]",
        reply_text
    )

    return match.group(1) if match else None


option_text = ("📑Get Detail Of Any Student\n\n"
                "✅Chose From Below Options ⬇️"
                )


def utc_to_ist(value):
    if value is None:
        return "Not available"

    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)

    ist_value = value + timedelta(hours=5, minutes=30)
    return ist_value.strftime("%d %b %Y, %I:%M %p IST")


def is_user_present(db: Session, user_id: int) -> bool:
    user = db.query(TelegramAttendanceUser).filter(
        TelegramAttendanceUser.chat_or_user_id == user_id
    ).one_or_none()
    return user is not None


@bot_router.post("/webhook")
async def bot_webhook(
                    requests: Request,
                    db: Session = Depends(get_telegramAttendenceBot_db),
                    secret_token: str | None = Header(
                                default=None,
                                alias="X-Telegram-Bot-Api-Secret-Token"
    )):
    try:
        if secret_token != settings.TELEGRAM_WEBHOOK_SECRET:
            raise HTTPException(status_code=403, detail="Forbidden")
        
        data = await requests.json()

        request = await bot_services.identify_update(data)

        if request["type"] != "unknown":
            chat_id = request["chat_id"]
            user_id = request["user_id"]
            user_name = request["user_name"]

            user_exists = is_user_present(db, user_id)

            if user_exists == False:
                new_user = TelegramAttendanceUser(
                    chat_or_user_id = user_id,
                    user_name = user_name,
                    created_at = util.get_now_utc()
                )
                db.add(new_user)
                await pushbullet_notification("New User", f"New user huree 🍹")

        if request["type"] == "callback":
            match request["callback_data"]:
                case "CURRENT_ATTENDANCE":
                    await send_question(chat_id, "CURRENT_ATTENDANCE", "✅Type The Roll Number✅")

                case "CYCLE_TEST_MARKS":
                    active_request = await academic_services.get_active_request(db, user_id)
                    if active_request is not None:
                        await bot_services.send_text(
                            chat_id,
                            "⚠️ <b>Please wait</b>\n"
                            "━━━━━━━━━━━━━━━━━━\n"
                            "You already have an active request.\n"
                            "Please wait until it is completed.",
                        )
                        return True
                    await send_question(chat_id, "CYCLE_TEST_MARKS", "✅Type The Roll Number✅")

                case "SEMESTER_MARKS":
                    active_request = await academic_services.get_active_request(db, user_id)
                    if active_request is not None:
                        await bot_services.send_text(
                            chat_id,
                            "⚠️ <b>Please wait</b>\n"
                            "━━━━━━━━━━━━━━━━━━\n"
                            "You already have an active request.\n"
                            "Please wait until it is completed.",
                        )
                        return True
                    await send_question(chat_id, "SEMESTER_MARKS", "✅Type The Roll Number✅")

                case "MOBILE_NUMBER":
                    active_request = await academic_services.get_active_request(db, user_id)
                    if active_request is not None:
                        await bot_services.send_text(
                            chat_id,
                            "⚠️ <b>Please wait</b>\n"
                            "━━━━━━━━━━━━━━━━━━\n"
                            "You already have an active request.\n"
                            "Please wait until it is completed.",
                        )
                        return True
                    await send_question(chat_id, "MOBILE_NUMBER", "✅Type Your Mobile Number✅")

                case "ADDRESS":
                    active_request = await academic_services.get_active_request(db, user_id)
                    if active_request is not None:
                        await bot_services.send_text(
                            chat_id,
                            "⚠️ <b>Please wait</b>\n"
                            "━━━━━━━━━━━━━━━━━━\n"
                            "You already have an active request.\n"
                            "Please wait until it is completed.",
                        )
                        return True
                    await send_question(chat_id, "ADDRESS", "✅Type Your Address✅")

                case "ADD_EMAIL":
                    email = await academic_services.get_user_email(db, user_id)
                    if email:
                        await bot_services.send_text(
                            chat_id,
                            f"⚠️ Email is already added: <b>{email}</b>",
                        )
                        return True
                    await send_question(chat_id, "ADD_EMAIL", "📧 Type Your Email Address")

                case "REQUEST_STATUS":
                    user = db.query(TelegramAttendanceUser).filter(
                        TelegramAttendanceUser.chat_or_user_id == user_id
                    ).one_or_none()

                    if user is None:
                        await bot_services.send_text(
                            chat_id,
                            "❌ Student account not found. Please start the bot again.",
                        )
                        return True

                    cutoff = util.get_now_utc() - timedelta(days=2)

                    pending_requests = db.query(AttendanceRequest).filter(
                        AttendanceRequest.user_id == user.id,
                        AttendanceRequest.status == RequestStatus.PENDING,
                    ).order_by(AttendanceRequest.created_at.desc()).all()

                    recent_finished_requests = db.query(AttendanceRequest).filter(
                        AttendanceRequest.user_id == user.id,
                        AttendanceRequest.status.in_([
                            RequestStatus.COMPLETED,
                            RequestStatus.REJECTED,
                        ]),
                        AttendanceRequest.updated_at.is_not(None),
                        AttendanceRequest.updated_at >= cutoff,
                    ).order_by(AttendanceRequest.updated_at.desc()).all()

                    old_finished_requests = db.query(AttendanceRequest).filter(
                        AttendanceRequest.user_id == user.id,
                        AttendanceRequest.status.in_([
                            RequestStatus.COMPLETED,
                            RequestStatus.REJECTED,
                        ]),
                        AttendanceRequest.updated_at.is_not(None),
                        AttendanceRequest.updated_at < cutoff,
                        AttendanceRequest.result.is_not(None),
                    ).all()

                    for old_request in old_finished_requests:
                        old_request.result = None

                    if not pending_requests and not recent_finished_requests:
                        await bot_services.send_text(
                            chat_id,
                            "📭 <b>No requests found</b>\n"
                            "━━━━━━━━━━━━━━━━━━\n"
                            "You have no active or recent request history.",
                        )
                        db.commit()
                        return True

                    lines = [
                        "📋 <b>Request Status</b>",
                        "━━━━━━━━━━━━━━━━━━",
                    ]

                    for item in pending_requests:
                        lines.extend([
                            f"⏳ <b>{item.request_type.value}</b>",
                            f"🎓 Roll / Value: {item.requested_roll}",
                            "Status: PENDING",
                            f"Created: {utc_to_ist(item.created_at)}",
                            "",
                        ])

                    for item in recent_finished_requests:
                        if item.status == RequestStatus.COMPLETED:
                            status_icon = "✅"
                        else:
                            status_icon = "❌"

                        lines.extend([
                            f"{status_icon} <b>{item.request_type.value}</b>",
                            f"🎓 Roll / Value: {item.requested_roll}",
                            f"Status: {item.status.value}",
                            f"Result: {item.result or 'Not available'}",
                            f"Updated: {utc_to_ist(item.updated_at)}",
                            "",
                        ])

                    lines.append("━━━━━━━━━━━━━━━━━━")
                    await bot_services.send_text(chat_id, "\n".join(lines))
                    db.commit()
                    return True
                case _:
                    pass


        if request["type"] == "message":
            user_message = request["user_message"]
            if isinstance(user_message, str) and user_message.lower() in ["/start", "start", "/menu", "menu"]:
                _ = await bot_services.send_options(chat_id, option_text)
                return True

            option = extract_option(request["message"])

            if option: # reply of a message
                match option:
                    case "CURRENT_ATTENDANCE":

                        is_valid_roll = validate_roll_number(request["user_message"])
                        if not is_valid_roll:
                            await bot_services.send_text(chat_id, "❌Invalid Roll Number❌")
                            return True

                        res, status_code = await academic_services.get_attendance(request["user_message"])
                        if res["success"] != True and status_code == 404:
                            await bot_services.send_text(
                                chat_id,
                                "❌ <b>No student found</b> for this roll number.\n\n"
                                "Please check the roll number and try again.",
                            )
                            return True

                        if res["success"] != True and status_code >= 500:
                            await bot_services.send_text(chat_id, "❌Some Issue In server Try After Some Time❌")
                            return True

                        if res["success"] != True:
                            await bot_services.send_text(chat_id, "❌Some Issue Occure Try After Some Time❌")
                            return True

                        attendance_icon = "✅" if res["status"] == "safe" else "⚠️"
                        attendance_report = (
                            "📊 <b>Attendance Report</b>\n"
                            "━━━━━━━━━━━━━━━━━━\n"
                            f"🎓 <b>Roll Number:</b> {res['roll_number']}\n"
                            f"{attendance_icon} <b>Attendance:</b> {res['percentage']}%\n"
                            "━━━━━━━━━━━━━━━━━━\n"
                            "Type <b>menu</b> to view options."
                        )
                        await bot_services.send_text(chat_id, attendance_report)
                        await pushbullet_notification("New attendence request", f"request for : {request["user_message"]}")
                        return True

                    case "CYCLE_TEST_MARKS":
                        res = await academic_services.cycle_test_mark(
                            db,
                            user_id,
                            request["user_message"],
                        )
                        await bot_services.send_text(chat_id, res["message"])
                        db.commit()
                        await pushbullet_notification("New request", f"request Type: CYCLE_TEST_MARKS")
                        return True
                    
                    case "SEMESTER_MARKS":
                        res = await academic_services.semester_mark(
                            db,
                            user_id,
                            request["user_message"],
                        )
                        await bot_services.send_text(chat_id, res["message"])
                        db.commit()
                        await pushbullet_notification("New request", f"request Type: SEMESTER_MARKS")
                        return True
                    
                    case "MOBILE_NUMBER":
                        res = await academic_services.mobile_number(
                            db,
                            user_id,
                            request["user_message"],
                        )
                        await bot_services.send_text(chat_id, res["message"])
                        db.commit()
                        await pushbullet_notification("New request", f"request Type: MOBILE_NUMBER")
                        return True
                    
                    case "ADDRESS":
                        res = await academic_services.address(
                            db,
                            user_id,
                            request["user_message"],
                        )
                        await bot_services.send_text(chat_id, res["message"])
                        db.commit()
                        await pushbullet_notification("New request", f"request Type: ADDRESS")
                        return True
                    
                    case "ADD_EMAIL":
                        res = await academic_services.add_user_email(
                            db,
                            user_id,
                            request["user_message"],
                        )
                        await bot_services.send_text(chat_id, res["message"])
                        if res["success"]:
                            db.commit()
                        return True
                    case _:
                        pass

            else: # new messsage
                _ = await bot_services.send_options(chat_id, option_text)

        db.commit()
    except HTTPException as httpe:
        print(f"ERROR = {str(httpe)}")
        raise httpe
    except Exception as e:
        print(f"ERROR = {str(e)}")
        return JSONResponse(
            status_code=200,
            content={
                "success": True,
                "message": "verify sucess",
                "data": None,
                "error": None
            }
        )

