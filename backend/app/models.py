"""
ORM 模型。
⚠️ 表结构待与云端同学的「后端数据库设计」评审对齐后定稿；定稿前字段可改。
命名：DB 列 snake_case，API 层 camelCase（schemas.py 统一映射）。
日期均为 YYYY-MM-DD 字符串，与前端 types.ts 约定一致。
"""
import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class User(Base):
    """邮箱账号（登录方式 = 邮箱 + 密码）。"""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: uid("usr"))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))  # pbkdf2_sha256$iters$salt$hash
    name: Mapped[str] = mapped_column(String(80), default="")
    # 头像：图标名 / emoji，或用户上传后的 data URI / 图片 URL（故用 Text 不限长）
    avatar: Mapped[str] = mapped_column(Text, default="🐾")
    created_at: Mapped[str] = mapped_column(String(40))  # ISO 字符串，与 CareStatus.updated_at 同款
    # App 消息推送偏好：总开关 + 免打扰时段（24 小时制 HH:mm，允许跨零点）。
    # 用三个专列而非 JSON：dnd_start/dnd_end 是可校验的时间，不是显示字符串。
    push_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    dnd_start: Mapped[str] = mapped_column(String(5), default="23:00")
    dnd_end: Mapped[str] = mapped_column(String(5), default="07:00")
    # 飞书机器人 webhook（按用户）：空 = 未配置，飞书外发自动跳过（App 内消息仍写）
    feishu_webhook: Mapped[str] = mapped_column(String(300), default="")


class Device(Base):
    """账号绑定的设备（摄像头 / 空调伴侣 / 温湿度计）。
    (provider, provider_device_id) 全局唯一：同一真实设备不能被重复绑定。
    provider_device_id 用设备平台的稳定标识（如米家 did），不能用会漂移的 IP。"""

    __tablename__ = "devices"
    __table_args__ = (UniqueConstraint("provider", "provider_device_id", name="uq_device_provider_did"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: uid("dev"))
    owner_user_id: Mapped[str] = mapped_column(String(40), ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(20), default="xiaomi")  # xiaomi | rtsp | generic
    provider_device_id: Mapped[str] = mapped_column(String(80))
    device_type: Mapped[str] = mapped_column(String(20))  # camera | ac_partner | sensor | purifier
    display_name: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[str] = mapped_column(String(40))  # ISO
    # 米家 model（如 xiaomi.airp.ua3）：siid/piid 按 model 自动映射，缺了会用默认属性
    model: Mapped[str] = mapped_column(String(60), default="")


class PetDeviceBinding(Base):
    """宠物 ↔ 设备绑定。一台设备可关联多只宠物（联合唯一防重复绑定）。"""

    __tablename__ = "pet_device_bindings"
    __table_args__ = (UniqueConstraint("pet_id", "device_id", name="uq_pet_device"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pet_id: Mapped[str] = mapped_column(String(40), ForeignKey("pets.id"), index=True)
    device_id: Mapped[str] = mapped_column(String(40), ForeignKey("devices.id"), index=True)


class Feedback(Base):
    """用户反馈（帮助与反馈提交落库）。"""

    __tablename__ = "feedbacks"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: uid("fb"))
    user_id: Mapped[str] = mapped_column(String(40), ForeignKey("users.id"), index=True)
    content: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[str] = mapped_column(String(40))  # ISO


class AiUsage(Base):
    """AI 功能每日用量（按用户/日期/功能 计数，用于配额限流）。user_key 未登录时为 'anon'。"""

    __tablename__ = "ai_usage"
    __table_args__ = (UniqueConstraint("user_key", "date", "kind", name="uq_ai_usage"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_key: Mapped[str] = mapped_column(String(40), index=True)
    date: Mapped[str] = mapped_column(String(10))  # YYYY-MM-DD
    kind: Mapped[str] = mapped_column(String(20))  # insight | climate
    count: Mapped[int] = mapped_column(Integer, default=0)


class Pet(Base):
    __tablename__ = "pets"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: uid("pet"))
    # 归属账号（数据隔离）：新宠物一律取登录身份，不信客户端传值；
    # 可空仅为旧库迁移兼容（迁移脚本回填演示宠物），归属校验对 NULL 一律 404
    user_id: Mapped[str | None] = mapped_column(
        String(40), ForeignKey("users.id"), index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(80))
    species: Mapped[str] = mapped_column(String(10))  # cat | dog
    breed: Mapped[str] = mapped_column(String(80))
    sex: Mapped[str] = mapped_column(String(10))  # male | female
    age_years: Mapped[float] = mapped_column(Float)
    weight_kg: Mapped[float] = mapped_column(Float)
    # 同 User.avatar：图标名 / emoji / 上传后的图片 URI
    avatar: Mapped[str] = mapped_column(Text, default="🐾")
    neutered: Mapped[bool | None] = mapped_column(Boolean, nullable=True)  # None=未知


class HealthProfile(Base):
    __tablename__ = "health_profiles"

    pet_id: Mapped[str] = mapped_column(String(40), ForeignKey("pets.id"), primary_key=True)
    # HealthInsight 整体存 JSON（与前端 types.ts 同构），null=尚未生成
    insight: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ai_hint: Mapped[str | None] = mapped_column(String(500), nullable=True)  # 兼容 v2 迁移


class HealthModule(Base):
    """预设模块 id（weight/vaccine/…）在各宠物间复用，主键为 (pet_id, id)。"""

    __tablename__ = "health_modules"

    pet_id: Mapped[str] = mapped_column(String(40), ForeignKey("pets.id"), primary_key=True)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    emoji: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(80))
    detail: Mapped[str] = mapped_column(String(120), default="")
    custom: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class HealthRecord(Base):
    __tablename__ = "health_records"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: uid("rec"))
    pet_id: Mapped[str] = mapped_column(String(40), ForeignKey("pets.id"), index=True)
    module_id: Mapped[str] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="note")
    title: Mapped[str] = mapped_column(String(120))
    date: Mapped[str] = mapped_column(String(10))  # YYYY-MM-DD
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    food_status: Mapped[str | None] = mapped_column(String(10), nullable=True)  # current|past
    temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    stool_score: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1-5
    deworm_scope: Mapped[str | None] = mapped_column(String(10), nullable=True)
    next_due_date: Mapped[str | None] = mapped_column(String(10), nullable=True)


class WeightEntry(Base):
    __tablename__ = "weight_entries"
    __table_args__ = (UniqueConstraint("pet_id", "date", name="uq_weight_pet_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pet_id: Mapped[str] = mapped_column(String(40), ForeignKey("pets.id"), index=True)
    date: Mapped[str] = mapped_column(String(10))
    kg: Mapped[float] = mapped_column(Float)


class AiHistoryItem(Base):
    """AI 分析历史（健康分析 / 健康周报统一快照，payload 与前端同构 camelCase）。"""

    __tablename__ = "ai_history_items"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: uid("ah"))
    pet_id: Mapped[str] = mapped_column(String(40), ForeignKey("pets.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # insight | weeklyReport
    payload: Mapped[dict] = mapped_column(JSON)  # HealthInsight / AiWeeklyReport
    generated_at: Mapped[str] = mapped_column(String(40))  # ISO


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: uid("alt"))
    pet_id: Mapped[str] = mapped_column(String(40), ForeignKey("pets.id"), index=True)
    level: Mapped[str] = mapped_column(String(10))  # warn | danger
    icon: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(120))
    desc: Mapped[str] = mapped_column(String(300), default="")
    time: Mapped[str] = mapped_column(String(10))  # HH:mm
    dismissed: Mapped[bool] = mapped_column(Boolean, default=False)
    # YYYY-MM-DD，支持「今日」过滤；重分析只替换 source='ai' 行
    date: Mapped[str] = mapped_column(String(10), default="")
    source: Mapped[str] = mapped_column(String(10), default="ai")  # ai | demo | manual


class TimelineEvent(Base):
    __tablename__ = "timeline_events"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: uid("tl"))
    pet_id: Mapped[str] = mapped_column(String(40), ForeignKey("pets.id"), index=True)
    time: Mapped[str] = mapped_column(String(10))  # HH:mm
    type: Mapped[str] = mapped_column(String(20))  # BehaviorType
    icon: Mapped[str] = mapped_column(String(10))
    act: Mapped[str] = mapped_column(String(120))
    # ai=行为识别自动记录（主路径）；manual=用户手动补记
    source: Mapped[str] = mapped_column(String(10), default="ai")
    # YYYY-MM-DD，支持「今日」过滤
    date: Mapped[str] = mapped_column(String(10), default="")


class AnalysisRun(Base):
    """行为分析运行快照 — 段落/关键点/统计的真相源，也是后台任务状态行。

    每 (pet_id, day) 一行，重分析覆盖（segments/key_points 为 JSON 快照，
    集锦生成只读这里，不再重跑 LLM）。
    """

    __tablename__ = "analysis_runs"
    __table_args__ = (UniqueConstraint("pet_id", "day", name="uq_analysis_pet_day"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: uid("arun"))
    pet_id: Mapped[str] = mapped_column(String(40), ForeignKey("pets.id"), index=True)
    day: Mapped[str] = mapped_column(String(10))  # YYYY-MM-DD
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending|running|done|failed
    video_path: Mapped[str] = mapped_column(String(500), default="")
    video_duration_sec: Mapped[float] = mapped_column(Float, default=0)
    video_start_hhmm: Mapped[str] = mapped_column(String(5), default="00:00")  # 视频 t=0 的墙钟
    segments: Mapped[dict] = mapped_column(JSON, default=list)  # canonical 段落快照
    key_points: Mapped[dict] = mapped_column(JSON, default=list)
    interventions: Mapped[dict] = mapped_column(JSON, default=list)
    stats: Mapped[dict] = mapped_column(JSON, default=dict)  # camelCase 统计
    llm_calls_used: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[str] = mapped_column(String(40), default="")
    updated_at: Mapped[str] = mapped_column(String(40), default="")
    finished_at: Mapped[str] = mapped_column(String(40), default="")


class VlogRecord(Base):
    """往期回放记录 — 生成过的集锦持久化（账号隔离，VlogScreen 历史列表数据源）。

    视频文件落在 <VLOG_OUTPUT_DIR>/<user_id>/ 下（数据盘挂载，持久化）；
    video_name 只存文件名，读取时按 user_id 定位，鉴权后服务。
    """

    __tablename__ = "vlog_records"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: uid("vlog"))
    user_id: Mapped[str] = mapped_column(String(40), index=True)  # 归属账号（账号隔离）
    pet_id: Mapped[str] = mapped_column(String(40), ForeignKey("pets.id"), index=True)
    date: Mapped[str] = mapped_column(String(10), index=True)  # YYYY-MM-DD（回放日期）
    title: Mapped[str] = mapped_column(String(120), default="")
    desc: Mapped[str] = mapped_column(String(300), default="")
    duration_sec: Mapped[float] = mapped_column(Float, default=0)
    clip_count: Mapped[int] = mapped_column(Integer, default=0)
    clips: Mapped[dict] = mapped_column(JSON, default=list)
    video_name: Mapped[str] = mapped_column(String(200), default="")  # <user_id>/ 下的文件名
    cover: Mapped[str] = mapped_column(String(10), default="🎬")
    pushed: Mapped[bool] = mapped_column(Boolean, default=False)
    featured: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[str] = mapped_column(String(40), default="")


class CareStatus(Base):
    """宠物行为状态（数据源后续接行为识别模型，先落库）。"""

    __tablename__ = "care_status"

    pet_id: Mapped[str] = mapped_column(String(40), ForeignKey("pets.id"), primary_key=True)
    emoji: Mapped[str] = mapped_column(String(10), default="🐾")
    label: Mapped[str] = mapped_column(String(40), default="未知")
    behavior: Mapped[str] = mapped_column(String(20), default="rest")
    source: Mapped[str] = mapped_column(String(40), default="AI 行为识别")
    updated_at: Mapped[str] = mapped_column(String(40))  # ISO


class Environment(Base):
    """全局环境单例行（id 固定为 'default'）。
    temp_c/humidity 仅在真实传感器读取后写入，无设备时为 null（不写死演示值）。"""

    __tablename__ = "environment"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default="default")
    temp_c: Mapped[float | None] = mapped_column(Float, nullable=True, default=None)
    humidity: Mapped[float | None] = mapped_column(Float, nullable=True, default=None)
    note: Mapped[str] = mapped_column(String(200), default="")
    ac_on: Mapped[bool] = mapped_column(Boolean, default=False)
    purifier_on: Mapped[bool] = mapped_column(Boolean, default=False)


class Notification(Base):
    """App 内消息中心收件箱（推送落库；飞书 webhook 等外部推送另发）。"""

    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: uid("ntf"))
    user_id: Mapped[str] = mapped_column(String(40), ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    desc: Mapped[str] = mapped_column(String(300), default="")
    tone: Mapped[str] = mapped_column(String(20), default="brand")  # brand | warn | accent
    icon: Mapped[str] = mapped_column(String(20), default="bell")
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[str] = mapped_column(String(40))  # ISO


class MiAccountBinding(Base):
    """用户的小米账号绑定（按用户隔离，一个用户一行）。

    ⚠️ 只存 miservice 的 token，**不存米家密码** —— 密码仅在登录请求时使用，
    登录成功即丢弃；token 过期后需重新登录（可能再次触发小米短信风控）。
    """

    __tablename__ = "mi_account_bindings"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: uid("mia"))
    user_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("users.id"), unique=True, index=True
    )
    mi_username: Mapped[str] = mapped_column(String(80))  # 小米账号（手机号/邮箱）
    token_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # miservice token dict
    # pending 等待登录 | otp_pending 等验证码 | active 可用 | expired 需重登
    status: Mapped[str] = mapped_column(String(20), default="pending")
    bound_at: Mapped[str] = mapped_column(String(40))  # ISO
    last_login_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    device_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # device_list 快照
