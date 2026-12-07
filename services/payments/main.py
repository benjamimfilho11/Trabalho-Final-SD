import socket
from contextlib import asynccontextmanager
from decimal import Decimal

from fastapi import FastAPI, Depends, HTTPException, status
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import String, Numeric, Integer, select
from sqlalchemy.orm import Mapped, mapped_column, Session

from database import Base, init_db, check_db, get_db


# Nome do pod (Kubernetes) ou do container (Compose).
POD_NAME = socket.gethostname()


# ==========================================
# MODELO DO BANCO DE DADOS
# ==========================================

class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)

    order_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )


# ==========================================
# ESQUEMAS DE VALIDAÇÃO
# ==========================================

class PaymentCreate(BaseModel):
    order_id: int = Field(gt=0)

    amount: Decimal = Field(
        gt=0,
        max_digits=10,
        decimal_places=2
    )

    simulate_failure: bool = False


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    amount: Decimal
    status: str


# ==========================================
# INICIALIZAÇÃO
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Payments Service",
    description="Microsserviço responsável pelo processamento de pagamentos.",
    version="1.0.0",
    lifespan=lifespan,
    # Sem Swagger: a aplicação é usada apenas pelo cliente de terminal.
    docs_url=None,
    redoc_url=None,
    openapi_url=None
)


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "payments",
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
        "service": "payments",
        "pod": POD_NAME
    }


# ==========================================
# PROCESSAMENTO DE PAGAMENTOS
# ==========================================

@app.post(
    "/payments",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED
)
def create_payment(
    data: PaymentCreate,
    db: Session = Depends(get_db)
):

    # Simula a aprovação ou recusa do pagamento.
    payment_status = (
        "declined"
        if data.simulate_failure
        else "approved"
    )

    payment = Payment(
        order_id=data.order_id,
        amount=data.amount,
        status=payment_status
    )

    db.add(payment)
    db.commit()
    db.refresh(payment)

    return payment


# ==========================================
# LISTAGEM DE PAGAMENTOS
# ==========================================

@app.get(
    "/payments",
    response_model=list[PaymentResponse]
)
def list_payments(db: Session = Depends(get_db)):

    payments = db.scalars(
        select(Payment).order_by(Payment.id.desc())
    ).all()

    return payments


# ==========================================
# CONSULTA DE PAGAMENTO
# ==========================================

@app.get(
    "/payments/{payment_id}",
    response_model=PaymentResponse
)
def get_payment(
    payment_id: int,
    db: Session = Depends(get_db)
):

    payment = db.get(Payment, payment_id)

    if not payment:
        raise HTTPException(
            status_code=404,
            detail="Pagamento não encontrado"
        )

    return payment