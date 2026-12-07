# ============================================================
# RESILIENTSHOP - DEPLOY NO KUBERNETES
#
# Uso:
#   .\scripts\deploy.ps1
#   .\scripts\deploy.ps1 -Delete      (remove tudo, inclusive os dados)
#
# Antes, construa as imagens com .\scripts\build.ps1
# ============================================================

param(
    [switch]$Delete
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$K8s = Join-Path $Root "k8s"
$Namespace = "resilientshop"

function Invoke-Kubectl {
    kubectl @args

    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao executar: kubectl $args"
    }
}

if ($Delete) {
    Write-Host "Removendo o namespace $Namespace (inclusive os volumes)..." -ForegroundColor Yellow
    kubectl delete namespace $Namespace --ignore-not-found
    exit 0
}

Write-Host "`n>> Namespace" -ForegroundColor Cyan
Invoke-Kubectl apply -f (Join-Path $K8s "namespace.yaml")

$Services = @("products", "payments", "notifications", "orders", "gateway")

Write-Host "`n>> Microsserviços" -ForegroundColor Cyan

foreach ($Service in $Services) {
    Invoke-Kubectl apply -f (Join-Path $K8s "$Service.yaml")
}

foreach ($Service in $Services) {
    Invoke-Kubectl -n $Namespace rollout status "deployment/$Service" --timeout=180s
}

Write-Host "`n>> Estado do cluster" -ForegroundColor Cyan
kubectl -n $Namespace get deployments,pods,services,pvc

Write-Host "`nGateway disponível em http://localhost:30080 (NodePort)" -ForegroundColor Green
Write-Host "Para usar o cliente na porta 8000 (pare o Compose antes):"
Write-Host "  kubectl port-forward -n $Namespace svc/gateway 8000:8000"
Write-Host "  python client/main.py"
