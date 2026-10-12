# PetLog 后端：FastAPI + uvicorn + ffmpeg（Vlog 剪辑）
FROM python:3.12-slim

# ffmpeg：Vlog 集锦剪辑拼接依赖
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./

# pip 源：构建环境可能不通 pypi.org（apt 通、PyPI 不通是常见内网限制）。
# 依次尝试内网 Artifactory → 清华镜像 → 官方源，任一成功即止；
# 也可在流水线用 --build-arg PIP_INDEX_URL=... 指定唯一源。
ARG PIP_INDEX_URL=
RUN set -eux; \
    idxs=""; \
    if [ -n "${PIP_INDEX_URL}" ]; then idxs="${PIP_INDEX_URL}"; fi; \
    idxs="${idxs} https://pkgs.d.xiaomi.net/artifactory/api/pypi/pypi-virtual/simple https://pypi.tuna.tsinghua.edu.cn/simple https://pypi.org/simple"; \
    for idx in ${idxs}; do \
      echo ">>> pip install via ${idx}"; \
      if pip install --no-cache-dir --retries 3 --timeout 30 -i "${idx}" -r requirements.txt; then \
        echo ">>> pip install OK: ${idx}"; \
        exit 0; \
      fi; \
      echo ">>> pip install FAILED: ${idx}"; \
    done; \
    echo ">>> all pip indices failed"; \
    exit 1

COPY app ./app

# 内置一天素材（文件名 HH_MM.mp4 = 墙钟时刻，如 18_34.mp4 = 18:34）
# 后续接摄像头视频流后可移除，改由 TEST_VIDEO_DIR / 云存储提供
COPY videos/day /app/videos/day

# 内部部署平台 的 /app/data 是持久化盘；集锦按账号存入该盘。
# 运行时会创建 vlogs 子目录，避免镜像里的目录被挂载盘遮住。
ENV VLOG_OUTPUT_DIR=/app/data/vlogs

ENV DATABASE_URL=sqlite:///./petlog.db
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health')" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
