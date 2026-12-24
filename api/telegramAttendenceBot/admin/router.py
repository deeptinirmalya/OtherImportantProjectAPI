from fastapi import APIRouter, HTTPException, Request, Depends, Query
from security.telegramAttendenceBot.auth import get_client_info, create_access_token, token_required
from .schema import AnswerRequestSchema, AnswerStatus, LoginSchema
from core.config import settings
import utils.util as util
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import update
from db.session import get_telegramAttendenceBot_db
from db.models.telegramAttendenceBot.base import (
    TelegramAttendanceUser,
    Request as UserRequest,
    RequestType,
    RequestStatus,
)
import uuid
import json
import html
import secrets
from service.telegramAttendenceBot import bot_services
auth_router = APIRouter()

ACCESS_TOKEN_COOKIE_CONFIG = {
    "httponly": True,
    "secure": True,
    "samesite": "none",
    "path": "/",
}

CSRF_TOKEN_COOKIE_CONFIG = {
    "httponly": False,
    "secure": True,
    "samesite": "none",
    "path": "/",
}

@auth_router.get("/verify")
def verify(user_data: dict = Depends(token_required(allowed_roles=["admin"]))):
    return JSONResponse(
        status_code=200,
        content={
            "success": True,
            "message": "verify sucess",
            "data": None,
            "error": None
        }
    )

@auth_router.post("/login")
async def login(
    request: Request,
    data: LoginSchema
):
    try:
        if data.username != settings.USER_NAME or data.password != settings.PASSWORD:
            raise HTTPException(status_code=403, detail="invalid Cradential")
        
        random_uuid = str(uuid.uuid4())
        if data.remember_me == True:
            minute = settings.ACCESS_TOKEN_EXPIRE_MINUTES_LONG
            exp_time = settings.ACCESS_TOKEN_EXPIRE_MLSECOND_LONG
        else:
            minute = settings.ACCESS_TOKEN_EXPIRE_MINUTES_SHORT
            exp_time = settings.ACCESS_TOKEN_EXPIRE_MLSECOND_SHORT

        client_info =  await get_client_info(request)
        fingerprint = util.generate_fingerprint(client_info["ip"], client_info["user_agent"])
        
        token = create_access_token(1, "admin", "active", random_uuid, minute, fingerprint)

        csrf_token = secrets.token_urlsafe(32)
        response = JSONResponse(
            status_code=200,
            content={
                "success": True,
                "message": "Login success full",
                "data":{
                    "role": "admin",
                    "csrf_token": csrf_token,
                    },
                "error": None   
            }
        )
        max_age = minute * 60
        response.set_cookie(
            key="access_token",
            value=token,
            max_age=max_age,
            **ACCESS_TOKEN_COOKIE_CONFIG,
        )
        response.set_cookie(
            key="csrf_token",
            value=csrf_token,
            max_age=max_age,
            **CSRF_TOKEN_COOKIE_CONFIG,
        )
        return response
    except HTTPException as http:
        raise http
    except Exception as e:
        print(e)
        raise HTTPException(status_code=500, detail="Internal Server Error")


@auth_router.get("/requests")
def view_requests(
    request_type: RequestType = Query(..., description="Request type"),
    status: RequestStatus = Query(..., description="Request status"),
    db: Session = Depends(get_telegramAttendenceBot_db),
    user_data: dict = Depends(token_required(allowed_roles=["admin"])),
):
    try:
        rows = (
            db.query(UserRequest, TelegramAttendanceUser)
            .join(
                TelegramAttendanceUser,
                TelegramAttendanceUser.id == UserRequest.user_id,
            )
            .filter(
                UserRequest.request_type == request_type,
                UserRequest.status == status,
            )
            .order_by(UserRequest.created_at.desc())
            .all()
        )

        data = [
            {
                "request_id": attendance_request.id,
                "chat_or_user_id": user.chat_or_user_id,
                "request_type": attendance_request.request_type.value,
                "status": attendance_request.status.value,
                "requested_roll": attendance_request.requested_roll,
                "result": attendance_request.result,
                "created_at": attendance_request.created_at.isoformat()
                if attendance_request.created_at
                else None,
                "updated_at": attendance_request.updated_at.isoformat()
                if attendance_request.updated_at
                else None,
            }
            for attendance_request, user in rows
        ]

        return JSONResponse(
            status_code=200,
            content={
                "success": True,
                "message": "Requests fetched successfully",
                "data": data,
                "error": None,
            },
        )
    except HTTPException as httpe:
        raise httpe
    except Exception as e:
        raise HTTPException(status_code=500, detail="internal server error")



@auth_router.post("/requests/answer")
async def answer_request(
    answer: AnswerRequestSchema,
    db: Session = Depends(get_telegramAttendenceBot_db),
    _: dict = Depends(token_required(allowed_roles=["admin"])),
):
    try:

        user = db.query(TelegramAttendanceUser).filter(
            (
                (TelegramAttendanceUser.chat_or_user_id == answer.chat_or_user_id)
            )
        ).one_or_none()

        if user is None:
            raise HTTPException(status_code=404, detail="Student not found")

        request_data = (
            db.query(UserRequest)
            .where(
                UserRequest.id == answer.request_id,
            )
        ).one_or_none()

        if request_data is None:
            raise HTTPException(status_code=404, detail="Request not found")

        if request_data.user_id != user.id:
            raise HTTPException(
                status_code=409,
                detail="Not a valid request",
            )
        footer1 = (
                    "\n💡 Type <b>menu</b> to view other options.\n"
                    "📧 Add your email to receive notifications."
                )
        footer2 = ("\n💡 Type <b>menu</b> to view other options.\n")

        if answer.status == AnswerStatus.REJECTED:
            db.execute(
                    update(UserRequest)
                    .where(UserRequest.id == answer.request_id)
                    .values(
                        status = RequestStatus.REJECTED,
                        result = answer.failure_msg,
                        updated_at = util.get_now_utc()
                    )
                )
            db.commit()
            msg = (
                "❌ <b>Request Rejected</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"📋 <b>Request Type:</b> {request_data.request_type}\n"
                f"📋 <b>Requested Roll No:</b> {request_data.requested_roll}\n\n"
                f"📝 <b>Reason:</b> {answer.failure_msg}\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "Type <b>menu</b> to view other options."
            )

            await bot_services.send_text(user.chat_or_user_id, msg)
            await util.notify_user(db, user.id, "💥Requested data Result Is Here", "<h3>Open the <strong>Helping Buddy</strong> bot to see the result</h3>")

            return JSONResponse(
                status_code=200,
                content={
                    "success": True,
                    "message": "update success full",
                    "data": None,
                    "error": None
                }
            )


        elif answer.status == AnswerStatus.COMPLETED:
            if request_data.request_type == RequestType.CYCLE_TEST:
                db.execute(
                    update(UserRequest)
                    .where(UserRequest.id == answer.request_id)
                    .values(
                        status = RequestStatus.COMPLETED,
                        result = json.dumps(answer.data or [], ensure_ascii=False),
                        updated_at = util.get_now_utc()
                    )
                )
                db.commit()

                msg = (
                        "📊 <b>✅ Request Completed</b>\n"
                        "━━━━━━━━━━━━━━━━━━\n"
                        f"📋 <b>Type:</b> CYCLE TEST\n"
                        f"🆔 <b>request Roll:</b> {request_data.requested_roll}\n"
                        "━━━━━━━━━━━━━━━━━━\n"
                    )

                for item in answer.data or []:
                        msg += (
                            f"📚 <b>Semester:</b> {item.get('semister_no', '-')}\n"
                            f"📝 <b>Cycle Test:</b> {item.get('cycle_test_no', '-')}\n"
                            f"🎯 <b>Mark:</b> {item.get('mark', '-')}\n"
                            "   ━━━━━━━━━━━━━━  \n"
                        )

                msg += footer1 if user.email is None else footer2

                await bot_services.send_text(user.chat_or_user_id, "<h3>Open the <strong>Helping Buddy</strong> bot to see the result</h3>")
                await util.notify_user(db, user.id, "💥Requested data Result Is Here", msg)
                
                return JSONResponse(
                    status_code=200,
                    content={
                        "success": True,
                        "message": "update success full",
                        "data": None,
                        "error": None
                    }
                )
            
            if request_data.request_type == RequestType.SEMESTER:
                db.execute(
                    update(UserRequest)
                    .where(UserRequest.id == answer.request_id)
                    .values(
                        status = RequestStatus.COMPLETED,
                        result = json.dumps(answer.data or [], ensure_ascii=False),
                        updated_at = util.get_now_utc()
                    )
                )
                db.commit()

                msg = (
                        "📊 <b>✅ Request Completed</b>\n"
                        "━━━━━━━━━━━━━━━━━━\n"
                        f"📋 <b>Type:</b> SEMESTER\n"
                        f"🆔 <b>requested Roll:</b> {request_data.requested_roll}\n"
                        "━━━━━━━━━━━━━━━━━━\n"
                    )

                for item in answer.data or []:
                        msg += (
                            f"📚 <b>Semester:</b> {item.get('semister_no', '-')}\n"
                            f"📝 <b>SGPA :</b> {item.get('sgpa', '-')}\n"
                            "   ━━━━━━━━━━━━━━  \n"
                        )

                msg += footer1 if user.email is None else footer2

                await bot_services.send_text(user.chat_or_user_id, msg)
                await util.notify_user(db, user.id, "💥Requested data Result Is Here", "<h3>Open the <strong>Helping Buddy</strong> bot to see the result</h3>")

                return JSONResponse(
                    status_code=200,
                    content={
                        "success": True,
                        "message": "update success full",
                        "data": None,
                        "error": None
                    }
                )

            if request_data.request_type == RequestType.MOBILE_NUMBER:
                db.execute(
                    update(UserRequest)
                    .where(UserRequest.id == answer.request_id)
                    .values(
                        status = RequestStatus.COMPLETED,
                        result = answer.description.strip(),
                        updated_at = util.get_now_utc()
                    )
                )
                db.commit()
                msg = (
                        "📊 <b>✅ Request Completed</b>\n"
                        "━━━━━━━━━━━━━━━━━━\n"
                        f"📋 <b>Type:</b> MOBILE NUMBER\n"
                        f"🆔 <b>request Roll:</b> {request_data.requested_roll}\n"
                        "━━━━━━━━━━━━━━━━━━\n",
                        f"<b>Mobile no:</b> {answer.description.strip()}"
                        "━━━━━━━━━━━━━━━━━━\n",
                    )
                msg = "".join(msg)
                msg += footer1 if user.email is None else footer2

                await bot_services.send_text(user.chat_or_user_id, msg)
                await util.notify_user(db, user.id, "💥Requested data Result Is Here", "<h3>Open the <strong>Helping Buddy</strong> bot to see the result</h3>")

                return JSONResponse(
                    status_code=200,
                    content={
                        "success": True,
                        "message": "update success full",
                        "data": None,
                        "error": None
                    }
                )
            if request_data.request_type == RequestType.ADDRESS:
                db.execute(
                    update(UserRequest)
                    .where(UserRequest.id == answer.request_id)
                    .values(
                        status = RequestStatus.COMPLETED,
                        result = answer.description.strip(),
                        updated_at = util.get_now_utc()
                    )
                )
                db.commit()
                msg = (
                        "📊 <b>✅ Request Completed</b>\n"
                        "━━━━━━━━━━━━━━━━━━\n"
                        f"📋 <b>Type:</b> ADDRESS\n"
                        f"🆔 <b>request Roll:</b> {request_data.requested_roll}\n"
                        "━━━━━━━━━━━━━━━━━━\n",
                        f"<b>DATA:</b> ⬇️\n"
                        f"{answer.description.strip()}"
                        "━━━━━━━━━━━━━━━━━━\n",
                    )
                msg = "".join(msg)
                msg += footer1 if user.email is None else footer2

                await bot_services.send_text(user.chat_or_user_id, msg)
                await util.notify_user(db, user.id, "💥Requested data Result Is Here", "<h3>Open the <strong>Helping Buddy</strong> bot to see the result</h3>")

                return JSONResponse(
                    status_code=200,
                    content={
                        "success": True,
                        "message": "update success full",
                        "data": None,
                        "error": None
                    }
                )

        else:
            raise HTTPException(status_code=404, detail="Invalid status to update")


        db.commit()
        # await bot_services.send_text(user.chat_or_user_id, message)
    except HTTPException as httpe:
        db.rollback()
        raise httpe
    except Exception as e:
        raise HTTPException(status_code=500, detail="Server is unavilable")
    
        # return JSONResponse(
        #     status_code=200,
        #     content={
        #         "success": True,
        #         "message": f"Request {answer.status.value.lower()} successfully",
        #         "data": {
        #             "request_id": request_data.id,
        #             "user_id": user.chat_or_user_id,
        #             "request_type": request_data.request_type.value,
        #             "status": request_data.status.value,
        #             "result": request_data.result,
        #             "updated_at": request_data.updated_at.isoformat(),
        #         },
        #         "error": None,
        #     },
        # )

