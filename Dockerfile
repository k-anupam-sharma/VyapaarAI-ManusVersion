FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=3000
RUN groupadd --system app && useradd --system --gid app --home-dir /app app
COPY --chown=app:app public/ ./public/
COPY --chown=app:app scripts/ ./scripts/
USER app
EXPOSE 3000
CMD ["python3", "scripts/serve.py"]
