<#
.SYNOPSIS
  Abre o acesso local ao SupportHub rodando no Kubernetes (kubectl port-forward).

  Necessário quando o cluster é do tipo "kind" (padrão do Docker Desktop
  recente): nele os NodePorts (30080, 30030...) não ficam acessíveis no
  localhost. O port-forward cria um túnel do seu PC até o Service no cluster.

  Deixe esta janela aberta durante a demonstração; Ctrl+C encerra os túneis.
  (Não rode junto com o Docker Compose: as portas são as mesmas.)

.EXAMPLE
  .\scripts\k8s-port-forward.ps1
#>
$forwards = @(
    @{ Svc = "frontend";   Local = 8080; Remote = 80;   Name = "App" },
    @{ Svc = "grafana";    Local = 3000; Remote = 3000; Name = "Grafana (admin/admin)" },
    @{ Svc = "prometheus"; Local = 9090; Remote = 9090; Name = "Prometheus" },
    @{ Svc = "mailpit";    Local = 8025; Remote = 8025; Name = "Mailpit" }
)

$jobs = foreach ($f in $forwards) {
    Start-Job -Name $f.Svc -ArgumentList $f.Svc, $f.Local, $f.Remote -ScriptBlock {
        param($svc, $local, $remote)
        # Reabre o túnel se ele cair (ex.: pod recriado pelo HPA ou rollout)
        while ($true) {
            kubectl -n supporthub port-forward "svc/$svc" "${local}:${remote}" | Out-Null
            Start-Sleep -Seconds 2
        }
    }
}

Write-Host "Tuneis abertos:" -ForegroundColor Green
foreach ($f in $forwards) { Write-Host ("  {0,-24} http://localhost:{1}" -f $f.Name, $f.Local) }
Write-Host "`nCtrl+C para encerrar."

try {
    while ($true) { Start-Sleep -Seconds 5 }
} finally {
    $jobs | Stop-Job -PassThru | Remove-Job
    Get-CimInstance Win32_Process -Filter "Name = 'kubectl.exe'" |
        Where-Object { $_.CommandLine -like "*port-forward*supporthub*" -or $_.CommandLine -like "*supporthub*port-forward*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue }
    Write-Host "Tuneis encerrados."
}
