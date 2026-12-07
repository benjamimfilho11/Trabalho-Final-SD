import pytest


@pytest.fixture
def client(service_client):
    _, client = service_client("payments")
    return client


def test_health_e_ready(client):
    assert client.get("/health").json()["service"] == "payments"
    assert client.get("/ready").status_code == 200


def test_pagamento_aprovado(client):
    response = client.post("/payments", json={
        "order_id": 1,
        "amount": "259.80"
    })

    assert response.status_code == 201
    assert response.json()["status"] == "approved"


def test_pagamento_recusado_quando_simulado(client):
    response = client.post("/payments", json={
        "order_id": 2,
        "amount": "10.00",
        "simulate_failure": True
    })

    assert response.status_code == 201
    assert response.json()["status"] == "declined"


def test_valor_invalido_e_rejeitado(client):
    response = client.post("/payments", json={
        "order_id": 1,
        "amount": "0"
    })

    assert response.status_code == 422


def test_listar_e_consultar_pagamentos(client):
    created = client.post("/payments", json={
        "order_id": 7,
        "amount": "50.00"
    }).json()

    payments = client.get("/payments").json()
    assert len(payments) == 1

    payment = client.get(f"/payments/{created['id']}").json()
    assert payment["order_id"] == 7


def test_pagamento_inexistente_retorna_404(client):
    assert client.get("/payments/999").status_code == 404
