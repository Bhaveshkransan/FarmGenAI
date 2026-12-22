import json
from copy import deepcopy
from uuid import uuid4
import asyncio
from datetime import datetime, timezone
from sqlalchemy import select

from backend.db.session import AsyncSessionLocal, engine, Base, _run_async
from backend.db.models.schema import *
from backend.db.models.transport_agent_models import *

class Database:
    @classmethod
    def __init__(cls, session):
        session = session

    users: dict = {}
    farmers: dict = {}
    buyers: dict = {}
    produce: dict = {}
    negotiations: dict = {}
    offers: dict = {}
    contracts: dict = {}
    history: dict = {}
    buyer_workflows: dict = {}

    @staticmethod
    def generate_id(prefix: str) -> str:
        return f"{prefix}_{uuid4().hex[:8]}"
    @classmethod
    async def reset(cls):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        Database.users.clear()
        Database.farmers.clear()
        Database.buyers.clear()
        Database.produce.clear()
        Database.negotiations.clear()
        Database.offers.clear()
        Database.contracts.clear()
        Database.history.clear()
        Database.buyer_workflows.clear()
    @classmethod
    async def upsert_farmer_async(cls, payload: dict) -> dict:
        p = deepcopy(payload)
        farmer_id = p.get("id") or Database.generate_id("farmer")
        p["id"] = farmer_id
        async with AsyncSessionLocal() as session:
            db_farmer = await session.get(DBFarmer, farmer_id)
            if not db_farmer:
                db_farmer = DBFarmer(id=farmer_id)
                session.add(db_farmer)
            db_farmer.name = p.get("name")
            db_farmer.contact_number = p.get("contact_number")
            db_farmer.location = p.get("location")
            db_farmer.village = p.get("village")
            db_farmer.taluka = p.get("taluka")
            db_farmer.district = p.get("district")
            db_farmer.state = p.get("state")
            db_farmer.latitude = p.get("latitude")
            db_farmer.longitude = p.get("longitude")
            db_farmer.language = p.get("language")
            db_farmer.farm_size_acres = p.get("farm_size_acres")
            db_farmer.farming_type = p.get("farming_type")
            db_farmer.preferences = p.get("preferences")
            await session.commit()
        Database.farmers[farmer_id] = p
        return p
    @classmethod
    async def upsert_buyer_async(cls, payload: dict) -> dict:
        p = deepcopy(payload)
        buyer_id = p.get("id") or Database.generate_id("buyer")
        p["id"] = buyer_id
        async with AsyncSessionLocal() as session:
            db_buyer = await session.get(DBBuyer, buyer_id)
            if not db_buyer:
                db_buyer = DBBuyer(id=buyer_id)
                session.add(db_buyer)
            
            db_buyer.user_id = p.get("user_id")
            db_buyer.buyer_name = p.get("buyer_name")
            db_buyer.crop = p.get("crop")
            db_buyer.min_price = p.get("target_price") or p.get("min_price")
            db_buyer.max_price = p.get("max_price") or p.get("budget")
            db_buyer.quantity = p.get("quantity")
            db_buyer.location = p.get("location")
            db_buyer.urgency = p.get("urgency")
            db_buyer.neg_mode = p.get("neg_mode")
            db_buyer.strategy = p.get("strategy")
            db_buyer.status = p.get("status", "ACTIVE")
            await session.commit()
        Database.buyers[buyer_id] = p
        return p
    @classmethod
    async def list_buyers_async(cls) -> list:
        async with AsyncSessionLocal() as session:
            res = await session.execute(select(DBBuyer))
            rows = res.scalars().all()
            results = []
            for r in rows:
                is_req = bool((r.crop and str(r.crop).strip()) or str(r.id or "").startswith("req_"))
                results.append({
                    "id": r.id,
                    "requirement_id": r.id,
                    "kind": "requirement" if is_req else "profile",
                    "user_id": r.user_id,
                    "name": r.buyer_name,
                    "buyer_name": r.buyer_name,
                    "crop": r.crop,
                    "min_price": r.min_price,
                    "target_price": r.min_price,
                    "max_price": r.max_price,
                    "budget": (r.quantity or 0) * (r.max_price or 0) if r.quantity else 0,
                    "quantity": r.quantity,
                    "location": r.location,
                    "urgency": r.urgency,
                    "neg_mode": r.neg_mode,
                    "strategy": r.strategy,
                    "status": r.status or "ACTIVE"
                })
        for b_id, b_val in Database.buyers.items():
            if not any(x["id"] == b_id for x in results):
                results.append(b_val)
        return results
    @classmethod
    async def upsert_produce_async(cls, payload: dict) -> dict:
        p = deepcopy(payload)
        produce_id = p.get("id") or Database.generate_id("produce")
        p["id"] = produce_id
        async with AsyncSessionLocal() as session:
            db_produce = await session.get(DBProduce, produce_id)
            if not db_produce:
                db_produce = DBProduce(id=produce_id)
                session.add(db_produce)
            
            db_produce.user_id = p.get("user_id")
            db_produce.farmer_name = p.get("farmer_name")
            db_produce.crop = p.get("crop")
            db_produce.crop_category = p.get("crop_category")
            db_produce.variety = p.get("variety")
            db_produce.grade = p.get("grade")
            db_produce.quantity = p.get("quantity")
            db_produce.unit = p.get("unit", "kg")
            db_produce.min_sale_quantity = p.get("min_sale_quantity")
            db_produce.expected_price = p.get("expected_price")
            db_produce.min_price = p.get("min_price")
            db_produce.price_unit = p.get("price_unit", "per_kg")
            db_produce.quality_info = p.get("quality_info")
            db_produce.harvest_date = p.get("harvest_date")
            db_produce.availability_date = p.get("availability_date")
            db_produce.preferred_selling_date = p.get("preferred_selling_date")
            db_produce.shelf_life = p.get("shelf_life")
            db_produce.location = p.get("location")
            db_produce.latitude = p.get("latitude")
            db_produce.longitude = p.get("longitude")
            db_produce.storage_info = p.get("storage_info")
            db_produce.processing_info = p.get("processing_info")
            db_produce.transport_reqs = p.get("transport_reqs")
            db_produce.selected_services = p.get("selected_services")
            db_produce.images = p.get("images")
            db_produce.description = p.get("description")
            db_produce.language = p.get("language")
            db_produce.status = p.get("status", "ACTIVE")
            await session.commit()
        Database.produce[produce_id] = p
        return p
    @classmethod
    async def list_produce_async(cls) -> list:
        async with AsyncSessionLocal() as session:
            res = await session.execute(select(DBProduce))
            rows = res.scalars().all()
            results = []
            for r in rows:
                results.append({
                    "id": r.id,
                    "user_id": r.user_id,
                    "farmer_name": r.farmer_name,
                    "crop": r.crop,
                    "crop_category": r.crop_category,
                    "variety": r.variety,
                    "grade": r.grade,
                    "quantity": r.quantity,
                    "unit": r.unit,
                    "min_sale_quantity": r.min_sale_quantity,
                    "expected_price": r.expected_price,
                    "min_price": r.min_price,
                    "price_unit": r.price_unit,
                    "quality_info": r.quality_info,
                    "harvest_date": r.harvest_date,
                    "availability_date": r.availability_date,
                    "preferred_selling_date": r.preferred_selling_date,
                    "shelf_life": r.shelf_life,
                    "location": r.location,
                    "latitude": r.latitude,
                    "longitude": r.longitude,
                    "storage_info": r.storage_info,
                    "processing_info": r.processing_info,
                    "transport_reqs": r.transport_reqs,
                    "selected_services": r.selected_services,
                    "images": r.images,
                    "description": r.description,
                    "language": r.language,
                    "status": r.status
                })
        Database.produce = {p["id"]: p for p in results}
        return results
    @classmethod
    async def get_produce_async(cls, produce_id: str) -> dict | None:
        async with AsyncSessionLocal() as session:
            db_produce = await session.get(DBProduce, produce_id)
            if db_produce:
                return {
                    "id": db_produce.id,
                    "user_id": db_produce.user_id,
                    "farmer_name": db_produce.farmer_name,
                    "crop": db_produce.crop,
                    "crop_category": db_produce.crop_category,
                    "variety": db_produce.variety,
                    "grade": db_produce.grade,
                    "quantity": db_produce.quantity,
                    "unit": db_produce.unit,
                    "min_sale_quantity": db_produce.min_sale_quantity,
                    "expected_price": db_produce.expected_price,
                    "min_price": db_produce.min_price,
                    "price_unit": db_produce.price_unit,
                    "quality_info": db_produce.quality_info,
                    "harvest_date": db_produce.harvest_date,
                    "availability_date": db_produce.availability_date,
                    "preferred_selling_date": db_produce.preferred_selling_date,
                    "shelf_life": db_produce.shelf_life,
                    "location": db_produce.location,
                    "latitude": db_produce.latitude,
                    "longitude": db_produce.longitude,
                    "storage_info": db_produce.storage_info,
                    "processing_info": db_produce.processing_info,
                    "transport_reqs": db_produce.transport_reqs,
                    "selected_services": db_produce.selected_services,
                    "images": db_produce.images,
                    "description": db_produce.description,
                    "language": db_produce.language,
                    "status": db_produce.status
                }
            return None
    @classmethod
    async def delete_produce_async(cls, produce_id: str):
        async with AsyncSessionLocal() as session:
            db_produce = await session.get(DBProduce, produce_id)
            if db_produce:
                db_produce.status = "EXPIRED"
                await session.commit()
        if produce_id in Database.produce:
            Database.produce[produce_id]["status"] = "EXPIRED"

    @classmethod
    async def deduct_produce_inventory_async(cls, produce_id: str, sold_quantity: float) -> dict | None:
        import math
        if not produce_id:
            return None
        qty = float(sold_quantity)
        if not math.isfinite(qty) or qty <= 0:
            raise ValueError("sold_quantity must be a finite number greater than 0")
        async with AsyncSessionLocal() as session:
            res = await session.execute(
                select(DBProduce).where(DBProduce.id == produce_id).with_for_update()
            )
            db_produce = res.scalar_one_or_none()
            if not db_produce:
                return None
            current_status = (db_produce.status or "ACTIVE").upper()
            if current_status not in ("ACTIVE", "PARTIAL"):
                raise ValueError(f"Listing '{produce_id}' is not available for sale (status={current_status}).")
            current_qty = float(db_produce.quantity or 0)
            if qty > current_qty:
                raise ValueError(
                    f"Insufficient inventory for listing '{produce_id}': requested {qty} kg, available {current_qty} kg."
                )
            remaining = round(current_qty - qty, 2)
            db_produce.quantity = remaining
            db_produce.status = "SOLD" if remaining <= 0 else "ACTIVE"
            await session.commit()
            result = {
                "id": db_produce.id,
                "crop": db_produce.crop,
                "quantity": db_produce.quantity,
                "status": db_produce.status
            }
            if produce_id in Database.produce:
                Database.produce[produce_id]["quantity"] = remaining
                Database.produce[produce_id]["status"] = db_produce.status
            return result
    @classmethod
    async def create_booking_async(cls, booking: dict):
        from backend.db.models.transport_agent_models import DBVehicle
        from sqlalchemy import select
        async with AsyncSessionLocal() as session:
            db_booking = DBBooking(
                booking_id=booking["booking_id"],
                negotiation_id=booking.get("negotiation_id"),
                crop=booking.get("crop"),
                origin_location=booking.get("origin_location"),
                destination_location=booking.get("destination_location"),
                booked_by=booking.get("booked_by"),
                status=booking.get("status", "CONFIRMED"),
                vehicle_id=booking.get("vehicle_id"),
                truck=booking.get("truck"),
                capacity_kg=booking.get("capacity_kg"),
                quantity=booking.get("quantity"),
                distance_km=booking.get("distance_km"),
                pickup_time=booking.get("pickup_time"),
                estimated_transit_hours=booking.get("estimated_transit_hours"),
                estimated_cost=booking.get("estimated_cost"),
                created_at=booking.get("created_at")
            )
            session.add(db_booking)
            
            # Update DBVehicle status if vehicle_id provided
            if booking.get("vehicle_id"):
                v_res = await session.execute(select(DBVehicle).where(DBVehicle.vehicle_id == booking["vehicle_id"]))
                veh = v_res.scalars().first()
                if veh:
                    veh.status = "BOOKED"
            await session.commit()
    @classmethod
    async def get_booking_async(cls, booking_id: str) -> dict | None:
        async with AsyncSessionLocal() as session:
            db_booking = await session.get(DBBooking, booking_id)
            if db_booking:
                return {
                    "booking_id": db_booking.booking_id,
                    "negotiation_id": db_booking.negotiation_id,
                    "crop": db_booking.crop,
                    "origin_location": db_booking.origin_location,
                    "destination_location": db_booking.destination_location,
                    "booked_by": db_booking.booked_by,
                    "status": db_booking.status,
                    "vehicle_id": db_booking.vehicle_id,
                    "truck": db_booking.truck,
                    "capacity_kg": db_booking.capacity_kg,
                    "quantity": db_booking.quantity,
                    "distance_km": db_booking.distance_km,
                    "pickup_time": db_booking.pickup_time,
                    "estimated_transit_hours": db_booking.estimated_transit_hours,
                    "estimated_cost": db_booking.estimated_cost,
                    "created_at": db_booking.created_at,
                    "updated_at": db_booking.updated_at
                }
            return None
    @classmethod
    async def list_bookings_async(cls) -> list:
        async with AsyncSessionLocal() as session:
            res = await session.execute(select(DBBooking))
            rows = res.scalars().all()
            return [{
                "booking_id": r.booking_id,
                "negotiation_id": r.negotiation_id,
                "crop": r.crop,
                "origin_location": r.origin_location,
                "destination_location": r.destination_location,
                "booked_by": r.booked_by,
                "status": r.status,
                "vehicle_id": r.vehicle_id,
                "truck": r.truck,
                "capacity_kg": r.capacity_kg,
                "quantity": r.quantity,
                "distance_km": r.distance_km,
                "pickup_time": r.pickup_time,
                "estimated_transit_hours": r.estimated_transit_hours,
                "estimated_cost": r.estimated_cost,
                "created_at": r.created_at,
                "updated_at": r.updated_at
            } for r in rows]
    @classmethod
    async def update_booking_async(cls, booking_id: str, payload: dict):
        async with AsyncSessionLocal() as session:
            async with AsyncSessionLocal() as session:
                db_booking = await session.get(DBBooking, booking_id)
                if db_booking:
                    if "status" in payload: db_booking.status = payload["status"]
                    if "updated_at" in payload: db_booking.updated_at = payload["updated_at"]
    @classmethod
    @classmethod
    async def create_negotiation_async(cls, payload: dict) -> dict:
        p = deepcopy(payload)
        neg_id = p.get("negotiation_id") or Database.generate_id("neg")
        p["negotiation_id"] = neg_id
        try:
            async with AsyncSessionLocal() as session:
                db_neg = await session.get(DBNegotiation, neg_id)
                if not db_neg:
                    db_neg = DBNegotiation(negotiation_id=neg_id)
                    session.add(db_neg)
                db_neg.crop = p.get("crop")
                db_neg.quantity = p.get("quantity")
                db_neg.farmer_id = p.get("farmer_id")
                db_neg.buyer_id = p.get("buyer_id")
                db_neg.user_id = p.get("user_id")
                db_neg.farmer_name = p.get("farmer") or p.get("farmer_name")
                db_neg.status = p.get("status")
                db_neg.current_round = p.get("current_round", 0)
                db_neg.summary = p.get("summary")
                db_neg.final_price = p.get("final_price")
                tp = p.get("transport_plan")
                if isinstance(tp, dict):
                    import json
                    tp = json.dumps(tp)
                db_neg.transport_plan = tp
                db_neg.peer_node = p.get("peer_node")
                db_neg.listing_id = p.get("listing_id")
                db_neg.min_price = p.get("min_price")
                db_neg.market_price = p.get("market_price")
                db_neg.logs = p.get("logs", [])
                db_neg.market_offers = p.get("market_offers", [])
                sb = p.get("selected_buyer") or {}
                if not isinstance(sb, dict):
                    sb = {}
                sb.setdefault("workflow_mode", p.get("workflow_mode", "FULL_SUPPLY_CHAIN"))
                if p.get("selected_services"):
                    sb.setdefault("selected_services", p.get("selected_services"))
                if p.get("district"):
                    sb.setdefault("district", p.get("district"))
                if p.get("location"):
                    sb.setdefault("location", p.get("location"))
                if p.get("buyer_location"):
                    sb.setdefault("buyer_location", p.get("buyer_location"))
                db_neg.selected_buyer = sb
                db_neg.signatures = p.get("signatures", {})
                db_neg.warehouse_plan = p.get("warehouse_plan")
                db_neg.processor_plan = p.get("processor_plan")
                db_neg.end_to_end_deal = p.get("end_to_end_deal")
                db_neg.contract_hash = p.get("contract_hash")
                await session.commit()
        except Exception:
            pass
        Database.negotiations[neg_id] = p
        return p
    @classmethod
    async def get_negotiation_async(cls, neg_id: str) -> dict:
        try:
            async with AsyncSessionLocal() as session:
                db_neg = await session.get(DBNegotiation, neg_id)
                if db_neg:
                    return {
                        "negotiation_id": db_neg.negotiation_id,
                        "crop": db_neg.crop,
                        "quantity": db_neg.quantity,
                        "min_price": getattr(db_neg, "min_price", None),
                        "market_price": getattr(db_neg, "market_price", None),
                        "target_price": getattr(db_neg, "min_price", None),
                        "farmer_id": db_neg.farmer_id,
                        "buyer_id": db_neg.buyer_id,
                        "user_id": db_neg.user_id,
                        "farmer": db_neg.farmer_name,
                        "farmer_name": db_neg.farmer_name,
                        "status": db_neg.status,
                        "current_round": db_neg.current_round,
                        "summary": db_neg.summary,
                        "final_price": db_neg.final_price,
                        "transport_plan": db_neg.transport_plan,
                        "warehouse_plan": getattr(db_neg, "warehouse_plan", None),
                        "processor_plan": getattr(db_neg, "processor_plan", None),
                        "workflow_mode": getattr(db_neg, "workflow_mode", None) or (db_neg.selected_buyer.get("workflow_mode") if isinstance(db_neg.selected_buyer, dict) else None) or "FULL_SUPPLY_CHAIN",
                        "selected_services": getattr(db_neg, "selected_services", None) or (db_neg.selected_buyer.get("selected_services") if isinstance(db_neg.selected_buyer, dict) else {}),
                        "district": getattr(db_neg, "district", None) or (db_neg.selected_buyer.get("district") if isinstance(db_neg.selected_buyer, dict) else None),
                        "location": getattr(db_neg, "location", None) or (db_neg.selected_buyer.get("location") if isinstance(db_neg.selected_buyer, dict) else None),
                        "buyer_name": getattr(db_neg, "buyer_name", None) or (db_neg.selected_buyer.get("buyer_name") if isinstance(db_neg.selected_buyer, dict) else None),
                        "peer_node": db_neg.peer_node,
                        "listing_id": getattr(db_neg, "listing_id", None),
                        "logs": db_neg.logs or [],
                        "market_offers": db_neg.market_offers or [],
                        "selected_buyer": db_neg.selected_buyer or {},
                        "signatures": db_neg.signatures or {},
                        "warehouse_plan": getattr(db_neg, "warehouse_plan", None),
                        "processor_plan": getattr(db_neg, "processor_plan", None),
                        "end_to_end_deal": getattr(db_neg, "end_to_end_deal", None),
                        "contract_hash": getattr(db_neg, "contract_hash", None)
                    }
        except Exception:
            pass
        return Database.negotiations.get(neg_id)

    @classmethod
    async def list_negotiations_async(cls, limit: int = 50) -> list:
        try:
            async with AsyncSessionLocal() as session:
                res = await session.execute(
                    select(DBNegotiation).order_by(DBNegotiation.negotiation_id.desc()).limit(limit)
                )
                rows = res.scalars().all()
                if rows:
                    return [{
                        "id": r.negotiation_id,
                        "negotiation_id": r.negotiation_id,
                        "crop": r.crop,
                        "quantity": r.quantity,
                        "min_price": getattr(r, "min_price", None),
                        "market_price": getattr(r, "market_price", None),
                        "farmer_id": r.farmer_id,
                        "buyer_id": r.buyer_id,
                        "user_id": r.user_id,
                        "farmer": r.farmer_name,
                        "farmer_name": r.farmer_name,
                        "status": r.status,
                        "current_round": r.current_round,
                        "summary": r.summary,
                        "final_price": r.final_price,
                        "transport_plan": r.transport_plan,
                        "peer_node": r.peer_node,
                        "listing_id": getattr(r, "listing_id", None),
                        "logs": r.logs or [],
                        "market_offers": r.market_offers or [],
                        "selected_buyer": r.selected_buyer or {},
                        "signatures": r.signatures or {},
                        "warehouse_plan": getattr(r, "warehouse_plan", None),
                        "processor_plan": getattr(r, "processor_plan", None),
                        "end_to_end_deal": getattr(r, "end_to_end_deal", None),
                        "contract_hash": getattr(r, "contract_hash", None),
                        "created_at": getattr(r, "created_at", None) or datetime.now(timezone.utc).isoformat()
                    } for r in rows]
        except Exception:
            pass
        negs = list(Database.negotiations.values())
        for n in negs:
            if not n.get("created_at"):
                n["created_at"] = datetime.now(timezone.utc).isoformat()
        negs.reverse()
        return negs[:limit]
    @classmethod
    async def update_negotiation_async(cls, neg_id: str, payload: dict):
        payload["negotiation_id"] = neg_id
        try:
            async with AsyncSessionLocal() as session:
                db_neg = await session.get(DBNegotiation, neg_id)
                if not db_neg:
                    db_neg = DBNegotiation(negotiation_id=neg_id)
                    session.add(db_neg)
                if "crop" in payload: db_neg.crop = payload["crop"]
                if "quantity" in payload: db_neg.quantity = payload["quantity"]
                if "farmer_id" in payload: db_neg.farmer_id = payload["farmer_id"]
                if "buyer_id" in payload: db_neg.buyer_id = payload["buyer_id"]
                if "user_id" in payload: db_neg.user_id = payload["user_id"]
                if "farmer_name" in payload or "farmer" in payload: db_neg.farmer_name = payload.get("farmer") or payload.get("farmer_name")
                if "status" in payload: db_neg.status = payload["status"]
                if "min_price" in payload: db_neg.min_price = payload["min_price"]
                if "market_price" in payload: db_neg.market_price = payload["market_price"]
                if "current_round" in payload: db_neg.current_round = payload["current_round"]
                if "summary" in payload: db_neg.summary = payload["summary"]
                if "final_price" in payload: db_neg.final_price = payload["final_price"]
                if "transport_plan" in payload:
                    tp = payload["transport_plan"]
                    if isinstance(tp, dict):
                        import json
                        tp = json.dumps(tp)
                    db_neg.transport_plan = tp
                if "warehouse_plan" in payload:
                    wp = payload["warehouse_plan"]
                    if isinstance(wp, dict):
                        import json
                        wp = json.dumps(wp)
                    db_neg.warehouse_plan = wp
                if "processor_plan" in payload:
                    pp = payload["processor_plan"]
                    if isinstance(pp, dict):
                        import json
                        pp = json.dumps(pp)
                    db_neg.processor_plan = pp
                if "peer_node" in payload: db_neg.peer_node = payload["peer_node"]
                if "logs" in payload: db_neg.logs = payload["logs"]
                if "market_offers" in payload: db_neg.market_offers = payload["market_offers"]
                if "selected_buyer" in payload: db_neg.selected_buyer = payload["selected_buyer"]
                if "signatures" in payload: db_neg.signatures = payload["signatures"]
                if "warehouse_plan" in payload: db_neg.warehouse_plan = payload["warehouse_plan"]
                if "processor_plan" in payload: db_neg.processor_plan = payload["processor_plan"]
                if "end_to_end_deal" in payload: db_neg.end_to_end_deal = payload["end_to_end_deal"]
                if "contract_hash" in payload: db_neg.contract_hash = payload["contract_hash"]
                await session.commit()
        except Exception:
            pass
        if neg_id in Database.negotiations:
            Database.negotiations[neg_id].update(payload)
        else:
            Database.negotiations[neg_id] = payload
    @classmethod
    async def append_offer_async(cls, negotiation_id: str, payload: dict) -> dict:
        p = deepcopy(payload)
        p["id"] = Database.generate_id("offer")
        p["negotiation_id"] = negotiation_id
        agent = (p.get("agent") or "").strip() or (p.get("sender") or "").strip() or ("Buyer Agent" if p.get("round", 1) % 2 != 0 else "Farmer Ramesh")
        p["agent"] = agent
        p["sender"] = agent
        try:
            async with AsyncSessionLocal() as session:
                db_offer = DBOffer(
                    id=p["id"],
                    negotiation_id=negotiation_id,
                    round_num=p.get("round", 0),
                    sender=agent,
                    price=p.get("price"),
                    quantity=p.get("quantity"),
                    message=p.get("message")
                )
                session.add(db_offer)
                await session.commit()
        except Exception:
            pass
        Database.offers[p["id"]] = p
        return p
    @classmethod
    async def get_offers_for_negotiation_async(cls, negotiation_id: str) -> list:
        try:
            async with AsyncSessionLocal() as session:
                res = await session.execute(
                    select(DBOffer)
                    .where(DBOffer.negotiation_id == negotiation_id)
                    .order_by(DBOffer.round_num)
                )
                rows = res.scalars().all()
                if rows:
                    return [{
                        "id": r.id,
                        "negotiation_id": r.negotiation_id,
                        "round": r.round_num,
                        "agent": (r.sender or "").strip() or ("Buyer Agent" if r.round_num % 2 != 0 else "Farmer Ramesh"),
                        "sender": (r.sender or "").strip() or ("Buyer Agent" if r.round_num % 2 != 0 else "Farmer Ramesh"),
                        "price": r.price,
                        "quantity": r.quantity,
                        "message": r.message
                    } for r in rows]
        except Exception:
            pass
        mem_offers = [o for o in Database.offers.values() if o.get("negotiation_id") == negotiation_id]
        mem_offers.sort(key=lambda x: x.get("round", 0))
        return mem_offers
    @classmethod
    async def create_contract_async(cls, payload: dict) -> dict:
        p = deepcopy(payload)
        p["id"] = Database.generate_id("contract")
        try:
            async with AsyncSessionLocal() as session:
                db_contract = DBContract(
                    id=p["id"],
                    negotiation_id=p.get("negotiation_id"),
                    farmer_id=p.get("farmer_id"),
                    buyer_id=p.get("buyer_id"),
                    crop=p.get("crop"),
                    quantity=p.get("quantity"),
                    final_price=p.get("final_price") or p.get("price"),
                    status=p.get("status") or p.get("state")
                )
                session.add(db_contract)
                await session.commit()
        except Exception:
            pass
        Database.contracts[p["id"]] = p
        return p
    @classmethod
    async def add_history_async(cls, user_id: str, entry: dict):
        record_id = Database.generate_id("hist")
        entry = deepcopy(entry)
        entry["user_id"] = user_id
        import datetime, time
        if "created_at" not in entry:
            entry["created_at"] = datetime.datetime.utcnow().isoformat()
        if "timestamp" not in entry:
            entry["timestamp"] = time.time()
        
        # Ensure flattened top-level attributes from details if present
        if "details" in entry and isinstance(entry["details"], dict):
            det = entry["details"]
            for k in ("negotiation_id", "crop", "quantity", "final_price", "status", "farmer", "farmer_name", "buyer", "buyer_name", "transaction_id"):
                if not entry.get(k) and det.get(k):
                    entry[k] = det[k]
        if not entry.get("status"):
            entry["status"] = "DEAL"

        try:
            async with AsyncSessionLocal() as session:
                db_history = DBHistory(
                    id=record_id,
                    user_id=user_id,
                    data=json.dumps(entry),
                    negotiation_id=entry.get("negotiation_id"),
                    crop=entry.get("crop"),
                    quantity=entry.get("quantity"),
                    status=entry.get("status"),
                    final_price=entry.get("final_price"),
                    summary=entry.get("summary"),
                    market_price=entry.get("market_price"),
                    negotiation_rounds=entry.get("negotiation_rounds"),
                    successful=entry.get("successful"),
                    failure_reason=entry.get("failure_reason"),
                    farmer_strategy=entry.get("farmer_strategy"),
                    farmer_reward=entry.get("farmer_reward"),
                    buyer_strategy=entry.get("buyer_strategy"),
                    buyer_reward=entry.get("buyer_reward"),
                    warehouse_strategy=entry.get("warehouse_strategy"),
                    warehouse_reward=entry.get("warehouse_reward"),
                    transport_strategy=entry.get("transport_strategy"),
                    transport_reward=entry.get("transport_reward"),
                    processor_strategy=entry.get("processor_strategy"),
                    processor_reward=entry.get("processor_reward"),
                    compost_strategy=entry.get("compost_strategy"),
                    compost_reward=entry.get("compost_reward")
                )
                session.add(db_history)
                await session.commit()
        except Exception:
            pass
        if user_id not in Database.history:
            Database.history[user_id] = []
        Database.history[user_id].append(entry)

    @classmethod
    def get_history(cls, user_id: str = "all") -> list:
        async def _get():
            return await cls.get_history_async(user_id)
        return _run_async(_get())

    @classmethod
    async def get_history_async(cls, user_id: str = "all") -> list:
        results = []
        seen_ids = set()
        seen_negs = set()
        try:
            async with AsyncSessionLocal() as session:
                if user_id == "all":
                    res = await session.execute(select(DBHistory).order_by(DBHistory.id.desc()).limit(100))
                else:
                    res = await session.execute(
                        select(DBHistory).where(
                            (DBHistory.user_id == user_id) | (DBHistory.user_id == "all") | (DBHistory.user_id.is_(None))
                        ).order_by(DBHistory.id.desc()).limit(100)
                    )
                rows = res.scalars().all()
                for r in rows:
                    item = None
                    if r.data:
                        try:
                            item = json.loads(r.data)
                        except Exception:
                            item = None
                    if not item:
                        item = {
                            "negotiation_id": r.negotiation_id,
                            "crop": r.crop,
                            "quantity": r.quantity,
                            "status": r.status or "DEAL",
                            "final_price": r.final_price,
                            "summary": r.summary,
                            "farmer_strategy": r.farmer_strategy,
                            "farmer_reward": r.farmer_reward,
                            "buyer_strategy": r.buyer_strategy,
                            "buyer_reward": r.buyer_reward,
                            "warehouse_strategy": r.warehouse_strategy,
                            "warehouse_reward": r.warehouse_reward,
                            "transport_strategy": r.transport_strategy,
                            "transport_reward": r.transport_reward,
                            "processor_strategy": r.processor_strategy,
                            "processor_reward": r.processor_reward,
                            "compost_strategy": r.compost_strategy,
                            "compost_reward": r.compost_reward
                        }
                    # Populate top-level fields from details if present
                    det = item.get("details") or {}
                    if isinstance(det, dict):
                        for k in ("negotiation_id", "crop", "quantity", "final_price", "price", "status", "farmer", "farmer_name", "buyer", "buyer_name", "transaction_id", "contract_hash", "total_value"):
                            if not item.get(k) and det.get(k):
                                item[k] = det[k]
                    if not item.get("farmer") and item.get("farmer_name"):
                        item["farmer"] = item["farmer_name"]
                    if not item.get("farmer_name") and item.get("farmer"):
                        item["farmer_name"] = item["farmer"]
                    if not item.get("status"):
                        item["status"] = "DEAL"

                    # Deduplicate by unique transaction_id or negotiation_id
                    neg_id = str(item.get("negotiation_id") or r.negotiation_id or "")
                    dedup_key = item.get("transaction_id") or neg_id or str(len(results))
                    if dedup_key in seen_ids:
                        continue
                    seen_ids.add(dedup_key)
                    if neg_id:
                        seen_negs.add(neg_id)
                    results.append(item)

                # Also surface completed deals from DBNegotiation so any signed deal is guaranteed to show
                neg_res = await session.execute(
                    select(DBNegotiation).where(
                        DBNegotiation.status.in_(["DEAL", "ACCEPTED", "SETTLED", "COMPLETED", "ESCALATED_PROCESSING"])
                    ).order_by(DBNegotiation.negotiation_id.desc()).limit(50)
                )
                for n in neg_res.scalars().all():
                    if n.negotiation_id and n.negotiation_id not in seen_negs and n.negotiation_id not in seen_ids:
                        seen_negs.add(n.negotiation_id)
                        seen_ids.add(n.negotiation_id)
                        results.append({
                            "id": f"txn_{n.negotiation_id}",
                            "negotiation_id": n.negotiation_id,
                            "type": "DEAL_FINALIZED",
                            "crop": n.crop or "Agricultural Produce",
                            "quantity": n.quantity or 500.0,
                            "final_price": n.final_price or n.min_price or 45.0,
                            "status": n.status or "DEAL",
                            "farmer": n.farmer_name or "Maharashtra Farmer Network",
                            "farmer_name": n.farmer_name or "Maharashtra Farmer Network",
                            "buyer": "AgroCorp Procurement Director",
                            "buyer_name": "AgroCorp Procurement Director",
                            "summary": n.summary or f"Finalized procurement contract for {n.quantity}kg {n.crop}.",
                            "created_at": getattr(n, "created_at", None) or datetime.now(timezone.utc).isoformat()
                        })
        except Exception as e:
            print("Error fetching history async:", e)

        def _get_sort_key(item):
            ts = item.get("created_at") or item.get("timestamp") or 0
            if isinstance(ts, (int, float)):
                return ts
            try:
                import datetime
                return datetime.datetime.fromisoformat(str(ts).replace('Z', '+00:00')).timestamp()
            except Exception:
                return 0

        if results:
            results.sort(key=_get_sort_key, reverse=True)
            return results

        if user_id in Database.history:
            mem_items = deepcopy(Database.history[user_id])
            if mem_items:
                mem_items.sort(key=_get_sort_key, reverse=True)
                if all(_get_sort_key(m) == 0 for m in mem_items):
                    mem_items.reverse()
            return mem_items
        return results
    @classmethod
    def get_msp_price(cls, crop: str) -> float | None:
        async def _get():
            async with AsyncSessionLocal() as session:
                stmt = select(DBMspPrice).where(DBMspPrice.crop.ilike(crop))
                res = await session.execute(stmt)
                row = res.scalars().first()
                return row.msp_price_per_quintal if row else None
        try:
            return _run_async(_get())
        except Exception as e:
            print("MSP PRICE EXCEPTION:", e)
            return None
    @classmethod
    def get_market_mappings(cls, district: str) -> list:
        async def _get():
            async with AsyncSessionLocal() as session:
                stmt = select(DBMarketMapping).where(DBMarketMapping.district.ilike(district))
                res = await session.execute(stmt)
                rows = res.scalars().all()
                return [{"district": r.district, "market_name": r.market_name, "state": r.state} for r in rows]
        try:
            return _run_async(_get())
        except Exception:
            return []
    @classmethod
    def get_crop_quality_reference(cls, crop: str) -> list:
        async def _get():
            async with AsyncSessionLocal() as session:
                stmt = select(DBCropQualityReference).where(DBCropQualityReference.crop.ilike(crop))
                res = await session.execute(stmt)
                rows = res.scalars().all()
                return [{
                    "crop": r.crop,
                    "variety": r.variety,
                    "grade": r.grade,
                    "min_size_mm": r.min_size_mm,
                    "max_moisture_pct": r.max_moisture_pct,
                    "color_standards": r.color_standards,
                    "skin_firmness": r.skin_firmness,
                    "common_defects_allowed": r.common_defects_allowed
                } for r in rows]
        try:
            return _run_async(_get())
        except Exception:
            return []
    @classmethod
    def get_seasonal_calendar(cls) -> list:
        async def _get():
            async with AsyncSessionLocal() as session:
                stmt = select(DBSeasonalCalendar)
                res = await session.execute(stmt)
                rows = res.scalars().all()
                return [{
                    "season_id": r.season_id,
                    "event_name": r.event_name,
                    "month_range": r.month_range,
                    "affected_crops": r.affected_crops,
                    "price_impact_trend": r.price_impact_trend,
                    "market_behavior_description": r.market_behavior_description
                } for r in rows]
        try:
            return _run_async(_get())
        except Exception:
            return []
    @classmethod
    def get_trust_score(cls, user_id: str) -> dict | None:
        async def _get():
            async with AsyncSessionLocal() as session:
                stmt = select(DBTrustScore).where(DBTrustScore.user_id == user_id)
                res = await session.execute(stmt)
                r = res.scalars().first()
                if not r:
                    return None
                return {
                    "user_id": r.user_id,
                    "trust_score_final": r.trust_score_final
                }
        try:
            return _run_async(_get())
        except Exception:
            return None
    @classmethod

    def get_warehouse_list(cls, district: str) -> list:
        async def _get():
            async with AsyncSessionLocal() as session:
                stmt = select(DBWarehouse).where(DBWarehouse.district.ilike(district))
                res = await session.execute(stmt)
                rows = res.scalars().all()
                return [{
                    "warehouse_id": r.warehouse_id,
                    "name": r.name,
                    "district": r.district,
                    "location": r.location,
                    "type": r.type,
                    "capacity_mt": r.capacity_mt,
                    "available_capacity_mt": r.available_capacity_mt,
                    "price_per_mt_per_day": r.price_per_mt_per_day,
                    "rating": r.rating,
                    "contact_number": r.contact_number
                } for r in rows]
        try:
            return _run_async(_get())
        except Exception:
            return []
    @classmethod

    def get_transporter_list(cls, current_location: str) -> list:
        async def _get():
            async with AsyncSessionLocal() as session:
                stmt = select(DBTransporter).where(DBTransporter.current_location.ilike(current_location))
                res = await session.execute(stmt)
                rows = res.scalars().all()
                return [{
                    "transporter_id": r.transporter_id,
                    "provider_name": r.provider_name,
                    "vehicle_type": r.vehicle_type,
                    "capacity_mt": r.capacity_mt,
                    "rate_per_km": r.rate_per_km,
                    "base_fare": r.base_fare,
                    "rating": r.rating,
                    "contact_number": r.contact_number,
                    "current_location": r.current_location
                } for r in rows]
        try:
            return _run_async(_get())
        except Exception:
            return []

    @classmethod
    async def upsert_workflow_plan_async(cls, plan_id: str, data: dict) -> dict:
        async with AsyncSessionLocal() as session:
            db_plan = await session.get(DBWorkflowPlan, plan_id)
            if not db_plan:
                db_plan = DBWorkflowPlan(plan_id=plan_id)
                session.add(db_plan)
            
            db_plan.user_id = data.get("user_id")
            db_plan.listing_id = data.get("listing_id")
            db_plan.crop = data.get("crop")
            db_plan.quantity = data.get("quantity")
            db_plan.urgency = data.get("urgency")
            db_plan.recommendation = data.get("recommendation")
            db_plan.options = data.get("options")
            db_plan.created_at = data.get("created_at")
            await session.commit()
        return data

    @classmethod
    async def get_workflow_plans_async(cls, user_id: str = None) -> list:
        async with AsyncSessionLocal() as session:
            query = select(DBWorkflowPlan)
            if user_id:
                query = query.where(DBWorkflowPlan.user_id == user_id)
            query = query.order_by(DBWorkflowPlan.created_at.desc())
            res = await session.execute(query)
            rows = res.scalars().all()
            
            return [{
                "plan_id": r.plan_id,
                "user_id": r.user_id,
                "listing_id": r.listing_id,
                "crop": r.crop,
                "quantity": r.quantity,
                "urgency": r.urgency,
                "recommendation": r.recommendation,
                "options": r.options,
                "created_at": r.created_at
            } for r in rows]

    @classmethod
    async def save_transport_trip_async(cls, trip: dict) -> dict:
        async with AsyncSessionLocal() as session:
            db_trip = DBTransportTrip(
                trip_id=trip.get("trip_id") or cls.generate_id("trip"),
                request_id=trip.get("request_id"),
                vehicle_id=trip.get("vehicle_id", "V01"),
                vehicle_type=trip.get("vehicle_type", "Medium Truck"),
                crop=trip.get("crop"),
                quantity_kg=float(trip.get("quantity_kg", 0.0)),
                pickup_location=trip.get("pickup_location", "Ahmednagar"),
                delivery_location=trip.get("delivery_location", "Pune"),
                distance_km=float(trip.get("distance_km", 0.0)),
                estimated_duration_hours=float(trip.get("estimated_duration_hours", 0.0)),
                fuel_cost=float(trip.get("fuel_cost", 0.0)),
                toll_cost=float(trip.get("toll_cost", 0.0)),
                driver_cost=float(trip.get("driver_cost", 0.0)),
                maintenance_cost=float(trip.get("maintenance_cost", 0.0)),
                loading_cost=float(trip.get("loading_cost", 0.0)),
                waiting_cost=float(trip.get("waiting_cost", 0.0)),
                total_operating_cost=float(trip.get("total_operating_cost", 0.0)),
                minimum_acceptable_price=float(trip.get("minimum_acceptable_price", 0.0)),
                agreed_price=float(trip.get("agreed_price", 0.0)),
                expected_profit=float(trip.get("expected_profit", 0.0)),
                status=trip.get("status", "CONFIRMED"),
                details_json=trip.get("details_json", {}),
                created_at=trip.get("created_at")
            )
            session.add(db_trip)
            await session.commit()
            return trip

    @classmethod
    async def get_transport_trip_async(cls, trip_id: str) -> dict | None:
        async with AsyncSessionLocal() as session:
            db_trip = await session.get(DBTransportTrip, trip_id)
            if db_trip:
                return {
                    "trip_id": db_trip.trip_id,
                    "request_id": db_trip.request_id,
                    "vehicle_id": db_trip.vehicle_id,
                    "vehicle_type": db_trip.vehicle_type,
                    "crop": db_trip.crop,
                    "quantity_kg": db_trip.quantity_kg,
                    "pickup_location": db_trip.pickup_location,
                    "delivery_location": db_trip.delivery_location,
                    "distance_km": db_trip.distance_km,
                    "estimated_duration_hours": db_trip.estimated_duration_hours,
                    "fuel_cost": db_trip.fuel_cost,
                    "toll_cost": db_trip.toll_cost,
                    "driver_cost": db_trip.driver_cost,
                    "maintenance_cost": db_trip.maintenance_cost,
                    "loading_cost": db_trip.loading_cost,
                    "waiting_cost": db_trip.waiting_cost,
                    "total_operating_cost": db_trip.total_operating_cost,
                    "minimum_acceptable_price": db_trip.minimum_acceptable_price,
                    "agreed_price": db_trip.agreed_price,
                    "expected_profit": db_trip.expected_profit,
                    "status": db_trip.status,
                    "details_json": db_trip.details_json,
                    "created_at": db_trip.created_at
                }
            return None

    @classmethod
    async def list_transport_trips_async(cls, limit: int = 50) -> list[dict]:
        async with AsyncSessionLocal() as session:
            stmt = select(DBTransportTrip).order_by(DBTransportTrip.created_at.desc()).limit(limit)
            result = await session.execute(stmt)
            rows = result.scalars().all()
            return [{
                "trip_id": r.trip_id,
                "request_id": r.request_id,
                "vehicle_id": r.vehicle_id,
                "vehicle_type": r.vehicle_type,
                "crop": r.crop,
                "quantity_kg": r.quantity_kg,
                "pickup_location": r.pickup_location,
                "delivery_location": r.delivery_location,
                "distance_km": r.distance_km,
                "estimated_duration_hours": r.estimated_duration_hours,
                "fuel_cost": r.fuel_cost,
                "toll_cost": r.toll_cost,
                "total_operating_cost": r.total_operating_cost,
                "agreed_price": r.agreed_price,
                "expected_profit": r.expected_profit,
                "status": r.status,
                "created_at": r.created_at
            } for r in rows]

    @classmethod
    async def upsert_buyer_workflow_async(cls, payload: dict) -> dict:
        p = deepcopy(payload)
        wf_id = p.get("workflow_id") or p.get("id") or Database.generate_id("wf")
        p["workflow_id"] = wf_id
        if "id" not in p:
            p["id"] = wf_id
        req_id = p.get("requirement_id") or ""
        buyer_id = p.get("buyer_id") or "buyer_default"
        now_iso = datetime.now(timezone.utc).isoformat()
        if not p.get("created_at"):
            p["created_at"] = now_iso
        p["updated_at"] = now_iso

        try:
            async with AsyncSessionLocal() as session:
                db_wf = await session.get(DBBuyerWorkflowState, wf_id)
                if not db_wf and req_id:
                    stmt = select(DBBuyerWorkflowState).where(DBBuyerWorkflowState.requirement_id == req_id).order_by(DBBuyerWorkflowState.updated_at.desc())
                    res = await session.execute(stmt)
                    db_wf = res.scalars().first()

                if not db_wf:
                    db_wf = DBBuyerWorkflowState(workflow_id=wf_id, requirement_id=req_id, buyer_id=buyer_id)
                    session.add(db_wf)
                else:
                    wf_id = db_wf.workflow_id
                    p["workflow_id"] = wf_id

                db_wf.requirement_id = req_id
                db_wf.buyer_id = buyer_id
                db_wf.crop = p.get("crop")
                db_wf.quantity = float(p.get("quantity") or 0.0)
                db_wf.quality = p.get("quality")
                db_wf.pickup_location = p.get("pickup_location")
                db_wf.delivery_location = p.get("delivery_location")
                db_wf.delivery_deadline_hours = float(p.get("delivery_deadline_hours") or 24.0)
                db_wf.selected_agents = p.get("selected_agents", [])
                db_wf.current_agent = p.get("current_agent")
                db_wf.completed_agents = p.get("completed_agents", [])
                db_wf.failed_agents = p.get("failed_agents", [])
                db_wf.pending_agents = p.get("pending_agents", [])
                db_wf.farmer_deal = p.get("farmer_deal", {})
                db_wf.agent_outcomes = p.get("agent_outcomes", {})
                db_wf.final_plan = p.get("final_plan")
                db_wf.conversation_context = p.get("conversation_context", [])
                db_wf.audit_logs = p.get("audit_logs", [])
                db_wf.last_action = p.get("last_action")
                db_wf.last_response = p.get("last_response")
                db_wf.workflow_status = p.get("workflow_status", "INITIALIZED")
                db_wf.created_at = p.get("created_at")
                db_wf.updated_at = p.get("updated_at")
                await session.commit()
        except Exception as e:
            import logging
            logging.getLogger("database_repo").warning(f"Failed to persist buyer workflow state to DB: {e}")

        Database.buyer_workflows[wf_id] = p
        if req_id:
            Database.buyer_workflows[req_id] = p
        return p

    @classmethod
    async def get_buyer_workflow_async(cls, workflow_id: str = None, requirement_id: str = None) -> dict | None:
        try:
            async with AsyncSessionLocal() as session:
                db_wf = None
                if workflow_id:
                    db_wf = await session.get(DBBuyerWorkflowState, workflow_id)
                if not db_wf and requirement_id:
                    stmt = select(DBBuyerWorkflowState).where(DBBuyerWorkflowState.requirement_id == requirement_id).order_by(DBBuyerWorkflowState.updated_at.desc())
                    res = await session.execute(stmt)
                    db_wf = res.scalars().first()

                if db_wf:
                    record = {
                        "workflow_id": db_wf.workflow_id,
                        "requirement_id": db_wf.requirement_id,
                        "buyer_id": db_wf.buyer_id,
                        "crop": db_wf.crop,
                        "quantity": db_wf.quantity,
                        "quality": db_wf.quality,
                        "pickup_location": db_wf.pickup_location,
                        "delivery_location": db_wf.delivery_location,
                        "delivery_deadline_hours": db_wf.delivery_deadline_hours,
                        "selected_agents": db_wf.selected_agents or [],
                        "current_agent": db_wf.current_agent,
                        "completed_agents": db_wf.completed_agents or [],
                        "failed_agents": db_wf.failed_agents or [],
                        "pending_agents": db_wf.pending_agents or [],
                        "farmer_deal": db_wf.farmer_deal or {},
                        "agent_outcomes": db_wf.agent_outcomes or {},
                        "final_plan": db_wf.final_plan,
                        "conversation_context": db_wf.conversation_context or [],
                        "audit_logs": db_wf.audit_logs or [],
                        "last_action": db_wf.last_action,
                        "last_response": db_wf.last_response,
                        "workflow_status": db_wf.workflow_status,
                        "created_at": db_wf.created_at,
                        "updated_at": db_wf.updated_at
                    }
                    Database.buyer_workflows[db_wf.workflow_id] = record
                    Database.buyer_workflows[db_wf.requirement_id] = record
                    return record
        except Exception as e:
            import logging
            logging.getLogger("database_repo").warning(f"Failed to query buyer workflow state from DB: {e}")

        if workflow_id and workflow_id in Database.buyer_workflows:
            return Database.buyer_workflows[workflow_id]
        if requirement_id and requirement_id in Database.buyer_workflows:
            return Database.buyer_workflows[requirement_id]
        return None

    @classmethod
    async def list_buyer_workflows_async(cls, buyer_id: str = None) -> list[dict]:
        try:
            async with AsyncSessionLocal() as session:
                stmt = select(DBBuyerWorkflowState)
                if buyer_id:
                    stmt = stmt.where(DBBuyerWorkflowState.buyer_id == buyer_id)
                stmt = stmt.order_by(DBBuyerWorkflowState.updated_at.desc())
                res = await session.execute(stmt)
                rows = res.scalars().all()
                if rows:
                    return [{
                        "workflow_id": r.workflow_id,
                        "requirement_id": r.requirement_id,
                        "buyer_id": r.buyer_id,
                        "crop": r.crop,
                        "quantity": r.quantity,
                        "quality": r.quality,
                        "pickup_location": r.pickup_location,
                        "delivery_location": r.delivery_location,
                        "delivery_deadline_hours": r.delivery_deadline_hours,
                        "selected_agents": r.selected_agents or [],
                        "current_agent": r.current_agent,
                        "completed_agents": r.completed_agents or [],
                        "failed_agents": r.failed_agents or [],
                        "pending_agents": r.pending_agents or [],
                        "farmer_deal": r.farmer_deal or {},
                        "agent_outcomes": r.agent_outcomes or {},
                        "final_plan": r.final_plan,
                        "conversation_context": r.conversation_context or [],
                        "audit_logs": r.audit_logs or [],
                        "last_action": r.last_action,
                        "last_response": r.last_response,
                        "workflow_status": r.workflow_status,
                        "created_at": r.created_at,
                        "updated_at": r.updated_at
                    } for r in rows]
        except Exception:
            pass
        workflows = list(Database.buyer_workflows.values())
        if buyer_id:
            workflows = [w for w in workflows if w.get("buyer_id") == buyer_id]
        return workflows

