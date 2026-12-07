import pytest


@pytest.fixture
def client(service_client):
    _, client = service_client("products")
    return client


def test_health_mostra_o_pod(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["service"] == "products"
    assert response.json()["pod"]


def create(client, name="Fone Bluetooth", price="129.90", stock=25):
    return client.post("/products", json={
        "name": name,
        "description": "Produto de teste.",
        "price": price,
        "stock": stock
    }).json()


def test_catalogo_comeca_vazio(client):
    assert client.get("/products").json() == []


def test_cadastrar_e_consultar_produto(client):
    response = client.post("/products", json={
        "name": "Cadeira Gamer",
        "description": "Cadeira reclinável.",
        "price": "999.90",
        "stock": 3
    })

    assert response.status_code == 201

    product_id = response.json()["id"]

    product = client.get(f"/products/{product_id}").json()
    assert product["name"] == "Cadeira Gamer"
    assert product["stock"] == 3


def test_produto_inexistente_retorna_404(client):
    assert client.get("/products/999").status_code == 404


def test_preco_invalido_e_rejeitado(client):
    response = client.post("/products", json={
        "name": "Produto",
        "price": "-10",
        "stock": 1
    })

    assert response.status_code == 422


def test_reservar_e_liberar_estoque(client):
    create(client)
    stock = client.get("/products/1").json()["stock"]

    assert client.post(
        "/products/1/reserve", json={"quantity": 2}
    ).status_code == 200
    assert client.get("/products/1").json()["stock"] == stock - 2

    assert client.post(
        "/products/1/release", json={"quantity": 2}
    ).status_code == 200
    assert client.get("/products/1").json()["stock"] == stock


def test_reserva_maior_que_estoque_retorna_409(client):
    product = create(client, stock=8)

    response = client.post(
        f"/products/{product['id']}/reserve", json={"quantity": 1000}
    )

    assert response.status_code == 409


def test_simulacao_de_liveness(client):
    assert client.get("/health").status_code == 200

    client.post("/chaos/unhealthy")

    assert client.get("/health").status_code == 500


def test_simulacao_de_readiness(client):
    assert client.get("/ready").status_code == 200

    client.post("/chaos/unready")
    assert client.get("/ready").status_code == 503
    # O processo continua vivo: só deixa de receber tráfego.
    assert client.get("/health").status_code == 200

    client.post("/chaos/ready")
    assert client.get("/ready").status_code == 200


def test_swagger_desligado(client):
    assert client.get("/docs").status_code == 404
