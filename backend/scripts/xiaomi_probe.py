"""
米家云探针：用你自己的小米账号登录云端，列出设备清单（找空调伴侣/温湿度计的 did）。
用法（在 backend/ 目录下）：
  set XIAOMI_USER=小米账号（手机号/邮箱）
  set XIAOMI_PASS=密码
  python -m scripts.xiaomi_probe
  python -m scripts.xiaomi_probe --control <did> --on     # 真实开空调（演示前验证）
  python -m scripts.xiaomi_probe --control <did> --off
⚠️ 非官方接口：请用专用演示账号；首次登录可能触发小米风控（需短信验证），先在手机上登录一次再试。
"""
import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import settings  # noqa: E402
from app.services import xiaomi_cloud  # noqa: E402

AC_KEYWORDS = ("acpartner", "aircondition", "climate", "lumi.ac", "xiaomi.ac")
SENSOR_KEYWORDS = ("sensor_ht", "mijia.sensor", "weather")


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--control", metavar="DID", help="对指定 did 下发开关指令")
    parser.add_argument("--on", action="store_true", help="开空调")
    parser.add_argument("--off", action="store_true", help="关空调")
    parser.add_argument("--temp", type=int, default=None, help="设定温度（开时生效）")
    args = parser.parse_args()

    if not settings.XIAOMI_USER or not settings.XIAOMI_PASS:
        print("❌ 请先设置环境变量 XIAOMI_USER / XIAOMI_PASS（小米账号）")
        return 1

    try:
        devices = await xiaomi_cloud.list_devices()
    except Exception as e:
        print(f"❌ 登录/拉取设备失败: {e}")
        return 1

    print(f"✅ 登录成功，共 {len(devices)} 个设备：\n")
    print(f"{'did':<24} {'model':<36} name")
    print("-" * 80)
    for d in devices:
        mark = ""
        model = d.get("model", "")
        if any(k in model for k in AC_KEYWORDS):
            mark = "  ← 空调/空调伴侣候选"
        elif any(k in model for k in SENSOR_KEYWORDS):
            mark = "  ← 温湿度计候选"
        print(f"{d.get('did',''):<24} {model:<36} {d.get('name','')}{mark}")

    if args.control:
        if not (args.on or args.off):
            print("\n⚠️ --control 需要搭配 --on 或 --off")
            return 1
        settings.XIAOMI_AC_DID = args.control  # 仅本次进程生效
        on = bool(args.on)
        print(f"\n→ 对 did={args.control} 下发 {'开' if on else '关'}空调指令…")
        try:
            result = await xiaomi_cloud.set_ac_power(on, args.temp if on else None)
            print(f"✅ 云接口返回: {result}（code=0 为成功；请打开米家 App 确认设备状态）")
        except Exception as e:
            print(f"❌ 控制失败: {e}")
            print("提示：did/siid/piid 可能不对，用 --on 前先在米家 App 确认设备在线；")
            print("      spec 属性可用环境变量 XIAOMI_AC_POWER_SIID/PIID 调整（默认 2/1）。")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
