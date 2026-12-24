import secrets
from fastapi import FastAPI
from api.api import api_router

app = FastAPI()


from fastapi import FastAPI, HTTPException, Request, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field
from api.api import api_router
from core.config import settings
from sqlalchemy.orm import Session
from sqlalchemy import text
# from db.session import get_db
from worker.task import delever_mail
# from faker import Faker
import random



# app = FastAPI(
#     title="master API",
#     version="0.1.0",
#     docs_url="/docs",
#     redoc_url="/redoc",
# )
app = FastAPI(
    title="other API",
    version="0.2.0",
    docs_url="/docs" if settings.PYTHON_ENV == "production" else None,
    redoc_url=None,
)




class DeliverMailRequest(BaseModel):
    authority_name: str
    subject: str
    body: str
    receiver_emails: list[str]
    cc_emails: list[str] | None = None
    bcc_emails: list[str] | None = None
    body_type: str = "html"
    priority_level: int = Field(default=5, ge=0, le=10)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS if settings.PYTHON_ENV == "production" else ["http://localhost:5500", "http://localhost:3000", "http://127.0.0.1:5500", "http://127.0.0.1:3000"],
    allow_credentials=True,     
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With", "X-CSRF-Token", "Accept", "X-API-Key"],
)

# 🛡️ Global Exception Handler (Standardized Responses)
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "message": exc.detail,
            "data": None,
            "errors": None
        }
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    error_msg = errors[0].get("msg") if errors else "Validation failed"
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "message": error_msg,
            "data": None,
            "error": "Validation Error"
        }
    )


# Security Headers Middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data: https://fastapi.tiangolo.com; "
        "connect-src 'self' https://cdn.jsdelivr.net;"
    )
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response

app.include_router(api_router, prefix="/api")




    


# @app.api_route("/", methods=["GET", "HEAD"])
# async def root(key: str, db: Session = Depends(get_db)):
#     try:
#         if key != settings.API_ACCESS_KEY:
#             raise HTTPException(status_code=401, detail="Invalid key")

#         db.execute(text("SELECT 1"))

#         return {"status": "ok"}

#     except HTTPException as http:
#         raise http
#     except Exception as e:
#         print(f"\nERROR:- {str(e)}\n")
#         raise HTTPException(status_code=500, detail="Internal Server Error")

@app.api_route("/{key}", methods=["GET", "HEAD"])
async def root(key: str):
    try:
        if key != settings.API_ACCESS_KEY:
            raise HTTPException(status_code=401, detail="Invalid key")

        return {"status": "ok"}

    except HTTPException as http:
        raise http
    except Exception as e:
        print(f"\nERROR:- {str(e)}\n")
        raise HTTPException(status_code=500, detail="Internal Server Error")


# from db.session import test_telegramAttendenceBot_db_connection
# @app.get("/test-db")
# async def test_db():
#     test_telegramAttendenceBot_db_connection()
#     return True

from service.telegramAttendenceBot import bot_services
@app.get("/bot_secret")
async def bot_secret():
    await bot_services.telegram_request(
            "setWebhook",
            {
                "url": "https://new-domain.com/api/telegram-attendence-bot/bot/webhook",
                "secret_token": settings.TELEGRAM_WEBHOOK_SECRET,
                "allowed_updates": ["message", "callback_query"]
            }
        )
    return True

