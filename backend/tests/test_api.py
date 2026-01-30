import os
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./test_api.db"

from app.main import app  # noqa: E402
from app.db import Base, engine  # noqa: E402


client = TestClient(app)


def setup_module(module):
    Base.metadata.create_all(bind=engine)


def teardown_module(module):
    Base.metadata.drop_all(bind=engine)
    try:
        os.remove("./test_api.db")
    except FileNotFoundError:
        pass


def test_feature_flow():
    response = client.post(
        "/features",
        json={
            "title": "Feature A",
            "description": "Desc",
            "external_id": "EXT-1",
            "effort": 2,
        },
    )
    assert response.status_code == 200
    feature_id = response.json()["id"]

    scores_payload = {
        "items": [
            {"feature_id": feature_id, "parameter_key": "impact", "value": 5},
            {"feature_id": feature_id, "parameter_key": "reach", "value": 4},
            {"feature_id": feature_id, "parameter_key": "confidence", "value": 3},
        ]
    }
    scores_response = client.post("/scores/bulk", json=scores_payload)
    assert scores_response.status_code == 200

    ev_response = client.get(f"/features/{feature_id}/ev")
    assert ev_response.status_code == 200
    data = ev_response.json()
    assert data["ev"] == 2.034976
