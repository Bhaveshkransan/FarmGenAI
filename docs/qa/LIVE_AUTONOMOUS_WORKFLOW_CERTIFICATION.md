# FarmGenAI — Phase 1.1: Live Autonomous Workflow Certification

**Date:** 2026-12-19  
**Repository:** `D:\Bhavesh_Workspace\Backups\Code_Repositories_From_D_Projects\FarmGenAI`  
**Branch / Base Commit:** `feature/buyer-agent-verification` @ `317f623`  
**Git Status:** Local uncommitted changes only (no push, no merge).  
**Stack Tested:** Real Docker Compose stack (`farmgenai-postgres` PostgreSQL 16, `farmgenai-redis` Redis 7, `farmgenai-chroma` ChromaDB, `farmgenai-ollama` `qwen2.5:1.5b`, `farmgenai-backend`, `farmgenai-worker`, rebuilt `farmgenai-frontend` Nginx).

---

## 1. Deployment & Baseline Verification

* Rebuilt and restarted **only** `farmgenai-frontend` (`docker compose up -d --no-deps --build frontend`, Vite built in `6.65s`, `2,896` modules transformed) so updated `NegotiationRoom.tsx`, `Login.tsx`, and `nginx.conf` are live in Docker.
* Verified **no existing Docker volumes were deleted** and **no business data was reset**:
  * Baseline Postgres counts: `308` produce listings, `1` warehouse booking, `0` `ACTIVE` negotiations (`DEAL: 38`, `ACCEPTED: 27`, `ESCALATED_STORAGE: 12`, `FAILED: 6`, `REJECTED: 5`, `COUNTER_OFFER: 5`, `NO_EXECUTABLE_DEAL: 2`).
* **Nginx redirect fix verified live:**
  * `GET http://127.0.0.1:8080/api/v1/farmers` -> `307 Location: http://127.0.0.1:8080/api/v1/farmers/` (port `:8080` preserved; following redirect returns `403` unauthenticated as expected).
* `GET http://127.0.0.1:8080/health` -> `{"status":"healthy","database":"up","redis":"up"}`.

---

## 2. All 8 Autonomous Workflows (Real PostgreSQL)

Executed via [tests/certify_live_postgres.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/tests/certify_live_postgres.py) inside `farmgenai-backend` (`DB_URL_SCHEME=postgresql+asyncpg`), using isolated `cert_*` IDs cleaned up on exit (`CLEANUP_COMPLETE`):

| # | Workflow | Status | `agent_statuses` | Total Cost (`₹`) | Isolation Verified? |
| :--- | :--- | :--- | :--- | ---: | :--- |
| 1 | `1_farmer_only` | `DEAL_SELECTED` | `FARMER: DEAL`, `TRANSPORT: NOT_SELECTED`, `WAREHOUSE: NOT_SELECTED`, `PROCESSOR: NOT_SELECTED` | `60,000.00` | YES |
| 2 | `2_farmer_warehouse` *(5,000 kg Soybean, ₹59 target, ₹66.30 ceiling, Thane)* | `DEAL_SELECTED` | `FARMER: DEAL`, `TRANSPORT: NOT_SELECTED`, `WAREHOUSE: COMPLETED`, `PROCESSOR: NOT_SELECTED` | `324,000.00` | YES (`₹300,000` produce + `₹24,000` warehouse) |
| 3 | `3_farmer_transport` | `DEAL_SELECTED` | `FARMER: DEAL`, `TRANSPORT: COMPLETED`, `WAREHOUSE: NOT_SELECTED`, `PROCESSOR: NOT_SELECTED` | `63,803.87` | YES |
| 4 | `4_farmer_transport_warehouse` | `DEAL_SELECTED` | `FARMER: DEAL`, `TRANSPORT: COMPLETED`, `WAREHOUSE: COMPLETED`, `PROCESSOR: NOT_SELECTED` | `68,603.87` | YES |
| 5 | `5_full_supply_chain` | `DEAL_SELECTED` | `FARMER: DEAL`, `TRANSPORT: COMPLETED`, `WAREHOUSE: COMPLETED`, `PROCESSOR: COMPLETED` | `136,603.87` | YES |
| 6 | `6_transport_only` | `PRODUCE_BYPASSED` | `FARMER: NOT_SELECTED`, `TRANSPORT: COMPLETED`, `WAREHOUSE: NOT_SELECTED`, `PROCESSOR: NOT_SELECTED` | `3,281.56` | YES |
| 7 | `7_warehouse_only` | `PRODUCE_BYPASSED` | `FARMER: NOT_SELECTED`, `TRANSPORT: NOT_SELECTED`, `WAREHOUSE: COMPLETED`, `PROCESSOR: NOT_SELECTED` | `4,800.00` | YES |
| 8 | `8_processor_only` | `PRODUCE_BYPASSED` | `FARMER: NOT_SELECTED`, `TRANSPORT: NOT_SELECTED`, `WAREHOUSE: NOT_SELECTED`, `PROCESSOR: COMPLETED` | `68,000.00` | YES |

### Original Farmer + Warehouse Event Trace (`2_farmer_warehouse`)

```text
Crop: Soybean | Qty: 5,000 kg | Target: ₹59.00/kg | Ceiling: ₹66.30/kg
[1] Cert Soybean Producer 1 (Nashik, Maharashtra) | Ask: ₹60.00/kg | Dist: 135.0 km
[ROUND 1] Branch #1: Seller Ask ₹60.00 | Buyer Bid ₹60.00 -> ACCEPT
[DEAL FINALIZED] Final Agreed Price: ₹60.00/kg | Total Produce: ₹300,000.00
WAREHOUSE: COMPLETED (3 days @ ₹1.60/kg/day * 5,000 kg = ₹24,000.00)
TRANSPORT: NOT_SELECTED (None) | PROCESSOR: NOT_SELECTED (None)
TOTAL COST: ₹324,000.00
```

---

## 3. PostgreSQL Concurrency, Atomicity & Idempotency Evidence

Executed against real `farmgenai-postgres` (`cert_*` rows cleaned up after each check):

| Check | Result | Evidence |
| :--- | :--- | :--- |
| Concurrent warehouse capacity booking (`2 x 11,000 kg` on `wh_nashik_cold` `12,000 kg`) | **PASS** | `PG CONCURRENT WAREHOUSE: ok=1 err=1` |
| Concurrent produce inventory deduction (`2 x 80 kg` on `100 kg` listing via `SELECT ... FOR UPDATE`) | **PASS** | `PG CONCURRENT INVENTORY: ok=1 err=1 qty_after=20.0` |
| Oversell rollback on `/accept` (`50 kg` requested, `20 kg` remaining) | **PASS** | `OVERSELL_ROLLBACK: http=400 db_status=ACTIVE passed=True` |
| Duplicate finalization protection on `/accept` | **PASS** | `DUPLICATE_ACCEPT: first=200 second=409 passed=True` |

---

## 4. Randomized 7-Crop Maharashtra Verification

Executed via [tests/certify_live_postgres_p2.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/tests/certify_live_postgres_p2.py) (`random.Random(20261219)`):
* **Result:** `ALL_7_CROPS_PASSED=True` across all 7 canonical crops (`Sugarcane`, `Soybean`, `Cotton`, `Jowar`, `Onion`, `Bajra`, `Rice`) and randomized Maharashtra districts, including negative/infeasible cases (e.g., `Sugarcane` `Latur`: ask `₹4.09/kg` vs ceiling `₹1.89/kg` -> `4` rounds -> `REJECT` / `NO WINNER`, zero downstream leakage).

---

## 5. Worker Restart & Recovery

* Executed `docker compose restart agent-worker`.
* `farmgenai-worker` restarted cleanly in ~6s, transitioned to `healthy` (Redis-pinging healthcheck), and logged:
  ```text
  AgentWorker initializing...
  Connecting to Redis at redis://redis:6379/0...
  ✅ AgentWorker ready. Listening for negotiation jobs...
  ```
* `GET http://127.0.0.1:8080/health` remained `{"status":"healthy","database":"up","redis":"up"}`.

---

## 6. Runtime Provider & Fallback Evidence

Captured transparently by our new `LLMClient` fallback logging during the live run:
* `DATABASE`: `postgresql+asyncpg` (`farmgenai-postgres`) — **self-hosted, active**.
* `REDIS`: `farmgenai-redis` — **self-hosted, active**.
* `CHROMADB`: `http://chromadb:8000` (`12` PDF chunks indexed) — **self-hosted, active**.
* `EMBEDDINGS`: `all-MiniLM-L6-v2` — **loaded locally** (`103/103` weights, `2,460 it/s`).
* `LLM`: `ollama` (`qwen2.5:1.5b`, `timeout=30.0s`) — **self-hosted, active**, with **documented CPU timeouts**:
  * Several transport/summary prompts exceeded `30.0s` on CPU, logging explicitly:
    `LLMClient - WARNING - Ollama generation failed (http://ollama:11434, model=qwen2.5:1.5b, timeout=30.0s): Read timed out`
    `attempts=[{'provider': 'ollama', 'status': 'failed', 'reason': 'request failed, timed out, or empty'}, {'provider': 'gemini', 'status': 'skipped', 'reason': 'GEMINI_API_KEY not set'}, {'provider': 'groq', 'status': 'skipped', 'reason': 'GROQ_API_KEY not set'}]`
  * When Ollama timed out, deterministic math/template fallback executed transparently without fabricating LLM claims.
* `MinIO`: disabled (`ENABLE_MINIO=False`, LocalDisk active).
* `data.gov.in`: `DATA_GOV_IN_API_KEY` not set; local `buyer_current_mandi_prices.json` (`437` records) + XGBoost models active.

---

## 7. Remaining Limitations (Production Readiness Assessment)

**Do NOT declare full production readiness yet** until these remaining items are addressed:
1. **Interactive live browser walkthrough not automated in this pass:** Backend/DB/API certification and container rebuild are complete, and the Cloudflare live tunnel is up, but automated Playwright/Chrome DOM clicking across the full UI submission-to-settlement flow was not run here.
2. **CPU Ollama latency:** `qwen2.5:1.5b` on CPU hits `30s` timeouts on longer transport/orchestration prompts. Production deployment requires either a GPU-backed Ollama host or configuring `GEMINI_API_KEY` / `GROQ_API_KEY`.
3. **Self-arranged transport UI input:** Backend accepts `self_arranged_transport` and explicitly reports `MISSING_DEPENDENCY` / `USER_ARRANGED`, but the requirement form UI can be extended to capture optional self-arranged vehicle details directly.
4. **In-flight worker kill chaos test:** Worker restart recovery was verified while idle; killing `agent-worker` mid-execution of an active Redis Stream job should be tested in a dedicated soak suite.
5. **Pre-existing non-blocking warnings:** `scikit-learn` version mismatch (`1.9.0` vs `1.7.2`), `pypdf` `startxref` warning, `HF_TOKEN` rate-limit warning, and `STATUTORY_BENCHMARKS` drift between `constants.py` and `negotiation_service.py`.

---

## 8. Files Added / Updated in Phase 1.1

* [tests/certify_live_postgres.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/tests/certify_live_postgres.py) *(new)*
* [tests/certify_live_postgres_p2.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/tests/certify_live_postgres_p2.py) *(new)*
* [docs/qa/LIVE_AUTONOMOUS_WORKFLOW_CERTIFICATION.md](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/docs/qa/LIVE_AUTONOMOUS_WORKFLOW_CERTIFICATION.md) *(new)*
* Rebuilt Docker image: `farmgenai-frontend:latest` (shipping updated `NegotiationRoom.tsx`, `Login.tsx`, and `nginx.conf`).
