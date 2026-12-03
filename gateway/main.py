
import os
from typing import Any

import httpx

from fastapi import (
    FastAPI,
    HTTPException,
    Request,
    Body
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response


# ============================================================
# RESILIENTSHOP - API GATEWAY
# Ponto central de comunicação entre os microsserviços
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
        "Ponto central de entrada da aplicação ResilientShop, "
        "responsável por encaminhar as requisições aos "
        "microsserviços de produtos, pedidos, pagamentos "
        "e notificações."
    ),
    version="1.0.0"
)


# ============================================================
# CONFIGURAÇÃO DE CORS
# ============================================================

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


# ============================================================
# HEALTH CHECK
# ============================================================

@app.get(
    "/health",
    operation_id="gateway_health",
    tags=["Health"]
)
async def health():

    return {
        "status": "healthy",
        "service": "gateway",
        "version": "1.0.0",
        "available_services": list(SERVICES.keys())
    }


# ============================================================
# FUNÇÃO CENTRAL DE ENCAMINHAMENTO
# ============================================================

async def forward_request(
    service: str,
    request: Request,
    path: str = ""
):

    # Localiza o microsserviço responsável pela requisição.
    service_url = SERVICES.get(service)

    if not service_url:
        raise HTTPException(
            status_code=404,
            detail=f"Microsserviço '{service}' não encontrado."
        )

    # Monta a URL de destino sem duplicar barras.
    if path:
        target_url = (
            f"{service_url.rstrip('/')}/"
            f"{path.lstrip('/')}"
        )
    else:
        target_url = service_url.rstrip("/")

    # Preserva os cabeçalhos relevantes da requisição.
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

    # Recupera o corpo original da requisição.
    request_body = await request.body()

    # Encaminha a operação ao microsserviço.
    try:

        async with httpx.AsyncClient(
            timeout=httpx.Timeout(
                timeout=10.0,
                connect=3.0
            ),
            follow_redirects=True
        ) as client:

            downstream_response = await client.request(
                method=request.method,
                url=target_url,
                params=request.query_params,
                content=request_body,
                headers=headers
            )

        # Remove cabeçalhos que não devem ser reutilizados
        # após o processamento da resposta pelo HTTPX.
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

        # Devolve o conteúdo e o status original ao cliente.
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
# ROTAS GET
# ============================================================

@app.get(
    "/api/{service}",
    operation_id="proxy_get_root",
    tags=["Proxy - GET"]
)
async def proxy_get_root(
    service: str,
    request: Request
):

    return await forward_request(
        service=service,
        request=request
    )


@app.get(
    "/api/{service}/{path:path}",
    operation_id="proxy_get_path",
    tags=["Proxy - GET"]
)
async def proxy_get_path(
    service: str,
    path: str,
    request: Request
):

    return await forward_request(
        service=service,
        request=request,
        path=path
    )


# ============================================================
# ROTAS POST
# ============================================================

@app.post(
    "/api/{service}",
    operation_id="proxy_post_root",
    tags=["Proxy - POST"]
)
async def proxy_post_root(
    service: str,
    request: Request,
    body: Any = Body(
        ...,
        description="Dados JSON enviados ao microsserviço."
    )
):

    return await forward_request(
        service=service,
        request=request
    )


@app.post(
    "/api/{service}/{path:path}",
    operation_id="proxy_post_path",
    tags=["Proxy - POST"]
)
async def proxy_post_path(
    service: str,
    path: str,
    request: Request,
    body: Any = Body(
        ...,
        description="Dados JSON enviados ao microsserviço."
    )
):

    return await forward_request(
        service=service,
        request=request,
        path=path
    )


# ============================================================
# ROTAS PUT
# ============================================================

@app.put(
    "/api/{service}",
    operation_id="proxy_put_root",
    tags=["Proxy - PUT"]
)
async def proxy_put_root(
    service: str,
    request: Request,
    body: Any = Body(...)
):

    return await forward_request(
        service=service,
        request=request
    )


@app.put(
    "/api/{service}/{path:path}",
    operation_id="proxy_put_path",
    tags=["Proxy - PUT"]
)
async def proxy_put_path(
    service: str,
    path: str,
    request: Request,
    body: Any = Body(...)
):

    return await forward_request(
        service=service,
        request=request,
        path=path
    )


# ============================================================
# ROTAS PATCH
# ============================================================

@app.patch(
    "/api/{service}",
    operation_id="proxy_patch_root",
    tags=["Proxy - PATCH"]
)
async def proxy_patch_root(
    service: str,
    request: Request,
    body: Any = Body(...)
):

    return await forward_request(
        service=service,
        request=request
    )


@app.patch(
    "/api/{service}/{path:path}",
    operation_id="proxy_patch_path",
    tags=["Proxy - PATCH"]
)
async def proxy_patch_path(
    service: str,
    path: str,
    request: Request,
    body: Any = Body(...)
):

    return await forward_request(
        service=service,
        request=request,
        path=path
    )


# ============================================================
# ROTAS DELETE
# ============================================================

@app.delete(
    "/api/{service}",
    operation_id="proxy_delete_root",
    tags=["Proxy - DELETE"]
)
async def proxy_delete_root(
    service: str,
    request: Request,
    body: Any = Body(default=None)
):

    return await forward_request(
        service=service,
        request=request
    )


@app.delete(
    "/api/{service}/{path:path}",
    operation_id="proxy_delete_path",
    tags=["Proxy - DELETE"]
)
async def proxy_delete_path(
    service: str,
    path: str,
    request: Request,
    body: Any = Body(default=None)
):

    return await forward_request(
        service=service,
        request=request,
        path=path
    )
