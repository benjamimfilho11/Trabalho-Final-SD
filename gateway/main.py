
import os
import socket

import httpx

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response


# ============================================================
# RESILIENTSHOP - API GATEWAY
# ============================================================


# ============================================================
# CONFIGURAÇÃO DOS MICROSSERVIÇOS
# ============================================================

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


# ============================================================
# INICIALIZAÇÃO DA APLICAÇÃO
# ============================================================

app = FastAPI(
    title="ResilientShop API Gateway",
    description=(
        "Ponto central de entrada da aplicação ResilientShop. "
        "Responsável pela comunicação entre os microsserviços "
        "de produtos, pedidos, pagamentos e notificações."
    ),
    version="1.0.0",
    # Sem Swagger: a aplicação é usada apenas pelo cliente de terminal.
    docs_url=None,
    redoc_url=None,
    openapi_url=None
)


# ============================================================
# HEALTH CHECK
# ============================================================

@app.get("/health")
async def health():

    return {
        "status": "healthy",
        "service": "gateway",
        "pod": socket.gethostname(),
        "version": "1.0.0",
        "configured_services": list(SERVICES.keys())
    }


@app.get("/ready")
async def ready():

    # O gateway não guarda estado: se o processo responde,
    # ele já pode receber tráfego.
    return {
        "status": "ready",
        "service": "gateway",
        "pod": socket.gethostname()
    }


# ============================================================
# ENCAMINHAMENTO DAS REQUISIÇÕES
# ============================================================

async def forward_request(
    service: str,
    request: Request,
    path: str = ""
):

    # Identifica o microsserviço responsável pela requisição.
    service_url = SERVICES.get(service)

    if not service_url:
        raise HTTPException(
            status_code=404,
            detail=f"Microsserviço '{service}' não encontrado."
        )

    # Monta o endereço de destino.
    target_url = (
        f"{service_url.rstrip('/')}/{path.lstrip('/')}"
        if path
        else service_url.rstrip("/")
    )

    # Remove cabeçalhos específicos da conexão original.
    excluded_request_headers = {
        "host",
        "content-length",
        "connection",
        "transfer-encoding",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailer",
        "upgrade"
    }

    headers = {
        key: value
        for key, value in request.headers.items()
        if key.lower() not in excluded_request_headers
    }

    # Preserva o corpo original enviado pelo cliente.
    request_body = await request.body()

    # O serviço de pedidos realiza várias chamadas internas.
    # Por isso, precisa de um tempo de resposta maior.
    timeout = httpx.Timeout(
        timeout=30.0 if service == "orders" else 10.0,
        connect=3.0
    )

    try:

        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False
        ) as client:

            downstream_response = await client.request(
                method=request.method,
                url=target_url,
                params=request.query_params,
                content=request_body,
                headers=headers
            )

        # Remove cabeçalhos que precisam ser recalculados
        # antes de devolver a resposta ao cliente.
        excluded_response_headers = {
            "content-length",
            "transfer-encoding",
            "connection",
            "keep-alive",
            "content-encoding",
            "proxy-authenticate",
            "proxy-authorization",
            "te",
            "trailer",
            "upgrade"
        }

        response_headers = {
            key: value
            for key, value in downstream_response.headers.items()
            if key.lower() not in excluded_response_headers
        }

        return Response(
            content=downstream_response.content,
            status_code=downstream_response.status_code,
            headers=response_headers
        )

    except httpx.TimeoutException:

        raise HTTPException(
            status_code=504,
            detail=(
                f"Tempo limite excedido ao acessar "
                f"o microsserviço '{service}'."
            )
        )

    except httpx.RequestError:

        raise HTTPException(
            status_code=503,
            detail=(
                f"Microsserviço '{service}' "
                "indisponível no momento."
            )
        )


# ============================================================
# ROTAS DE ENCAMINHAMENTO
# /api/{serviço}/{caminho} -> http://{serviço}:{porta}/{caminho}
# ============================================================

METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]


@app.api_route(
    "/api/{service}",
    methods=METHODS
)
async def proxy_root(
    service: str,
    request: Request
):

    return await forward_request(
        service=service,
        request=request
    )


@app.api_route(
    "/api/{service}/{path:path}",
    methods=METHODS
)
async def proxy_path(
    service: str,
    path: str,
    request: Request
):

    return await forward_request(
        service=service,
        request=request,
        path=path
    )
