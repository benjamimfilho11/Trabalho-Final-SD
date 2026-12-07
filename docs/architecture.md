# Arquitetura da ResilientShop

## Componentes

```mermaid
flowchart LR
    C[Cliente de terminal<br/>client/main.py] -->|HTTP| G[API Gateway<br/>sem banco, escalável]
    G --> P[Products]
    G --> O[Orders]
    G --> PA[Payments]
    G --> N[Notifications]
    O -->|consulta e reserva| P
    O -->|pagamento simulado| PA
    O -.->|melhor esforço| N
    P --- DP[(products.db)]
    O --- DO[(orders.db)]
    PA --- DPA[(payments.db)]
    N --- DN[(notifications.db)]
```

| Componente | Porta | Réplicas (k8s) | Banco | Responsabilidade |
|---|---|---|---|---|
| gateway | 8000 (NodePort 30080) | 1, escalável | nenhum | Encaminha `/api/{serviço}/...` |
| products | 8001 | 1 | SQLite em volume | Catálogo e estoque |
| orders | 8002 | 1 | SQLite em volume | Coordena a compra |
| payments | 8003 | 1 | SQLite em volume | Pagamento fictício |
| notifications | 8004 | 1 | SQLite em volume | Registro de avisos |

Todos os serviços usam Python com FastAPI. A documentação automática
(Swagger/ReDoc) está desligada: a aplicação é usada só pelo cliente de
terminal.

## Comunicação

- Cliente → gateway → serviços: REST/HTTP síncrono, com JSON.
- Dentro do cluster, cada serviço é encontrado pelo nome do seu `Service`
  (DNS do Kubernetes), por exemplo `http://products:8001`. No Compose, o
  nome do serviço cumpre o mesmo papel.
- O `/health` de cada serviço devolve o campo `pod` (nome do pod ou do
  container), usado para mostrar qual réplica respondeu.

## Fluxo de compra

1. `orders` consulta o produto e calcula o total no servidor.
2. Reserva o estoque (`UPDATE ... WHERE stock >= quantidade`, atômico).
3. Grava o pedido como `processing`.
4. Chama `payments` e trata o resultado:

| Resultado do pagamento | Estoque | Status do pedido | HTTP |
|---|---|---|---|
| Aprovado | mantém | `confirmed` | 201 |
| Recusado | devolve | `payment_failed` | 402 |
| Serviço fora do ar / erro | devolve | `payment_error` | 503 |
| Sem resposta (timeout de leitura) | **mantém** | `payment_unknown` | 504 |
| Devolução de estoque falhou | — | `compensation_pending` | 402/503 |

O caso do timeout é tratado à parte porque o pagamento pode ter sido
aprovado mesmo sem a resposta chegar. Devolver o estoque nessa situação
poderia liberar um item já pago; por isso o pedido fica para conferência.

5. Com o pedido confirmado, tenta registrar a notificação. Se falhar, a
   compra continua confirmada e a resposta traz
   `notification_status: "failed"`.

Chamadas internas usam timeout (5 s; conexão em 2 s). Operações de escrita
não são repetidas automaticamente, porque não há controle de idempotência.

## Kubernetes

| Mecanismo | Configuração | Demonstração |
|---|---|---|
| Self-healing | `Deployment` recria o pod excluído | `demo.ps1 -Experimento selfhealing` |
| Persistência | um `PersistentVolumeClaim` por serviço com banco | produtos continuam após o self-healing |
| Escala manual | `kubectl scale deployment/gateway` (não é HPA) | `demo.ps1 -Experimento escala` |
| Balanceamento | `Service` distribui entre os pods do gateway | `demo.ps1 -Experimento balanceamento` |
| Liveness probe | `GET /health`; 3 falhas → reinício | `demo.ps1 -Experimento liveness` |
| Readiness probe | `GET /ready` (testa o banco); falha → sai do Service | `demo.ps1 -Experimento readiness` |
| Tolerância a falhas | notificação em melhor esforço | `demo.ps1 -Experimento notificacoes` |
| Limites de recursos | `requests`/`limits` de CPU e memória | `kubectl describe pod` |

`products` tem rotas usadas apenas nos experimentos: `POST /chaos/unhealthy`
(faz o liveness falhar), `POST /chaos/unready` e `POST /chaos/ready`. O
`demo.ps1` as chama com `kubectl exec` dentro do pod.

## Decisões

- **Uma réplica por serviço com banco.** Cada serviço guarda os dados em um
  arquivo SQLite. Com duas réplicas haveria dois arquivos (ou dois processos
  disputando o mesmo), e os dados divergiriam. Só o gateway, que não tem
  estado, é escalado.
- **Estratégia `Recreate`** nos serviços com banco: numa atualização, o pod
  antigo é encerrado antes do novo subir.
- **Catálogo vazio no início.** Os produtos são cadastrados pelo menu do
  cliente.

## Limitações

- O cluster é local (um nó) e cada serviço com banco tem uma réplica: durante
  a substituição de um pod, aquele serviço fica indisponível por alguns
  segundos. Os experimentos mostram recuperação de pods, não alta
  disponibilidade.
- Pedidos `payment_unknown` precisam de conferência manual; não há
  reconciliação automática com o serviço de pagamentos.
- A notificação não tem reenvio.
- `/health` indica que o processo responde; quem verifica o banco é o
  `/ready`.
- `database/init.sql` e `k8s/postgres.yaml` são da proposta anterior com
  PostgreSQL e não são usados.
