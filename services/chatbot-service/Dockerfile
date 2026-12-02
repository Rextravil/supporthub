# ---------------------------------------------------------------
# chatbot-service - Chat ao vivo com bot de primeiro atendimento
# Imagem base oficial do Docker Hub: python:3.12-slim
# ---------------------------------------------------------------
FROM python:3.12-slim

# Evita arquivos .pyc e garante logs sem buffer (aparecem na hora no docker logs)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SERVICE_NAME=chatbot-service

WORKDIR /app

# Instala dependências primeiro para aproveitar o cache de camadas do Docker
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Executa como usuário sem privilégios (boa prática de segurança)
RUN useradd --create-home --uid 10001 appuser
USER 10001

EXPOSE 8000

# Healthcheck usado pelo Docker (no Kubernetes usamos liveness/readiness probes)
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=2)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
