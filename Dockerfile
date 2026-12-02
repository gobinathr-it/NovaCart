FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY pyproject.toml .
COPY app ./app
COPY admin_portal ./admin_portal
COPY evals ./evals
RUN pip install --no-cache-dir .

RUN mkdir -p /data/faiss

EXPOSE 8001
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
