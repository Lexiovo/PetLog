"""
Pydantic schemas：JSON 字段与前端 src/mock/types.ts 严格同构（camelCase）。
DB 层 snake_case → API 层 camelCase 统一在本文件映射。
"""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


def to_camel(s: str) -> str:
    parts = s.split("_")
    return parts[0] + "".join(p.title() for p in parts[1:])


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


# ---------------------------------------------------------------- Pet
class PetIn(CamelModel):
    name: str
    species: Literal["cat", "dog"]
    breed: str
    sex: Literal["male", "female"]
    age_years: float = Field(alias="ageYears")
    weight_kg: float = Field(alias="weightKg")
    avatar: str = "🐾"
    neutered: Optional[bool] = None


class PetOut(PetIn):
    id: str


class AvatarUploadOut(CamelModel):
    """上传头像的返回：avatar 可直接写进 Pet.avatar。"""
    avatar: str


# ---------------------------------------------------------------- Health
class WeightEntryOut(CamelModel):
    date: str
    kg: float


class WeightEntryIn(CamelModel):
    date: str
    kg: float


class HealthRecordIn(CamelModel):
    module_id: Optional[str] = Field(default=None, alias="moduleId")
    kind: Literal["vaccine", "deworm", "diet", "exam", "medical", "temp", "poop", "note"] = "note"
    title: str
    date: str
    note: Optional[str] = None
    food_status: Optional[Literal["current", "past"]] = Field(default=None, alias="foodStatus")
    temp_c: Optional[float] = Field(default=None, alias="tempC")
    stool_score: Optional[int] = Field(default=None, alias="stoolScore", ge=1, le=5)
    deworm_scope: Optional[Literal["internal", "external", "both"]] = Field(
        default=None, alias="dewormScope"
    )
    next_due_date: Optional[str] = Field(default=None, alias="nextDueDate")


class HealthRecordPatch(CamelModel):
    """PATCH：除 moduleId/kind 外均可改（与前端 store 行为一致）。"""

    title: Optional[str] = None
    date: Optional[str] = None
    note: Optional[str] = None
    food_status: Optional[Literal["current", "past"]] = Field(default=None, alias="foodStatus")
    temp_c: Optional[float] = Field(default=None, alias="tempC")
    stool_score: Optional[int] = Field(default=None, alias="stoolScore", ge=1, le=5)
    deworm_scope: Optional[Literal["internal", "external", "both"]] = Field(
        default=None, alias="dewormScope"
    )
    next_due_date: Optional[str] = Field(default=None, alias="nextDueDate")


class HealthRecordOut(HealthRecordIn):
    id: str
    module_id: str = Field(alias="moduleId")
    kind: str


class HealthModuleIn(CamelModel):
    emoji: str
    title: str


class HealthModuleOut(CamelModel):
    id: str
    emoji: str
    title: str
    detail: str
    custom: Optional[bool] = None


class HealthSignalOut(CamelModel):
    id: str
    level: Literal["ok", "warn", "danger"]
    text: str


class HealthInsightOut(CamelModel):
    summary: str
    score: float
    priority: Literal["P0", "P1"]
    signals: list[HealthSignalOut]
    generated_at: str = Field(alias="generatedAt")
    source: str


class AiHistoryItemOut(CamelModel):
    """AI 分析历史条目；payload 为 camelCase 透传（HealthInsight / AiWeeklyReport）。"""

    id: str
    kind: Literal["insight", "weeklyReport"]
    generated_at: str = Field(alias="generatedAt")
    payload: dict


class HealthProfileOut(CamelModel):
    pet_id: str = Field(alias="petId")
    insight: Optional[HealthInsightOut] = None
    history: list[AiHistoryItemOut] = []
    weight_log: list[WeightEntryOut] = Field(alias="weightLog")
    modules: list[HealthModuleOut]
    records: list[HealthRecordOut]


# ---------------------------------------------------------------- Care
class PetStatusOut(CamelModel):
    emoji: str
    label: str
    behavior: str
    source: str
    updated_at: str = Field(alias="updatedAt")


class AlertOut(CamelModel):
    id: str
    level: str
    icon: str
    title: str
    desc: str
    time: str


class TimelineEventIn(CamelModel):
    time: str
    type: Literal["rest", "play", "eat", "drink", "toilet", "active"]
    icon: str
    act: str
    # ai=行为识别自动记录；manual=手动补记。缺省 ai，兼容旧客户端。
    source: Literal["ai", "manual"] = "ai"


class TimelineEventOut(TimelineEventIn):
    id: str


# ---------------------------------------------------------------- 行为分析 / Vlog
# 契约以 src/mock/types.ts 的 BehaviorAnalysis / BehaviorEntry 为准（camelCase 输出）
class BehaviorEntryOut(CamelModel):
    """行为分析单条结果（段落级）"""

    timestamp: float
    time_str: str
    behavior: str
    category: str
    confidence: float
    description: str
    alert: bool
    alert_level: str
    highlight_score: int


class AnalysisStatsOut(CamelModel):
    video_duration_sec: float
    llm_calls: int
    motion_pct: float
    total_sec: float
    segment_count: int = 0
    key_point_count: int = 0
    vision_sec: float = 0


class BehaviorAnalysisOut(CamelModel):
    """POST /vlog/analyze?wait=true 与 GET /vlog/analysis 的 analysis 字段"""

    timeline: list[BehaviorEntryOut]
    alerts: list[AlertOut]
    interventions: list[dict]
    stats: AnalysisStatsOut


class AnalysisJobOut(CamelModel):
    """任务启动响应 / 轮询状态（analysis 仅 done 时非空）"""

    job_id: str
    status: str  # pending | running | done | failed
    pet_id: str
    day: str
    error: str = ""
    analysis: Optional[BehaviorAnalysisOut] = None


class AnalyzeIn(CamelModel):
    pet_id: str


class VlogGenerateOut(CamelModel):
    """POST /vlog/generate — 全 camelCase（前端 vlogAnalyzer.ts 同步解析）"""

    clips: list[dict]
    video_url: str
    total_sec: float
    clip_count: int
    timeline: list[BehaviorEntryOut] = []
    alerts: list[AlertOut] = []
    interventions: list[dict] = []
    vlog: dict = {}


class VlogRecordOut(CamelModel):
    """往期回放记录（GET /vlogs）— 与前端 types.ts 的 Vlog 对齐"""

    id: str
    title: str
    date: str  # YYYY-MM-DD
    date_label: str  # 「10月9日」展示文案
    duration_sec: float
    desc: str = ""
    cover: str = "🎬"
    pushed: bool = False
    featured: bool = False
    video_url: str
    clip_count: int = 0
    clips: list[dict] = []


class AirQualityOut(CamelModel):
    """空气质量（米家空气净化器读数，无设备时字段为 null）。"""
    pm25: Optional[float] = None
    co2: Optional[float] = None
    tvoc: Optional[float] = None
    hcho: Optional[float] = None
    filter_life: Optional[int] = Field(default=None, alias="filterLife")


class EnvironmentOut(CamelModel):
    """环境读数；未绑定设备/未配米家云时 tempC/humidity/airQuality 为 null。"""
    temp_c: Optional[float] = Field(default=None, alias="tempC")
    humidity: Optional[float] = None
    note: str = ""
    # 未绑定设备/读不到状态时为 null（不写死演示值）
    ac_on: Optional[bool] = Field(default=None, alias="acOn")
    air_quality: Optional[AirQualityOut] = Field(default=None, alias="airQuality")
    purifier_on: Optional[bool] = Field(default=None, alias="purifierOn")


class DeviceIn(CamelModel):
    provider: str = "xiaomi"
    provider_device_id: str = Field(alias="providerDeviceId")  # 米家 did / RTSP 流地址等稳定标识
    device_type: Literal["camera", "ac_partner", "sensor", "purifier"] = Field(alias="deviceType")
    display_name: str = Field(default="", alias="displayName")


class DeviceOut(CamelModel):
    id: str
    provider: str
    provider_device_id: str = Field(alias="providerDeviceId")
    device_type: str = Field(alias="deviceType")
    display_name: str = Field(alias="displayName")
    created_at: str = Field(alias="createdAt")
    bound_pet_count: int = Field(default=0, alias="boundPetCount")


class AcToggleIn(CamelModel):
    on: bool
    temp_c: Optional[float] = Field(default=None, alias="tempC")  # 开机设定温度
    mode: Optional[Literal["auto", "cool", "dry", "heat", "fan"]] = None  # 开机模式


class AcToggleOut(CamelModel):
    ac_on: bool = Field(alias="acOn")


class ConsultIn(CamelModel):
    symptoms: str
    duration: str = ""


class ConsultOut(CamelModel):
    summary: str
    urgency: Literal["low", "medium", "high"]
    see_vet: bool = Field(alias="seeVet")
    home_care: list[str] = Field(alias="homeCare")
    warning: str


class VisionIn(CamelModel):
    # 可选：不传 = 由模型先判别类别再评估（前端只传图片）；传了 = 单任务评估（兼容旧调用）
    mode: Optional[Literal["poop", "food", "body"]] = None
    image_url: str = Field(alias="imageUrl")  # http(s) 或 data URI base64


class VisionOut(CamelModel):
    mode: str
    verdict: str
    score: Optional[int] = None  # 便便模式 1-5
    advice: str
    detail: str


class WeeklyReportOut(CamelModel):
    title: str
    body: str
    highlights: list[str]
    stars: int  # 1-5 本周健康指数


class AlertExplainOut(CamelModel):
    cause: str
    severity: Literal["low", "medium", "high"]
    action: str
    is_urgent: bool = Field(alias="isUrgent")


class PurifierToggleIn(CamelModel):
    on: bool


class PurifierToggleOut(CamelModel):
    purifier_on: bool = Field(alias="purifierOn")



class ClimateAutoIn(CamelModel):
    """可选：前端手动喂给 AI 的当前室温（有真传感器时忽略）。"""

    temp_c: Optional[float] = Field(default=None, alias="tempC")
    humidity: Optional[float] = None


class ClimateAutoOut(CamelModel):
    temp_c: Optional[float] = Field(default=None, alias="tempC")
    humidity: Optional[float] = None
    decision: bool  # AI/规则判断：是否应开空调
    ac_on: bool = Field(alias="acOn")  # 执行后的空调状态
    control: str  # xiaomi-cloud | local-mock
    detail: str  # 判断依据（规则文案 / DeepSeek 理由）


# ---------------------------------------------------------------- Auth（邮箱 + 密码）
class RegisterIn(CamelModel):
    email: str
    password: str = Field(min_length=6)  # 更短 → 422
    name: Optional[str] = None
    code: Optional[str] = None  # 邮箱验证码（SMTP 开启时必填）


class LoginIn(CamelModel):
    email: str
    password: str


class SendCodeIn(CamelModel):
    email: str
    scene: Literal["register", "reset"] = "register"


class SendCodeOut(CamelModel):
    ok: bool = True
    ttl_seconds: int = Field(default=600, alias="ttlSeconds")


class ResetPasswordIn(CamelModel):
    email: str
    code: str
    new_password: str = Field(min_length=6, alias="newPassword")


class UserOut(CamelModel):
    id: str
    email: str
    name: str
    avatar: str


class UserUpdateIn(CamelModel):
    """改当前账号资料。目前前端只用到 avatar（图片 URI / 图标名）与 name。"""

    name: Optional[str] = None
    avatar: Optional[str] = None


class PushSettingsOut(CamelModel):
    """App 消息推送偏好。dnd_start/dnd_end 为 24 小时制 HH:mm，跨零点合法（23:00→07:00）。
    feishu_webhook 为空表示未配置 —— 飞书外发跳过，App 内消息仍写。"""

    enabled: bool = True
    dnd_start: str = Field("23:00", alias="dndStart")
    dnd_end: str = Field("07:00", alias="dndEnd")
    feishu_webhook: str = Field("", alias="feishuWebhook")


class PushSettingsIn(CamelModel):
    enabled: Optional[bool] = None
    dnd_start: Optional[str] = Field(None, alias="dndStart")
    dnd_end: Optional[str] = Field(None, alias="dndEnd")
    # 字段级 PATCH：只改传了的；传空串表示清空 webhook
    feishu_webhook: Optional[str] = Field(None, alias="feishuWebhook")


class AuthSessionOut(CamelModel):
    token: str
    user: UserOut


# ---------------------------------------------------------------- 账号安全与反馈
class ChangePasswordIn(CamelModel):
    old_password: str = Field(min_length=1, alias="oldPassword")
    new_password: str = Field(min_length=6, alias="newPassword")


class FeedbackIn(CamelModel):
    content: str = Field(min_length=1, max_length=1000)


class FeedbackOut(CamelModel):
    ok: bool = True
    id: str


# ---------------------------------------------------------------- 米家账号绑定
class MiBindIn(CamelModel):
    """绑定米家账号：密码只在本次登录用，**不落库**。"""

    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=128)


class MiReloginIn(CamelModel):
    """重新登录：用户名已存，只补密码。"""

    password: str = Field(min_length=1, max_length=128)


class MiOtpIn(CamelModel):
    challenge_id: str = Field(alias="challengeId")
    code: str = Field(min_length=4, max_length=8)


class MiDeviceOut(CamelModel):
    did: str
    model: str
    name: str
    device_type: Optional[str] = Field(default=None, alias="deviceType")
    bound: bool = False


class MiBindResultOut(CamelModel):
    status: str  # ok | need_otp | failed
    challenge_id: Optional[str] = Field(default=None, alias="challengeId")
    method: Optional[str] = None
    error: Optional[str] = None
    devices: list[MiDeviceOut] = []


class MiAccountOut(CamelModel):
    bound: bool
    status: str = "unbound"  # unbound | pending | otp_pending | active | expired
    mi_username: str = Field(default="", alias="miUsername")
    bound_at: Optional[str] = Field(default=None, alias="boundAt")
    devices: list[MiDeviceOut] = []
