import socket
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException, status
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import String, Integer, select
from sqlalchemy.orm import Mapped, mapped_column, Session

from database import Base, init_db, check_db, get_db


# Nome do pod (Kubernetes) ou do container (Compose).
POD_NAME = socket.gethostname()


# ==========================================
# MODELO DO BANCO DE DADOS
# ==========================================

class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)

    order_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True
    )

    message: Mapped[str] = mapped_column(
        String(500),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="sent"
    )


# ==========================================
# ESQUEMAS DE VALIDAÇÃO
# ==========================================

class NotificationCreate(BaseModel):
    order_id: int = Field(gt=0)

    message: str = Field(
        min_length=2,
        max_length=500
    )


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    message: str
    status: str


# ==========================================
# INICIALIZAÇÃO
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Notifications Service",
    description="Microsserviço responsável pelo registro de notificações.",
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
        "service": "notifications",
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
        "service": "notifications",
        "pod": POD_NAME
    }


# ==========================================
# REGISTRAR NOTIFICAÇÃO
# ==========================================

@app.post(
    "/notifications",
    response_model=NotificationResponse,
    status_code=status.HTTP_201_CREATED
)
def create_notification(
    data: NotificationCreate,
    db: Session = Depends(get_db)
):

    notification = Notification(
        order_id=data.order_id,
        message=data.message
    )

    db.add(notification)
    db.commit()
    db.refresh(notification)

    return notification


# ==========================================
# LISTAR NOTIFICAÇÕES
# ==========================================

@app.get(
    "/notifications",
    response_model=list[NotificationResponse]
)
def list_notifications(db: Session = Depends(get_db)):

    notifications = db.scalars(
        select(Notification).order_by(Notification.id.desc())
    ).all()

    return notifications


# ==========================================
# CONSULTAR NOTIFICAÇÃO
# ==========================================

@app.get(
    "/notifications/{notification_id}",
    response_model=NotificationResponse
)
def get_notification(
    notification_id: int,
    db: Session = Depends(get_db)
):

    notification = db.get(Notification, notification_id)

    if not notification:
        raise HTTPException(
            status_code=404,
            detail="Notificação não encontrada"
        )

    return notification