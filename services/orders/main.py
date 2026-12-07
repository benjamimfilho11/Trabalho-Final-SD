import os
import socket
from contextlib import asynccontextmanager
from decimal import Decimal

import httpx

from fastapi import FastAPI, Depends, HTTPException, status
from pydantic import BaseModel, Field, ConfigDict

from sqlalchemy import String, Integer, Numeric, select
from sqlalchemy.orm import Mapped, mapped_column, Session

from database import Base, init_db, check_db, get_db


# Nome do pod (Kubernetes) ou do container (Compose).
POD_NAME = socket.gethostname()


# ==========================================
# ENDEREÇOS DOS MICROSSERVIÇOS
# ==========================================

PRODUCTS_URL = os.getenv(
    "PRODUCTS_URL",
    "http://localhost:8001"
)

PAYMENTS_URL = os.getenv(
    "PAYMENTS_URL",
    "http://localhost:8003"
)

NOTIFICATIONS_URL = os.getenv(
    "NOTIFICATIONS_URL",
    "http://localhost:8004"
)


# ==========================================
# MODELO DO BANCO DE DADOS
# ==========================================

class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)

    product_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    total: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending"
    )


# ==========================================
# ESQUEMAS DE VALIDAÇÃO
# ==========================================

class OrderCreate(BaseModel):
    product_id: int = Field(gt=0)

    quantity: int = Field(gt=0)

    simulate_payment_failure: bool = False


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    quantity: int
    total: Decimal
    status: str

    # Preenchido apenas na criação do pedido:
    # "sent" ou "failed" (notificação em melhor esforço).
    notification_status: str | None = None


# ==========================================
# INICIALIZAÇÃO
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Orders Service",
    description="Microsserviço responsável pela coordenação dos pedidos.",
    version="1.0.0",
    lifespan=lifespan,
    # Sem Swagger: a aplicação é usada apenas pelo cliente de terminal.
    docs_url=None,
    redoc_url=None,
    openapi_url=None
)


# ==========================================
# FUNÇÕES AUXILIARES
# ==========================================

async def release_stock(
    client: httpx.AsyncClient,
    product_id: int,
    quantity: int
) -> bool:

    try:
        response = await client.post(
            f"{PRODUCTS_URL}/products/{product_id}/release",
            json={"quantity": quantity}
        )

        response.raise_for_status()

        return True

    except (httpx.HTTPError, httpx.InvalidURL):
        return False


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "orders",
        "pod": POD_NAME
    }


@app.get("/ready")
def ready():

    if not check_db():
        raise HTTPException(
            status_code=503,
            detail="Banco de dados indisponível"
        )

    return {
        "status": "ready",
        "service": "orders",
        "pod": POD_NAME
    }


# ==========================================
# CRIAÇÃO E PROCESSAMENTO DE PEDIDOS
# ==========================================

@app.post(
    "/orders",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED
)
async def create_order(
    data: OrderCreate,
    db: Session = Depends(get_db)
):

    timeout = httpx.Timeout(
        timeout=5.0,
        connect=2.0
    )

    async with httpx.AsyncClient(timeout=timeout) as client:

        # 1. Consulta o produto no catálogo.
        try:
            response = await client.get(
                f"{PRODUCTS_URL}/products/{data.product_id}"
            )

            if response.status_code == 404:
                raise HTTPException(
                    status_code=404,
                    detail="Produto não encontrado."
                )

            response.raise_for_status()

            product = response.json()

        except HTTPException:
            raise

        except httpx.HTTPError:
            raise HTTPException(
                status_code=503,
                detail="Não foi possível consultar o catálogo."
            )

        # 2. Calcula o valor total da compra.
        total = (
            Decimal(str(product["price"])) * data.quantity
        )

        # 3. Solicita a reserva do estoque.
        try:
            response = await client.post(
                f"{PRODUCTS_URL}/products/{data.product_id}/reserve",
                json={"quantity": data.quantity}
            )

            if response.status_code == 409:
                raise HTTPException(
                    status_code=409,
                    detail="Estoque insuficiente."
                )

            response.raise_for_status()

        except HTTPException:
            raise

        except httpx.HTTPError:
            raise HTTPException(
                status_code=503,
                detail="Não foi possível reservar o estoque."
            )

        # 4. Registra o pedido no banco de dados.
        order = Order(
            product_id=data.product_id,
            quantity=data.quantity,
            total=total,
            status="processing"
        )

        try:
            db.add(order)
            db.commit()
            db.refresh(order)

        except Exception:
            db.rollback()

            stock_released = await release_stock(
                client,
                data.product_id,
                data.quantity
            )

            if not stock_released:
                raise HTTPException(
                    status_code=500,
                    detail="Falha ao registrar pedido e liberar estoque."
                )

            raise HTTPException(
                status_code=500,
                detail="Não foi possível registrar o pedido."
            )

        # 5. Solicita o processamento do pagamento.
        try:
            response = await client.post(
                f"{PAYMENTS_URL}/payments",
                json={
                    "order_id": order.id,
                    "amount": str(total),
                    "simulate_failure": data.simulate_payment_failure
                }
            )

            response.raise_for_status()

            payment = response.json()

        except (httpx.ReadTimeout, httpx.WriteTimeout):

            # O pedido chegou ao serviço de pagamentos, mas a resposta
            # não voltou a tempo: o pagamento pode ter sido aprovado.
            # Liberar o estoque aqui poderia "vender" um item já pago,
            # então o pedido fica pendente de conferência manual.
            order.status = "payment_unknown"
            db.commit()

            raise HTTPException(
                status_code=504,
                detail=(
                    "Sem resposta do serviço de pagamentos. "
                    "O pedido ficou pendente de conferência."
                )
            )

        except httpx.HTTPError:

            # Falha de conexão ou erro do serviço: o pagamento
            # não foi registrado, então é seguro desfazer a reserva.

            # Tenta desfazer a reserva quando o pagamento não
            # pode ser confirmado pelo serviço responsável.
            stock_released = await release_stock(
                client,
                data.product_id,
                data.quantity
            )

            order.status = (
                "payment_error"
                if stock_released
                else "compensation_pending"
            )

            db.commit()

            raise HTTPException(
                status_code=503,
                detail="Falha na comunicação com o serviço de pagamentos."
            )

        # 6. Trata a recusa do pagamento.
        if payment["status"] != "approved":

            stock_released = await release_stock(
                client,
                data.product_id,
                data.quantity
            )

            order.status = (
                "payment_failed"
                if stock_released
                else "compensation_pending"
            )

            db.commit()

            raise HTTPException(
                status_code=402,
                detail="Pagamento recusado. Verifique o status do pedido."
            )

        # 7. Confirma o pedido após a aprovação.
        order.status = "confirmed"
        db.commit()
        db.refresh(order)

        # 8. Registra a notificação sem comprometer a compra.
        try:
            response = await client.post(
                f"{NOTIFICATIONS_URL}/notifications",
                json={
                    "order_id": order.id,
                    "message": "Pedido confirmado com sucesso."
                }
            )

            response.raise_for_status()

            order.notification_status = "sent"

        except httpx.HTTPError:
            # A indisponibilidade das notificações não desfaz
            # um pedido que já foi confirmado; apenas avisa o cliente.
            order.notification_status = "failed"

        return order


# ==========================================
# LISTAGEM DE PEDIDOS
# ==========================================

@app.get(
    "/orders",
    response_model=list[OrderResponse]
)
def list_orders(db: Session = Depends(get_db)):

    orders = db.scalars(
        select(Order).order_by(Order.id.desc())
    ).all()

    return orders


# ==========================================
# CONSULTA DE PEDIDO
# ==========================================

@app.get(
    "/orders/{order_id}",
    response_model=OrderResponse
)
def get_order(
    order_id: int,
    db: Session = Depends(get_db)
):

    order = db.get(Order, order_id)

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Pedido não encontrado."
        )

    return order