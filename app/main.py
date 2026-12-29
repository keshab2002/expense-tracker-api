import datetime
import secrets
import time
from typing import List
from fastapi import FastAPI, Depends, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from .database import engine, get_db
from . import models, schemas, auth, ai_service, pdf_service, email_service

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="Expense Tracker API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def health_check():
    return {"status": "ok", "message": "Expense Tracker API is live"}

# ==================== AUTH ENDPOINTS ====================

@app.post("/auth/signup", response_model=schemas.UserOut)
def signup(payload: schemas.UserSignUp, db: Session = Depends(get_db)):
    existing = db.query(models.User).filter(models.User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    user = models.User(
        username=payload.username.strip(),
        email=payload.email.lower(),
        hashed_passcode=auth.hash_passcode(payload.passcode),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

@app.post("/auth/login", response_model=schemas.TokenResponse)
def login(payload: schemas.UserLogin, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == payload.email.lower()).first()
    if not user or not auth.verify_passcode(payload.passcode, user.hashed_passcode):
        raise HTTPException(status_code=401, detail="Invalid email or passcode")

    token = auth.create_access_token(user.id)
    return {"access_token": token, "token_type": "bearer", "user": user}

@app.get("/auth/me", response_model=schemas.UserOut)
def get_me(current_user: models.User = Depends(auth.get_current_user)):
    return current_user

@app.put("/auth/profile", response_model=schemas.UserOut)
def update_profile(
    payload: schemas.ProfileUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    new_email = payload.email.lower()
    if new_email != current_user.email:
        taken = db.query(models.User).filter(models.User.email == new_email).first()
        if taken:
            raise HTTPException(status_code=400, detail="Email already in use")

    if payload.new_passcode:
        if not payload.current_passcode or not auth.verify_passcode(
            payload.current_passcode, current_user.hashed_passcode
        ):
            raise HTTPException(status_code=400, detail="Current passcode is incorrect")
        current_user.hashed_passcode = auth.hash_passcode(payload.new_passcode)

    current_user.username = payload.username.strip()
    current_user.email = new_email
    db.commit()
    db.refresh(current_user)
    return current_user

# ==================== TRANSACTION ENDPOINTS ====================

@app.get("/transactions", response_model=List[schemas.TransactionResponse])
def get_transactions(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    return (
        db.query(models.Transaction)
        .filter(models.Transaction.user_id == current_user.id)
        .order_by(models.Transaction.date_and_time.desc())
        .all()
    )

@app.post("/transactions", response_model=schemas.TransactionResponse)
def create_transaction(
    txn: schemas.TransactionCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    new_txn = models.Transaction(
        user_id=current_user.id,
        transaction_type=txn.transaction_type,
        amount=txn.amount,
        source_or_reason=txn.source_or_reason.strip(),
        category=txn.category,
        mode_of_transaction=txn.mode_of_transaction,
        date_and_time=txn.date_and_time or datetime.datetime.utcnow(),
    )
    db.add(new_txn)
    db.commit()
    db.refresh(new_txn)
    return new_txn

@app.put("/transactions/{txn_id}", response_model=schemas.TransactionResponse)
def update_transaction(
    txn_id: int,
    txn: schemas.TransactionCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    db_txn = (
        db.query(models.Transaction)
        .filter(models.Transaction.id == txn_id, models.Transaction.user_id == current_user.id)
        .first()
    )
    if not db_txn:
        raise HTTPException(status_code=404, detail="Transaction not found")

    db_txn.transaction_type = txn.transaction_type
    db_txn.amount = txn.amount
    db_txn.source_or_reason = txn.source_or_reason.strip()
    db_txn.category = txn.category
    db_txn.mode_of_transaction = txn.mode_of_transaction
    if txn.date_and_time:
        db_txn.date_and_time = txn.date_and_time

    db.commit()
    db.refresh(db_txn)
    return db_txn

@app.delete("/transactions/{txn_id}")
def delete_transaction(
    txn_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    db_txn = (
        db.query(models.Transaction)
        .filter(models.Transaction.id == txn_id, models.Transaction.user_id == current_user.id)
        .first()
    )
    if not db_txn:
        raise HTTPException(status_code=404, detail="Transaction not found")

    db.delete(db_txn)
    db.commit()
    return {"message": "Deleted"}

# ==================== AI INSIGHTS ENDPOINTS ====================

MAX_AI_PER_DAY = 2
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

def _get_today_ist() -> str:
    return datetime.datetime.now(IST).strftime("%Y-%m-%d")

def _get_used_today(user: models.User) -> int:
    if user.last_ai_request_date == _get_today_ist():
        return user.ai_requests_today or 0
    return 0

def _get_span_start_utc(span: str) -> datetime.datetime:
    now_ist = datetime.datetime.now(IST)
    if span == "Weekly":
        start_ist = (now_ist - datetime.timedelta(days=6)).replace(hour=0, minute=0, second=0, microsecond=0)
    elif span == "Monthly":
        start_ist = now_ist.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    elif span == "Quarterly":
        q_month = ((now_ist.month - 1) // 3) * 3 + 1
        start_ist = now_ist.replace(month=q_month, day=1, hour=0, minute=0, second=0, microsecond=0)
    else:  # Yearly
        start_ist = now_ist.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    return start_ist.astimezone(datetime.timezone.utc).replace(tzinfo=None)

@app.get("/ai/status", response_model=schemas.AIStatusResponse)
def get_ai_status(current_user: models.User = Depends(auth.get_current_user)):
    used = _get_used_today(current_user)
    return {
        "remaining": max(0, MAX_AI_PER_DAY - used),
        "limit": MAX_AI_PER_DAY,
        "used_today": used,
    }

@app.post("/ai/analyse", response_model=schemas.AIAnalyseResponse)
def analyse_with_ai(
    payload: schemas.AIAnalyseRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    today = _get_today_ist()
    used = _get_used_today(current_user)
    if used >= MAX_AI_PER_DAY:
        raise HTTPException(
            status_code=429,
            detail="Daily AI limit reached (2/2). Resets at midnight.",
        )

    start_utc = _get_span_start_utc(payload.span)
    txns = (
        db.query(models.Transaction)
        .filter(
            models.Transaction.user_id == current_user.id,
            models.Transaction.date_and_time >= start_utc,
        )
        .order_by(models.Transaction.date_and_time.desc())
        .all()
    )

    if not txns:
        return {
            "report": f"No transactions found for the {payload.span.lower()} period.\nAdd a few expenses or earnings first—this check did not use one of your daily AI credits.",
            "remaining": MAX_AI_PER_DAY - used,
            "limit": MAX_AI_PER_DAY,
        }

    try:
        report_text = ai_service.generate_expense_insights(payload.span, txns)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI generation failed: {str(e)}")

    current_user.ai_requests_today = used + 1
    current_user.last_ai_request_date = today
    db.commit()

    return {
        "report": report_text,
        "remaining": max(0, MAX_AI_PER_DAY - current_user.ai_requests_today),
        "limit": MAX_AI_PER_DAY,
    }

# ==================== EMAIL OTP ENDPOINTS ====================

# In-memory OTP store: { email: (otp_code, expires_at_timestamp) }
OTP_STORE: dict[str, tuple[str, float]] = {}
OTP_TTL_SECONDS = 600  # 10 minutes

@app.post("/auth/send-otp")
def send_otp(payload: schemas.OTPRequest, db: Session = Depends(get_db)):
    email = payload.email.lower()
    if db.query(models.User).filter(models.User.email == email).first():
        raise HTTPException(status_code=400, detail="Email is already registered")

    otp_code = f"{secrets.randbelow(900000) + 100000}"
    OTP_STORE[email] = (otp_code, time.time() + OTP_TTL_SECONDS)

    try:
        email_service.send_otp_email(email, otp_code)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to send OTP email: {str(e)}")

    return {"message": "OTP sent to your email"}

@app.post("/auth/verify-otp")
def verify_otp(payload: schemas.OTPVerify):
    email = payload.email.lower()
    record = OTP_STORE.get(email)
    if not record:
        raise HTTPException(status_code=400, detail="No OTP found. Please request a new one.")

    saved_otp, expires_at = record
    if time.time() > expires_at:
        OTP_STORE.pop(email, None)
        raise HTTPException(status_code=400, detail="OTP expired. Please request a new one.")

    if payload.otp.strip() != saved_otp:
        raise HTTPException(status_code=400, detail="Invalid OTP")

    OTP_STORE.pop(email, None)
    return {"verified": True}

# ==================== PDF REPORT ENDPOINT ====================

def _parse_date_range_utc(start_date: str, end_date: str):
    try:
        s_day = datetime.datetime.strptime(start_date, "%Y-%m-%d")
        e_day = datetime.datetime.strptime(end_date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="Dates must be in YYYY-MM-DD format")

    if s_day > e_day:
        raise HTTPException(status_code=400, detail="Start date cannot be after end date")

    start_ist = s_day.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=IST)
    end_ist = e_day.replace(hour=23, minute=59, second=59, microsecond=999999, tzinfo=IST)

    start_utc = start_ist.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    end_utc = end_ist.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return start_utc, end_utc

@app.get("/reports/pdf")
def download_pdf_report(
    start_date: str,
    end_date: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    start_utc, end_utc = _parse_date_range_utc(start_date, end_date)
    txns = (
        db.query(models.Transaction)
        .filter(
            models.Transaction.user_id == current_user.id,
            models.Transaction.date_and_time >= start_utc,
            models.Transaction.date_and_time <= end_utc,
        )
        .order_by(models.Transaction.date_and_time.desc())
        .all()
    )

    pdf_bytes = pdf_service.build_expense_report_pdf(
        username=current_user.username,
        email=current_user.email,
        start_date_str=start_date,
        end_date_str=end_date,
        transactions=txns,
    )
    filename = f"Expense_Report_{start_date}_to_{end_date}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

# ==================== AI EXPENSE CHATBOT ENDPOINT ====================

# Simple sliding-window rate limit: 25 chat queries / hour per user
CHAT_RATE_LIMIT = 25
CHAT_WINDOW_SECONDS = 3600
CHAT_USAGE_LOG: dict[int, list[float]] = {}

@app.post("/ai/chat", response_model=schemas.AIChatResponse)
def chat_with_expenses(
    payload: schemas.AIChatRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    now_ts = time.time()
    recent_calls = [
        ts for ts in CHAT_USAGE_LOG.get(current_user.id, [])
        if now_ts - ts < CHAT_WINDOW_SECONDS
    ]
    if len(recent_calls) >= CHAT_RATE_LIMIT:
        raise HTTPException(
            status_code=429,
            detail="Chat limit reached for this hour. Try again shortly.",
        )

    txns = (
        db.query(models.Transaction)
        .filter(models.Transaction.user_id == current_user.id)
        .order_by(models.Transaction.date_and_time.desc())
        .all()
    )

    try:
        answer = ai_service.answer_expense_question(
            payload.question,
            txns,
            history=payload.history,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chat failed: {str(e)}")
    return {"answer": answer}