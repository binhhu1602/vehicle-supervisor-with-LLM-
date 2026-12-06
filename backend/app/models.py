"""Database tables (README_DOAN.md, section 5.7)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db import Base


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("usr"))
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16))  # admin | operator | viewer
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LLMProfile(Base):
    __tablename__ = "llm_profiles"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("llm"))
    name: Mapped[str] = mapped_column(String(100))
    model: Mapped[str] = mapped_column(String(100))
    base_url: Mapped[str] = mapped_column(String(255))
    api_key_encrypted: Mapped[str] = mapped_column(Text)
    api_key_hint: Mapped[str] = mapped_column(String(16))
    temperature: Mapped[float] = mapped_column(Float, default=0.0)
    max_iterations: Mapped[int] = mapped_column(Integer, default=8)
    max_tool_rounds: Mapped[int] = mapped_column(Integer, default=2)
    extra_body: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Camera(Base):
    __tablename__ = "cameras"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("cam"))
    name: Mapped[str] = mapped_column(String(100))
    source_type: Mapped[str] = mapped_column(String(32))  # video_file | rtsp | sumo_screenshot | mock
    uri: Mapped[str] = mapped_column(String(500), default="")
    scenario: Mapped[str] = mapped_column(String(8))  # which intersection the ROIs refer to
    detector: Mapped[str] = mapped_column(String(16), default="mock")  # mock | custom
    detector_options: Mapped[dict] = mapped_column(JSON, default=dict)
    target_fps: Mapped[float] = mapped_column(Float, default=5.0)
    confidence: Mapped[float] = mapped_column(Float, default=0.35)
    anchor: Mapped[str] = mapped_column(String(16), default="bottom_center")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    rois: Mapped[list[CameraRoi]] = relationship(
        back_populates="camera", cascade="all, delete-orphan", order_by="CameraRoi.id"
    )


class CameraRoi(Base):
    __tablename__ = "camera_rois"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[str] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), index=True)
    movement_id: Mapped[str] = mapped_column(String(32))
    polygon: Mapped[list] = mapped_column(JSON)
    camera: Mapped[Camera] = relationship(back_populates="rois")


class Location(Base):
    """A monitored intersection shown on the map. Runs/cameras are linked through `camera_id`."""

    __tablename__ = "locations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("loc"))
    name: Mapped[str] = mapped_column(String(100))
    address: Mapped[str] = mapped_column(String(255), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    scenario: Mapped[str] = mapped_column(String(8))  # SUMO network that models this intersection
    camera_id: Mapped[str | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    camera: Mapped[Camera | None] = relationship()


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("run"))
    scenario: Mapped[str] = mapped_column(String(8))
    event_config: Mapped[str] = mapped_column(String(255))
    controller: Mapped[str] = mapped_column(String(16))
    observation_source: Mapped[str] = mapped_column(String(16), default="detector")
    llm_profile_id: Mapped[str | None] = mapped_column(
        ForeignKey("llm_profiles.id", ondelete="SET NULL"), nullable=True
    )
    camera_id: Mapped[str | None] = mapped_column(ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    num_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    use_gui: Mapped[bool] = mapped_column(Boolean, default=False)
    sim_mode: Mapped[str] = mapped_column(String(8), default="mock")
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    final_sim_time: Mapped[float | None] = mapped_column(Float, nullable=True)
    steps: Mapped[int] = mapped_column(Integer, default=0)
    static_info: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class RunStep(Base):
    __tablename__ = "run_steps"
    __table_args__ = (UniqueConstraint("run_id", "step"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    step: Mapped[int] = mapped_column(Integer)
    sim_time: Mapped[float] = mapped_column(Float)
    phase_id: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(32))
    explanation: Mapped[str] = mapped_column(Text, default="")
    mp_phase_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    decision: Mapped[dict] = mapped_column(JSON)


class OverrideLog(Base):
    __tablename__ = "override_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    phase_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # None = cleared
    hold_steps: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
