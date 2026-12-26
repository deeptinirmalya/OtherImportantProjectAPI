import math
import httpx
from core.config import settings
from utils import util
from worker.task import pushbullet_notification

from db.models.telegramAttendenceBot.base import (
    TelegramAttendanceUser,
    Request,
    RequestType,
    RequestStatus,
)

def calculate_attendance_metrics(attendance_list):
    total_attended = 0
    total_conducted = 0
    
    for day in attendance_list:
        if "Total" in day:
            att, cond = map(int, day["Total"].split('/'))
            total_attended += att
            total_conducted += cond
        
    if total_conducted == 0:
        return 0.0, "No classes conducted yet.", 0, "neutral"
        
    current_pct = (total_attended / total_conducted) * 100
    
    if current_pct < 80.0:
        needed = math.ceil((0.80 * total_conducted - total_attended) / 0.20)
        needed = max(0, needed) 
        message = f"{needed} consecutive classes to reach the 80% Attendance."
        action_value = needed
        status = "shortage"
    else:
        can_bunk = math.floor((total_attended / 0.80) - total_conducted)
        can_bunk = max(0, can_bunk)
        message = f"You can safely bunk {can_bunk} classes."
        action_value = can_bunk
        status = "safe"

    return round(current_pct, 2), message, action_value, status




async def get_attendance(roll_number: str):
    if not isinstance(roll_number, str) or not roll_number.strip():
        return {"success": False,
                "status_code": 400,
                "detail": "Roll number is required."}, 400

    roll_number = roll_number.strip().upper()
    erp_url = f"{settings.ERP_URL}{roll_number}"

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(erp_url)

        if response.status_code != 200:
            _ = util.send_pushbullet("error from attendence bot",f"Failed to fetch data from ERP server.\n\n status code:-{response.status_code}")
            return {
                "success": False,
                "detail": "Failed to fetch data from ERP server."
            }, response.status_code

        try:
            erp_data = response.json()
        except ValueError as ve:
            _ = util.send_pushbullet("error from attendence bot",f"ERP server returned invalid data.\n\n status code:-{response.status_code} \n\n error:- {ve}")
            return {"success": False,
                    "status_code": 502,
                    "detail": "ERP server returned invalid data."}, 502

        attendance_list = erp_data.get("dataAttendance", [])
        if not attendance_list:
            _ = util.send_pushbullet("error from attendence bot",f"No attendance logs discovered for this roll number. {roll_number}")
            return {
                "success": False,
                "status_code": 404,
                "detail": "No attendance logs discovered for this roll number."
            }, 404

        percentage, message, action_value, status = calculate_attendance_metrics(
            attendance_list
        )
        return {
            "success": True,
            "roll_number": roll_number,
            "percentage": percentage,
            "message": message,
            "action_value": action_value,
            "status": status,
        }, 200
    except httpx.RequestError as exc:
        print(exc)
        _ = util.send_pushbullet("error from attendence bot",f"ERP server returned invalid data.\n\n status code:-{response.status_code} \n\n error:- {exc}")
        return {"success": False,"status_code": 503,"detail": "Internal server unreachable."}, 503


async def _create_request(db, chat_or_user_id, request_type, requested_value):
    if not isinstance(requested_value, str) or not requested_value.strip():
        return {
            "success": False,
            "status_code": 400,
            "message": "Please provide a valid value."
        }

    requested_value = requested_value.strip()

    user = db.query(TelegramAttendanceUser).filter(
        TelegramAttendanceUser.chat_or_user_id == chat_or_user_id
    ).one_or_none()

    if user is None:
        return {
            "success": False,
            "status_code": 404,
            "message": "Student account not found. Please start the bot again."
        }

    pending_request = db.query(Request).filter(
        Request.user_id == user.id,
        Request.request_type == request_type,
        Request.status == RequestStatus.PENDING,
    ).first()

    if pending_request is not None:
        labels = {
            RequestType.CYCLE_TEST: "cycle test",
            RequestType.SEMESTER: "semester",
            RequestType.MOBILE_NUMBER: "mobile number",
            RequestType.ADDRESS: "address",
        }
        return {
            "success": False,
            "status_code": 409,
            "message":("<b>⚠️ Wait ⚠️</b>\n"
                    "━━━━━━━━━━━━━━━━━━\n"
                    f"wait untill your {labels[request_type].lower()} request is completed\n"
                    "━━━━━━━━━━━━━━━━━━\n"
                    "⚠️ Add eamil to get notify") ,
        }

    request = Request(
        user_id=user.id,
        request_type=request_type,
        status=RequestStatus.PENDING,
        requested_roll=requested_value,
        created_at=util.get_now_utc(),
        updated_at=None,
    )
    db.add(request)
    db.flush()

    labels = {
        RequestType.CYCLE_TEST: "Cycle test",
        RequestType.SEMESTER: "Semester",
        RequestType.MOBILE_NUMBER: "Mobile number",
        RequestType.ADDRESS: "Address",
    }
    await pushbullet_notification("New request", f"request Type: {labels[request_type].lower()}")
    return {
        "success": True,
        "status_code": 201,
        "message": ("<b>✅ Success ✅</b>\n"
                    "━━━━━━━━━━━━━━━━━━\n"
                    f"Your {labels[request_type].lower()} request was submitted successfully.\n"
                    "━━━━━━━━━━━━━━━━━━\n"
                    "⚠️ It Will Take 2-3 hour"
                    " Add eamil to get notify "
                    ),
        "request_id": request.id,
    }


async def cycle_test_mark(db, chat_or_user_id, roll_number):
    return await _create_request(
        db,
        chat_or_user_id,
        RequestType.CYCLE_TEST,
        roll_number,
    )


async def semester_mark(db, chat_or_user_id, roll_number):
    return await _create_request(
        db,
        chat_or_user_id,
        RequestType.SEMESTER,
        roll_number,
    )


# async def semester_mark(db, chat_or_user_id, roll_number):
#     return await semister_mark(db, chat_or_user_id, roll_number)




async def mobile_number(db, chat_or_user_id, roll_number):
    return await _create_request(
        db,
        chat_or_user_id,
        RequestType.MOBILE_NUMBER,
        roll_number,
    )


async def address(db, chat_or_user_id, roll_number):
    return await _create_request(
        db,
        chat_or_user_id,
        RequestType.ADDRESS,
        roll_number,
    )


async def get_active_request(db, chat_or_user_id):
    user = db.query(TelegramAttendanceUser).filter(
        TelegramAttendanceUser.chat_or_user_id == chat_or_user_id
    ).one_or_none()

    if user is None:
        return None

    return db.query(Request).filter(
        Request.user_id == user.id,
        Request.status == RequestStatus.PENDING,
    ).order_by(Request.created_at.desc()).first()


async def get_user_email(db, chat_or_user_id):
    user = db.query(TelegramAttendanceUser).filter(
        TelegramAttendanceUser.chat_or_user_id == chat_or_user_id
    ).one_or_none()

    if user is None:
        return None

    return user.email


async def add_user_email(db, chat_or_user_id, email):
    if not isinstance(email, str) or not email.strip():
        return {
            "success": False,
            "message": "❌ Please enter a valid email address.",
        }

    email = email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        return {
            "success": False,
            "message": "❌ Please enter a valid email address.",
        }

    user = db.query(TelegramAttendanceUser).filter(
        TelegramAttendanceUser.chat_or_user_id == chat_or_user_id
    ).one_or_none()

    if user is None:
        return {
            "success": False,
            "message": "Student account not found. Please start the bot again.",
        }

    if user.email:
        return {
            "success": False,
            "message": f"⚠️ Email is already added: <b>{user.email}</b>",
        }

    user.email = email
    db.flush()

    return {
        "success": True,
        "message": f"✅ Email added successfully: <b>{email}</b>",
    }
        