import os

import httpx

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response


# ==========================================
# CONFIGURAÇÃO DOS MICROSSERVIÇOS
# ==========================================

SERVICES = {
    "products": os.getenv(
        "PRODUCTS_URL",
        "http://localhost:8001"
    ),

    "orders": os.getenv(
        "ORDERS_URL",
        "http://localhost:8002"
    ),

    "payments": os.getenv(
        "PAYMENTS_URL",
        "http://localhost:8003"
    ),

    "notifications": os.getenv(
        "NOTIFICATIONS_URL",
        "http://localhost:8004"
    )
}


# ==========================================
# INICIALIZAÇÃO DA APLICAÇÃO
# ==========================================

app = FastAPI(
    title="ResilientShop API Gateway",
    description="Ponto central de entrada da aplicação ResilientShop.",
    version="1.0.0"
)


# ==========================================
# CONFIGURAÇÃO DE CORS
# ==========================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8080",
        "http://127.0.0.1:8080"
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "gateway"
    }


# ==========================================
# ENCAMINHAMENTO DE REQUISIÇÕES
# ==========================================

@app.api_route(
    "/api/{service}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"]
)
@app.api_route(
    "/api/{service}/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"]
)
async def proxy_request(
    service: str,
    request: Request,
    path: str = ""
):

    # Identifica o microsserviço responsável pela operação.
    service_url = SERVICES.get(service)

    if not service_url:
        raise HTTPException(
            status_code=404,
            detail="Microsserviço não encontrado."
        )

    # Monta o endereço de destino preservando o caminho solicitado.
    target_url = (
        f"{service_url}/{path}"
        if path
        else service_url
    )

    # Preserva os parâmetros da URL e os cabeçalhos necessários.
    headers = {
        key: value
        for key, value in request.headers.items()
        if key.lower() not in {
            "host",
            "content-length",
            "connection",
            "transfer-encoding"
        }
    }

    # Encaminha a requisição ao microsserviço de destino.
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(
                timeout=5.0,
                connect=2.0
            )
        ) as client:

            response = await client.request(
                method=request.method,
                url=target_url,
                params=request.query_params,
                content=await request.body(),
                headers=headers
            )

        # Retorna ao cliente a resposta recebida do microsserviço.
        return Response(
            content=response.content,
            status_code=response.status_code,
            headers={
                "content-type": response.headers.get(
                    "content-type",
                    "application/json"
                )
            }
        )

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail=f"Tempo limite excedido ao acessar {service}."
        )

    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail=f"Microsserviço {service} indisponível."
        )