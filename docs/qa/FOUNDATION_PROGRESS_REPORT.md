# FarmGenAI — Foundation Progress Report

**Date:** 2026-12-19  
**Repository:** `D:\Bhavesh_Workspace\Backups\Code_Repositories_From_D_Projects\FarmGenAI`  
**Branch / Base Commit:** `feature/buyer-agent-verification` @ `317f623`  
**Git Status:** Local uncommitted changes only (no push, no merge).

---

## 1. Docker Service Health & Baseline

All 9 Docker Compose services were started (`docker compose up -d --no-build`) and verified healthy/running:

| Service | Container | Status | Exposed Port |
| :--- | :--- | :--- | :--- |
| Backend API | `farmgenai-backend` | Up (`healthy`) | `8000` |
| Agent Worker | `farmgenai-worker` | Up (`healthy`, now Redis-pinged) | internal `8000` |
| Frontend (Nginx) | `farmgenai-frontend` | Up (`healthy`) | `8080` |
| PostgreSQL 16 | `farmgenai-postgres` | Up (`healthy`) | `5433 -> 5432` |
| Redis 7 | `farmgenai-redis` | Up (`healthy`) | `6379` |
| ChromaDB | `farmgenai-chroma` | Up | `8001 -> 8000` |
| Ollama | `farmgenai-ollama` | Up (`qwen2.5:1.5b` loaded) | `11434` |
| Prometheus | `farmgenai-prometheus` | Up | `9090` |
| Grafana | `farmgenai-grafana` | Up | `3001 -> 3000` |

Note: `farmgenai-frontend` image was **not** rebuilt inside Docker in this pass (`frontend/nginx.conf` and `frontend/src/pages/auth/Login.tsx` were edited and verified via `npm run build` in `8.72s`). Run `docker compose up -d --build frontend` to deploy the updated Nginx and Login bundle into the container.

---

## 2. Actual Runtime Providers & Data Sources

| Capability / Agent Layer | Classification | Runtime Provider / Source | Credentials Present? | Fallback Behavior |
| :--- | :--- | :--- | :--- | :--- |
| Primary Database | Self-hosted | `farmgenai-postgres` (`postgresql+asyncpg`) | Local `.env` password | SQLite (`agrinegotiator.db`) when Postgres unreachable or `TESTING=1` |
| Queue / PubSub | Self-hosted | `farmgenai-redis` (`redis://redis:6379/0`) | None required | In-memory fallback if Redis unreachable |
| RAG Vector Store | Self-hosted | `farmgenai-chroma` (`http://chromadb:8000`) | None required | Local `PersistentClient` (`./node_storage/chroma_db_v2`) |
| Embeddings | Cached / Local | `sentence-transformers` (`all-MiniLM-L6-v2`) | Optional `HF_TOKEN` (not set) | Fails cleanly if model cache broken (fixed locally on Windows) |
| LLM Inference | Self-hosted | `farmgenai-ollama` (`qwen2.5:1.5b`, timeout `30s`) | Local URL configured | `gemini` -> `groq` (if keys set and not strict) -> deterministic math |
| Cloud LLM (Gemini) | Unavailable | Google Gemini REST/SDK | `GEMINI_API_KEY` **not set** | Skipped explicitly in `attempts[]` |
| Cloud LLM (Groq) | Unavailable | Groq Chat Completions | `GROQ_API_KEY` **not set** | Skipped explicitly in `attempts[]` |
| Live Mandi Prices (Phase 1) | Unavailable | `data.gov.in` Agmarknet API | `DATA_GOV_IN_API_KEY` / `DATA_GOV_API_KEY` **not set** | Skipped; falls back to Farmer.in / local JSON |
| Public Mandi Prices (Phase 2) | Live external | `https://farmer.in/api/open/prices.json` | No key required | Returns 0 records for some crops; falls back to local dataset |
| Local Mandi Dataset & ML | Cached / Static + Math | `buyer_current_mandi_prices.json` (437 records) + Maharashtra XGBoost models | N/A | Always available locally |
| Weather & Geocoding | Live external | Open-Meteo (`https://api.open-meteo.com`) | No key required | Deterministic fallback on network failure |
| Road Routing / Distance | Live external | OSRM (`https://router.project-osrm.org`) | No key required | Haversine distance matrix on timeout (`read timeout=3`) |
| Payment / Escrow | Simulated | In-app APMC Escrow & UPI simulator | N/A (not live) | Marked explicitly as `SIMULATED_ESCROW_SETTLED` (`simulated: true`) |
| Warehouse Inventory | Self-hosted (now persisted) | `warehouse_bookings` table in PostgreSQL | N/A | Hardcoded facility profiles (`_WAREHOUSE_PROFILES`) + DB bookings |
| Negotiations / Offers | Self-hosted + Math | LangGraph (`agent-worker`) + statutory MSP/FRP benchmarks | N/A | Deterministic counter-offer math when LLM unavailable |

---

## 3. Repaired Defects

1. **Backend vs. `agent-worker` environment parity (`docker-compose.yml`, `backend/core/config.py`)**
   - `agent-worker` was missing `GROQ_API_KEY`, `DATA_GOV_API_KEY`, `DATA_GOV_IN_API_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`, and `ENVIRONMENT`. Now aligned with `backend`.
   - `backend/core/config.py` was missing `ENVIRONMENT`, `ALLOW_DEMO_AUTH`, `ALLOW_MOCK_AUTH`, `LLM_PROVIDER`, `LLM_STRICT_PROVIDER`, `OLLAMA_TIMEOUT_SECONDS`, `GROQ_API_KEY`, `DATA_GOV_API_KEY`, and defaulted `OLLAMA_MODEL` to `qwen2:0.5b` instead of `qwen2.5:1.5b`. Aligned across both files.
   - Replaced `agent-worker` no-op healthcheck (`sys.exit(0)`) with a live Redis `ping()`.
   - **Verified runtime parity:** both containers report identical values for all 12 checked config keys.

2. **Explicit LLM provider selection & transparent fallback reporting (`llm/llm_client.py`, `backend/main.py`)**
   - Fixed bug where `LLM_PROVIDER=ollama` fell through to `else:` and prioritized `["gemini", "groq", "ollama"]`.
   - Added `LLM_STRICT_PROVIDER`, configurable `OLLAMA_TIMEOUT_SECONDS` (default `30s`, replacing hardcoded `12s`), `generate_with_meta()`, `last_call_meta`, and explicit warning logs on failure/fallback.
   - Added secret-free `GET /api/v1/system/providers` endpoint.

3. **Authentication hardening & demo sign-in isolation (`backend/core/security.py`, `backend/api/v1/auth.py`, `frontend/src/pages/auth/Login.tsx`)**
   - Fixed missing `import os` in `backend/core/security.py` (previously caused `NameError` when `mock_token` was supplied).
   - Restricted `mock_token` strictly to non-production with explicit `ALLOW_MOCK_AUTH=true`.
   - `POST /api/v1/auth/refresh` previously issued a `buyer` JWT to anonymous callers; now requires a valid Bearer JWT and refreshes that caller's own identity.
   - `GET /api/v1/auth/me` previously returned a stub; now requires a valid Bearer JWT and returns the caller's profile.
   - Isolated demo accounts (`@agrinegotiator.com`) from production (`ENVIRONMENT=production` returns `403` unless `ALLOW_DEMO_AUTH=true` is explicitly set).
   - Added `GET /api/v1/auth/config` and updated `Login.tsx` to hide demo buttons / `?demo=...` auto-login when `demo_auth_enabled` is `false`.

4. **Warehouse booking auth, persistence & double-booking fix (`backend/db/models/schema.py`, `backend/services/storage_service.py`, `backend/routes/warehouse_routes.py`)**
   - Reproduced defect: unauthenticated `POST /api/v1/warehouse/book` allowed booking `11,000 kg` twice on `wh_nashik_cold` (`12,000 kg` capacity), both returning `available_capacity_after_assignment: 1000.0` with no persistence.
   - Added `DBWarehouseBooking` (`warehouse_bookings` table), atomic locked capacity checking, finite/positive input validation, and persisted bookings.
   - Required `get_current_user` on `POST /api/v1/warehouse/book` and `POST /api/v1/warehouse/assign-transport`.

5. **Buyer-Farmer procurement transaction integrity & authorization (`backend/routes/negotiation_routes.py`, `backend/repositories/database_repo.py`)**
   - Added `_require_negotiation_access()` and required `get_current_user` on `accept`, `transaction`, `reject`, `counter`/`intervene`, and `pay`.
   - Blocked finalization/payment/transaction retrieval on non-existent (`404`) or unfinalized/failed/already-finalized (`409`) negotiations.
   - Validated finite strictly positive prices/quantities (`math.isfinite`).
   - Moved `deduct_produce_inventory_async()` **before** marking negotiation `DEAL`, writing history, or broadcasting WebSocket completion, and stopped silently clamping oversold quantities (`sold_quantity > current_qty` now raises `ValueError`).
   - Removed unconditional history pollution of `usr_buyer_demo`, `usr_farmer_demo`, and `"all"`.
   - Clearly labeled simulated escrow responses (`simulated: true`, `SIMULATED_ESCROW_SETTLED`).

6. **Nginx trailing-slash redirect port preservation (`frontend/nginx.conf`)**
   - Changed `proxy_set_header Host $host;` to `proxy_set_header Host $http_host;` so FastAPI `307` redirects preserve `:8080`.

---

## 4. Changed & Added Files

* [docker-compose.yml](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/docker-compose.yml)
* [backend/core/config.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/backend/core/config.py)
* [backend/core/security.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/backend/core/security.py)
* [backend/api/v1/auth.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/backend/api/v1/auth.py)
* [backend/db/models/schema.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/backend/db/models/schema.py)
* [backend/repositories/database_repo.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/backend/repositories/database_repo.py)
* [backend/services/storage_service.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/backend/services/storage_service.py)
* [backend/routes/warehouse_routes.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/backend/routes/warehouse_routes.py)
* [backend/routes/negotiation_routes.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/backend/routes/negotiation_routes.py)
* [backend/main.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/backend/main.py)
* [llm/llm_client.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/llm/llm_client.py)
* [frontend/nginx.conf](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/frontend/nginx.conf)
* [frontend/src/pages/auth/Login.tsx](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/frontend/src/pages/auth/Login.tsx)
* [tests/test_foundation_regression.py](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/tests/test_foundation_regression.py) *(new)*
* [docs/qa/FOUNDATION_PROGRESS_REPORT.md](file:///D:/Bhavesh_Workspace/Backups/Code_Repositories_From_D_Projects/FarmGenAI/docs/qa/FOUNDATION_PROGRESS_REPORT.md) *(new)*

---

## 5. Verification Results

* **Regression test suite (`docker exec -e TESTING=1 -e ENVIRONMENT=development farmgenai-backend python -m pytest tests/test_foundation_regression.py -v`):**
  * **9 passed, 0 failed** in `9.21s`.
* **Live HTTP verification against `http://127.0.0.1:8000`:**
  * `GET /api/v1/system/providers` -> `200` (secret-free, shows `provider_order: ["ollama", "gemini", "groq"]`, `ollama_timeout_seconds: 30.0`, `database.mode: "postgres"`, `redis.connected: true`, `demo_auth_enabled: false`)
  * `GET /api/v1/auth/config` -> `200` (`{"demo_auth_enabled": false, "environment": "production"}`)
  * Unauthenticated `POST /api/v1/auth/refresh` -> `403`
  * Unauthenticated `GET /api/v1/auth/me` -> `403`
  * Unauthenticated `POST /api/v1/warehouse/book` -> `403`
  * Unauthenticated `POST /api/v1/negotiations/neg_does_not_exist_xyz/accept` -> `403`
  * Unauthenticated `GET /api/v1/negotiations/neg_does_not_exist_xyz/transaction` -> `403`
  * Unauthenticated `POST /api/v1/negotiations/neg_does_not_exist_xyz/pay` -> `403`
* **Frontend build (`npm.cmd run build`):**
  * Passed (`✓ 2896 modules transformed`, built in `8.72s`).

---

## 6. Remaining Blockers & Decisions Required from Stakeholders

1. **Local Demo Auth Policy (`.env` currently has `ENVIRONMENT=production`):**
   - Because `ENVIRONMENT=production` and `ALLOW_DEMO_AUTH` defaults to `false`, the demo accounts (`*@agrinegotiator.com`) are now correctly blocked with `403`.
   - **Decision:** For local development testing, set `ALLOW_DEMO_AUTH=true` (or `ENVIRONMENT=development`) in local `.env` and recreate `backend` / `agent-worker`. Keep `ALLOW_DEMO_AUTH=false` in production deployments.
2. **External Credentials (Optional but Recommended for Production):**
   - `DATA_GOV_IN_API_KEY` (and `DATA_GOV_API_KEY`): required for live Government of India Agmarknet daily mandi prices. Alternative: local `buyer_current_mandi_prices.json` + XGBoost models.
   - `GEMINI_API_KEY` and/or `GROQ_API_KEY`: recommended if CPU Ollama latency (`qwen2.5:1.5b`) is too slow for concurrent production traffic. Alternative: host Ollama on GPU.
3. **Live Payment / Escrow Integration:**
   - Current `/pay` endpoint is an explicit simulator (`SIMULATED_ESCROW_SETTLED`). A real payment gateway (e.g., Razorpay/UPI escrow) is required before accepting live funds.
4. **Frontend Container Rebuild:**
   - `farmgenai-frontend` still serves the previously built image until `docker compose up -d --build frontend` is run to include the updated `nginx.conf` and `Login.tsx`.
5. **Known Non-Blocking Tech Debt:**
   - `scikit-learn` version mismatch warning (`1.9.0` pickled models vs `1.7.2` container runtime).
   - FastAPI duplicate `operation_id` warnings from alias router mounts (`/negotiations` & `/negotiation`, `/processors` & `/processor`).
   - Unused `hf_cache:` named volume declared in `docker-compose.yml` (containers currently bind-mount `~/.cache/huggingface`).
   - `GET /api/v1/negotiations/{id}/parallel-branches` returns `400` when polled prior to `POST /parallel-procure`.
