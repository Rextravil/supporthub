<#
.SYNOPSIS
  Constrói as imagens e implanta o SupportHub no cluster Kubernetes atual.

.EXAMPLE
  .\scripts\k8s-deploy.ps1              # Docker Desktop (Kubernetes ligado)
  .\scripts\k8s-deploy.ps1 -Minikube    # minikube: também carrega as imagens no cluster
  .\scripts\k8s-deploy.ps1 -SkipBuild   # só reaplica os manifests
#>
param(
    [switch]$Minikube,
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)   # raiz do projeto

$images = @("ticket-service", "kb-service", "chatbot-service", "notification-worker", "frontend") |
    ForEach-Object { "supporthub/${_}:1.0.0" }

function Invoke-Step([string]$Title, [scriptblock]$Command) {
    Write-Host "`n==> $Title" -ForegroundColor Cyan
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "Falhou: $Title" }
}

if (-not $SkipBuild) {
    Invoke-Step "Construindo imagens Docker" { docker compose build }
}
if ($Minikube) {
    foreach ($img in $images) { Invoke-Step "Carregando $img no minikube" { minikube image load $img } }
}

Invoke-Step "Namespace, ConfigMap e Secret" { kubectl apply -f k8s/00-namespace-config.yaml }

# ConfigMaps do Grafana gerados a partir dos mesmos arquivos usados no Compose
Invoke-Step "ConfigMaps do Grafana" {
    kubectl -n supporthub create configmap grafana-datasources `
        --from-file=infra/grafana/provisioning/datasources/datasource.yml `
        --dry-run=client -o yaml | kubectl apply -f -
    kubectl -n supporthub create configmap grafana-dashboard-provider `
        --from-file=infra/grafana/provisioning/dashboards/dashboards.yml `
        --dry-run=client -o yaml | kubectl apply -f -
    kubectl -n supporthub create configmap grafana-dashboards `
        --from-file=infra/grafana/dashboards/supporthub.json `
        --dry-run=client -o yaml | kubectl apply -f -
}

Invoke-Step "Aplicando todos os manifests" { kubectl apply -f k8s/ }

foreach ($d in @("ticket-service", "kb-service", "chatbot-service", "notification-worker", "frontend", "grafana")) {
    Invoke-Step "Aguardando deployment/$d" { kubectl -n supporthub rollout status "deployment/$d" --timeout=240s }
}

kubectl -n supporthub get pods,svc,hpa

$hostAddr = if ($Minikube) { (minikube ip) } else { "localhost" }
Write-Host "`nPronto!" -ForegroundColor Green
Write-Host "  App ........ http://${hostAddr}:30080"
Write-Host "  Grafana .... http://${hostAddr}:30030  (admin / admin)"
Write-Host "  Prometheus . http://${hostAddr}:30090"
Write-Host "  Mailpit .... http://${hostAddr}:30025"
