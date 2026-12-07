import os

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, sessionmaker


# ==========================================
# CONFIGURAÇÃO DO BANCO DE DADOS
# ==========================================

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "sqlite:///./notifications.db"
)

connect_args = (
    {"check_same_thread": False}
    if DATABASE_URL.startswith("sqlite")
    else {}
)

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)


# ==========================================
# CLASSE BASE DOS MODELOS
# ==========================================

class Base(DeclarativeBase):
    pass


# ==========================================
# INICIALIZAÇÃO E SESSÕES
# ==========================================

def init_db():
    Base.metadata.create_all(bind=engine)


def check_db() -> bool:
    # Usado pelo readiness probe: o pod só recebe tráfego
    # se conseguir acessar o próprio banco.
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True

    except SQLAlchemyError:
        return False


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
