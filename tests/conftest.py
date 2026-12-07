import importlib
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


ROOT = Path(__file__).resolve().parent.parent


def load_service(name: str, db_path: Path, monkeypatch):
    """
    Importa o main.py de um microsserviço usando um banco SQLite
    temporário. Como todos os serviços têm arquivos chamados
    main.py e database.py, os módulos antigos são removidos do
    cache antes de cada importação.
    """

    service_dir = ROOT / "services" / name

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.syspath_prepend(str(service_dir))

    for module in ("main", "database"):
        sys.modules.pop(module, None)

    main = importlib.import_module("main")

    for module in ("main", "database"):
        sys.modules.pop(module, None)

    return main


@pytest.fixture
def service_client(tmp_path, monkeypatch):
    """Retorna uma função que cria o TestClient de um serviço."""

    clients = []

    def factory(name: str):
        main = load_service(name, tmp_path / f"{name}.db", monkeypatch)
        client = TestClient(main.app)
        client.__enter__()  # executa o lifespan (cria tabelas e seed)
        clients.append(client)
        return main, client

    yield factory

    for client in clients:
        client.__exit__(None, None, None)
