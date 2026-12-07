import pytest


@pytest.fixture
def client(service_client):
    _, client = service_client("notifications")
    return client


def test_health_e_ready(client):
    assert client.get("/health").json()["service"] == "notifications"
    assert client.get("/ready").status_code == 200


def test_registrar_notificacao(client):
    response = client.post("/notifications", json={
        "order_id": 1,
        "message": "Pedido confirmado com sucesso."
    })

    assert response.status_code == 201
    assert response.json()["status"] == "sent"


def test_mensagem_vazia_e_rejeitada(client):
    response = client.post("/notifications", json={
        "order_id": 1,
        "message": ""
    })

    assert response.status_code == 422


def test_listar_e_consultar_notificacoes(client):
    created = client.post("/notifications", json={
        "order_id": 3,
        "message": "Teste"
    }).json()

    assert len(client.get("/notifications").json()) == 1

    notification = client.get(f"/notifications/{created['id']}").json()
    assert notification["order_id"] == 3


def test_notificacao_inexistente_retorna_404(client):
    assert client.get("/notifications/999").status_code == 404
