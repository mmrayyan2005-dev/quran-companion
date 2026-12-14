"""
Tables for the "written answer" feature.

ask_answers - saved answers, so the same question is never sent to the AI twice.
ask_usage   - how many fresh AI answers each user has used today (daily limit).
"""
from datetime import date, datetime, timezone

from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from app.db.session import Base


class AskAnswer(Base):
    __tablename__ = "ask_answers"

    id = Column(Integer, primary_key=True)
    question_key = Column(String(300), unique=True, nullable=False, index=True)
    question = Column(String(400), nullable=False)
    answer = Column(Text, nullable=False)
    sources_json = Column(Text, nullable=False)
    model = Column(String(80), nullable=False, default="")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class AskUsage(Base):
    __tablename__ = "ask_usage"
    __table_args__ = (UniqueConstraint("user_id", "used_on", name="uq_ask_usage_user_day"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    used_on = Column(Date, nullable=False, default=date.today)
    count = Column(Integer, nullable=False, default=0)
