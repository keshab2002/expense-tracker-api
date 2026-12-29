import datetime
import enum
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Enum
from sqlalchemy.orm import relationship
from .database import Base

class TransactionType(str, enum.Enum):
    EARNING = "EARNING"
    BURNING = "BURNING"

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_passcode = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    ai_requests_today = Column(Integer, default=0)
    last_ai_request_date = Column(String, nullable=True)  # YYYY-MM-DD

    transactions = relationship(
        "Transaction", back_populates="user", cascade="all, delete-orphan"
    )

class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    transaction_type = Column(Enum(TransactionType), nullable=False)
    amount = Column(Float, nullable=False)
    mode_of_transaction = Column(String, nullable=True)
    category = Column(String, nullable=True)
    source_or_reason = Column(String, nullable=False)
    date_and_time = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="transactions")