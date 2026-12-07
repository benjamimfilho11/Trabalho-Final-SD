# ============================================================
# RESILIENTSHOP - EXPERIMENTOS NO KUBERNETES
#
# Uso:
#   .\scripts\demo.ps1 -Experimento status
#   .\scripts\demo.ps1 -Experimento compra
#   .\scripts\demo.ps1 -Experimento selfhealing [-Servico products]
#   .\scripts\demo.ps1 -Experimento escala [-Replicas 2]
#   .\scripts\demo.ps1 -Experimento balanceamento
#   .\scripts\demo.ps1 -Experimento liveness
#   .\scripts\demo.ps1 -Experimento readiness
#   .\scripts\demo.ps1 -Experimento notificacoes
#   .\scripts\demo.ps1 -Experimento todos
#
# Usa o gateway pela NodePort (http://localhost:30080): assim cada
# requisição abre uma conexão nova e pode cair em outro pod.
# Os resultados também são gravados em evidencias/resultados.csv.
# ============================================================

param(
    [ValidateSet(
        "status", "compra", "selfhealing", "escala", "balanceamento",
        "liveness", "readiness", "notificacoes", "todos"
    )]
    [string]$Experimento = "status",

    [ValidateSet("products", "orders", "payments", "notifications", "gateway")]
    [string]$Servico = "products",

    [int]$Replicas = 2,

    [string]$GatewayUrl = "http://localhost:30080"
)

$ErrorActionPreference = "Stop"

$Namespace = "resilientshop"
$Root = Split-Path -Parent $PSScriptRoot
$EvidenceDir = Join-Path $Root "evidencias"
$EvidenceFile = Join-Path $EvidenceDir "resultados.csv"


# ============================================================
# FUNÇÕES AUXILIARES
# ============================================================

function Write-Step([string]$Text) {
    Write-Host "`n=== $Text ===" -ForegroundColor Cyan
}

function Save-Evidence([string]$Experiment, [string]$Metric, $Value) {
    if (-not (Test-Path $EvidenceDir)) {
        New-Item -ItemType Directory -Path $EvidenceDir | Out-Null
    }

    if (-not (Test-Path $EvidenceFile)) {
        "data_hora;experimento;metrica;valor" | Out-File $EvidenceFile -Encoding utf8
    }

    $Now = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    "$Now;$Experiment;$Metric;$Value" | Out-File $EvidenceFile -Append -Encoding utf8

    Write-Host "  [evidência] $Metric = $Value" -ForegroundColor Green
}

function Get-Pods([string]$App) {
    $Json = kubectl -n $Namespace get pods -l "app=$App" -o json | Out-String | ConvertFrom-Json

    foreach ($Pod in $Json.items) {
        $ReadyCondition = $Pod.status.conditions | Where-Object { $_.type -eq "Ready" }

        $Restarts = 0
        if ($Pod.status.containerStatuses) {
            $Restarts = $Pod.status.containerStatuses[0].restartCount
        }

        [pscustomobject]@{
            Nome       = $Pod.metadata.name
            Pronto     = ($ReadyCondition.status -eq "True")
            Reinicios  = $Restarts
            Encerrando = [bool]$Pod.metadata.deletionTimestamp
        }
    }
}

function Get-FirstReadyPod([string]$App) {
    $Pod = Get-Pods $App | Where-Object { $_.Pronto -and -not $_.Encerrando } | Select-Object -First 1

    if (-not $Pod) {
        throw "Nenhum pod pronto de '$App'."
    }

    return $Pod.Nome
}

function Invoke-Chaos([string]$Pod, [string]$Action) {
    # Executa dentro do pod de products para atingir exatamente ele.
    $Code = "import urllib.request as u; print(u.urlopen(u.Request('http://localhost:8001/chaos/$Action', method='POST')).read().decode())"
    kubectl -n $Namespace exec $Pod -- python -c $Code
}

function Test-Request([string]$Path) {
    try {
        Invoke-RestMethod -Uri "$GatewayUrl$Path" -DisableKeepAlive -TimeoutSec 3 | Out-Null
        return $true
    }
    catch {
        return $false
    }
}

function Get-ProductId {
    # O catálogo começa vazio: cadastra um produto se precisar.
    $Products = @(Invoke-RestMethod "$GatewayUrl/api/products/products")
    $Available = $Products | Where-Object { $_.stock -gt 0 } | Select-Object -First 1

    if ($Available) {
        return $Available.id
    }

    $Body = @{
        name        = "Fone Bluetooth"
        description = "Fone sem fio com estojo de carregamento."
        price       = "129.90"
        stock       = 25
    } | ConvertTo-Json

    $Created = Invoke-RestMethod -Method Post -Uri "$GatewayUrl/api/products/products" `
        -ContentType "application/json; charset=utf-8" -Body $Body

    return $Created.id
}

function New-Order {
    $Body = @{
        product_id               = (Get-ProductId)
        quantity                 = 1
        simulate_payment_failure = $false
    } | ConvertTo-Json

    return Invoke-RestMethod -Method Post -Uri "$GatewayUrl/api/orders/orders" `
        -ContentType "application/json" -Body $Body -TimeoutSec 30
}


# ============================================================
# EXPERIMENTOS
# ============================================================

function Show-Status {
    Write-Step "Estado do cluster"
    kubectl -n $Namespace get deployments,pods,services,pvc
}

function Test-Purchase {
    Write-Step "Compra pelo gateway ($GatewayUrl)"

    $Order = New-Order
    $Order | Format-List

    Save-Evidence "compra" "status_pedido_$($Order.id)" $Order.status
}

function Test-SelfHealing {
    Write-Step "Self-healing: excluindo o pod de $Servico"

    $Victim = Get-FirstReadyPod $Servico
    $Desired = 1
    if ($Servico -eq "gateway") {
        $Desired = @(Get-Pods "gateway" | Where-Object { $_.Pronto }).Count
    }

    Write-Host "Pod removido: $Victim"
    Get-Pods $Servico | Format-Table

    $HealthPath = "/api/$Servico/health"
    if ($Servico -eq "gateway") { $HealthPath = "/health" }

    $Ok = 0
    $Failed = 0
    $Watch = [System.Diagnostics.Stopwatch]::StartNew()

    kubectl -n $Namespace delete pod $Victim --wait=false | Out-Null

    while ($true) {
        if (Test-Request $HealthPath) { $Ok++ } else { $Failed++ }

        $Ready = @(Get-Pods $Servico | Where-Object {
            $_.Pronto -and -not $_.Encerrando -and $_.Nome -ne $Victim
        })

        if ($Ready.Count -ge $Desired) { break }

        if ($Watch.Elapsed.TotalSeconds -gt 120) {
            throw "O pod não foi substituído em 120 s."
        }

        Start-Sleep -Milliseconds 500
    }

    $Watch.Stop()
    Get-Pods $Servico | Format-Table

    Save-Evidence "selfhealing_$Servico" "tempo_recuperacao_s" ([math]::Round($Watch.Elapsed.TotalSeconds, 1))
    Save-Evidence "selfhealing_$Servico" "requisicoes_ok" $Ok
    Save-Evidence "selfhealing_$Servico" "requisicoes_com_erro" $Failed

    if ($Servico -eq "products") {
        # O SQLite está no volume persistente: os produtos continuam lá.
        $Count = @(Invoke-RestMethod "$GatewayUrl/api/products/products").Count
        Save-Evidence "selfhealing_$Servico" "produtos_apos_recuperacao" $Count
    }
}

function Test-LoadBalancing([int]$Count = 20) {
    Write-Step "Balanceamento entre os pods do gateway ($Count requisições)"

    $Pods = @{}
    $Errors = 0

    for ($i = 1; $i -le $Count; $i++) {
        try {
            $Response = Invoke-RestMethod -Uri "$GatewayUrl/health" -DisableKeepAlive -TimeoutSec 3
            $Pods[$Response.pod] += 1
        }
        catch {
            $Errors++
        }
    }

    $Pods.GetEnumerator() | Sort-Object Name | Format-Table Name, Value -AutoSize

    foreach ($Entry in $Pods.GetEnumerator()) {
        Save-Evidence "balanceamento" "respostas_$($Entry.Name)" $Entry.Value
    }

    Save-Evidence "balanceamento" "erros" $Errors
}

function Test-Scaling {
    Write-Step "Escala manual do gateway para $Replicas réplicas (não é HPA)"

    $Watch = [System.Diagnostics.Stopwatch]::StartNew()

    kubectl -n $Namespace scale deployment/gateway "--replicas=$Replicas"
    kubectl -n $Namespace rollout status deployment/gateway --timeout=120s

    $Watch.Stop()
    Get-Pods "gateway" | Format-Table

    Save-Evidence "escala" "tempo_ate_${Replicas}_replicas_s" ([math]::Round($Watch.Elapsed.TotalSeconds, 1))

    Test-LoadBalancing
}

function Test-Liveness {
    Write-Step "Liveness probe: marcando products como não saudável"

    $Pod = Get-FirstReadyPod "products"
    $Before = (Get-Pods "products" | Where-Object { $_.Nome -eq $Pod }).Reinicios

    Write-Host "Pod: $Pod (reinícios antes: $Before)"
    Invoke-Chaos $Pod "unhealthy"

    $Watch = [System.Diagnostics.Stopwatch]::StartNew()

    while ($true) {
        $Current = Get-Pods "products" | Where-Object { $_.Nome -eq $Pod }

        if ($Current.Reinicios -gt $Before -and $Current.Pronto) { break }

        if ($Watch.Elapsed.TotalSeconds -gt 120) {
            throw "O container não foi reiniciado em 120 s."
        }

        Start-Sleep -Seconds 1
    }

    $Watch.Stop()
    Get-Pods "products" | Format-Table

    Write-Host "Eventos do pod:"
    kubectl -n $Namespace get events --field-selector "involvedObject.name=$Pod" --sort-by=.lastTimestamp

    Save-Evidence "liveness" "tempo_ate_reinicio_e_pronto_s" ([math]::Round($Watch.Elapsed.TotalSeconds, 1))
}

function Test-Readiness {
    Write-Step "Readiness probe: tirando products do tráfego"

    $Pod = Get-FirstReadyPod "products"
    Write-Host "Pod: $Pod"

    Invoke-Chaos $Pod "unready"

    $Watch = [System.Diagnostics.Stopwatch]::StartNew()

    while ((Get-Pods "products" | Where-Object { $_.Nome -eq $Pod }).Pronto) {
        if ($Watch.Elapsed.TotalSeconds -gt 60) {
            throw "O pod continuou pronto após 60 s."
        }
        Start-Sleep -Milliseconds 500
    }

    $Watch.Stop()
    Save-Evidence "readiness" "tempo_ate_sair_do_service_s" ([math]::Round($Watch.Elapsed.TotalSeconds, 1))

    Get-Pods "products" | Format-Table

    Write-Host "Endpoints do Service products (o pod não aparece como pronto):"
    kubectl -n $Namespace get endpointslices -l "kubernetes.io/service-name=products" -o wide

    $Failed = 0
    for ($i = 1; $i -le 5; $i++) {
        if (-not (Test-Request "/api/products/products")) { $Failed++ }
    }

    Save-Evidence "readiness" "requisicoes_recusadas_de_5" $Failed

    $Restarts = (Get-Pods "products" | Where-Object { $_.Nome -eq $Pod }).Reinicios
    Save-Evidence "readiness" "reinicios_do_pod" $Restarts

    Write-Step "Devolvendo products ao tráfego"
    Invoke-Chaos $Pod "ready"

    while (-not (Get-Pods "products" | Where-Object { $_.Nome -eq $Pod }).Pronto) {
        Start-Sleep -Milliseconds 500
    }

    Get-Pods "products" | Format-Table
}

function Test-NotificationFailure {
    Write-Step "Tolerância a falhas: notificações fora do ar"

    # Garante o produto antes de derrubar o serviço.
    Get-ProductId | Out-Null

    kubectl -n $Namespace scale deployment/notifications --replicas=0

    while (@(Get-Pods "notifications").Count -gt 0) {
        Start-Sleep -Milliseconds 500
    }

    Write-Host "Notificações com 0 réplicas. Realizando uma compra..."

    try {
        $Order = New-Order
        $Order | Format-List

        Save-Evidence "notificacoes" "status_pedido" $Order.status
        Save-Evidence "notificacoes" "notification_status" $Order.notification_status
    }
    finally {
        Write-Step "Restaurando o serviço de notificações"
        kubectl -n $Namespace scale deployment/notifications --replicas=1
        kubectl -n $Namespace rollout status deployment/notifications --timeout=120s
    }
}


# ============================================================
# EXECUÇÃO
# ============================================================

switch ($Experimento) {
    "status"        { Show-Status }
    "compra"        { Test-Purchase }
    "selfhealing"   { Test-SelfHealing }
    "escala"        { Test-Scaling }
    "balanceamento" { Test-LoadBalancing }
    "liveness"      { Test-Liveness }
    "readiness"     { Test-Readiness }
    "notificacoes"  { Test-NotificationFailure }
    "todos" {
        Show-Status
        Test-Purchase
        Test-SelfHealing
        Test-Scaling
        Test-Liveness
        Test-Readiness
        Test-NotificationFailure
    }
}
