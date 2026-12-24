"""End-to-end FastAPI tests covering pipeline, recalculate, disruption, address & copilot."""

from fastapi.testclient import TestClient

from backend.app.main import app


def test_full_api_pipeline():
    with TestClient(app) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"

        g = client.post("/api/pipeline/generate", json={"seed": 42, "n_orders": 240, "n_riders": 10, "weather": "clear"})
        assert g.status_code == 200
        orders = g.json()["orders_preview"]
        assert len(orders) == 240

        p = client.post("/api/pipeline/predict")
        assert p.status_code == 200
        assert p.json()["summary"]["orders_scored"] == 240

        c = client.post("/api/pipeline/consolidate")
        assert c.status_code == 200
        assert c.json()["summary"]["stops_after"] < 240

        opt = client.post("/api/pipeline/optimise", json={"risk_threshold": 0.30, "vrp_time_limit_ms": 900})
        assert opt.status_code == 200
        summary = opt.json()["summary"]
        assert summary["saving_per_delivery_inr"] > 0
        assert len(opt.json()["routes"]) > 0

        # Live slider recalculation changes cost immediately
        rc = client.post(
            "/api/recalculate",
            json={
                "cost_params": {"rider_hourly_inr": 250.0, "fuel_per_km_inr": 7.0, "reattempt_cost_inr": 100.0, "rto_cost_inr": 200.0},
                "risk_threshold": 0.25,
            },
        )
        assert rc.status_code == 200
        assert rc.json()["summary"]["baseline"]["cost_per_delivery_inr"] > summary["baseline"]["cost_per_delivery_inr"]

        # Address Intelligence DIGIPIN suggestion
        poor_order = next((o for o in orders if o["address_type"] == "landmark_only"), orders[0])
        addr = client.post("/api/address/suggest", json={"order_id": poor_order["order_id"]})
        assert addr.status_code == 200
        assert addr.json()["risk_reduction_abs"] >= 0.0

        # Live disruption re-optimisation (<3s)
        dis = client.post("/api/disruption", json={"kind": "rider_absent", "count": 2})
        assert dis.status_code == 200
        assert dis.json()["disruption"]["solve_ms"] < 3500
        assert len(dis.json()["after_routes"]) > 0

        # Ops Copilot grounded answer
        cop = client.post("/api/copilot/ask", json={"question": "Which pincodes cause most failures?"})
        assert cop.status_code == 200
        assert "top_pincodes" in cop.json()["facts"]
