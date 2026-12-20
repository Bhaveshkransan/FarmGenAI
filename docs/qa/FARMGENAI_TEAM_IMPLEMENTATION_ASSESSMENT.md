# FarmGenAI — Independent Team Implementation & Production Readiness Assessment

**Assessment Date:** 2026-12-20  
**Mode:** Read-only architectural review (no source code modified, no database mutated, no push/merge).  
**Repository:** `D:\Bhavesh_Workspace\Backups\Code_Repositories_From_D_Projects\FarmGenAI`  
**Branch / Base Commit:** `feature/buyer-agent-verification` @ `317f623` (plus **15 uncommitted modified files**, **3 prior QA reports**, and **4 test scripts**).

---

## 1. Executive Summary

FarmGenAI has a **real, running multi-container architecture** (PostgreSQL 16, Redis 7, ChromaDB, Ollama `qwen2.5:1.5b`, FastAPI backend, LangGraph `agent-worker`, React/Vite/Nginx frontend, Prometheus, Grafana) and genuine domain orchestration foundations. Recent uncommitted hardening repairs fixed major auth, warehouse double-booking, inventory overselling, env parity, LLM routing, and deselected-agent leakage defects.

However, **the application is NOT yet ready for 10 real commercial users without completing several P0 items**:

1. **Synthetic/Seeded Data Dominance:** Most commercial tables are populated with academic/demo records (`173` farmers, `125` buyers, `311` produce listings, `50` warehouses, `150` transporters, `30` processors, `40` vehicles, `100` negotiations, `326` history rows), while real operational transport & trust tables are **empty (`0` rows)** (`transport_bookings`, `transport_carrier_bookings`, `transport_cost_parameters`, `transport_negotiations`, `transport_providers`, `transport_requests`, `fuel_prices`, `toll_rates`, `trust_scores`, `compost_plants`, `workflow_plans`, `auth_logs`).
2. **Disconnected Catalogs vs. DB Tables:** `storage_service.py` uses `3` hardcoded `_WAREHOUSE_PROFILES` (ignoring `50` rows in `warehouses`), `processor_service.py` uses hardcoded `_PROCESSOR_CATALOG` (ignoring `30` rows in `processors`), and `transport_service.py` uses `3` hardcoded `_FLEET` entries (ignoring `40` rows in `vehicles`).
3. **Auth Gaps on Non-Hardened Routers:** `processor_routes.py` (`0/7` require auth), `matching_routes.py` (`0/3` require auth), `market_routes.py` (`0/6` require auth), and several `transport_routes.py` (`12/31` require auth) / `warehouse_routes.py` (`2/7` require auth) / `buyer_routes.py` (`3/6` require auth) routes remain unauthenticated or optional-auth.
4. **External Integrations & Local CPU LLM Limits:** `GEMINI_API_KEY`, `GROQ_API_KEY`, and `DATA_GOV_IN_API_KEY` are **not configured**. Local Ollama (`qwen2.5:1.5b`) works for short prompts but frequently hits the `30s` timeout on CPU during longer multi-agent turns, dropping to deterministic fallback templates.
5. **Simulated Settlement:** Payment and escrow (`/api/v1/negotiations/{id}/pay`) are explicitly simulated (`SIMULATED_ESCROW_SETTLED`, `simulated: true`) — no real payment gateway is wired.
6. **Statutory Benchmark Drift:** `STATUTORY_BENCHMARKS` values differ between `backend/core/constants.py` and `backend/services/negotiation_service.py` for 5 of the 7 canonical crops.

---

## 2. Agent-by-Agent Implementation Status Matrix

| Agent | Key Source Files | Overall Status | Real DB Integration | LLM / RAG / ML | Primary Gaps / Blockers |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Buyer Agent** | `agents/buyer_agent.py`, `backend/agents/buyer_graph.py`, `backend/services/buyer_orchestrator.py`, `backend/services/buyer_workflow_service.py`, `backend/routes/buyer_requirement_routes.py`, `frontend/src/pages/buyer/BuyerDashboard.tsx` | **Strongest / Partially Production-Ready** | `buyers` (`125`), `buyer_workflow_states` (`30`), `negotiations` (`100`), `warehouse_bookings` (`3`) | Ollama (`qwen2.5:1.5b`, fallback to deterministic math), ChromaDB RAG (12 PDF chunks), XGBoost price models | `buyer_routes.py` (`3/6` req auth); `self_arranged_transport` lacks UI inputs; benchmark drift vs `constants.py`; automated DOM walkthrough pending |
| **Farmer Agent** | `agents/farmer_agent.py`, `backend/agents/stakeholders/farmer_agent.py`, `backend/routes/farmer_routes.py`, `backend/routes/crop_listing_routes.py`, `frontend/src/pages/farmer/FarmerDashboard.tsx` | **Partially Implemented** | `farmers` (`173`), `produce` (`311`), `negotiations` (`100`) | Deterministic rules + shared LangGraph/Ollama fallback | `crop_listing_routes.py` (`6/9` req auth, `1` optional); demo user association hardcoded in legacy paths; real farmer onboarding/KYC unbuilt |
| **Transport Agent** | `agents/transporter_agent.py`, `backend/agents/transport_agent/{graph,nodes,prompts,state}.py`, `backend/services/{transport_service,transport_cost_service,routing_service,fuel_service,maps_service,vehicle_service}.py`, `backend/routes/transport_routes.py`, `frontend/src/pages/transport/*` | **Partially Implemented** | `transporters` (`150`), `vehicles` (`40`), `transport_trips` (`1`); **0 rows** in `transport_bookings`, `transport_carrier_bookings`, `transport_cost_parameters`, `transport_negotiations`, `transport_providers`, `transport_requests`, `fuel_prices`, `toll_rates` | OSRM (`router.project-osrm.org`, 3s timeout -> Haversine fallback), Ollama (`qwen2.5:1.5b`, frequent 30s CPU timeout -> `LLM negotiation failed` warning) | `transport_service.py` uses hardcoded `_FLEET` (3 trucks); only `12/31` routes in `transport_routes.py` require auth; carrier booking/fuel/toll tables completely empty |
| **Warehouse Agent** | `agents/warehouse_agent.py`, `backend/agents/warehouse_agent/workflow.py`, `backend/services/storage_service.py`, `backend/routes/warehouse_routes.py`, `frontend/src/pages/warehouse/WarehouseDashboard.tsx` | **Partially Implemented (Booking Persistence Fixed)** | `warehouses` (`50` seeded), `warehouse_bookings` (`3` persisted, locked capacity check) | Deterministic ranking (`location`, `cost`, `capacity`, `shelf_life`) | Still ranks hardcoded `_WAREHOUSE_PROFILES` (`3` hubs) instead of `warehouses` table (`50` rows); no owner CRUD/schedule/lifecycle (`received`, `active`, `released`, `cancelled`, `expired`); no crop-temperature compatibility matrix |
| **Processor Agent** | `agents/processor_agent.py`, `backend/agents/processor_agent/workflow.py`, `backend/services/processor_service.py`, `backend/routes/processor_routes.py`, `frontend/src/pages/processor/ProcessorDashboard.tsx` | **Partially Implemented / Catalog-Backed** | `processors` (`30` seeded) — **unused** by `processor_service.py` | Deterministic catalog lookup (`mode: "CATALOG_ALLOCATION"`) | `processor_routes.py` has **0/7 routes requiring auth** (`4` optional); `_PROCESSOR_CATALOG` is hardcoded in Python; no capacity deduction, scheduling, or order lifecycle persistence |
| **Supporting Orchestration & Intelligence** | `backend/agents/graph_orchestrator.py`, `backend/workers/agent_worker.py`, `backend/services/{rag_service,price_prediction_service,current_mandi_service,matching_service,supply_chain_intelligence_service,external_apis,weather_service}.py`, `llm/llm_client.py` | **Working Core with Known Limits** | `msp_prices` (`7`), `seasonal_calendar` (`7`), `crop_quality_references` (`14`), `market_mappings` (`45`), `history` (`326`), `contracts` (`3`), `trust_scores` (`0`), `workflow_plans` (`0`) | ChromaDB (`chromadb:8000`), `all-MiniLM-L6-v2` embeddings, XGBoost models (`sklearn` `1.9.0` vs `1.7.2` warning), Ollama (`30s` timeout) | `trust_scores` empty (`0` rows); `matching_routes.py` (`0/3` req auth) & `market_routes.py` (`0/6` req auth); duplicate `operation_id` warnings; `sklearn` version mismatch; `agent-worker` in-flight kill chaos test unverified |

---

## 3. Real vs. Simulated Functionality Matrix

Classification legend: `REAL AND VERIFIED` | `IMPLEMENTED BUT UNVERIFIED` | `PARTIALLY IMPLEMENTED` | `SYNTHETIC / SEEDED` | `DETERMINISTIC FALLBACK` | `HARDCODED / MOCK` | `NOT IMPLEMENTED` | `BROKEN`

| Feature | Classification | Evidence |
| :--- | :--- | :--- |
| JWT Login / Register / Refresh / `/me` | **REAL AND VERIFIED** | `backend/api/v1/auth.py`, `backend/core/security.py`; verified via `pytest tests/test_foundation_regression.py` (`9/9` pass) & live HTTP (`403` unauth) |
| Demo Account Isolation (`ENVIRONMENT=production`) | **REAL AND VERIFIED** | `DEMO_ACCOUNT_EMAILS`, `is_demo_auth_enabled()`, `GET /api/v1/auth/config`, `Login.tsx`; local `.env` explicitly sets `ALLOW_DEMO_AUTH=true` |
| Backend/Worker Env Parity & Redis Healthcheck | **REAL AND VERIFIED** | `docker-compose.yml`, `backend/core/config.py`; both containers report identical values across 12 checked config keys |
| Explicit LLM Provider Selection & Fallback Logging | **REAL AND VERIFIED** | `llm/llm_client.py` (`generate_with_meta`, `get_runtime_status`), `GET /api/v1/system/providers` |
| Autonomous Scope Isolation (Deselected Agents Stay Inactive) | **REAL AND VERIFIED** | `backend/services/buyer_orchestrator.py`; verified across all 8 workflows in real PostgreSQL (`tests/certify_live_postgres.py`) |
| Upstream Farmer Deal Gate (No Phantom Downstream Booking) | **REAL AND VERIFIED** | `buyer_orchestrator.py` (`BLOCKED_NO_FARMER_DEAL`); verified in `test_no_eligible_farmers_blocks_downstream_no_phantom_booking` |
| Concurrent Warehouse Double-Booking Prevention | **REAL AND VERIFIED** | `storage_service.py` + `DBWarehouseBooking`; verified in real PostgreSQL (`ok=1, err=1`) |
| Concurrent Produce Inventory Deduction (`SELECT ... FOR UPDATE`) | **REAL AND VERIFIED** | `database_repo.py` (`deduct_produce_inventory_async`); verified in real PostgreSQL (`ok=1, err=1, qty_after=20.0`) |
| Duplicate Deal Finalization & Oversell Rollback | **REAL AND VERIFIED** | `negotiation_routes.py`; verified in real PostgreSQL (`400` + `ACTIVE`, `200` then `409`) |
| Nginx `:8080` Trailing-Slash Redirect Preservation | **REAL AND VERIFIED** | `frontend/nginx.conf` (`Host $http_host`); verified `307 -> http://127.0.0.1:8080/api/v1/farmers/` |
| Full Interactive Browser E2E Walkthrough (Rebuilt UI) | **IMPLEMENTED BUT UNVERIFIED** | `NegotiationRoom.tsx` rebuilt & deployed in `farmgenai-frontend`, `vite build` passed (`6.65s`), live DOM walkthrough not executed |
| Mid-Flight `agent-worker` Kill Recovery | **IMPLEMENTED BUT UNVERIFIED** | Idle restart verified (`6s` -> `healthy`); crash mid-Redis-stream-job not yet chaos-tested |
| Negotiation Counter-Offer Math (`BuyerBusinessRules`, `FarmerBusinessRules`) | **DETERMINISTIC FALLBACK** (production-valid math) | `backend/core/business_rules.py`, `llm/llm_client.py` (`negotiation_reasoning`) |
| Haversine Distance Matrix | **DETERMINISTIC FALLBACK** (production-valid math) | `backend/services/external_apis.py` (`haversine_distance`), `maps_service.py` |
| XGBoost Price Predictions | **IMPLEMENTED BUT UNVERIFIED** (accuracy unvalidated on live data) | `backend/services/price_prediction_service.py`; `sklearn` `InconsistentVersionWarning` (`1.9.0` -> `1.7.2`) |
| Warehouse Facility Catalog (`_WAREHOUSE_PROFILES`) | **HARDCODED / MOCK** | `backend/services/storage_service.py` (3 profiles; `warehouses` table has 50 unused seeded rows) |
| Processor Catalog (`_PROCESSOR_CATALOG`) | **HARDCODED / MOCK** | `backend/services/processor_service.py` (`mode: "CATALOG_ALLOCATION"`; `processors` table has 30 unused seeded rows) |
| Transport Fleet (`_FLEET`) | **HARDCODED / MOCK** | `backend/services/transport_service.py` (3 trucks; `vehicles` table has 40 seeded rows, `transport_bookings` = `0`) |
| Seeded Farmers / Buyers / Produce / History | **SYNTHETIC / SEEDED** | `farmers` (`173`), `buyers` (`125`), `produce` (`311`), `history` (`326`), `negotiations` (`100`) |
| Payment / Escrow Settlement (`/pay`) | **HARDCODED / MOCK** (explicitly labeled) | `negotiation_routes.py` (`SIMULATED_ESCROW_SETTLED`, `simulated: true`, no live gateway) |
| `trust_scores` / `auth_logs` / `compost_plants` / `fuel_prices` / `toll_rates` | **NOT IMPLEMENTED** (0 DB rows) | Live PostgreSQL table count audit (`0` rows each) |
| `STATUTORY_BENCHMARKS` Consistency | **BROKEN** (drifted constants) | `constants.py` vs `negotiation_service.py` disagree on Sugarcane, Soybean, Cotton, Onion, Bajra |
| `processor_routes.py` / `matching_routes.py` / `market_routes.py` Auth | **BROKEN** (missing auth guards) | `req_auth=0` on all three routers |

---

## 4. Complete Data Provenance Inventory

| Data Domain | Actual Origin | Zero-Record Behavior | Shown as Real/Live? |
| :--- | :--- | :--- | :--- |
| Farmer identities & produce listings | Seeded DB rows (`173` farmers, `311` produce) + user-created records | Returns `[]` / `NO_ELIGIBLE_FARMERS` (verified when `allow_test_fixtures=False`) | Seeded farmers displayed as real Maharashtra producers unless filtered |
| Buyer requirements | Seeded DB rows (`125` buyers) + user-submitted requirements | Returns `[]` | Mixes seeded and user rows |
| Transporters & vehicles | `transporters` (`150`), `vehicles` (`40`), hardcoded `_FLEET` (`3`) in `transport_service.py`; `transport_providers`/`transport_bookings` = `0` | Hardcoded `_FLEET` still answers even if DB is empty | Hardcoded `_FLEET` presented as live fleet |
| Warehouses & capacities | Hardcoded `_WAREHOUSE_PROFILES` (`3`) + persisted `warehouse_bookings` (`3`); `warehouses` (`50` seeded) unused by `storage_service.py` | Hardcoded 3 profiles still answer if `warehouses` table is empty | Presented as APMC buffer storage |
| Processors & capacities | Hardcoded `_PROCESSOR_CATALOG` (`processor_service.py`); `processors` (`30` seeded) unused | Hardcoded catalog still answers if `processors` table is empty | Presented as allocated industrial mill (`CATALOG_ALLOCATION`) |
| Mandi prices | `buyer_current_mandi_prices.json` (`437` records) + `Farmer.in` (often 0 records) + unconfigured `data.gov.in` | Falls back to local JSON / mock | UI/logs should explicitly label cached dataset vs live API |
| Weather conditions | Live Open-Meteo API (`no key`) -> fallback on error | Fallback values used | Generally live when internet works |
| Road distances | Live OSRM (`router.project-osrm.org`, `3s` timeout) -> Haversine matrix | Falls back cleanly to Haversine | Timeout logged cleanly in backend logs |
| MSP / FRP benchmarks | Hardcoded dicts in `constants.py` & `negotiation_service.py` + `msp_prices` (`7` rows) | Uses hardcoded dict | **Needs independent verification** against official GOI 2025–26 notifications |
| Trust scores | `trust_scores` table has `0` rows | Defaults / empty | Not live-populated |
| Negotiation history | PostgreSQL `history` (`326` rows), `negotiations` (`100`), `offers` (`104`) | Empty list | Demo history pollution fixed in uncommitted changes |
| Price predictions | Local XGBoost models (`sklearn` `1.9.0` saved, `1.7.2` runtime) | Warning logged | Should be flagged as model estimates, not guarantees |
| Agent-generated offers | Ollama `qwen2.5:1.5b` (when <30s) -> deterministic math counter-offer | Deterministic fallback runs cleanly | Fallback now logged transparently in `LLMClient` |
| Transactions & payments | Computed SHA-256 contract hash + simulated escrow/UPI (`simulated: true`) | `404`/`409` on missing/unfinalized deals | Now explicitly labeled `SIMULATED_ESCROW_SETTLED` |

---

## 5. External API & AI Provider Matrix

| Integration | Purpose | Credentials Configured? | Verified Runtime? | Fallback Behavior | Essential for 10 Users? | Local / Free Alternative |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Ollama (`qwen2.5:1.5b`)** | Self-hosted LLM inference | N/A (local Docker URL) | **Yes** (short prompts pass; longer prompts hit `30s` CPU timeout) | Deterministic math/template | Yes (unless cloud LLM used) | GPU host or `GEMINI_API_KEY` / `GROQ_API_KEY` |
| **Google Gemini** | Fast cloud LLM | **No** (`len=0`) | No (skipped explicitly) | Falls back to Ollama / deterministic | Optional (recommended if CPU Ollama too slow) | Free tier Google AI Studio key |
| **Groq** | Fast cloud LLM | **No** (`len=0`) | No (skipped explicitly) | Falls back to Ollama / deterministic | Optional | Free tier Groq console key |
| **data.gov.in (Agmarknet)** | Live daily APMC mandi prices | **No** (`len=0`) | No (skipped) | `Farmer.in` -> `buyer_current_mandi_prices.json` (437 rows) | Optional for MVP, recommended for live pricing | Free `data.gov.in` API key |
| **Farmer.in** | Public mandi price feed | None required | Called, returned `0` records for Onion | Local JSON dataset | Optional | Local JSON / `data.gov.in` |
| **Open-Meteo** | Weather & geocoding | None required | Configured (`no key`) | Deterministic weather fallback | Optional | Free tier works directly |
| **OSRM** | Road distance & routing | None required | Called; timed out at `3s` on *Jalgaon -> Rahata* | Haversine distance matrix | Optional | Self-hosted OSRM or Haversine |
| **HuggingFace (`all-MiniLM-L6-v2`)** | Local RAG embeddings | Optional `HF_TOKEN` not set | **Yes** (loaded inside Docker, `103/103` weights) | Fails cleanly if cache corrupt | Essential for RAG | Already cached locally in Docker |
| **Payment Gateway (Razorpay/UPI)** | Live escrow & payouts | **No** | Not implemented | `SIMULATED_ESCROW_SETTLED` (`simulated: true`) | Essential before handling real money | Manual bank/UPI settlement tracking for 10-user pilot |
| **MinIO** | Object storage | `ENABLE_MINIO=False` | Disabled | LocalDisk storage | Optional | LocalDisk works for 10 users |

---

## 6. Cross-Agent Coordination Map

```text
User Requirement Submission (BuyerDashboard / API)
  -> [buyer_requirement_routes.py] (normalize qty, target_price, max_price, selected_services)
  -> [buyer_workflow_service.py] (DBBuyerWorkflowState persisted in Postgres)
  -> [buyer_orchestrator.py] (single authoritative coordinator)
       ├── Gate 1: Farmer Sourcing (if selected) -> LangGraph / parallel branches -> winner or NO_ELIGIBLE_FARMERS
       ├── Gate 2: Upstream Deal Check (downstream_allowed = not farmer_selected or winner is not None)
       ├── If TRANSPORT selected -> run_transport_workflow() -> OSRM / Haversine + Ollama / fallback
       ├── If WAREHOUSE selected -> assign_storage() -> locked PostgreSQL warehouse_bookings
       │     └── If TRANSPORT deselected -> dependencies["transport"] = USER_ARRANGED | MISSING_DEPENDENCY
       ├── If PROCESSOR selected -> _PROCESSOR_CATALOG allocation (not yet DB-backed)
       └── Reconcile cost_breakdown + agent_statuses -> persist -> broadcast WORKFLOW_COMPLETED
```

### Shared Interface Contracts (Must Remain Compatible)
- `selected_services`: `{farmer_matching, transport, warehouse, processor}` — explicit `false` always disables the agent.
- `agent_statuses`: `{"FARMER", "TRANSPORT", "WAREHOUSE", "PROCESSOR"}` -> `NOT_SELECTED | PENDING | DEAL | COMPLETED | FAILED | BLOCKED_NO_FARMER_DEAL | NO_ELIGIBLE_FARMERS`.
- `cost_breakdown`: `{"produce_cost", "transport_cost", "warehouse_cost", "processor_cost", "total_cost"}`.
- `dependencies["transport"]`: `{"required", "selected", "status": "USER_ARRANGED" | "MISSING_DEPENDENCY"}`.
- `backend/core/constants.py`: single source of truth for `CROP_MASTER`, `MAHARASHTRA_DISTRICTS`, `WorkflowMode`.

---

## 7. Business Scope & Constraints Consistency Audit

- **7 Canonical Crops:** `Sugarcane`, `Soybean`, `Cotton`, `Jowar`, `Onion`, `Bajra`, `Rice` (enforced by `validate_crop()`).
- **Geographic Scope:** `Maharashtra` (all 36 districts in `MAHARASHTRA_DISTRICTS`).
- **Critical Constant Drift Found (`STATUTORY_BENCHMARKS`):**
  - `Sugarcane`: `constants.py` = `315.0 (per_quintal)` vs `negotiation_service.py` = `3.40 (per_kg)`
  - `Soybean`: `43.36` vs `48.92`
  - `Cotton`: `70.21` vs `71.21`
  - `Onion`: `15.0` vs `25.00`
  - `Bajra`: `25.50` vs `26.25`
  - *(Jowar `33.71` and Rice `23.00` match.)*
- **Guardrail Formula Drift:** `constants.py` comment states `max(target * 1.35, bench * 1.40)` / `bench * 0.35`, `business_rules.py` uses `1.35 / 1.40` & `0.35`, and `negotiation_routes.py` `/accept` uses `1.75` & `0.25`.
- **Unit Normalization:** Verify `per_quintal` vs `per_kg` conversion consistently across every API boundary (`Sugarcane` FRP vs per-kg pricing).
- **Note:** Statutory MSP/FRP figures in source code have **not** been externally verified against official Government of India 2025–26 notifications.

---

## 8. Team-Specific Implementation Roadmaps (MVP for 10 Real Users vs. Scale)

### 1. Buyer Agent Developer
* **[P0] Add `self_arranged_transport` UI fields in requirement form** — *Problem:* Backend supports `USER_ARRANGED`, UI lacks input. *Files:* `BuyerDashboard.tsx`, `buyer_requirement_routes.py`. *AC:* Submitting Farmer + Warehouse with self-arranged vehicle persists and shows `USER_ARRANGED`.
* **[P0] Add auth to remaining `buyer_routes.py` endpoints (`3/6` unprotected)** — *Files:* `backend/routes/buyer_routes.py`. *AC:* Unauthenticated mutations/private reads return `401/403`.
* **[P1] Automated Playwright E2E walkthrough** — *Problem:* Rebuilt `NegotiationRoom.tsx` passed build & backend matrix, needs live browser DOM assertions. *Files:* `tests/`. *AC:* Full submission-to-summary browser test passes with zero console errors.

### 2. Farmer Agent Developer
* **[P0] Enforce auth & ownership on remaining `crop_listing_routes.py` endpoints (`6/9` req auth)** — *Files:* `backend/routes/crop_listing_routes.py`. *AC:* Farmers can only edit/delete their own listings.
* **[P0] Real farmer onboarding & listing validation** — *Problem:* Remove reliance on seeded demo farmers for real users. *Files:* `backend/routes/farmer_routes.py`, `frontend/src/pages/farmer/FarmerDashboard.tsx`. *AC:* Fresh farmer with zero seeded rows can register, post a listing, and match a real buyer.
* **[P1] Populate `trust_scores` from actual completed/breached contracts** — *Problem:* `trust_scores` table has `0` rows. *AC:* Deal finalization/failure updates trust records.

### 3. Transport Agent Developer
* **[P0] Secure `transport_routes.py` (`12/31` currently require auth)** — *Files:* `backend/routes/transport_routes.py`. *AC:* Every booking/mutation endpoint requires JWT + ownership/role check.
* **[P0] Replace hardcoded `_FLEET` with DB-backed `vehicles` / `transport_providers` & persist `transport_bookings`** — *Problem:* `transport_bookings`, `transport_negotiations`, `transport_requests`, `transport_providers`, `fuel_prices`, `toll_rates` all have `0` rows. *Files:* `backend/services/transport_service.py`, `backend/agents/transport_agent/`. *AC:* Owner registers vehicle -> booking persists -> double-booking rejected.
* **[P1] Raise/configure OSRM timeout & cache route distances in DB** — *Problem:* `3s` timeout fell back to Haversine during live run. *Files:* `backend/services/maps_service.py`.

### 4. Warehouse Agent Developer *(Phase 2 Ready)*
* **[P0] Replace `_WAREHOUSE_PROFILES` with DB-backed `warehouses` table managed by authenticated owners** — *Problem:* `storage_service.py` ignores the `50` DB rows and has no facility CRUD. *Files:* `backend/services/storage_service.py`, `backend/routes/warehouse_routes.py`, `backend/db/models/schema.py`. *AC:* Warehouse owner registers facility -> discovered by orchestration -> unauthorized edits return `403`.
* **[P0] Full booking lifecycle & date-range overlap checking** — *Problem:* Bookings lack `start_date`/`end_date`, `pending/confirmed/received/active/released/cancelled/expired` states. *AC:* Overlapping reservations exceeding capacity are rejected; cancellation restores capacity.
* **[P0] Update `WarehouseDashboard.tsx` to show authenticated owner's real facilities & bookings** — *Files:* `frontend/src/pages/warehouse/WarehouseDashboard.tsx`.
* **[P1] Crop-temperature/shelf-life compatibility rules across all 7 canonical crops** (without claiming unverified facility certifications).

### 5. Processor Agent Developer
* **[P0] Add authentication to `processor_routes.py` (`0/7` require auth)** — *Files:* `backend/routes/processor_routes.py`. *AC:* All mutating routes require JWT + ownership.
* **[P0] Replace `_PROCESSOR_CATALOG` with DB-backed `processors` table & persisted orders** — *Problem:* Currently returns `CATALOG_ALLOCATION` with zero persistence or capacity deduction. *Files:* `backend/services/processor_service.py`, `backend/agents/processor_agent/workflow.py`. *AC:* Processor owner updates capacity -> buyer order deducts capacity -> over-capacity rejected.
* **[P1] Wire `ProcessorDashboard.tsx` to real owner orders & capacity.**

### 6. Shared Infrastructure & Integration
* **[P0] Unify `STATUTORY_BENCHMARKS` into `backend/core/constants.py` (single source of truth)** — eliminate drift with `negotiation_service.py` and verify figures against official GOI 2025–26 notifications.
* **[P0] Add auth to `matching_routes.py` (`0/3`) & evaluate `market_routes.py` (`0/6`)** — rate-limit/protect compute-heavy matching endpoints.
* **[P0] Production LLM decision** — either deploy GPU Ollama or provide `GEMINI_API_KEY` / `GROQ_API_KEY` so negotiations don't hit `30s` CPU timeouts.
* **[P0] Real payment/escrow plan** — keep `SIMULATED_ESCROW_SETTLED` clearly gated behind non-production or integrate Razorpay/manual bank reconciliation for the 10-user pilot.
* **[P1] Separate seed scripts from production startup & isolate synthetic rows.**
* **[P1] Fix `scikit-learn` version mismatch (`1.9.0` vs `1.7.2`), duplicate FastAPI `operation_id` warnings, and run mid-flight `agent-worker` kill chaos test.**
* **[P2] Scaling improvements** (multi-worker Redis Streams partitioning, dedicated Nginx DNS resolver to avoid stale container IPs on recreate, CI pipeline running `test_foundation_regression.py` + `test_autonomous_orchestration_matrix.py`).

---

## 9. Production Readiness Scenarios (Today)

| Scenario | What Happens Today |
| :--- | :--- |
| All synthetic commercial data excluded | Buyer/Farmer matching cleanly returns `NO_ELIGIBLE_FARMERS` (`0` candidates). **HOWEVER**, Warehouse, Transport, and Processor still return hardcoded catalog entries (`_WAREHOUSE_PROFILES`, `_FLEET`, `_PROCESSOR_CATALOG`). |
| 10 genuine users register | Registration/login/refresh/me work on real PostgreSQL; demo logins blocked in `ENVIRONMENT=production` (when `ALLOW_DEMO_AUTH=false`). Users can trade Farmer–Buyer, but Transport/Warehouse/Processor owners cannot manage their own real DB inventories end-to-end yet. |
| No eligible supplier exists | Returns `NO_ELIGIBLE_FARMERS`, blocks downstream agents (`BLOCKED_NO_FARMER_DEAL`), `total_cost: 0.0`. |
| No transport / storage capacity exists | Warehouse returns `FAILED` / `400`; Transport returns `INFEASIBLE`. |
| External APIs fail | `data.gov.in` skipped (no key) -> local JSON; `OSRM` timeout -> Haversine; `Open-Meteo` -> fallback. |
| Local LLM times out (`30s` CPU) | Logged transparently by `LLMClient`; falls back to deterministic math/templates (no crash, degraded conversational quality). |
| Concurrent resource reservations | Warehouse booking lock & `SELECT ... FOR UPDATE` inventory deduction verified in real PostgreSQL (`ok=1, err=1`). |
| Worker restart during active negotiation | Idle restart verified (`6s` -> healthy); mid-flight crash recovery remains untested. |

### Recommended Implementation Sequence
1. **Unify `STATUTORY_BENCHMARKS` + close remaining router auth gaps** (`processor_routes`, `transport_routes`, `matching_routes`, `buyer_routes`, `crop_listing_routes`).
2. **Complete Phase 2 — Warehouse Agent** (DB-backed owner facilities, date-overlap booking lifecycle, `WarehouseDashboard.tsx`).
3. **Complete Transport Agent** (DB-backed vehicles/bookings, fuel/toll parameters, owner UI).
4. **Complete Processor Agent** (DB-backed processors/orders, capacity deduction).
5. **Configure production LLM (`Gemini`/`Groq` or GPU `Ollama`), optional `DATA_GOV_IN_API_KEY`, and live payment/reconciliation policy.**
6. **Run full Playwright browser E2E + mid-flight worker chaos test + clean-DB (zero-seed) smoke test before onboarding the first 10 real users.**
