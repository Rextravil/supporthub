<#
.SYNOPSIS
  Gera tráfego de demonstração (chamados, buscas e conversas no chat)
  para popular o painel do agente e os gráficos do Grafana.

.EXAMPLE
  .\scripts\demo-traffic.ps1                          # Docker Compose (porta 8080)
  .\scripts\demo-traffic.ps1 -BaseUrl http://localhost:30080 -Rounds 50   # Kubernetes
#>
param(
    [string]$BaseUrl = "http://localhost:8080",
    [int]$Rounds = 20
)

$ErrorActionPreference = "Continue"

$tickets = @(
    @{ subject = "Sistema fora do ar"; description = "Desde as 9h ninguem consegue acessar" },
    @{ subject = "Erro ao gerar relatório"; description = "Aparece erro 500 ao exportar" },
    @{ subject = "Duvida sobre planos"; description = "Como faco para mudar para o plano anual?" },
    @{ subject = "Cobranca indevida"; description = "Fui cobrado duas vezes este mes" },
    @{ subject = "Trocar e-mail da conta"; description = "Quero usar outro endereço" }
)
$questions = @("esqueci minha senha", "como cancelo a assinatura", "nota fiscal",
               "como integrar com a api", "meu cartao foi recusado", "qual a cor do ceu?")
$names = @("Maria Silva", "Joao Souza", "Carla Dias", "Pedro Lima")

function Send-Json($Path, $Body) {
    Invoke-RestMethod -Method Post -Uri "$BaseUrl$Path" -ContentType "application/json; charset=utf-8" `
        -Body ([System.Text.Encoding]::UTF8.GetBytes(($Body | ConvertTo-Json -Compress)))
}

for ($i = 1; $i -le $Rounds; $i++) {
    $t = $tickets | Get-Random
    $n = $names | Get-Random
    $email = ($n.ToLower() -replace " ", ".") + "@example.com"
    try {
        $created = Send-Json "/api/tickets" @{
            subject = $t.subject; description = $t.description
            customer_name = $n; customer_email = $email; channel = "portal"
        }
        Write-Host "[$i] chamado #$($created.id) prioridade=$($created.priority) agente=$($created.assigned_to)"
        if ((Get-Random -Maximum 3) -eq 0) {
            Invoke-RestMethod -Method Patch -Uri "$BaseUrl/api/tickets/$($created.id)" `
                -ContentType "application/json" -Body '{"status":"resolvido"}' | Out-Null
        }
    } catch { Write-Warning "Falha ao abrir chamado: $_" }

    $q = $questions | Get-Random
    try {
        $r = Send-Json "/api/chat" @{ message = $q }
        Write-Host "     chat '$q' -> intent=$($r.intent)"
        Invoke-RestMethod -Uri "$BaseUrl/api/kb/search?q=$([uri]::EscapeDataString($q))" | Out-Null
    } catch { Write-Warning "Falha no chat: $_" }
}
Write-Host "`nConcluido. Veja o Grafana e o Mailpit." -ForegroundColor Green
