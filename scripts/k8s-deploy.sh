#!/usr/bin/env bash
# Constrói as imagens e implanta o SupportHub no cluster Kubernetes atual.
#   ./scripts/k8s-deploy.sh             # Docker Desktop / cluster que já enxerga as imagens
#   ./scripts/k8s-deploy.sh --minikube  # também carrega as imagens no minikube
set -euo pipefail
cd "$(dirname "$0")/.."

MINIKUBE=false
[[ "${1:-}" == "--minikube" ]] && MINIKUBE=true

echo "==> Construindo imagens"
docker compose build

if $MINIKUBE; then
  for s in ticket-service kb-service chatbot-service notification-worker frontend; do
    echo "==> Carregando supporthub/$s:1.0.0 no minikube"
    minikube image load "supporthub/$s:1.0.0"
  done
fi

kubectl apply -f k8s/00-namespace-config.yaml

echo "==> ConfigMaps do Grafana (a partir de infra/grafana)"
kubectl -n supporthub create configmap grafana-datasources \
  --from-file=infra/grafana/provisioning/datasources/datasource.yml --dry-run=client -o yaml | kubectl apply -f -
kubectl -n supporthub create configmap grafana-dashboard-provider \
  --from-file=infra/grafana/provisioning/dashboards/dashboards.yml --dry-run=client -o yaml | kubectl apply -f -
kubectl -n supporthub create configmap grafana-dashboards \
  --from-file=infra/grafana/dashboards/supporthub.json --dry-run=client -o yaml | kubectl apply -f -

echo "==> Aplicando manifests"
kubectl apply -f k8s/

for d in ticket-service kb-service chatbot-service notification-worker frontend grafana; do
  kubectl -n supporthub rollout status "deployment/$d" --timeout=240s
done

kubectl -n supporthub get pods,svc,hpa
HOST=localhost; $MINIKUBE && HOST=$(minikube ip)
echo
echo "App ........ http://$HOST:30080"
echo "Grafana .... http://$HOST:30030 (admin/admin)"
echo "Prometheus . http://$HOST:30090"
echo "Mailpit .... http://$HOST:30025"
