"""种子数据：与前端 src/mock/data.ts 对齐，保证 mock 模式/真实后端模式 UI 无感差异。"""
from datetime import datetime, timedelta


def _day(offset: int) -> str:
    """相对今天的日期字符串（种子日期随运行日动态生成，演示永远合理）。"""
    return (datetime.now() + timedelta(days=offset)).strftime("%Y-%m-%d")

from sqlalchemy.orm import Session

from . import models
from .auth import hash_password

# 预设模块（顺序即 sort_order）——与前端 data.ts healthByPet.modules 一致
PRESET_MODULES = [
    {"id": "weight", "emoji": "⚖️", "title": "体重记录", "detail": "趋势与历史"},
    {"id": "temp", "emoji": "🌡️", "title": "体温记录", "detail": "点击添加记录"},
    {"id": "vaccine", "emoji": "💉", "title": "疫苗记录", "detail": "疫苗接种"},
    {"id": "deworm", "emoji": "🐛", "title": "驱虫记录", "detail": "体内外驱虫"},
    {"id": "poop", "emoji": "💩", "title": "排便记录", "detail": "1 便秘 … 5 稀便"},
    {"id": "diet", "emoji": "🥣", "title": "饮食记录", "detail": "猫粮 / 狗粮"},
    {"id": "exam", "emoji": "🩺", "title": "体检报告", "detail": "体检记录"},
    {"id": "medical", "emoji": "🏥", "title": "就医记录", "detail": "就医 / 复诊"},
    {"id": "export", "emoji": "📤", "title": "一键导出", "detail": "就医 / 寄养调取"},
]

PETS = [
    {"id": "cola", "name": "可乐", "species": "cat", "breed": "英国短毛猫", "sex": "male",
     "age_years": 3, "weight_kg": 4.2, "avatar": "🐱", "neutered": True, "user_id": "usr_demo"},
    {"id": "doudou", "name": "豆豆", "species": "dog", "breed": "柯基", "sex": "female",
     "age_years": 2, "weight_kg": 11.5, "avatar": "🐶", "neutered": False, "user_id": "usr_demo"},
]

WEIGHTS = {
    "cola": [( _day(-330 + i * 30), round(3.6 + i * 0.055, 2)) for i in range(12)],
    "doudou": [( _day(-330 + i * 30), round(10.4 + i * 0.1, 2)) for i in range(12)],
}

RECORDS = {
    "cola": [
        {"id": "r1", "module_id": "vaccine", "kind": "vaccine", "title": "猫三联加强", "date": _day(-340),
         "note": f"下次 {_day(25)}", "next_due_date": _day(25)},
        {"id": "r2", "module_id": "vaccine", "kind": "vaccine", "title": "狂犬疫苗", "date": _day(-340)},
        {"id": "r3", "module_id": "exam", "kind": "exam", "title": "年度体检 · 血常规正常", "date": _day(-45),
         "note": "肾指标偏高一点点"},
        {"id": "r4", "module_id": "medical", "kind": "medical", "title": "软便就诊", "date": _day(-120),
         "note": "肠胃炎，已开药"},
        {"id": "r5", "module_id": "medical", "kind": "medical", "title": "复诊 · 痊愈", "date": _day(-113)},
        {"id": "r6", "module_id": "deworm", "kind": "deworm", "title": "大宠爱 · 体内外驱虫", "date": _day(-105),
         "deworm_scope": "both", "next_due_date": _day(-15)},
        {"id": "t1", "module_id": "temp", "kind": "temp", "title": "晨起体温", "date": _day(-20), "temp_c": 38.5},
        {"id": "t2", "module_id": "temp", "kind": "temp", "title": "午后体温", "date": _day(-12), "temp_c": 38.8},
        {"id": "t3", "module_id": "temp", "kind": "temp", "title": "就诊前体温", "date": _day(-5), "temp_c": 39.6,
         "note": "略偏高"},
        {"id": "p1", "module_id": "poop", "kind": "poop", "title": "排便", "date": _day(-6), "stool_score": 3},
        {"id": "p2", "module_id": "poop", "kind": "poop", "title": "排便", "date": _day(-4), "stool_score": 3},
        {"id": "p3", "module_id": "poop", "kind": "poop", "title": "排便", "date": _day(-1), "stool_score": 4},
        {"id": "d1", "module_id": "diet", "kind": "diet", "title": "皇家 幼猫粮 K36", "date": _day(-50),
         "note": "40g/餐 · 一天两餐", "food_status": "current"},
        {"id": "d2", "module_id": "diet", "kind": "diet", "title": "渴望 六种鱼", "date": _day(-30),
         "note": "拌餐 · 5g", "food_status": "current"},
        {"id": "d3", "module_id": "diet", "kind": "diet", "title": "爱肯拿 农场盛宴", "date": _day(-140),
         "note": "换粮后软便，已停", "food_status": "past"},
    ],
    "doudou": [
        {"id": "r7", "module_id": "vaccine", "kind": "vaccine", "title": "狂犬疫苗", "date": _day(-370),
         "note": f"下次 {_day(50)}", "next_due_date": _day(50)},
        {"id": "r8", "module_id": "exam", "kind": "exam", "title": "年度体检 · 全部正常", "date": _day(-60)},
        {"id": "t4", "module_id": "temp", "kind": "temp", "title": "常规体温", "date": _day(-15), "temp_c": 38.2},
        {"id": "p4", "module_id": "poop", "kind": "poop", "title": "排便", "date": _day(-3), "stool_score": 3},
        {"id": "d4", "module_id": "diet", "kind": "diet", "title": "冠能 成犬粮", "date": _day(-70),
         "note": "90g/餐 · 一天两餐", "food_status": "current"},
        {"id": "d5", "module_id": "diet", "kind": "diet", "title": "皇家 柯基专用", "date": _day(-180),
         "note": "幼犬阶段", "food_status": "past"},
    ],
}

INSIGHTS = {
    "cola": {
        "summary": "体重较上月 +8%，建议关注饮食结构与运动量。",
        "score": 7.2,
        "priority": "P1",
        "signals": [{"id": "weight-trend", "level": "warn", "text": "体重近3月持续上升，增幅约 +8%"}],
        "generatedAt": datetime.now().isoformat(),
        "source": "mock",
    },
    "doudou": {
        "summary": "各项指标平稳，运动量充足，继续保持~",
        "score": 9.0,
        "priority": "P1",
        "signals": [{"id": "overall-ok", "level": "ok", "text": "体重、排便与驱虫节奏均正常"}],
        "generatedAt": datetime.now().isoformat(),
        "source": "mock",
    },
}

STATUS = {
    "cola": {"emoji": "😴", "label": "休息中", "behavior": "rest"},
    "doudou": {"emoji": "🧶", "label": "玩耍中", "behavior": "play"},
}

ALERTS = {
    "cola": [
        {"id": "a1", "level": "danger", "icon": "⚠️", "title": "检测到持续吠叫", "desc": "建议查看回放片段，确认是否异常", "time": "10:23"},
        {"id": "a2", "level": "warn", "icon": "🍽️", "title": "长时间未进食", "desc": "已 6 小时未检测到进食行为", "time": "08:15"},
    ],
    "doudou": [
        {"id": "a3", "level": "warn", "icon": "💧", "title": "饮水量偏低", "desc": "今日饮水低于日常均值 40%", "time": "11:40"},
    ],
}

TIMELINE = {
    "cola": [
        {"id": "t1c", "time": "11:05", "type": "play", "icon": "🧶", "act": "玩耍 · 逗猫棒", "source": "ai"},
        {"id": "t2c", "time": "09:30", "type": "rest", "icon": "😴", "act": "窗边晒太阳休息", "source": "ai"},
        {"id": "t3c", "time": "07:50", "type": "eat", "icon": "🍽️", "act": "进食 · 约 40g", "source": "ai"},
    ],
    "doudou": [
        {"id": "t4c", "time": "11:00", "type": "active", "icon": "🐾", "act": "客厅来回踱步", "source": "ai"},
        {"id": "t5c", "time": "10:10", "type": "play", "icon": "🎾", "act": "玩耍 · 抛接球", "source": "ai"},
        {"id": "t6c", "time": "08:20", "type": "eat", "icon": "🍽️", "act": "进食 · 约 90g", "source": "ai"},
    ],
}


TEST_ACCOUNTS = [
    # 5 个测试账号 + 原演示账号；统一密码 petlog123（仅测试用，README 已注明）
    ("usr_demo", "demo@petlog.app", "梁欣"),
    ("usr_test1", "test1@petlog.com", "测试用户一"),
    ("usr_test2", "test2@petlog.com", "测试用户二"),
    ("usr_test3", "test3@petlog.com", "测试用户三"),
    ("usr_test4", "test4@petlog.com", "测试用户四"),
    ("usr_test5", "test5@petlog.com", "测试用户五"),
]
TEST_PASSWORD = "petlog123"


def seed_users_if_empty(db: Session) -> None:
    """测试/演示账号：与前端 src/api/authToken.ts 的 DEMO_ACCOUNT 同一套凭证。
    按邮箱幂等补齐——老库已有用户时也会把缺的测试账号种上。"""
    for uid_, email, name in TEST_ACCOUNTS:
        if db.query(models.User).filter(models.User.email == email).first():
            continue
        db.add(models.User(
            id=uid_,
            email=email,
            password_hash=hash_password(TEST_PASSWORD),
            name=name,
            avatar="👤" if uid_ == "usr_demo" else "🐾",
            created_at=datetime.now().isoformat(),
        ))
    db.commit()


def seed_demo_devices(db: Session) -> None:
    """演示账号绑定真实米家设备（幂等：老库 pets 已种过也能补上）。
    只绑 usr_demo —— Device 表 (provider, provider_device_id) 全局唯一，
    同一台真实设备不能重复绑定给多个账号；其他测试账号走 _require_ac_control 的
    测试邮箱放行，普通账号在「我的 → 设备管理」自行绑定。
    did 来自米家云探针（python -m scripts.xiaomi_probe）。"""
    now_iso = datetime.now().isoformat()
    for dev in [
        {"provider": "xiaomi", "provider_device_id": "2056579789", "device_type": "ac_partner",
         "display_name": "空调插座", "owner_user_id": "usr_demo"},
        {"provider": "xiaomi", "provider_device_id": "959586686", "device_type": "purifier",
         "display_name": "米家全效空气净化器 Ultra", "owner_user_id": "usr_demo"},
    ]:
        exists = (
            db.query(models.Device)
            .filter_by(provider=dev["provider"], provider_device_id=dev["provider_device_id"])
            .first()
        )
        if exists is None:
            db.add(models.Device(created_at=now_iso, **dev))
    db.commit()


def seed_if_empty(db: Session) -> None:
    # 用户种子独立判空，且必须先跑：老库 pets 已种过时也要能补上演示用户
    seed_users_if_empty(db)
    # 设备绑定独立幂等：老库也要补上，否则测试账号控制空调会被权限闸门 403
    seed_demo_devices(db)

    if db.query(models.Pet).count() > 0:
        return

    now_iso = datetime.now().isoformat()
    now_hm = (datetime.now() - timedelta(minutes=1)).strftime("%H:%M")

    db.add(models.Environment(id="default", note="真实设备读数 · 米家云接入", ac_on=False))

    for p in PETS:
        db.add(models.Pet(**p))
        db.add(models.HealthProfile(pet_id=p["id"], insight=INSIGHTS[p["id"]]))
        for i, m in enumerate(PRESET_MODULES):
            db.add(models.HealthModule(pet_id=p["id"], sort_order=i, **m))
        for date, kg in WEIGHTS[p["id"]]:
            db.add(models.WeightEntry(pet_id=p["id"], date=date, kg=kg))
        for r in RECORDS[p["id"]]:
            db.add(models.HealthRecord(pet_id=p["id"], **r))
        st = STATUS[p["id"]]
        db.add(models.CareStatus(pet_id=p["id"], emoji=st["emoji"], label=st["label"],
                                 behavior=st["behavior"], source="AI 行为识别", updated_at=now_iso))
        for a in ALERTS[p["id"]]:
            db.add(models.Alert(pet_id=p["id"], dismissed=False, source="demo",
                                date=datetime.now().date().isoformat(), **a))
        for t in TIMELINE[p["id"]]:
            db.add(models.TimelineEvent(pet_id=p["id"],
                                        date=datetime.now().date().isoformat(), **t))

    db.commit()
    _ = now_hm  # 时间线种子用固定 HH:mm，与前端 data.ts 一致
