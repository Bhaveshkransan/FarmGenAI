"""
Autonomous Multi-Agent Orchestration Verification Matrix.
Tests authoritative scope enforcement, ceiling preservation, cost reconciliation,
upstream Farmer deal gate, partial supply reporting, dependency reporting,
and concurrent warehouse capacity locking.
"""

import asyncio
import pytest
from backend.db.session import init_db
from backend.services.buyer_orchestrator import buyer_orchestration_service
from backend.services.storage_service import assign_storage


def _soybean_fixture_seller(name="Test Soybean FPO", loc="Nashik, Maharashtra", qty=5000.0, price=60.0, floor=55.0):
    return {
        "id": f"fix_{name.lower().replace(' ', '_')}",
        "name": name,
        "crop": "Soybean",
        "quantity": qty,
        "price": price,
        "min_price": floor,
        "floor_price": floor,
        "flexibility": 0.25,
        "location": loc,
        "distance_km": 150.0,
        "match_score": 94.0,
    }


def _base_req(selected_services: dict, **overrides):
    req = {
        "crop": "Soybean",
        "quantity": 5000.0,
        "min_purchase_quantity": 500.0,
        "target_price": 59.0,
        "max_price": 66.30,
        "reservation_price": 66.30,
        "location": "Thane, Maharashtra",
        "delivery_location": "Thane, Maharashtra",
        "holding_days": 3,
        "selected_services": selected_services,
        "sellers": [_soybean_fixture_seller()],
    }
    req.update(overrides)
    return req


@pytest.mark.asyncio
async def test_original_farmer_warehouse_scenario():
    await init_db()
    req = _base_req({
        "farmer_matching": True,
        "warehouse": True,
        "transport": False,
        "processor": False,
    })
    res = await buyer_orchestration_service.orchestrate_negotiation(req, negotiation_id="neg_mat_fw")

    assert res["requested_quantity"] == 5000.0
    assert res["reservation_price"] == 66.30
    assert res["winner"] is not None
    assert res["winner"]["final_price"] <= 66.30

    # Deselected agents MUST remain strictly inactive and NOT leaked from sci_result
    assert "TRANSPORT" not in res["permitted_agents"]
    assert "PROCESSOR" not in res["permitted_agents"]
    assert res["transport_assignment"] is None
    assert res["processor_assignment"] is None
    assert res["agent_statuses"]["TRANSPORT"] == "NOT_SELECTED"
    assert res["agent_statuses"]["PROCESSOR"] == "NOT_SELECTED"

    # Warehouse MUST be allocated and persisted
    wh = res["warehouse_assignment"]
    assert wh is not None and wh.get("persisted") is True
    assert wh.get("negotiation_id") == "neg_mat_fw"
    assert res["agent_statuses"]["WAREHOUSE"] == "COMPLETED"

    # Missing transport dependency must be explicitly reported
    assert res["dependencies"]["transport"]["status"] == "MISSING_DEPENDENCY"

    # Costs must reconcile exactly
    cb = res["cost_breakdown"]
    expected_produce = round(res["winner"]["final_price"] * res["allocated_quantity"], 2)
    expected_wh = round(wh["total_daily_cost"] * wh["recommended_days"], 2)
    assert cb["produce_cost"] == expected_produce
    assert cb["warehouse_cost"] == expected_wh
    assert cb["transport_cost"] == 0.0
    assert cb["processor_cost"] == 0.0
    assert cb["total_cost"] == round(expected_produce + expected_wh, 2)


@pytest.mark.asyncio
async def test_no_eligible_farmers_blocks_downstream_no_phantom_booking():
    await init_db()
    req = _base_req(
        {"farmer_matching": True, "warehouse": True, "transport": False, "processor": False},
        sellers=[],
        allow_test_fixtures=False,
    )
    res = await buyer_orchestration_service.orchestrate_negotiation(req, negotiation_id="neg_mat_empty")
    assert res["status"] == "NO_ELIGIBLE_FARMERS"
    assert res["candidate_count"] == 0
    assert res["allocated_quantity"] == 0.0
    assert res["transport_assignment"] is None
    assert res["warehouse_assignment"] is None
    assert res["processor_assignment"] is None
    assert res["agent_statuses"]["WAREHOUSE"] == "BLOCKED_NO_FARMER_DEAL"
    assert res["cost_breakdown"]["total_cost"] == 0.0


@pytest.mark.asyncio
async def test_farmer_only_keeps_all_downstream_inactive():
    await init_db()
    req = _base_req({
        "farmer_matching": True,
        "warehouse": False,
        "transport": False,
        "processor": False,
    })
    res = await buyer_orchestration_service.orchestrate_negotiation(req, negotiation_id="neg_mat_fo")
    assert res["transport_assignment"] is None
    assert res["warehouse_assignment"] is None
    assert res["processor_assignment"] is None
    assert res["agent_statuses"]["TRANSPORT"] == "NOT_SELECTED"
    assert res["agent_statuses"]["WAREHOUSE"] == "NOT_SELECTED"
    assert res["agent_statuses"]["PROCESSOR"] == "NOT_SELECTED"


@pytest.mark.asyncio
async def test_budget_exceeded_no_deal_and_blocks_downstream():
    await init_db()
    req = _base_req(
        {"farmer_matching": True, "warehouse": True, "transport": False, "processor": False},
        target_price=20.0,
        max_price=25.0,
        reservation_price=25.0,
        sellers=[_soybean_fixture_seller(price=62.0, floor=58.0)],
    )
    res = await buyer_orchestration_service.orchestrate_negotiation(req, negotiation_id="neg_mat_budget")
    assert res["winner"] is None
    assert res["allocated_quantity"] == 0.0
    assert res["warehouse_assignment"] is None
    assert res["transport_assignment"] is None
    assert res["agent_statuses"]["WAREHOUSE"] == "BLOCKED_NO_FARMER_DEAL"


@pytest.mark.asyncio
async def test_partial_supply_reports_allocated_and_remaining():
    await init_db()
    req = _base_req(
        {"farmer_matching": True, "warehouse": False, "transport": False, "processor": False},
        sellers=[_soybean_fixture_seller(qty=2000.0, price=58.0, floor=52.0)],
    )
    res = await buyer_orchestration_service.orchestrate_negotiation(req, negotiation_id="neg_mat_partial")
    assert res["requested_quantity"] == 5000.0
    assert res["allocated_quantity"] == 2000.0
    assert res["remaining_quantity"] == 3000.0


@pytest.mark.asyncio
async def test_self_arranged_transport_dependency_reported():
    await init_db()
    req = _base_req(
        {"farmer_matching": True, "warehouse": True, "transport": False, "processor": False},
        self_arranged_transport={"carrier": "Buyer Own Fleet", "vehicle_no": "MH-04-AB-1234"},
    )
    res = await buyer_orchestration_service.orchestrate_negotiation(req, negotiation_id="neg_mat_self_tr")
    assert res["transport_assignment"] is None
    assert res["dependencies"]["transport"]["status"] == "USER_ARRANGED"


@pytest.mark.asyncio
async def test_concurrent_warehouse_bookings_prevent_double_book():
    from sqlalchemy import delete
    from backend.db.models.schema import DBWarehouseBooking
    from backend.db.session import AsyncSessionLocal
    await init_db()
    async with AsyncSessionLocal() as session:
        await session.execute(delete(DBWarehouseBooking).where(DBWarehouseBooking.warehouse_id == "wh_nashik_cold"))
        await session.commit()
    payload = {
        "quantity": 11000.0,
        "location": "Nashik",
        "crop": "Onion",
        "shelf_life": 4,
        "warehouse_id": "wh_nashik_cold",
    }

    async def _try_book(uid):
        try:
            await assign_storage(payload, booked_by=uid)
            return "OK"
        except ValueError as e:
            return f"ERR:{e}"

    results = await asyncio.gather(_try_book("u1"), _try_book("u2"))
    ok_count = sum(1 for r in results if r == "OK")
    err_count = sum(1 for r in results if r.startswith("ERR:"))
    assert ok_count == 1
    assert err_count == 1
