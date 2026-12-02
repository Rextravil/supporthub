# ---------------------------------------------------------------
# frontend - Interface web + API Gateway (Nginx)
# Imagem base oficial do Docker Hub: nginx:1.27-alpine
# ---------------------------------------------------------------
FROM nginx:1.27-alpine

# Substitui a configuração padrão pela nossa (proxy para os microsserviços)
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Arquivos estáticos da aplicação
COPY index.html app.js style.css /usr/share/nginx/html/

EXPOSE 80

HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
  CMD wget -qO- http://127.0.0.1/healthz || exit 1
