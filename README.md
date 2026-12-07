# ResilientShop

Trabalho Final de Sistemas Distribuídos (UFPI, Prof. Dr. José Torres Neto).

Loja virtual em microsserviços (Python/FastAPI, SQLite, Docker e
Kubernetes), usada pelo terminal, para demonstrar comunicação distribuída,
orquestração e recuperação de falhas.

Arquitetura e decisões: [docs/architecture.md](docs/architecture.md).

## Estrutura

```
client/      cliente de terminal (fala só com o gateway)
gateway/     API Gateway (porta 8000)
services/    products, orders, payments, notifications
k8s/         manifestos do Kubernetes
scripts/     build.ps1, deploy.ps1, demo.ps1
tests/       testes com pytest
docs/        documentação da arquitetura
```

## Pré-requisitos

Python 3.13, Git, Docker Desktop iniciado e, para a parte de Kubernetes,
o Kubernetes do Docker Desktop habilitado (ou Minikube) e o `kubectl`.

## 1. Testes

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest -v
```

Os testes não precisam de Docker: usam bancos temporários e simulam os
serviços vizinhos.

## 2. Docker Compose

```powershell
docker compose up -d --build --remove-orphans
docker compose ps
python client/main.py
```

Espere os cinco serviços ficarem `healthy` antes de abrir o menu.
Para parar e voltar sem perder dados: `docker compose stop` e
`docker compose start` (não use `docker compose down -v`, que apaga os
volumes).

Falhas controladas (em outro terminal):

```powershell
docker compose stop notifications   # compra continua confirmada, com aviso
docker compose start notifications
docker compose stop payments        # erro controlado e estoque devolvido
docker compose start payments
```

## 3. Kubernetes

Pare o Compose antes (`docker compose stop`) para liberar a porta 8000.

```powershell
.\scripts\build.ps1            # no Minikube: .\scripts\build.ps1 -Minikube
.\scripts\deploy.ps1
kubectl get pods -n resilientshop
```

Para usar o cliente:

```powershell
kubectl port-forward -n resilientshop svc/gateway 8000:8000
python client/main.py          # em outro terminal
```

O gateway também fica em http://localhost:30080 (NodePort). Os
experimentos usam esse endereço porque o `port-forward` prende todas as
requisições em um único pod e não mostraria o balanceamento.

Se o PowerShell bloquear os scripts:
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.

Para remover tudo do cluster (inclusive os dados):
`.\scripts\deploy.ps1 -Delete`.

## 4. Experimentos

```powershell
.\scripts\demo.ps1 -Experimento status
.\scripts\demo.ps1 -Experimento compra
.\scripts\demo.ps1 -Experimento selfhealing            # exclui o pod de products
.\scripts\demo.ps1 -Experimento selfhealing -Servico gateway
.\scripts\demo.ps1 -Experimento escala -Replicas 2     # escala manual do gateway
.\scripts\demo.ps1 -Experimento balanceamento
.\scripts\demo.ps1 -Experimento liveness
.\scripts\demo.ps1 -Experimento readiness
.\scripts\demo.ps1 -Experimento notificacoes
```

Os tempos de recuperação, erros e contagens ficam em
`evidencias/resultados.csv`. Para voltar o gateway a 1 réplica:
`kubectl scale deployment/gateway --replicas=1 -n resilientshop`.
