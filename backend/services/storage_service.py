from copy import deepcopy
from datetime import datetime, timezone
import asyncio
import math
from uuid import uuid4

from sqlalchemy import select

from backend.db.models.schema import DBWarehouseBooking
from backend.db.session import AsyncSessionLocal
from database.db import Database


_WAREHOUSE_LOCK = asyncio.Lock()

_WAREHOUSE_PROFILES = [
    {
        "id": "wh_nashik_cold",
        "name": "Nashik Cold Storage",
        "location": "Nashik",
        "capacity_kg": 12000.0,
        "base_cost_per_kg_per_day": 1.9,
    },
    {
        "id": "wh_pune_hub",
        "name": "Pune Agro Hub",
        "location": "Pune",
        "capacity_kg": 9500.0,
        "base_cost_per_kg_per_day": 1.6,
    },
    {
        "id": "wh_mumbai_port",
        "name": "Mumbai Port Warehouse",
        "location": "Mumbai",
        "capacity_kg": 18000.0,
        "base_cost_per_kg_per_day": 2.2,
    },
]


async def _get_storage_loads_from_session(session) -> dict:
    loads = {profile["id"]: 0.0 for profile in _WAREHOUSE_PROFILES}
    # 1. Authoritative persisted warehouse bookings
    res = await session.execute(
        select(DBWarehouseBooking).where(DBWarehouseBooking.status.in_(["ASSIGNED", "CONFIRMED", "ACTIVE"]))
    )
    for row in res.scalars().all():
        if row.warehouse_id in loads:
            loads[row.warehouse_id] += float(row.quantity or 0.0)

    # 2. Historical in-memory ESCALATED_STORAGE rows (backward-compatibility)
    status_rows = list(Database.negotiations.values())
    storage_rows = [row for row in status_rows if row.get("status") == "ESCALATED_STORAGE"]
    for index, row in enumerate(storage_rows):
        wh = _WAREHOUSE_PROFILES[index % len(_WAREHOUSE_PROFILES)]
        loads[wh["id"]] += float(row.get("quantity", 0) or 0)

    return loads


async def _get_storage_loads() -> dict:
    async with AsyncSessionLocal() as session:
        return await _get_storage_loads_from_session(session)


def _format_warehouses(loads: dict) -> list:
    result = []
    for profile in _WAREHOUSE_PROFILES:
        used = round(loads.get(profile["id"], 0.0), 2)
        available = max(profile["capacity_kg"] - used, 0.0)
        utilization_pct = round((used / profile["capacity_kg"]) * 100, 2) if profile["capacity_kg"] else 0.0
        result.append(
            {
                **deepcopy(profile),
                "used_capacity_kg": used,
                "available_capacity_kg": round(available, 2),
                "utilization_pct": utilization_pct,
            }
        )
    return result


async def list_warehouses():
    loads = await _get_storage_loads()
    return _format_warehouses(loads)


async def assign_storage(produce: dict, booked_by: str | None = None):
    try:
        quantity = float(produce.get("quantity", 0) or 0)
    except (TypeError, ValueError):
        raise ValueError("quantity must be a valid finite number greater than 0")
    if not math.isfinite(quantity) or quantity <= 0:
        raise ValueError("quantity must be a finite number greater than 0")

    try:
        shelf_life = int(produce.get("shelf_life", 3) or 3)
    except (TypeError, ValueError):
        raise ValueError("shelf_life must be a positive integer")
    if shelf_life <= 0:
        raise ValueError("shelf_life must be greater than 0")

    location = str(produce.get("location", "")).strip() or "Unknown"
    crop = str(produce.get("crop", "produce")).strip() or "produce"
    negotiation_id = produce.get("negotiation_id")
    preferred_warehouse_id = produce.get("warehouse_id")

    async with _WAREHOUSE_LOCK:
        async with AsyncSessionLocal() as session:
            loads = await _get_storage_loads_from_session(session)
            warehouses = _format_warehouses(loads)

            if preferred_warehouse_id:
                candidates = [w for w in warehouses if w["id"] == preferred_warehouse_id]
                if not candidates:
                    raise ValueError(f"Unknown warehouse_id: {preferred_warehouse_id}")
                viable = [w for w in candidates if w["available_capacity_kg"] >= quantity]
            else:
                viable = [w for w in warehouses if w["available_capacity_kg"] >= quantity]

            if not viable:
                raise ValueError("No warehouse has enough available capacity for this quantity")

            def _rank_key(wh):
                location_bonus = 0 if wh["location"].lower() == location.lower() else 1
                urgency_penalty = 0.25 if shelf_life <= 2 else 0
                effective_cost = wh["base_cost_per_kg_per_day"] + urgency_penalty
                return (location_bonus, effective_cost, -wh["available_capacity_kg"])

            selected = sorted(viable, key=_rank_key)[0]
            total_daily_cost = round(quantity * selected["base_cost_per_kg_per_day"], 2)
            recommended_days = max(1, min(7, shelf_life))
            booking_id = f"whb_{uuid4().hex[:10]}"
            created_at = datetime.now(timezone.utc).isoformat()

            record = DBWarehouseBooking(
                booking_id=booking_id,
                warehouse_id=selected["id"],
                warehouse_name=selected["name"],
                location=selected["location"],
                negotiation_id=negotiation_id,
                booked_by=booked_by,
                crop=crop,
                quantity=quantity,
                recommended_days=recommended_days,
                cost_per_kg_per_day=selected["base_cost_per_kg_per_day"],
                total_daily_cost=total_daily_cost,
                status="ASSIGNED",
                created_at=created_at,
            )
            session.add(record)
            await session.commit()

            return {
                "booking_id": booking_id,
                "warehouse_id": selected["id"],
                "warehouse": selected["name"],
                "location": selected["location"],
                "negotiation_id": negotiation_id,
                "booked_by": booked_by,
                "crop": crop,
                "quantity": quantity,
                "cost_per_kg_per_day": selected["base_cost_per_kg_per_day"],
                "total_daily_cost": total_daily_cost,
                "available_capacity_after_assignment": round(selected["available_capacity_kg"] - quantity, 2),
                "recommended_days": recommended_days,
                "status": "ASSIGNED",
                "persisted": True,
                "created_at": created_at,
            }
