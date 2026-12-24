"""应用配置：环境变量优先，缺省项从 backend/.env 读取（stdlib 实现，零依赖）。"""
import logging
import os
import secrets
from pathlib import Path


def _load_env_file(path: Path) -> None:
    """极简 .env 加载：KEY=VALUE，# 注释；已存在的环境变量不覆盖（env 优先）。"""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.split(" #")[0].strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_env_file(Path(__file__).resolve().parent.parent / ".env")


def _ephemeral_secret() -> str:
    """未配置 JWT_SECRET 时生成一次性随机密钥（进程重启后登录态失效），并告警。"""
    logging.getLogger("petlog.config").warning(
        "⚠️ JWT_SECRET 未配置：已生成随机密钥，重启后登录态失效；生产必须配置 JWT_SECRET（见 docs/deploy.md）"
    )
    return secrets.token_hex(32)


class Settings:
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./petlog.db")
    AI_PROVIDER: str = os.getenv("AI_PROVIDER", "mock")
    DEEPSEEK_API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_BASE_URL: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    DEEPSEEK_MODEL: str = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
    DEEPSEEK_TIMEOUT: float = float(os.getenv("DEEPSEEK_TIMEOUT", "20"))

    # ---------------------------------------------------------------- 米家云（方案 C，非官方 MIoT 云接口）
    # 仅配演示账号；凭证只存后端环境变量，绝不进前端 bundle
    XIAOMI_USER: str = os.getenv("XIAOMI_USER", "")
    XIAOMI_PASS: str = os.getenv("XIAOMI_PASS", "")
    XIAOMI_SERVER: str = os.getenv("XIAOMI_SERVER", "cn")
    XIAOMI_AC_DID: str = os.getenv("XIAOMI_AC_DID", "")  # 空调伴侣 did（探针脚本可查）
    XIAOMI_SENSOR_DID: str = os.getenv("XIAOMI_SENSOR_DID", "")  # 温湿度计 did，可选
    XIAOMI_TOKEN_STORE: str = os.getenv("XIAOMI_TOKEN_STORE", ".mi.token")
    # 空调 miot-spec 属性（默认适配常见空调/空调伴侣：siid=2 空调服务，piid=1 开关，piid=3 目标温度）
    XIAOMI_AC_POWER_SIID: int = int(os.getenv("XIAOMI_AC_POWER_SIID", "2"))
    XIAOMI_AC_POWER_PIID: int = int(os.getenv("XIAOMI_AC_POWER_PIID", "1"))
    XIAOMI_AC_TEMP_SIID: int = int(os.getenv("XIAOMI_AC_TEMP_SIID", "2"))
    XIAOMI_AC_TEMP_PIID: int = int(os.getenv("XIAOMI_AC_TEMP_PIID", "3"))
    # 空气净化器（小米自家设备，走 miot 协议）
    XIAOMI_PURIFIER_DID: str = os.getenv("XIAOMI_PURIFIER_DID", "")
    XIAOMI_PURIFIER_POWER_SIID: int = int(os.getenv("XIAOMI_PURIFIER_POWER_SIID", "2"))
    XIAOMI_PURIFIER_POWER_PIID: int = int(os.getenv("XIAOMI_PURIFIER_POWER_PIID", "1"))
    # 开空调时的模式：cool 制冷 / heat 制热 / auto / dry 除湿 / fan 送风（miot 标准映射）
    XIAOMI_AC_MODE: str = os.getenv("XIAOMI_AC_MODE", "cool")
    XIAOMI_SENSOR_TEMP_SIID: int = int(os.getenv("XIAOMI_SENSOR_TEMP_SIID", "2"))
    XIAOMI_SENSOR_TEMP_PIID: int = int(os.getenv("XIAOMI_SENSOR_TEMP_PIID", "1"))
    XIAOMI_SENSOR_HUM_SIID: int = int(os.getenv("XIAOMI_SENSOR_HUM_SIID", "2"))
    XIAOMI_SENSOR_HUM_PIID: int = int(os.getenv("XIAOMI_SENSOR_HUM_PIID", "2"))

    # ---------------------------------------------------------------- 邮箱密码登录
    # JWT 签名密钥：生产必配 JWT_SECRET 环境变量（泄漏 = 可伪造登录态）。
    # 留空则启动时随机生成：仅限本地开发，进程重启后登录态失效。
    JWT_SECRET: str = os.getenv("JWT_SECRET", "") or _ephemeral_secret()
    JWT_TTL_SECONDS: int = int(os.getenv("JWT_TTL_SECONDS", str(60 * 60 * 24 * 7)))  # 7 天
    PBKDF2_ITERATIONS: int = int(os.getenv("PBKDF2_ITERATIONS", "260000"))

    # ---------------------------------------------------------------- 消息推送
    # 飞书机器人 webhook（群机器人）；不配则只走 App 内消息中心
    FEISHU_WEBHOOK_URL: str = os.getenv("FEISHU_WEBHOOK_URL", "")

    # ---------------------------------------------------------------- AI 功能每日配额（服务端代理成本闸门）
    # key 只存后端，用户走配额使用 AI；测试账号倍数放宽
    QUOTA_INSIGHT_PER_DAY: int = int(os.getenv("QUOTA_INSIGHT_PER_DAY", "10"))  # 健康分析/人/天
    QUOTA_CLIMATE_PER_DAY: int = int(os.getenv("QUOTA_CLIMATE_PER_DAY", "30"))  # AI 联动巡检/人/天
    QUOTA_TEST_MULTIPLIER: int = int(os.getenv("QUOTA_TEST_MULTIPLIER", "5"))  # 测试账号额度 ×5
    QUOTA_AI_EXTRA_PER_DAY: int = int(os.getenv("QUOTA_AI_EXTRA_PER_DAY", "20"))  # AI 工具箱（问诊/识别/周报/解读）
    # Vlog 集锦生成不限次数：generate 只读分析快照+ffmpeg（不调 LLM），成本由下方 LLM_DAILY_BUDGET 硬顶

    # ---------------------------------------------------------------- 猫咪行为识别（多模态 LLM）
    # mimo-v2-omni：支持图片输入，用于行为分析/异常告警/精彩片段筛选
    # ⚠️ key **必须**走环境变量，代码里绝不内置 —— 凭据进仓库 = 任何有读权限的人都能刷额度，
    # 且删掉代码行也清不掉 git 历史。
    # 缺省回退 DEEPSEEK_API_KEY：两者同在小米 LLM 网关，实测同一把 key 能同时打
    # /v1/chat/completions 与 /anthropic/v1/messages，所以配一把就够用。
    # 需要分开计费/换账号时，再单独配 MIMO_API_KEY 覆盖。
    MIMO_API_KEY: str = os.getenv("MIMO_API_KEY") or os.getenv("DEEPSEEK_API_KEY", "")
    MIMO_BASE_URL: str = os.getenv("MIMO_BASE_URL", "")  # LLM 网关地址（OpenAI 兼容 base URL），按环境配置
    MIMO_MODEL: str = os.getenv("MIMO_MODEL", "xiaomi/mimo-v2-omni")
    MIMO_TIMEOUT: float = float(os.getenv("MIMO_TIMEOUT", "60"))

    # ---------------------------------------------------------------- 精彩片段剪辑规则
    VLOG_MAX_CLIPS: int = int(os.getenv("VLOG_MAX_CLIPS", "5"))          # 最多片段数
    VLOG_CLIP_MIN_SEC: int = int(os.getenv("VLOG_CLIP_MIN_SEC", "5"))   # 单片段最短(秒)
    VLOG_CLIP_MAX_SEC: int = int(os.getenv("VLOG_CLIP_MAX_SEC", "10"))  # 单片段最长(秒)
    VLOG_TOTAL_MIN_SEC: int = int(os.getenv("VLOG_TOTAL_MIN_SEC", "30")) # 集锦总时长下限
    VLOG_TOTAL_MAX_SEC: int = int(os.getenv("VLOG_TOTAL_MAX_SEC", "60")) # 集锦总时长上限

    # ---------------------------------------------------------------- 测试视频（Demo 用，后续接摄像头替换）
    # 一天素材：目录下按文件名 HH_MM.mp4 命名的短视频（如 18_34.mp4 = 18:34 发生），
    # 空则用镜像内置 backend/videos/day/；TEST_VIDEO_PATH 为单文件旧模式（兼容）
    TEST_VIDEO_DIR: str = os.getenv("TEST_VIDEO_DIR", "")  # 空则用默认 day 目录
    TEST_VIDEO_PATH: str = os.getenv("TEST_VIDEO_PATH", "")  # 单文件模式（legacy）

    # ---------------------------------------------------------------- 集锦产物目录（按账号分目录）
    # 生成与读取统一走这里；容器部署设 /app/data/vlogs（数据盘挂载点，持久化）。
    # 结构：<VLOG_OUTPUT_DIR>/<user_id>/vlog_xxx.mp4 —— 账号隔离
    VLOG_OUTPUT_DIR: str = os.getenv("VLOG_OUTPUT_DIR", "")  # 空则 backend/output/（本地开发）

    # ---------------------------------------------------------------- 往期回放自补（启动后台线程）
    # 1=启动时自动补 10月9日 往期回放（幂等，缺记录才生成）；测试环境置 0（避免测试触发真扫描/LLM）
    DEMO_VLOG_HISTORY_SEED: str = os.getenv("DEMO_VLOG_HISTORY_SEED", "1")

    # ---------------------------------------------------------------- 传统视觉（CPU，无深度学习模型）
    # 快层全天扫长视频：MOG2 背景差分 + HSV 猫在场（hybrid_monitor 原型移植）
    VISION_SAMPLE_FPS: float = float(os.getenv("VISION_SAMPLE_FPS", "2"))  # 扫描采样帧率
    VISION_MOTION_THRESHOLD: float = float(os.getenv("VISION_MOTION_THRESHOLD", "0.015"))  # 运动像素占比活动阈值
    VISION_CAT_RATIO_MIN: float = float(os.getenv("VISION_CAT_RATIO_MIN", "0.03"))
    VISION_CAT_RATIO_MAX: float = float(os.getenv("VISION_CAT_RATIO_MAX", "0.7"))

    # ---------------------------------------------------------------- 行为段落切分（segmenter 纯规则）
    SEGMENT_GAP_SEC: float = float(os.getenv("SEGMENT_GAP_SEC", "60"))  # 间隔 < 该值的活动并成一段
    SEGMENT_MIN_SEC: float = float(os.getenv("SEGMENT_MIN_SEC", "30"))  # 过短活动段降级为关键点
    SEGMENT_LABEL_MAX_SEC: float = float(os.getenv("SEGMENT_LABEL_MAX_SEC", "180"))  # 超长段在能量谷底切开（一段=一次LLM=一行时间线）
    LONG_STATIC_MIN_SEC: float = float(os.getenv("LONG_STATIC_MIN_SEC", "1200"))  # 在场长静止 → inactive 候选
    PEAK_PROMINENCE: float = float(os.getenv("PEAK_PROMINENCE", "0.05"))  # 运动峰值显著度
    SPIKE_RATIO: float = float(os.getenv("SPIKE_RATIO", "3.0"))  # 突发运动 = 该倍数 × 前序均值
    CLIP_PAD_SEC: float = float(os.getenv("CLIP_PAD_SEC", "2"))  # 关键点出片段窗口的外扩
    ANALYSIS_DAY_START: str = os.getenv("ANALYSIS_DAY_START", "00:00")  # 视频 t=0 对应墙钟 HH:mm
    ANALYSIS_JOB_TIMEOUT_SEC: int = int(os.getenv("ANALYSIS_JOB_TIMEOUT_SEC", "1800"))  # running 超时判死

    # ---------------------------------------------------------------- LLM 全局日预算（管线级，非按用户）
    # 长视频不能盲扫 LLM（实测 4 分钟视频 21 次调用）；只对候选段打标，其余规则标注
    LLM_DAILY_BUDGET: int = int(os.getenv("LLM_DAILY_BUDGET", "100"))
    LLM_BUDGET_ALERT: int = int(os.getenv("LLM_BUDGET_ALERT", "20"))  # 告警候选优先
    LLM_BUDGET_HIGHLIGHT: int = int(os.getenv("LLM_BUDGET_HIGHLIGHT", "30"))  # 集锦候选
    LLM_BUDGET_TIMELINE: int = int(os.getenv("LLM_BUDGET_TIMELINE", "50"))  # 时间线语义标注
    LLM_FRAMES_PER_CALL: int = int(os.getenv("LLM_FRAMES_PER_CALL", "3"))  # 每次调用送的帧数

    # CORS：逗号分隔白名单；默认 * 仅限开发。生产配 web 实际域名，如 https://petlog.example.cn
    CORS_ALLOW_ORIGINS: str = os.getenv("CORS_ALLOW_ORIGINS", "*")

    # ---------------------------------------------------------------- SMTP（QQ/163 邮箱验证码、找回密码）
    # 授权码不是邮箱密码；只放 .env / 部署平台环境变量，勿提交
    SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.qq.com")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "465"))
    SMTP_FROM: str = os.getenv("SMTP_FROM", "")
    SMTP_USER: str = os.getenv("SMTP_USER", "")
    SMTP_AUTH_CODE: str = os.getenv("SMTP_AUTH_CODE", "")
    CODE_TTL_SECONDS: int = int(os.getenv("CODE_TTL_SECONDS", "600"))

    # ---------------------------------------------------------------- AI 联动空调
    CLIMATE_ON_THRESHOLD: float = float(os.getenv("CLIMATE_ON_THRESHOLD", "28"))  # ≥28℃ 建议开
    CLIMATE_TARGET_TEMP: int = int(os.getenv("CLIMATE_TARGET_TEMP", "26"))  # 开空调时设定温度
    CLIMATE_AI: str = os.getenv("CLIMATE_AI", "rule")  # rule（阈值规则）| deepseek（LLM 判断）

    # ---------------------------------------------------------------- 视频流（SRS）
    # SRS 的 http_server 地址（如 http://<服务器地址>:8080），按环境变量配置
    SRS_HTTP: str = os.getenv("SRS_HTTP", "")


settings = Settings()
