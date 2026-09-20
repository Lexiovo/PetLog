"""应用配置：全部来自环境变量，.env 由 uvicorn 自动加载或手动 export。"""
import os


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
    XIAOMI_SENSOR_TEMP_SIID: int = int(os.getenv("XIAOMI_SENSOR_TEMP_SIID", "2"))
    XIAOMI_SENSOR_TEMP_PIID: int = int(os.getenv("XIAOMI_SENSOR_TEMP_PIID", "1"))
    XIAOMI_SENSOR_HUM_SIID: int = int(os.getenv("XIAOMI_SENSOR_HUM_SIID", "2"))
    XIAOMI_SENSOR_HUM_PIID: int = int(os.getenv("XIAOMI_SENSOR_HUM_PIID", "2"))

    # ---------------------------------------------------------------- AI 联动空调
    CLIMATE_ON_THRESHOLD: float = float(os.getenv("CLIMATE_ON_THRESHOLD", "28"))  # ≥28℃ 建议开
    CLIMATE_TARGET_TEMP: int = int(os.getenv("CLIMATE_TARGET_TEMP", "26"))  # 开空调时设定温度
    CLIMATE_AI: str = os.getenv("CLIMATE_AI", "rule")  # rule（阈值规则）| deepseek（LLM 判断）


settings = Settings()
