import json

import httpx
import pytest


class FakeCluster:
    """
    Simula os serviços de produtos, pagamentos e notificações para
    testar o serviço de pedidos sem depender dos outros containers.
    """

    def __init__(self):
        self.stock = {1: 10}
        self.price = {1: "129.90"}
        self.products_down = False
        self.payments_down = False
        self.payments_slow = False
        self.notifications_down = False
        self.calls = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append((request.method, path))

        if request.url.port == 8001:
            if self.products_down:
                raise httpx.ConnectError("products fora do ar", request=request)

            return self.products(request, path)

        if request.url.port == 8003:
            if self.payments_down:
                raise httpx.ConnectError("payments fora do ar", request=request)

            if self.payments_slow:
                raise httpx.ReadTimeout("sem resposta", request=request)

            data = json.loads(request.content)
            status = "declined" if data["simulate_failure"] else "approved"

            return httpx.Response(201, json={
                "id": 1,
                "order_id": data["order_id"],
                "amount": data["amount"],
                "status": status
            })

        if request.url.port == 8004:
            if self.notifications_down:
                raise httpx.ConnectError("notifications fora do ar", request=request)

            return httpx.Response(201, json={"id": 1, "status": "sent"})

        return httpx.Response(404)

    def products(self, request, path):
        parts = path.strip("/").split("/")
        product_id = int(parts[1])

        if product_id not in self.stock:
            return httpx.Response(404, json={"detail": "Produto não encontrado"})

        if request.method == "GET":
            return httpx.Response(200, json={
                "id": product_id,
                "name": "Fone Bluetooth",
                "description": "",
                "price": self.price[product_id],
                "stock": self.stock[product_id]
            })

        quantity = json.loads(request.content)["quantity"]

        if parts[2] == "reserve":
            if self.stock[product_id] < quantity:
                return httpx.Response(409, json={"detail": "Estoque insuficiente"})
            self.stock[product_id] -= quantity

        if parts[2] == "release":
            self.stock[product_id] += quantity

        return httpx.Response(200, json={"product_id": product_id})


@pytest.fixture
def cluster():
    return FakeCluster()


@pytest.fixture
def client(service_client, cluster, monkeypatch):
    main, client = service_client("orders")

    real_async_client = httpx.AsyncClient
    transport = httpx.MockTransport(cluster.handler)

    monkeypatch.setattr(
        main.httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=transport, **kwargs)
    )

    return client


def new_order(client, quantity=2, fail=False):
    return client.post("/orders", json={
        "product_id": 1,
        "quantity": quantity,
        "simulate_payment_failure": fail
    })


def test_pedido_confirmado(client, cluster):
    response = new_order(client)

    assert response.status_code == 201

    order = response.json()
    assert order["status"] == "confirmed"
    assert order["total"] == "259.80"
    assert order["notification_status"] == "sent"
    assert cluster.stock[1] == 8


def test_produto_inexistente(client):
    response = client.post("/orders", json={
        "product_id": 99,
        "quantity": 1
    })

    assert response.status_code == 404


def test_estoque_insuficiente(client, cluster):
    response = new_order(client, quantity=50)

    assert response.status_code == 409
    assert cluster.stock[1] == 10


def test_pagamento_recusado_libera_estoque(client, cluster):
    response = new_order(client, fail=True)

    assert response.status_code == 402
    assert cluster.stock[1] == 10

    orders = client.get("/orders").json()
    assert orders[0]["status"] == "payment_failed"


def test_pagamentos_fora_do_ar_libera_estoque(client, cluster):
    cluster.payments_down = True

    response = new_order(client)

    assert response.status_code == 503
    assert cluster.stock[1] == 10
    assert client.get("/orders").json()[0]["status"] == "payment_error"


def test_timeout_no_pagamento_nao_libera_estoque(client, cluster):
    # Resultado desconhecido: o pagamento pode ter sido aprovado,
    # então a reserva é mantida e o pedido fica pendente.
    cluster.payments_slow = True

    response = new_order(client)

    assert response.status_code == 504
    assert cluster.stock[1] == 8
    assert client.get("/orders").json()[0]["status"] == "payment_unknown"


def test_notificacoes_fora_do_ar_nao_bloqueiam_compra(client, cluster):
    # Tolerância a falhas: a notificação é "melhor esforço".
    cluster.notifications_down = True

    response = new_order(client)

    assert response.status_code == 201
    assert response.json()["status"] == "confirmed"
    assert response.json()["notification_status"] == "failed"
    assert cluster.stock[1] == 8


def test_catalogo_fora_do_ar(client, cluster):
    cluster.products_down = True

    response = new_order(client)

    assert response.status_code == 503
    assert client.get("/orders").json() == []


def test_consultar_pedido(client):
    created = new_order(client).json()

    order = client.get(f"/orders/{created['id']}").json()

    assert order["status"] == "confirmed"
    assert order["notification_status"] is None
    assert client.get("/orders/999").status_code == 404
