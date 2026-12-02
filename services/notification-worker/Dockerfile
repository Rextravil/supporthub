# ---------------------------------------------------------------
# notification-worker - Consome eventos do Redis e envia e-mails
# Imagem base oficial do Docker Hub: python:3.12-slim
# ---------------------------------------------------------------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SERVICE_NAME=notification-worker

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY worker.py notifications.py ./

RUN useradd --create-home --uid 10001 appuser
USER 10001

# Porta onde o worker expõe /metrics para o Prometheus
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/metrics', timeout=2)"

CMD ["python", "worker.py"]
