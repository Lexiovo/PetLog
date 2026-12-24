# 后端镜像。
# 默认公开构建：python:3.12-slim + 安装 ffmpeg + pip 装依赖。
# 内部构建复用含 ffmpeg/依赖的预构建基础镜像（跳过软件源、离线校验依赖）：
#   docker build --build-arg BASE_IMAGE=<预构建基础镜像> --build-arg PREBUILT=1 ./backend
ARG BASE_IMAGE=python:3.12-slim
FROM ${BASE_IMAGE}

ARG PREBUILT=0
WORKDIR /app

COPY requirements.txt ./

# PREBUILT=1：不访问软件源，依赖若有变化立即失败，避免上线缺包；
# 默认：安装 ffmpeg 并在线安装依赖。
RUN if [ "$PREBUILT" = "1" ]; then \
      ffmpeg -version >/dev/null && pip install --no-index --disable-pip-version-check -r requirements.txt; \
    else \
      apt-get update && apt-get install -y --no-install-recommends ffmpeg \
      && rm -rf /var/lib/apt/lists/* \
      && pip install --disable-pip-version-check -r requirements.txt; \
    fi

# 基础镜像可能含旧版应用文件，先清理再复制，避免已删除的 Python 模块残留。
RUN rm -rf /app/app /app/videos/day

COPY app ./app
COPY assets/music ./assets/music

# 内置一天素材（文件名 HH_MM.mp4 = 墙钟时刻，如 18_34.mp4 = 18:34）
# 后续接摄像头视频流后可移除，改由 TEST_VIDEO_DIR / 云存储提供
COPY videos/day /app/videos/day

# 数据盘挂载到 /app/data 时，集锦按账号存入该盘持久化。
# 运行时会创建 vlogs 子目录，避免镜像里的目录被挂载盘遮住。
ENV VLOG_OUTPUT_DIR=/app/data/vlogs

ENV DATABASE_URL=sqlite:///./petlog.db
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health')" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
