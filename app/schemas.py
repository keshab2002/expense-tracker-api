from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field
from .models import TransactionType
from typing import Optional, List, Literal

# --- Auth & Profile ---
class UserSignUp(BaseModel):
    username: str
    email: EmailStr
    passcode: str

class UserLogin(BaseModel):
    email: EmailStr
    passcode: str

class ProfileUpdate(BaseModel):
    username: str
    email: EmailStr
    current_passcode: Optional[str] = None
    new_passcode: Optional[str] = None

class UserOut(BaseModel):
    id: int
    username: str
    email: EmailStr

    class Config:
        from_attributes = True

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut

# --- Transactions ---
class TransactionCreate(BaseModel):
    transaction_type: TransactionType  # "EARNING" or "BURNING"
    amount: float
    source_or_reason: str
    category: Optional[str] = "Others"
    mode_of_transaction: Optional[str] = "UPI"
    date_and_time: Optional[datetime] = None

class TransactionResponse(BaseModel):
    id: int
    transaction_type: TransactionType
    amount: float
    source_or_reason: str
    category: Optional[str]
    mode_of_transaction: Optional[str]
    date_and_time: datetime

    class Config:
        from_attributes = True

from typing import Literal

# --- AI Insights ---
class AIAnalyseRequest(BaseModel):
    span: Literal["Weekly", "Monthly", "Quarterly", "Yearly"] = "Monthly"

class AIStatusResponse(BaseModel):
    remaining: int
    limit: int
    used_today: int

class AIAnalyseResponse(BaseModel):
    report: str
    remaining: int
    limit: int

# --- OTP & Reports ---
class OTPRequest(BaseModel):
    email: EmailStr

class OTPVerify(BaseModel):
    email: EmailStr
    otp: str

class ReportRequest(BaseModel):
    start_date: str  # YYYY-MM-DD
    end_date: str    # YYYY-MM-DD

# --- AI Expense Chatbot ---
class ChatHistoryItem(BaseModel):
    role: Literal["user", "bot"]
    text: str = Field(..., min_length=1, max_length=400)

class AIChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=250)
    history: List[ChatHistoryItem] = Field(default_factory=list, max_length=12)

class AIChatResponse(BaseModel):
    answer: str