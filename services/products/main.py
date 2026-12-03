from contextlib import asynccontextmanager
from decimal import Decimal

from fastapi import FastAPI, Depends, HTTPException, status
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import String, Integer, Numeric, select, update
from sqlalchemy.orm import Mapped, mapped_column, Session

from database import Base, init_db, get_db


# ==========================================
# MODELO DO BANCO DE DADOS
# ==========================================

class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(
        String(120),
        nullable=False
    )

    description: Mapped[str] = mapped_column(
        String(500),
        default=""
    )

    price: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False
    )

    stock: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0
    )


# ==========================================
# ESQUEMAS DE VALIDAÇÃO
# ==========================================

class ProductCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)

    description: str = Field(
        default="",
        max_length=500
    )

    price: Decimal = Field(
        gt=0,
        max_digits=10,
        decimal_places=2
    )

    stock: int = Field(ge=0)


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    price: Decimal
    stock: int


class StockChange(BaseModel):
    quantity: int = Field(gt=0)


# ==========================================
# INICIALIZAÇÃO
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Products Service",
    description="Microsserviço responsável pelo catálogo e estoque.",
    version="1.0.0",
    lifespan=lifespan
)


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "products"
    }


# ==========================================
# LISTAR PRODUTOS
# ==========================================

@app.get(
    "/products",
    response_model=list[ProductResponse]
)
def list_products(db: Session = Depends(get_db)):

    products = db.scalars(
        select(Product).order_by(Product.id)
    ).all()

    return products


# ==========================================
# CADASTRAR PRODUTO
# ==========================================

@app.post(
    "/products",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED
)
def create_product(
    data: ProductCreate,
    db: Session = Depends(get_db)
):

    product = Product(**data.model_dump())

    db.add(product)
    db.commit()
    db.refresh(product)

    return product


# ==========================================
# CONSULTAR PRODUTO
# ==========================================

@app.get(
    "/products/{product_id}",
    response_model=ProductResponse
)
def get_product(
    product_id: int,
    db: Session = Depends(get_db)
):

    product = db.get(Product, product_id)

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Produto não encontrado"
        )

    return product


# ==========================================
# RESERVAR ESTOQUE
# ==========================================

@app.post("/products/{product_id}/reserve")
def reserve_stock(
    product_id: int,
    data: StockChange,
    db: Session = Depends(get_db)
):

    result = db.execute(
        update(Product)
        .where(
            Product.id == product_id,
            Product.stock >= data.quantity
        )
        .values(
            stock=Product.stock - data.quantity
        )
    )

    if result.rowcount == 0:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Produto inexistente ou estoque insuficiente"
        )

    db.commit()

    return {
        "product_id": product_id,
        "reserved": data.quantity
    }


# ==========================================
# LIBERAR ESTOQUE
# ==========================================

@app.post("/products/{product_id}/release")
def release_stock(
    product_id: int,
    data: StockChange,
    db: Session = Depends(get_db)
):

    result = db.execute(
        update(Product)
        .where(Product.id == product_id)
        .values(
            stock=Product.stock + data.quantity
        )
    )

    if result.rowcount == 0:
        db.rollback()

        raise HTTPException(
            status_code=404,
            detail="Produto não encontrado"
        )

    db.commit()

    return {
        "product_id": product_id,
        "released": data.quantity
    }