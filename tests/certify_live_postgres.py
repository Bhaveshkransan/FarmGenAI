"""
Phase 1.1 Live PostgreSQL Certification Script.
Runs against the real PostgreSQL, Redis, ChromaDB, and Ollama Docker services.
Uses strictly isolated `cert_*` IDs and cleans up ONLY its own test rows.
"""

import asyncio
import json
import random
from datetime import datetime, timezone
from uuid import uuid4

from httpx import AsyncClient, ASGITransport
from sqlalchemy import delete, select

from backend.core.constants import SUPPORTED_CROPS, STATUTORY_BENCHMARKS
from backend.core.security import create_access_token
from backend.db.models.schema import DBNegotiation, DBProduce, DBWarehouseBooking
from backend.db.session import AsyncSessionLocal, db_url, init_db
from backend.repositories.database_repo import Database
from backend.services.buyer_orchestrator import buyer_orchestration_service
from backend.services.storage_service import assign_storage


MAHA_DISTRICTS = ["Nashik", "Pune", "Thane", "Nagpur", "Latur", "Kolhapur", "Solapur"]


def _fixture_seller(crop: str, price: float, floor: float, qty: float, loc: str, idx: int = 1):
    return {
        "id": f"cert_seller_{crop.lower()}_{idx}",
        "name": f"Cert {crop} Producer {idx}",
        "crop": crop,
        "quantity": qty,
        "price": price,
        "min_price": floor,
        "floor_price": floor,
        "flexibility": 0.25,
        "location": loc,
        "distance_km": 120.0 + idx * 15,
        "match_score": 95.0 - idx,
    }


async def _cleanup_cert_rows(neg_ids, prod_ids):
    async with AsyncSessionLocal() as session:
        if neg_ids:
            await session.execute(delete(DBWarehouseBooking).where(DBWarehouseBooking.negotiation_id.in_(neg_ids)))
            await session.execute(delete(DBNegotiation).where(DBNegotiation.negotiation_id.in_(neg_ids)))
        await session.execute(delete(DBWarehouseBooking).where(DBWarehouseBooking.booked_by.like("cert_%")))
        if prod_ids:
            await session.execute(delete(DBProduce).where(DBProduce.id.in_(prod_ids)))
        await session.commit()


async def main():
    assert "postgres" in db_url.lower(), f"Expected PostgreSQL, got {db_url}"
    await init_db()
    print(f"DB_URL_SCHEME={db_url.split('://')[0]}")

    report = {
        "db_mode": "postgresql",
        "workflows": {},
        "postgres_checks": {},
        "randomized_7_crop": [],
    }
    created_negs = []
    created_prods = []

    try:
        # ── 1. All 8 Autonomous Workflows ────────────────────────────────────
        workflow_defs = [
            ("1_farmer_only", {"farmer_matching": True, "transport": False, "warehouse": False, "processor": False}, "SINGLE_AGENT", True),
            ("2_farmer_warehouse", {"farmer_matching": True, "transport": False, "warehouse": True, "processor": False}, "MULTI_AGENT", True),
            ("3_farmer_transport", {"farmer_matching": True, "transport": True, "warehouse": False, "processor": False}, "MULTI_AGENT", True),
            ("4_farmer_transport_warehouse", {"farmer_matching": True, "transport": True, "warehouse": True, "processor": False}, "MULTI_AGENT", True),
            ("5_full_supply_chain", {"farmer_matching": True, "transport": True, "warehouse": True, "processor": True}, "FULL_SUPPLY_CHAIN", True),
            ("6_transport_only", {"farmer_matching": False, "transport": True, "warehouse": False, "processor": False}, "TRANSPORT_ONLY", False),
            ("7_warehouse_only", {"farmer_matching": False, "transport": False, "warehouse": True, "processor": False}, "WAREHOUSE_ONLY", False),
            ("8_processor_only", {"farmer_matching": False, "transport": False, "warehouse": False, "processor": True}, "PROCESSOR_ONLY", False),
        ]

        for name, services, wf_mode, expect_farmer in workflow_defs:
            neg_id = f"cert_wf_{name}_{uuid4().hex[:6]}"
            created_negs.append(neg_id)
            qty = 2000.0 if name == "2_farmer_warehouse" else 1000.0
            if name == "2_farmer_warehouse":
                qty = 5000.0
            req = {
                "crop": "Soybean",
                "quantity": qty,
                "min_purchase_quantity": 500.0,
                "target_price": 59.0,
                "max_price": 66.30,
                "reservation_price": 66.30,
                "location": "Thane, Maharashtra",
                "delivery_location": "Thane, Maharashtra",
                "holding_days": 3,
                "workflow_mode": wf_mode,
                "user_id": f"cert_buyer_{name}",
                "selected_services": services,
                "sellers": [_fixture_seller("Soybean", 60.0, 55.0, qty, "Nashik, Maharashtra")] if expect_farmer else [],
            }
            res = await buyer_orchestration_service.orchestrate_negotiation(req, negotiation_id=neg_id)
            # Clear warehouse booking immediately between workflows so capacity remains clean
            async with AsyncSessionLocal() as session:
                await session.execute(delete(DBWarehouseBooking).where(DBWarehouseBooking.negotiation_id == neg_id))
                await session.commit()

            # Verify deselected agents stayed strictly inactive
            checks = {
                "transport_isolated": (res.get("transport_assignment") is None) if not services["transport"] else True,
                "warehouse_isolated": (res.get("warehouse_assignment") is None) if not services["warehouse"] else True,
                "processor_isolated": (res.get("processor_assignment") is None) if not services["processor"] else True,
                "ceiling_preserved": res.get("reservation_price") == 66.30,
                "qty_preserved": res.get("requested_quantity") == qty,
            }
            assert all(checks.values()), f"Workflow {name} failed isolation checks: {checks}"

            report["workflows"][name] = {
                "status": res.get("status"),
                "permitted_agents": res.get("permitted_agents"),
                "agent_statuses": res.get("agent_statuses"),
                "dependencies": res.get("dependencies"),
                "cost_breakdown": res.get("cost_breakdown"),
                "checks": checks,
            }
            print(f"WF {name}: status={res.get('status')} agent_statuses={res.get('agent_statuses')} cost={res.get('cost_breakdown', {}).get('total_cost')}")

        # ── 2. PostgreSQL Concurrent Warehouse Capacity Lock ─────────────────
        async def _try_wh(uid):
            try:
                await assign_storage(
                    {"quantity": 11000.0, "location": "Nashik", "crop": "Onion", "shelf_life": 4, "warehouse_id": "wh_nashik_cold"},
                    booked_by=uid,
                )
                return "OK"
            except ValueError as e:
                return f"ERR:{e}"

        wh_results = await asyncio.gather(_try_wh("cert_wh_1"), _try_wh("cert_wh_2"))
        wh_ok = sum(1 for r in wh_results if r == "OK")
        wh_err = sum(1 for r in wh_results if r.startswith("ERR:"))
        report["postgres_checks"]["concurrent_warehouse_booking"] = {"ok": wh_ok, "err": wh_err, "results": wh_results, "passed": (wh_ok == 1 and wh_err == 1)}
        print(f"PG CONCURRENT WAREHOUSE: ok={wh_ok} err={wh_err}")

        # ── 3. PostgreSQL Concurrent Produce Inventory Deduction ─────────────
        prod_id = f"cert_prod_{uuid4().hex[:8]}"
        created_prods.append(prod_id)
        async with AsyncSessionLocal() as session:
            session.add(DBProduce(
                id=prod_id,
                user_id="cert_farmer_1",
                farmer_name="Cert Farmer",
                crop="Soybean",
                quantity=100.0,
                min_price=50.0,
                expected_price=58.0,
                status="ACTIVE",
                location="Nashik",
            ))
            await session.commit()

        async def _try_deduct():
            try:
                await Database.deduct_produce_inventory_async(prod_id, 80.0)
                return "OK"
            except ValueError as e:
                return f"ERR:{e}"

        inv_results = await asyncio.gather(_try_deduct(), _try_deduct())
        inv_ok = sum(1 for r in inv_results if r == "OK")
        inv_err = sum(1 for r in inv_results if r.startswith("ERR:"))
        async with AsyncSessionLocal() as session:
            p_after = await session.get(DBProduce, prod_id)
            qty_after = float(p_after.quantity) if p_after else -1.0
        report["postgres_checks"]["concurrent_inventory_deduction"] = {
            "ok": inv_ok, "err": inv_err, "qty_after": qty_after,
            "passed": (inv_ok == 1 and inv_err == 1 and qty_after == 20.0),
        }
        print(f"PG CONCURRENT INVENTORY: ok={inv_ok} err={inv_err} qty_after={qty_after}")

        # ── 4. Duplicate Finalization & Oversell Rollback via HTTP ───────────
        from backend.main import app
        neg_dup = f"cert_dup_{uuid4().hex[:8]}"
        created_negs.append(neg_dup)
        async with AsyncSessionLocal() as session:
            session.add(DBNegotiation(
                negotiation_id=neg_dup,
                user_id="cert_buyer_dup",
                farmer_id="cert_farmer_1",
                crop="Soybean",
                quantity=20.0,
                market_price=55.0,
                min_price=50.0,
                final_price=55.0,
                status="ACTIVE",
                listing_id=prod_id,
            ))
            await session.commit()

        tok = create_access_token({"sub": "cert_buyer_dup", "role": "buyer"})
        hdr = {"Authorization": f"Bearer {tok}"}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Oversell attempt (remaining inventory is 20 kg, trying 50 kg) MUST return 400 and NOT finalize!
            r_over = await client.post(f"/api/v1/negotiations/{neg_dup}/accept", json={"price": 55.0, "quantity": 50.0, "listing_id": prod_id}, headers=hdr)
            async with AsyncSessionLocal() as session:
                n_check = await session.get(DBNegotiation, neg_dup)
                status_after_over = n_check.status if n_check else None

            # Valid accept (20 kg) MUST return 200
            r_ok = await client.post(f"/api/v1/negotiations/{neg_dup}/accept", json={"price": 55.0, "quantity": 20.0, "listing_id": prod_id}, headers=hdr)
            # Duplicate accept MUST return 409
            r_dup = await client.post(f"/api/v1/negotiations/{neg_dup}/accept", json={"price": 55.0, "quantity": 20.0, "listing_id": prod_id}, headers=hdr)

        report["postgres_checks"]["oversell_rollback"] = {
            "http_status": r_over.status_code,
            "db_status_after": status_after_over,
            "passed": (r_over.status_code == 400 and status_after_over == "ACTIVE"),
        }
        report["postgres_checks"]["duplicate_finalization_guard"] = {
            "first_status": r_ok.status_code,
            "second_status": r_dup.status_code,
            "passed": (r_ok.status_code == 200 and r_dup.status_code == 409),
        }
        print(f"PG OVERSELL ROLLBACK: http={r_over.status_code} db_status={status_after_over}")
        print(f"PG DUPLICATE ACCEPT: first={r_ok.status_code} second={r_dup.status_code}")

        # ── 5. Randomized 7-Crop Maharashtra Matrix (Feasible + Infeasible) ──
        rng = random.Random(20261219)
        for crop in SUPPORTED_CROPS:
            bench_raw = STATUTORY_BENCHMARKS[crop]
            bench = bench_raw["benchmark"] / 100.0 if bench_raw["unit"] == "per_quintal" else bench_raw["benchmark"]
            loc = rng.choice(MAHA_DISTRICTS) + ", Maharashtra"
            qty = float(rng.choice([500, 1000, 2500]))
            feasible = rng.choice([True, True, False])
            if feasible:
                target_p = round(bench * 1.15, 2)
                max_p = round(bench * 1.35, 2)
                seller = _fixture_seller(crop, round(bench * 1.12, 2), round(bench * 1.0, 2), qty, loc)
            else:
                target_p = round(bench * 0.5, 2)
                max_p = round(bench * 0.6, 2)
                seller = _fixture_seller(crop, round(bench * 1.3, 2), round(bench * 1.2, 2), qty, loc)

            nid = f"cert_rnd_{crop.lower()}_{uuid4().hex[:5]}"
            created_negs.append(nid)
            res = await buyer_orchestration_service.orchestrate_negotiation({
                "crop": crop,
                "quantity": qty,
                "min_purchase_quantity": 250.0,
                "target_price": target_p,
                "max_price": max_p,
                "reservation_price": max_p,
                "location": loc,
                "delivery_location": loc,
                "selected_services": {"farmer_matching": True, "warehouse": False, "transport": False, "processor": False},
                "sellers": [seller],
            }, negotiation_id=nid)
            passed = (res["winner"] is not None) if feasible else (res["winner"] is None)
            report["randomized_7_crop"].append({
                "crop": crop, "district": loc, "qty": qty, "feasible_expected": feasible,
                "status": res["status"], "allocated": res["allocated_quantity"],
                "transport_none": res["transport_assignment"] is None,
                "passed": passed and res["transport_assignment"] is None,
            })
            print(f"RND {crop} ({loc}, feasible={feasible}): status={res['status']} alloc={res['allocated_quantity']} passed={passed}")

        print("=== JSON_SUMMARY_BEGIN ===")
        print(json.dumps(report, indent=2, default=str))
        print("=== JSON_SUMMARY_END ===")

    finally:
        await _cleanup_cert_rows(created_negs, created_prods)
        print("CLEANUP_COMPLETE")


if __name__ == "__main__":
    asyncio.run(main())
