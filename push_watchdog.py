"""推流看门狗：ffmpeg 推流到 SRS，断流自动重连。

用法：python push_watchdog.py
监控逻辑：ffmpeg 进程退出，或 SRS 里没有 test 流，就自动重启推流。
"""
import os
import subprocess
import time
import urllib.request

FFMPEG = r"D:\PetLog\ffmpeg\ffmpeg.exe"
CAM_IP = os.getenv("CAM_HOST", "192.168.1.101")
SRS_IP = os.getenv("SRS_HOST", "192.168.1.100")
RTSP_URL = f"rtsp://admin:REDACTED_PASSWORD@{CAM_IP}:554/stream1"
RTMP_URL = f"rtmp://{SRS_IP}:1935/live/test"
SRS_API = f"http://{SRS_IP}:1985/api/v1/streams/"


def now():
    return time.strftime("%H:%M:%S")


def check_stream_alive():
    """SRS 里是否还有 test 流。"""
    try:
        with urllib.request.urlopen(SRS_API, timeout=5) as r:
            body = r.read().decode("utf-8", "ignore")
            return '"name":"test"' in body
    except Exception:
        return False


def start_push():
    return subprocess.Popen(
        [FFMPEG, "-loglevel", "error", "-rtsp_transport", "tcp",
         "-i", RTSP_URL, "-c", "copy", "-f", "flv", RTMP_URL],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def main():
    print(f"[{now()}] 推流看门狗启动（Ctrl+C 停止）")
    while True:
        proc = start_push()
        print(f"[{now()}] ffmpeg 推流启动 pid={proc.pid}")
        time.sleep(15)  # 等推流建立
        while True:
            time.sleep(20)
            if proc.poll() is not None:
                print(f"[{now()}] ffmpeg 退出，重启推流")
                break
            if not check_stream_alive():
                print(f"[{now()}] SRS 无流，重启推流")
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except Exception:
                    proc.kill()
                break


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"[{now()}] 已停止")
