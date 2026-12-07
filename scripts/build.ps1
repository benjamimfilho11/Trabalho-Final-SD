# ============================================================
# RESILIENTSHOP - BUILD DAS IMAGENS
#
# Uso:
#   .\scripts\build.ps1               (Docker Desktop com Kubernetes)
#   .\scripts\build.ps1 -Minikube     (também carrega as imagens no Minikube)
# ============================================================

param(
    [string]$Tag = "1.0",
    [switch]$Minikube
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot

$Images = [ordered]@{
    "gateway"       = "gateway"
    "products"      = "services/products"
    "orders"        = "services/orders"
    "payments"      = "services/payments"
    "notifications" = "services/notifications"
}

foreach ($Name in $Images.Keys) {

    $Image = "resilientshop/${Name}:$Tag"
    $Context = Join-Path $Root $Images[$Name]

    Write-Host "`n>> Construindo $Image" -ForegroundColor Cyan

    docker build -t $Image $Context

    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao construir $Image"
    }

    if ($Minikube) {
        Write-Host ">> Carregando $Image no Minikube" -ForegroundColor Cyan
        minikube image load $Image

        if ($LASTEXITCODE -ne 0) {
            throw "Falha ao carregar $Image no Minikube"
        }
    }
}

Write-Host "`nImagens prontas:" -ForegroundColor Green
docker images "resilientshop/*"
