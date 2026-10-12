# 复用已成功构建的后端镜像（含 ffmpeg 和 Python 依赖）。
# 内部部署平台 的 Kaniko 构建未启用镜像层缓存，直接从 python:3.12-slim 构建会反复下载 ffmpeg。
# 升级 requirements.txt 时先更新这个固定的基础镜像，再改下面的镜像地址。
FROM registry.example.internal/petlog/petlog-api:staging-REDACTED

WORKDIR /app

COPY requirements.txt ./

# 不访问软件源；依赖若有变化立即失败，避免上线缺包。
RUN ffmpeg -version >/dev/null && pip install --no-index --disable-pip-version-check -r requirements.txt

# 基础镜像含旧版应用文件，先清理再复制，避免已删除的 Python 模块残留。
RUN rm -rf /app/app /app/videos/day

COPY app ./app
COPY assets/music ./assets/music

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
