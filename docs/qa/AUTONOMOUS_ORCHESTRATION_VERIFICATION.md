# FarmGenAI — Autonomous Multi-Agent Orchestration Verification

**Date:** 2026-12-19  
**Repository:** `D:\Bhavesh_Workspace\Backups\Code_Repositories_From_D_Projects\FarmGenAI`  
**Branch / Base Commit:** `feature/buyer-agent-verification` @ `317f623`  
**Git Status:** Local uncommitted changes only (no push, no merge).

---

## 1. Observed Defects & Exact Root Causes

Reproduced scenario:
- Crop: `Soybean`, Quantity: `5,000 kg`, Min batch: `500 kg`
- Target price: `₹59/kg`, Max reservation price: `₹66.30/kg`
- Destination: `Thane, Maharashtra`
- Selected services: `farmer_matching: true`, `warehouse: true`, `transport: false`, `processor: false`

| # | Observed Defect | Exact Root Cause |
| :--- | :--- | :--- |
| 1 | Terminal reports `2,500 kg` instead of `5,000 kg` | `NegotiationRoom.tsx:217` fell back to hardcoded `2500` when `negState?.quantity` / `negState?.quantity_kg` was absent. |
| 2 | Ceiling reports `₹79.70/kg` instead of `₹66.30/kg` | `NegotiationRoom.tsx:246-248` ignored explicit `max_price`/`reservation_price` and computed `Math.round(Math.max(59 * 1.35, 48.92 * 1.40) * 10) / 10` = `79.7`. |
| 3 | Transport activated despite being deselected | **Three separate leaks:** (a) `buyer_orchestrator.py:1192` upgraded `SINGLE_AGENT` to `MULTI_AGENT` when Farmer + Warehouse were selected; (b) `buyer_orchestrator.py:1212,1215` checked `workflow_mode in ("TRANSPORT_ONLY", "FULL_SUPPLY_CHAIN", "MULTI_AGENT")`, bypassing `permitted_agents`; (c) `buyer_orchestrator.py:1427-1428` leaked `sci_result["best_option"]["selected_vehicle"]` into `transport_assignment` even when `TRANSPORT` was deselected; (d) `NegotiationRoom.tsx:286` defaulted `hasTransport` to `true` for `FULL_SUPPLY_CHAIN` when `raw.transport` was undefined. |
| 4 | Warehouse cost mismatch (`₹24,000` vs `₹4,500` vs `₹0`) | `NegotiationRoom.tsx:340` multiplied `total_daily_cost * (recommended_days || 3)` with a hardcoded `4000` fallback, summary line `2830` hardcoded `3 Days`, and `buyer_orchestrator.py` did not return a reconciled `cost_breakdown` object. |
| 5 | Summary indicates completed stages while Farmer active | Downstream agents in `buyer_orchestrator.py` executed even when `winner is None` (`STATUS: NO_ELIGIBLE_FARMERS`, `ALLOCATED_QTY: 0.0`). |
| 6 | Hardcoded "lowest landed cost" ranking label | `NegotiationRoom.tsx:2902` rendered the static string `'Selected #1: Lowest landed cost within budget, Grade A certified.'` regardless of actual candidate constraints or rationale. |
| 7 | Warehouse booking had no `negotiation_id` or `booked_by` | `buyer_orchestrator.py:1318` called `assign_storage(storage_req)` without `negotiation_id` or `booked_by`, and UI kept manual fallback strings. |

### Baseline Reproduction Trace (BEFORE fix)

Executed via `buyer_orchestration_service.orchestrate_negotiation(req, negotiation_id='neg_repro_fw')` with `TESTING=1`:

```text
STATUS: NO_ELIGIBLE_FARMERS
WORKFLOW_MODE: MULTI_AGENT
REQUESTED_QTY: 5000.0
ALLOCATED_QTY: 0.0
PERMITTED_AGENTS: ['BUYER', 'WAREHOUSE']
REQUIRED_AGENTS: ['BUYER', 'TRANSPORT', 'WAREHOUSE']
TRANSPORT_ASSIGNED?: True {'request_id': 'TR-neg_repro_fw', 'crop': 'Soybean', 'quantity_kg': 5000.0, ...}
WAREHOUSE_ASSIGNED?: True {'booking_id': 'whb_04ca352148', 'warehouse_id': 'wh_pune_hub', 'location': 'Pune', 'negotiation_id': None, 'booked_by': None, 'quantity': 5000.0, ...}
PROCESSOR_ASSIGNED?: False
CANDIDATE_COUNT: 0
```

Confirmed: `TRANSPORT` was executed despite NOT being in `PERMITTED_AGENTS`, and `5,000 kg` of warehouse storage was booked despite `ALLOCATED_QTY: 0.0`!

---

## 2. Implementation Changes

Reused existing `BuyerOrchestrationService` (`backend/services/buyer_orchestrator.py`) and `NegotiationRoom.tsx` — no duplicate orchestrator was introduced.

### Backend (`backend/services/buyer_orchestrator.py`)
- Strictly derived `permitted_agents` from explicit `selected_services` (removed `MULTI_AGENT` bypass that forced `TRANSPORT`).
- Added authoritative upstream Farmer deal gate (`downstream_allowed = (not farmer_selected) or (winner is not None)`): blocks downstream `TRANSPORT`, `WAREHOUSE`, and `PROCESSOR` allocation with status `BLOCKED_NO_FARMER_DEAL` when no valid farmer deal is reached.
- Added explicit `dependencies["transport"]` reporting when `WAREHOUSE` is selected without `TRANSPORT` (`USER_ARRANGED` when `self_arranged_transport` is supplied, `MISSING_DEPENDENCY` otherwise).
- Passed `negotiation_id` and `booked_by` into `assign_storage()` so every persisted warehouse booking is traceable.
- Added authoritative `agent_statuses`, `reservation_price`, `target_price`, and reconciled `cost_breakdown` (`produce_cost`, `transport_cost`, `warehouse_cost`, `processor_cost`, `total_cost`).
- Stopped leaking `sci_result["best_option"]["selected_vehicle"]` / `selected_warehouse` into `transport_assignment` / `warehouse_assignment` when those agents are not in `permitted_agents`.

### Frontend (`frontend/src/pages/negotiation/NegotiationRoom.tsx`)
- Replaced hardcoded `2500` quantity fallback with `negState?.quantity ?? negState?.quantity_kg ?? location.state?.quantity ?? 0`.
- Preserved explicit `max_price` / `reservation_price` verbatim (`₹66.30/kg` stays `₹66.30/kg` instead of inflating to `59 * 1.35 = ₹79.70/kg`).
- Fixed `hasTransport` / `hasWarehouse` / `hasProcessor` so explicit `false` is always honored and `FULL_SUPPLY_CHAIN` no longer forces `hasTransport = true`.
- Reconciled warehouse `agreedPrice` with `total_daily_cost * recommended_days` (removing hardcoded `4000` fallback) and replaced hardcoded `3 Days` label with actual `recommended_days`.
- Replaced hardcoded candidate selection string with dynamic `c.selection_reason` / actual match & landed-cost summary.

---

## 3. Test Matrix & Verification Results

### Automated Pytest Suite (`TESTING=1`, isolated SQLite)
Command: `docker exec -e TESTING=1 -e ENVIRONMENT=development farmgenai-backend bash -c "rm -f /app/agrinegotiator.db && python -m pytest tests/test_autonomous_orchestration_matrix.py tests/test_foundation_regression.py -v"`

Result: **16 passed, 0 failed in 25.50s**

| Test | Result | Key Assertions Verified |
| :--- | :--- | :--- |
| `test_original_farmer_warehouse_scenario` | PASS | `requested_quantity == 5000.0`, `reservation_price == 66.30`, `TRANSPORT` & `PROCESSOR` `NOT_SELECTED`/`None`, persisted warehouse booking linked to `neg_mat_fw`, `dependencies.transport == MISSING_DEPENDENCY`, `cost_breakdown.total_cost == produce_cost + warehouse_cost` |
| `test_no_eligible_farmers_blocks_downstream_no_phantom_booking` | PASS | `candidate_count == 0`, `allocated_quantity == 0.0`, `WAREHOUSE` is `BLOCKED_NO_FARMER_DEAL`, zero phantom booking, `total_cost == 0.0` |
| `test_farmer_only_keeps_all_downstream_inactive` | PASS | All downstream assignments `None` and `NOT_SELECTED` |
| `test_budget_exceeded_no_deal_and_blocks_downstream` | PASS | `winner is None`, `allocated_quantity == 0.0`, downstream `BLOCKED_NO_FARMER_DEAL` |
| `test_partial_supply_reports_allocated_and_remaining` | PASS | `requested_quantity == 5000.0`, `allocated_quantity == 2000.0`, `remaining_quantity == 3000.0` |
| `test_self_arranged_transport_dependency_reported` | PASS | `transport_assignment is None`, `dependencies.transport.status == USER_ARRANGED` |
| `test_concurrent_warehouse_bookings_prevent_double_book` | PASS | 2 concurrent `11,000 kg` requests on `12,000 kg` warehouse: `1` succeeded, `1` rejected |
| All 9 foundation regression tests | PASS | Explicit LLM routing, fallback metadata, `mock_token` prod guard, `/refresh` & `/me` auth, demo prod isolation, warehouse auth, negotiation auth/no-fake-txns, secret-free `/system/providers` |

### Frontend Build
- `npm.cmd run build` (`vite build`): **passed** (`✓ 2896 modules transformed`, built in `10.66s`).

---

## 4. Remaining Limitations & Follow-Up Items

1. **Frontend Docker container rebuild required:** Run `docker compose up -d --build frontend` so the running `farmgenai-frontend` container serves the updated `NegotiationRoom.tsx`, `Login.tsx`, and `nginx.conf`.
2. **Additional scenarios not yet automated in this pass:**
   - Interactive live browser E2E walkthrough across the rebuilt frontend container.
   - Worker-restart / WebSocket reconnect chaos tests.
   - Standalone `Transport-only`, `Warehouse-only`, `Processor-only`, `Invalid delivery timeline`, and randomized multi-crop (`7`-crop) fuzz sweeps.
3. **Manual UI reservation buttons:** `NegotiationRoom.tsx` still retains manual `Reserve Storage Slot` / `Accept Deal` controls for optional authorized intervention; further UI gating can hide them when an autonomous allocation is already persisted.
4. **Benchmark drift (pre-existing):** `STATUTORY_BENCHMARKS` differs between `backend/core/constants.py` and `backend/services/negotiation_service.py` for Sugarcane, Soybean, Cotton, Onion, and Bajra.
