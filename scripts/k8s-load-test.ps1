<#
.SYNOPSIS
  Gera carga DENTRO do cluster para demonstrar o autoscaling (HPA).
  Usa pods busybox (imagem do Docker Hub) definidos em k8s/load-test.

.EXAMPLE
  .\scripts\k8s-load-test.ps1          # inicia a carga
  .\scripts\k8s-load-test.ps1 -Stop    # para a carga
#>
param([switch]$Stop)

Set-Location (Split-Path -Parent $PSScriptRoot)
$manifest = "k8s/load-test/load-generator.yaml"

if ($Stop) {
    kubectl delete -f $manifest --ignore-not-found
    Write-Host "Carga interrompida. O HPA reduz as replicas apos ~2 min (janela de estabilizacao)."
    return
}

kubectl apply -f $manifest
Write-Host "Gerador de carga iniciado. Acompanhe em outro terminal:"
Write-Host "   kubectl -n supporthub get hpa -w"
Write-Host "   kubectl -n supporthub get pods -w"
