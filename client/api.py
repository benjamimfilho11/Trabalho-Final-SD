
import os

import httpx


# ============================================================
# RESILIENTSHOP - CLIENT API
# Comunicação entre o terminal e o API Gateway
# ============================================================

GATEWAY_URL = os.getenv(
    "GATEWAY_URL",
    "http://127.0.0.1:8000"
)


class APIError(Exception):
    """Representa erros recebidos durante uma requisição à API."""

    def __init__(self, message, status_code=None):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


# ============================================================
# CLIENTE HTTP
# ============================================================

def request(
    method: str,
    service: str,
    path: str = "",
    data: dict | None = None
):
    """
    Encaminha uma requisição ao microsserviço solicitado
    através do API Gateway.
    """

    url = f"{GATEWAY_URL}/api/{service}"

    if path:
        url = f"{url}/{path.lstrip('/')}"

    try:
        response = httpx.request(
            method=method,
            url=url,
            json=data,
            timeout=httpx.Timeout(
                timeout=15.0,
                connect=3.0
            )
        )

        if not response.is_success:
            try:
                error_data = response.json()
                message = error_data.get(
                    "detail",
                    "Erro ao processar a requisição."
                )
            except ValueError:
                message = response.text or "Erro na requisição."

            raise APIError(
                str(message),
                response.status_code
            )

        if not response.content:
            return None

        return response.json()

    except APIError:
        raise

    except httpx.TimeoutException:
        raise APIError(
            "Tempo limite excedido. Verifique a disponibilidade do serviço."
        )

    except httpx.ConnectError:
        raise APIError(
            "Não foi possível conectar ao Gateway. "
            "Verifique se os containers estão funcionando."
        )

    except httpx.RequestError as error:
        raise APIError(
            f"Falha na comunicação: {error}"
        )


# ============================================================
# PRODUTOS
# ============================================================

def list_products():
    return request(
        "GET",
        "products",
        "products"
    )


def get_product(product_id: int):
    return request(
        "GET",
        "products",
        f"products/{product_id}"
    )


def create_product(data: dict):
    return request(
        "POST",
        "products",
        "products",
        data
    )


# ============================================================
# PEDIDOS
# ============================================================

def create_order(
    product_id: int,
    quantity: int,
    simulate_payment_failure: bool = False
):
    return request(
        "POST",
        "orders",
        "orders",
        {
            "product_id": product_id,
            "quantity": quantity,
            "simulate_payment_failure": simulate_payment_failure
        }
    )


def list_orders():
    return request(
        "GET",
        "orders",
        "orders"
    )


def get_order(order_id: int):
    return request(
        "GET",
        "orders",
        f"orders/{order_id}"
    )


# ============================================================
# PAGAMENTOS
# ============================================================

def list_payments():
    return request(
        "GET",
        "payments",
        "payments"
    )


def get_payment(payment_id: int):
    return request(
        "GET",
        "payments",
        f"payments/{payment_id}"
    )


# ============================================================
# NOTIFICAÇÕES
# ============================================================

def list_notifications():
    return request(
        "GET",
        "notifications",
        "notifications"
    )


def get_notification(notification_id: int):
    return request(
        "GET",
        "notifications",
        f"notifications/{notification_id}"
    )


# ============================================================
# VERIFICAÇÃO DOS SERVIÇOS
# ============================================================

def check_service(service: str):
    return request(
        "GET",
        service,
        "health"
    )


def check_all_services():

    services = [
        "products",
        "orders",
        "payments",
        "notifications"
    ]

    results = {}

    for service in services:

        try:
            result = check_service(service)

            results[service] = {
                "available": True,
                "data": result
            }

        except APIError as error:

            results[service] = {
                "available": False,
                "error": error.message
            }

    return results
