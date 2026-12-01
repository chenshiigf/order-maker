# =========================================================
# Stage 1: 前端构建阶段（使用轻量 Node 镜像编译 Vue 静态资源）
# =========================================================
FROM node:22-alpine AS frontend-builder

WORKDIR /build/frontend

# 先复制依赖清单利用 Docker 构建缓存，package.json 没变就不必重装依赖
COPY frontend/package.json ./
RUN npm install --no-audit --no-fund

# 复制前端源码并打包成纯静态文件 (dist/)
COPY frontend/ ./
RUN npm run build


# =========================================================
# Stage 2: 最终运行阶段（仅包含 Python + 后端 + 编译后的前端）
# =========================================================
FROM python:3.12-slim

# 避免 Python 生成 .pyc 缓存并让日志实时打印
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

# 安装 Python 后端依赖
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# 复制后端代码、测试和模板目录
COPY backend/app ./app
COPY backend/tests ./tests
COPY templates ./templates

# 从 Stage 1 拷贝编译好的前端静态文件
COPY --from=frontend-builder /build/frontend/dist ./frontend_dist

# 创建非 root 运行用户与临时会话目录
RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /tmp/quote_sessions /app/templates \
    && chown -R appuser:appuser /app /tmp/quote_sessions

USER appuser

EXPOSE 8000

# Docker 健康检查：每 30 秒访问一次 /api/health
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
