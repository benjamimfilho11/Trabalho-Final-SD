
import os
from typing import Any

import httpx

from fastapi import FastAPI, HTTPException, Request, Body
from fastapi.middleware.cors import CORSMiddleware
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
# EXEMPLOS DE REQUISIÇÕES PARA O SWAGGER
# ============================================================

REQUEST_EXAMPLES = {

    "product": {
        "summary": "Cadastro de produto",
        "value": {
            "name": "Fone Bluetooth",
            "description": "Fone sem fio com estojo de carregamento.",
            "price": 129.90,
            "stock": 25
        }
    },

    "order": {
        "summary": "Criação de pedido",
        "value": {
            "product_id": 1,
            "quantity": 2,
            "simulate_payment_failure": False
        }
    },

    "payment": {
        "summary": "Processamento de pagamento",
        "value": {
            "order_id": 1,
            "amount": 129.90,
            "simulate_failure": False
        }
    },

    "notification": {
        "summary": "Registro de notificação",
        "value": {
            "order_id": 1,
            "message": "Pedido confirmado com sucesso."
        }
    },

    "stock": {
        "summary": "Reserva ou liberação de estoque",
        "value": {
            "quantity": 2
        }
    }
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
        "configured_services": list(SERVICES.keys())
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
# ROTAS GET
# ============================================================

@app.get(
    "/api/{service}",
    operation_id="proxy_get_root",
    tags=["GET"]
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
    tags=["GET"]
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
    tags=["POST"]
)
async def proxy_post_root(
    service: str,
    request: Request,
    body: dict[str, Any] = Body(
        ...,
        description="Objeto JSON enviado ao microsserviço.",
        openapi_examples=REQUEST_EXAMPLES
    )
):

    return await forward_request(
        service=service,
        request=request
    )


@app.post(
    "/api/{service}/{path:path}",
    operation_id="proxy_post_path",
    tags=["POST"]
)
async def proxy_post_path(
    service: str,
    path: str,
    request: Request,
    body: dict[str, Any] = Body(
        ...,
        description="Objeto JSON enviado ao microsserviço.",
        openapi_examples=REQUEST_EXAMPLES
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
    tags=["PUT"]
)
async def proxy_put_root(
    service: str,
    request: Request,
    body: dict[str, Any] = Body(...)
):

    return await forward_request(
        service=service,
        request=request
    )


@app.put(
    "/api/{service}/{path:path}",
    operation_id="proxy_put_path",
    tags=["PUT"]
)
async def proxy_put_path(
    service: str,
    path: str,
    request: Request,
    body: dict[str, Any] = Body(...)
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
    tags=["PATCH"]
)
async def proxy_patch_root(
    service: str,
    request: Request,
    body: dict[str, Any] = Body(...)
):

    return await forward_request(
        service=service,
        request=request
    )


@app.patch(
    "/api/{service}/{path:path}",
    operation_id="proxy_patch_path",
    tags=["PATCH"]
)
async def proxy_patch_path(
    service: str,
    path: str,
    request: Request,
    body: dict[str, Any] = Body(...)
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
    tags=["DELETE"]
)
async def proxy_delete_root(
    service: str,
    request: Request,
    body: dict[str, Any] | None = Body(default=None)
):

    return await forward_request(
        service=service,
        request=request
    )


@app.delete(
    "/api/{service}/{path:path}",
    operation_id="proxy_delete_path",
    tags=["DELETE"]
)
async def proxy_delete_path(
    service: str,
    path: str,
    request: Request,
    body: dict[str, Any] | None = Body(default=None)
):

    return await forward_request(
        service=service,
        request=request,
        path=path
    )
