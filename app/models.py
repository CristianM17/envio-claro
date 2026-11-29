from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, DecimalStr


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    telegram_chat_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    wallet_address: Mapped[str] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(2), default="CO")


class Recipient(Base):
    __tablename__ = "recipients"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    alias: Mapped[str] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(2), default="AR")
    keywords: Mapped[list] = mapped_column(JSON, default=list)  # "mamá", "madre"... para reconocerla en el texto
    telegram_chat_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    wallet_address: Mapped[str] = mapped_column(String(100))
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Transfer(Base):
    __tablename__ = "transfers"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    recipient_id: Mapped[int] = mapped_column(ForeignKey("recipients.id"))
    source_token: Mapped[str] = mapped_column(String(20), default="COLt")
    source_amount: Mapped[Decimal] = mapped_column(DecimalStr, default=Decimal("0"))
    dest_token: Mapped[str] = mapped_column(String(20), default="USDT0")
    dest_amount_est: Mapped[Decimal | None] = mapped_column(DecimalStr, nullable=True)
    dest_amount: Mapped[Decimal | None] = mapped_column(DecimalStr, nullable=True)  # lo que llegó de verdad
    usd_equiv: Mapped[Decimal] = mapped_column(DecimalStr, default=Decimal("0"))
    # draft|quoted|awaiting_confirmation|executing|delivered|blocked|cancelled|failed
    status: Mapped[str] = mapped_column(String(25), default="draft")
    raw_text: Mapped[str] = mapped_column(Text, default="")
    intent: Mapped[dict] = mapped_column(JSON, default=dict)
    quote_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    risk_level: Mapped[str] = mapped_column(String(10), default="low")  # low|medium|high
    risk_reasons: Mapped[list] = mapped_column(JSON, default=list)
    risk_ack: Mapped[bool] = mapped_column(Boolean, default=False)      # el usuario reconoció el riesgo
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_via: Mapped[str | None] = mapped_column(String(20), nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True)
    public_token: Mapped[str] = mapped_column(String(40), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    steps: Mapped[list["TransferStep"]] = relationship(back_populates="transfer", order_by="TransferStep.seq")


class TransferStep(Base):
    __tablename__ = "transfer_steps"
    id: Mapped[int] = mapped_column(primary_key=True)
    transfer_id: Mapped[int] = mapped_column(ForeignKey("transfers.id"))
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(20))      # convert | send | notify
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending|done|failed|skipped
    title: Mapped[str] = mapped_column(String(200), default="")
    tx_hash: Mapped[str | None] = mapped_column(String(100), nullable=True)
    detail: Mapped[str] = mapped_column(Text, default="")
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True)
    ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    transfer: Mapped[Transfer] = relationship(back_populates="steps")


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    actor: Mapped[str] = mapped_column(String(20))  # user|assistant|risk|system
    event: Mapped[str] = mapped_column(String(50))
    payload: Mapped[dict] = mapped_column(JSON)
    hash_prev: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))
