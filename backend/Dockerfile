# PetLog 后端：FastAPI + uvicorn + ffmpeg（Vlog 剪辑）
FROM python:3.12-slim

# ffmpeg：Vlog 集锦剪辑拼接依赖
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# 输出目录（Vlog 集锦视频，容器部署时挂载持久化卷）
RUN mkdir -p /app/output

ENV DATABASE_URL=sqlite:///./petlog.db
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health')" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
