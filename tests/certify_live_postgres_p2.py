"""Part 2 of Phase 1.1 live PostgreSQL certification: oversell rollback, duplicate accept, 7-crop matrix."""

import asyncio
import random
from uuid import uuid4
from httpx import AsyncClient, ASGITransport
from sqlalchemy import delete

from backend.core.constants import SUPPORTED_CROPS, STATUTORY_BENCHMARKS
from backend.core.security import create_access_token
from backend.db.models.schema import DBNegotiation, DBProduce
from backend.db.session import AsyncSessionLocal, init_db
from backend.main import app
from backend.services.buyer_orchestrator import buyer_orchestration_service

MAHA_DISTRICTS = ["Nashik", "Pune", "Thane", "Nagpur", "Latur", "Kolhapur", "Solapur"]


async def main():
    await init_db()
    prod_id = f"cert_p2_{uuid4().hex[:8]}"
    neg_dup = f"cert_d2_{uuid4().hex[:8]}"
    neg_ids = [neg_dup]
    try:
        async with AsyncSessionLocal() as s:
            s.add(DBProduce(
                id=prod_id, user_id="cert_f2", farmer_name="Cert Farmer", crop="Soybean",
                quantity=20.0, min_price=50.0, expected_price=58.0, status="ACTIVE", location="Nashik"
            ))
            s.add(DBNegotiation(
                negotiation_id=neg_dup, user_id="cert_b2", farmer_id="cert_f2", crop="Soybean",
                quantity=20.0, market_price=55.0, min_price=50.0, final_price=55.0,
                status="ACTIVE", listing_id=prod_id
            ))
            await s.commit()

        tok = create_access_token({"sub": "cert_b2", "role": "buyer"})
        hdr = {"Authorization": f"Bearer {tok}"}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r_over = await client.post(
                f"/api/v1/negotiations/{neg_dup}/accept",
                json={"price": 55.0, "quantity": 50.0, "listing_id": prod_id},
                headers=hdr,
            )
            async with AsyncSessionLocal() as s:
                n1 = await s.get(DBNegotiation, neg_dup)
                st_after_over = n1.status if n1 else None
            r_ok = await client.post(
                f"/api/v1/negotiations/{neg_dup}/accept",
                json={"price": 55.0, "quantity": 20.0, "listing_id": prod_id},
                headers=hdr,
            )
            r_dup = await client.post(
                f"/api/v1/negotiations/{neg_dup}/accept",
                json={"price": 55.0, "quantity": 20.0, "listing_id": prod_id},
                headers=hdr,
            )
        print(f"OVERSELL_ROLLBACK: http={r_over.status_code} db_status={st_after_over} passed={r_over.status_code == 400 and st_after_over == 'ACTIVE'}")
        print(f"DUPLICATE_ACCEPT: first={r_ok.status_code} second={r_dup.status_code} passed={r_ok.status_code == 200 and r_dup.status_code == 409}")

        rng = random.Random(20261219)
        all_ok = True
        for crop in SUPPORTED_CROPS:
            br = STATUTORY_BENCHMARKS[crop]
            bench = br["benchmark"] / 100.0 if br["unit"] == "per_quintal" else br["benchmark"]
            loc = rng.choice(MAHA_DISTRICTS) + ", Maharashtra"
            qty = float(rng.choice([500, 1000, 2500]))
            feasible = rng.choice([True, True, False])
            if feasible:
                tp, mp = round(bench * 1.15, 2), round(bench * 1.35, 2)
                seller = {
                    "id": f"cs_{crop}", "name": f"Cert {crop} FPO", "crop": crop, "quantity": qty,
                    "price": round(bench * 1.12, 2), "min_price": round(bench * 1.0, 2),
                    "floor_price": round(bench * 1.0, 2), "flexibility": 0.25, "location": loc,
                    "distance_km": 120.0, "match_score": 94.0,
                }
            else:
                tp, mp = round(bench * 0.5, 2), round(bench * 0.6, 2)
                seller = {
                    "id": f"cs_{crop}", "name": f"Cert {crop} FPO", "crop": crop, "quantity": qty,
                    "price": round(bench * 1.3, 2), "min_price": round(bench * 1.2, 2),
                    "floor_price": round(bench * 1.2, 2), "flexibility": 0.25, "location": loc,
                    "distance_km": 120.0, "match_score": 94.0,
                }
            nid = f"cert_rnd_{crop.lower()}_{uuid4().hex[:5]}"
            neg_ids.append(nid)
            res = await buyer_orchestration_service.orchestrate_negotiation({
                "crop": crop, "quantity": qty, "min_purchase_quantity": 250.0,
                "target_price": tp, "max_price": mp, "reservation_price": mp,
                "location": loc, "delivery_location": loc,
                "selected_services": {"farmer_matching": True, "warehouse": False, "transport": False, "processor": False},
                "sellers": [seller],
            }, negotiation_id=nid)
            ok = ((res["winner"] is not None) if feasible else (res["winner"] is None)) and (res["transport_assignment"] is None)
            all_ok = all_ok and ok
            print(f"RND_{crop}: district={loc} qty={qty} feasible_exp={feasible} status={res['status']} alloc={res['allocated_quantity']} ok={ok}")
        print(f"ALL_7_CROPS_PASSED={all_ok}")
    finally:
        async with AsyncSessionLocal() as s:
            await s.execute(delete(DBNegotiation).where(DBNegotiation.negotiation_id.in_(neg_ids)))
            await s.execute(delete(DBProduce).where(DBProduce.id == prod_id))
            await s.commit()
        print("P2_CLEANUP_DONE")


if __name__ == "__main__":
    asyncio.run(main())
