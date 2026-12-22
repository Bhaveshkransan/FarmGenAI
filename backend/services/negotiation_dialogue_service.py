"""Context-aware negotiation dialogue, adaptive transport evaluation, and candidate decision summaries.

All messages and explanations strictly reference verified record fields passed in.
Missing attributes (e.g. moisture, harvest date, certifications) are never invented.
Private reservation prices (seller floor, buyer max ceiling) are never exposed in
opposing-party message text.
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def _now_hhmm() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M")


def _try_llm_rewrite(
    prompt: str,
    fallback: str,
    use_llm: bool = False,
) -> str:
    """Optionally polish a concise single-line business message with local Ollama.

    Deterministic numbers/constraints always win; if Ollama is disabled, unavailable,
    times out, or returns an overly long/empty response, returns `fallback`.
    """
    if not use_llm:
        return fallback
    try:
        from llm.llm_client import LLMClient  # lazy import to avoid startup overhead

        client = LLMClient()
        resp = client.generate(prompt)
        text = (resp or "").strip().strip('"').strip("'")
        if 12 <= len(text) <= 320 and "namaste!" not in text.lower():
            return text
    except Exception as exc:
        logger.debug("LLM phrasing skipped (using concise deterministic message): %s", exc)
    return fallback


def build_farmer_turn_message(
    *,
    seller_name: str,
    location: str,
    crop: str,
    quantity: float,
    price: float,
    round_num: int,
    max_rounds: int,
    distance_km: float,
    previous_buyer_bid: Optional[float] = None,
    grade: Optional[str] = None,
    moisture: Optional[float] = None,
    shelf_life_days: Optional[int] = None,
    harvest_date: Optional[str] = None,
    is_final_hold: bool = False,
    use_llm: bool = False,
) -> str:
    """Generate a concise, varied, factual Farmer Agent message without robotic greetings."""
    qty_str = f"{quantity:,.0f} kg"
    facts: List[str] = []
    if grade:
        facts.append(f"Grade {grade}")
    if moisture is not None:
        facts.append(f"{moisture:.1f}% moisture")
    if shelf_life_days is not None and shelf_life_days > 0:
        facts.append(f"{shelf_life_days}d shelf life")
    if harvest_date:
        facts.append(f"harvested {harvest_date}")
    fact_suffix = f" ({', '.join(facts)})" if facts else ""

    if round_num == 1:
        fallback = (
            f"Listing {qty_str} of {crop} from {location}{fact_suffix} at ₹{price:.2f}/kg. "
            f"Estimated dispatch distance is {distance_km:.0f} km."
        )
    elif is_final_hold:
        fallback = (
            f"That's below what I can move this {qty_str} lot for. "
            f"My firm price from {location} stays ₹{price:.2f}/kg."
        )
    elif previous_buyer_bid is not None and price - previous_buyer_bid <= 1.5:
        fallback = (
            f"We're close after round {round_num - 1}. For {qty_str} picked up from {location}, "
            f"I can come down to ₹{price:.2f}/kg."
        )
    elif round_num == 2:
        fallback = (
            f"Given the {qty_str} volume, I can revise my {crop} quote to ₹{price:.2f}/kg"
            f"{' with ' + str(shelf_life_days) + 'd shelf life remaining' if shelf_life_days else ''}."
        )
    elif round_num >= max_rounds:
        fallback = (
            f"Final round offer: ₹{price:.2f}/kg for {qty_str} ex-{location}. "
            f"Let me know if we can close here."
        )
    else:
        fallback = (
            f"Adjusting from your ₹{previous_buyer_bid:.2f}/kg note—best I can do on this round is ₹{price:.2f}/kg."
            if previous_buyer_bid is not None
            else f"Updated quote for round {round_num}: ₹{price:.2f}/kg for {qty_str}."
        )

    if use_llm:
        prompt = (
            f"Rewrite this agricultural sales message in 1-2 short natural business sentences. "
            f"Do NOT start with Namaste. Do NOT invent any new facts, discounts, or certifications. "
            f"Keep the exact price Rs.{price:.2f}/kg and quantity {qty_str}. "
            f"Draft: {fallback}"
        )
        return _try_llm_rewrite(prompt, fallback, use_llm=True)
    return fallback


def build_buyer_turn_message(
    *,
    crop: str,
    quantity: float,
    seller_ask: float,
    buyer_bid: float,
    decision: str,
    round_num: int,
    max_rounds: int,
    distance_km: float,
    freight_per_kg: float = 0.0,
    use_llm: bool = False,
) -> str:
    """Generate a concise Buyer Agent reply that never exposes the private max ceiling."""
    qty_str = f"{quantity:,.0f} kg"
    gap = seller_ask - buyer_bid

    if decision == "ACCEPT":
        if round_num == 1:
            fallback = (
                f"₹{seller_ask:.2f}/kg works for our {qty_str} {crop} order at {distance_km:.0f} km. "
                f"Agreed to proceed with your offer."
            )
        else:
            fallback = (
                f"Accepted at ₹{seller_ask:.2f}/kg for {qty_str} of {crop}. "
                f"Ready to include this in final candidate ranking."
            )
    elif decision == "REJECT":
        fallback = (
            f"Unable to accept ₹{seller_ask:.2f}/kg after accounting for {distance_km:.0f} km transit"
            f"{f' (~₹{freight_per_kg:.2f}/kg freight)' if freight_per_kg > 0 else ''}. Closing this branch."
        )
    else:
        if gap > 8.0 and round_num == 1:
            fallback = (
                f"₹{seller_ask:.2f}/kg is above our target for {qty_str} from {distance_km:.0f} km away. "
                f"Countering at ₹{buyer_bid:.2f}/kg."
            )
        elif gap <= 2.5:
            fallback = (
                f"We're within ₹{gap:.2f}/kg. Can we settle at ₹{buyer_bid:.2f}/kg for the full {qty_str} lot?"
            )
        elif round_num >= max_rounds - 1:
            fallback = (
                f"Heading into the final round, my best offer is ₹{buyer_bid:.2f}/kg for {qty_str} of {crop}."
            )
        else:
            fallback = (
                f"Taking freight ({distance_km:.0f} km) into account, I can raise my counter to ₹{buyer_bid:.2f}/kg."
            )

    if use_llm:
        prompt = (
            f"Rewrite this buyer procurement message in 1-2 short natural business sentences. "
            f"Do NOT mention any reservation limit or ceiling. Do NOT invent new facts. "
            f"Keep decision={decision}, seller_ask=Rs.{seller_ask:.2f}/kg, buyer_bid=Rs.{buyer_bid:.2f}/kg. "
            f"Draft: {fallback}"
        )
        return _try_llm_rewrite(prompt, fallback, use_llm=True)
    return fallback


def classify_outcome_category(
    *,
    is_winner: bool,
    is_valid_deal: bool,
    outcome: str,
    rejection_reason: Optional[str] = None,
    rounds_count: int = 0,
) -> str:
    """Map branch results to the five explicit UI/audit outcome categories."""
    if is_winner and is_valid_deal:
        return "SELECTED"
    if is_valid_deal and not is_winner:
        return "ELIGIBLE_NOT_SELECTED"
    out_upper = (outcome or "").upper()
    if out_upper in ("DISQUALIFIED", "INFEASIBLE") or (
        rejection_reason and any(
            k in rejection_reason.lower()
            for k in ("capacity", "payload", "crop", "shelf", "minimum batch", "quantity", "mandatory", "moisture", "district")
        )
    ):
        return "REJECTED_MANDATORY_CONSTRAINT"
    if rounds_count == 0 and out_upper in ("UNKNOWN", "PENDING", "ACTIVE", "EVALUATING"):
        return "EVALUATION_INCOMPLETE"
    return "NEGOTIATION_UNSUCCESSFUL"


def build_farmer_decision_summary(
    branch: Dict[str, Any],
    winner: Optional[Dict[str, Any]],
    *,
    requested_qty: float,
    max_price: float,
    target_price: float,
) -> Dict[str, Any]:
    """Build a backend-grounded decision summary for a single farmer candidate."""
    is_winner = bool(branch.get("is_winner"))
    is_valid = bool(branch.get("is_valid_deal"))
    outcome = str(branch.get("outcome") or "UNKNOWN")
    rejection_reason = branch.get("rejection_reason")
    rounds_count = int(branch.get("rounds_count") or 0)
    exec_qty = float(branch.get("executable_quantity") or 0.0)
    dist_km = float(branch.get("distance_km") or 0.0)
    initial_ask = branch.get("initial_ask")
    final_price = branch.get("final_price")
    landed = float(branch.get("landed_cost_per_kg") or 0.0)
    total_landed = float(branch.get("total_landed_cost") or 0.0)
    match_score = float(branch.get("match_score") or 0.0)

    category = classify_outcome_category(
        is_winner=is_winner,
        is_valid_deal=is_valid,
        outcome=outcome,
        rejection_reason=rejection_reason,
        rounds_count=rounds_count,
    )

    strengths: List[str] = []
    limitations: List[str] = []

    if exec_qty >= requested_qty and requested_qty > 0:
        strengths.append(f"Full requested volume available ({exec_qty:,.0f} kg).")
    elif exec_qty > 0:
        limitations.append(f"Partial quantity available ({exec_qty:,.0f} kg of {requested_qty:,.0f} kg).")
    else:
        limitations.append("No executable quantity available.")

    if dist_km > 0:
        if dist_km <= 180:
            strengths.append(f"Shorter haul distance ({dist_km:.0f} km).")
        elif dist_km >= 400:
            limitations.append(f"Longer haul distance ({dist_km:.0f} km) increases freight.")

    if final_price is not None and final_price > 0:
        if final_price <= target_price:
            strengths.append(f"Final price ₹{final_price:.2f}/kg met or beat target (₹{target_price:.2f}/kg).")
        elif final_price <= max_price:
            strengths.append(f"Final price ₹{final_price:.2f}/kg stayed within authorized limit.")
        else:
            limitations.append(f"Price ₹{final_price:.2f}/kg exceeded authorized limit.")

    if branch.get("grade"):
        strengths.append(f"Listed grade: {branch['grade']}.")
    if branch.get("shelf_life_days"):
        days = int(branch["shelf_life_days"])
        if days >= 7:
            strengths.append(f"Reported shelf life: {days} days.")
        elif days <= 3:
            limitations.append(f"Tight shelf life: {days} days remaining.")

    if rejection_reason:
        limitations.append(rejection_reason)

    qty_ok = exec_qty > 0
    price_ok = bool(final_price is not None and 0 < final_price <= max_price)
    mandatory_checks = [
        {
            "label": "Quantity availability",
            "passed": qty_ok,
            "detail": f"{exec_qty:,.0f} kg executable vs {requested_qty:,.0f} kg requested",
        },
        {
            "label": "Authorized price limit",
            "passed": price_ok if final_price is not None else False,
            "detail": f"Final quote ₹{final_price:.2f}/kg" if final_price is not None else "No agreed price",
        },
        {
            "label": "Negotiation outcome",
            "passed": outcome == "DEAL",
            "detail": outcome,
        },
    ]

    comparison_vs_winner = "Selected winner"
    why_text = ""
    if is_winner:
        comparison_vs_winner = "This candidate is the confirmed winner."
        why_text = (
            f"Selected as {branch.get('selection_label', 'Best Overall Match')} with landed cost "
            f"₹{landed:.2f}/kg (₹{total_landed:,.0f} total) and match score {match_score:.0f}%."
        )
    elif winner and winner.get("landed_cost_per_kg") and landed > 0 and landed < 99999:
        w_landed = float(winner.get("landed_cost_per_kg") or 0.0)
        delta_kg = landed - w_landed
        delta_total = total_landed - float(winner.get("total_landed_cost") or 0.0)
        sign = "+" if delta_kg >= 0 else "-"
        comparison_vs_winner = (
            f"{sign}₹{abs(delta_kg):.2f}/kg landed vs {winner.get('seller_name', 'winner')} "
            f"({sign}₹{abs(delta_total):,.0f} total)."
        )
        if category == "ELIGIBLE_NOT_SELECTED":
            if delta_kg > 0:
                why_text = (
                    f"Reached a valid offer, but total landed cost was ₹{delta_kg:.2f}/kg higher than "
                    f"{winner.get('seller_name', 'the winner')}."
                )
            else:
                why_text = (
                    f"Reached a valid offer, but {winner.get('seller_name', 'the winner')} scored higher overall "
                    f"(match {float(winner.get('match_score') or 0):.0f}% vs {match_score:.0f}%)."
                )
        else:
            why_text = rejection_reason or f"Did not reach a valid agreement ({outcome})."
    else:
        comparison_vs_winner = "No winning candidate confirmed."
        why_text = rejection_reason or f"Negotiation outcome: {outcome}."

    return {
        "outcome_category": category,
        "selection_label": branch.get("selection_label") or ("Best Overall Match" if is_winner else category.replace("_", " ").title()),
        "initial_quote": initial_ask,
        "final_offer": final_price,
        "landed_cost_per_kg": round(landed, 2) if landed < 99999 else None,
        "total_landed_cost": round(total_landed, 2) if total_landed > 0 else None,
        "rounds_count": rounds_count,
        "mandatory_satisfied": all(c["passed"] for c in mandatory_checks),
        "mandatory_checks": mandatory_checks,
        "strengths": strengths or ["No extra strengths recorded on listing."],
        "limitations": limitations or ["None flagged."],
        "why_text": why_text,
        "comparison_vs_winner": comparison_vs_winner,
    }


def _rate_per_km_for_vehicle(capacity_kg: float, refrigerated: bool) -> float:
    if capacity_kg <= 1000:
        rate = 16.0
    elif capacity_kg <= 2500:
        rate = 24.0
    elif capacity_kg <= 5000:
        rate = 36.0
    elif capacity_kg <= 15000:
        rate = 52.0
    else:
        rate = 70.0
    if refrigerated:
        rate = round(rate * 1.35, 2)
    return rate


def evaluate_and_narrate_transport_candidates(
    vehicles: List[Dict[str, Any]],
    *,
    origin: str,
    destination: str,
    distance_km: float,
    quantity_kg: float,
    crop: str = "",
    max_freight_budget: Optional[float] = None,
    top_k: int = 5,
    use_llm: bool = False,
) -> Dict[str, Any]:
    """Rank real DB vehicles with transparent scoring, adaptive conversations, and honest labels.

    Fixes two critical defects:
    1. Never hardcodes descending match % (98, 94, 90, ...).
    2. Never labels a higher-cost carrier 'Best Freight' — distinguishes
       'Lowest Freight' vs 'Best Overall Match' with exact evidence.
    """
    if not vehicles:
        return {
            "candidates": [],
            "winner_vehicle_id": None,
            "lowest_cost_vehicle_id": None,
            "message": "No available vehicles found in database.",
        }

    dist = max(10.0, float(distance_km or 100.0))
    qty = max(1.0, float(quantity_kg or 1000.0))
    origin_keywords = [kw for kw in origin.lower().replace(",", " ").split() if len(kw) > 3]
    perishable = crop.strip().lower() in ("onion",)

    # 1. Compute base quotes and feasibility per vehicle
    prelim: List[Dict[str, Any]] = []
    for v in vehicles:
        cap = float(v.get("capacity_kg") or 0.0)
        if cap <= 0:
            continue
        refrig = bool(v.get("refrigerated"))
        rate = float(v.get("rate_per_km") or _rate_per_km_for_vehicle(cap, refrig))
        base_freight = round(rate * dist, 2)
        loc = str(v.get("current_location") or "")
        loc_lower = loc.lower()
        near_origin = any(kw in loc_lower for kw in origin_keywords)
        rating = float(v.get("rating") or 0.0)
        is_capacity_fit = cap >= qty
        utilization_pct = round(min(100.0, (qty / cap) * 100.0), 1)
        overage_ratio = cap / qty if qty > 0 else 1.0

        prelim.append({
            "raw": v,
            "vehicle_id": str(v.get("vehicle_id") or ""),
            "vehicle_name": str(v.get("vehicle_name") or "Unnamed Vehicle"),
            "vehicle_type": str(v.get("vehicle_type") or "Truck"),
            "capacity_kg": cap,
            "utilization_pct": utilization_pct,
            "overage_ratio": overage_ratio,
            "rate_per_km": rate,
            "initial_freight": base_freight,
            "current_location": loc or "Location not specified",
            "near_origin": near_origin,
            "rating": rating if rating > 0 else None,
            "refrigerated": refrig,
            "is_capacity_fit": is_capacity_fit,
            "perishable_bonus": (refrig and perishable),
        })

    if not prelim:
        return {
            "candidates": [],
            "winner_vehicle_id": None,
            "lowest_cost_vehicle_id": None,
            "message": "No vehicles with valid capacity data found.",
        }

    # 1b. Pre-screen & shortlist ONLY the top_k feasible candidates BEFORE calling the LLM.
    # This avoids wasting Groq/Gemini API calls on infeasible or non-shortlisted vehicles.
    import time as _time
    _t0 = _time.monotonic()
    prelim_fit = [p for p in prelim if p["is_capacity_fit"]]
    prelim_infit = [p for p in prelim if not p["is_capacity_fit"]]
    prelim_fit.sort(key=lambda p: (
        p["initial_freight"],
        0 if p["near_origin"] else 1,
        -(p["rating"] or 0.0),
    ))
    shortlisted = prelim_fit[:top_k]
    # Guarantee diversity: include a nearby vehicle if not already in top_k
    if prelim_fit and not any(p["near_origin"] for p in shortlisted):
        near_cand = next((p for p in prelim_fit if p["near_origin"]), None)
        if near_cand and len(shortlisted) >= top_k:
            shortlisted[-1] = near_cand
    prelim = shortlisted if shortlisted else prelim_infit[:top_k]

    # 2. Adaptive negotiation per shortlisted vehicle (LLM-driven when Groq/Gemini key is set)
    # Bounded per-run LLM call budget to respect Groq free-tier TPM/RPM limits without 429 stalls.
    llm_call_budget = int(os.getenv("LLM_MAX_CALLS_PER_EVAL", "10")) if "os" in globals() else 10
    llm_calls_made = 0
    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_tokens_used = 0
    for item in prelim:
        base = item["initial_freight"]
        cap_fit = item["is_capacity_fit"]
        near = item["near_origin"]
        util = item["utilization_pct"]
        vname = item["vehicle_name"]
        vtype = item["vehicle_type"]
        rate = item["rate_per_km"]
        loc = item["current_location"]
        msgs: List[Dict[str, Any]] = []
        now = _now_hhmm()

        if not cap_fit:
            item["final_freight"] = base
            item["outcome"] = "DISQUALIFIED"
            item["status"] = "Rejected (Capacity)"
            item["rounds_count"] = 0
            item["rejection_reason"] = (
                f"Vehicle capacity {item['capacity_kg']:,.0f} kg is below required payload {qty:,.0f} kg."
            )
            msgs.append({
                "id": f"tr_{item['vehicle_id']}_sys",
                "sender": "Platform Guardrail",
                "sender_role": "system",
                "text": item["rejection_reason"],
                "price": None,
                "round": 0,
                "decision": "REJECT",
                "time": now,
            })
            item["chat_messages"] = msgs
            continue

        # Distinct attribute-driven strategy per candidate (NOT identical 2 rounds / 55% concession)
        import hashlib
        cand_hash = int(hashlib.md5(f"{item['vehicle_id']}:{vname}".encode()).hexdigest()[:6], 16)
        style_variant = cand_hash % 3  # 0: collaborative, 1: firm-premium, 2: volume-sensitive

        discount_potential = 0.04
        if near:
            discount_potential += 0.032
        if dist >= 250:
            discount_potential += 0.022
        if item["overage_ratio"] <= 1.6:
            discount_potential += 0.018
        elif item["overage_ratio"] >= 4.0:
            discount_potential -= 0.02
        if item["refrigerated"]:
            discount_potential -= 0.012
        if item["rating"] and item["rating"] >= 4.8:
            discount_potential -= 0.008
        discount_potential += (style_variant - 1) * 0.011  # honest policy variation across carriers

        discount_potential = max(0.02, min(0.125, discount_potential))
        carrier_floor = round(base * (1.0 - discount_potential), 2)
        buyer_target = round(base * (1.0 - min(0.135, discount_potential + 0.024 + (style_variant * 0.005))), 2)

        # Auto-enable LLM when a fast cloud key (Groq/Gemini) is configured OR explicitly requested
        from llm.llm_client import LLMClient
        import os
        has_fast_cloud_llm = bool(os.getenv("GROQ_API_KEY") or os.getenv("GEMINI_API_KEY"))
        invoke_llm = bool(use_llm or has_fast_cloud_llm)
        llm_client = LLMClient() if invoke_llm else None
        llm_turns = 0
        fallback_turns = 0
        used_provider = None
        used_model = None

        # Round 1: Carrier opens with role-isolated context (does NOT know buyer's private max_freight_budget)
        carrier_ctx = (
            f"Vehicle: {vname} ({vtype}), capacity {item['capacity_kg']:,.0f} kg ({util:.0f}% load for {qty:,.0f} kg), "
            f"refrigerated={item['refrigerated']}, stationed at {loc}, rating={item['rating'] or 'unrated'}. "
            f"Route: {origin} to {destination} ({dist:.0f} km). Rate: ₹{rate:.2f}/km (base ₹{base:,.0f}). "
            f"PRIVATE MINIMUM ACCEPTABLE FREIGHT (never disclose): ₹{carrier_floor:,.0f}."
        )
        buyer_ctx = (
            f"Cargo: {qty:,.0f} kg {crop or 'produce'}. Route: {origin} to {destination} ({dist:.0f} km). "
            f"Evaluating carrier {vname} ({vtype}, {item['capacity_kg']:,.0f} kg cap, stationed at {loc}). "
            f"Target freight: ₹{buyer_target:,.0f}. "
            + (f"PRIVATE MAX FREIGHT BUDGET (never disclose): ₹{max_freight_budget:,.0f}." if max_freight_budget is not None else "No explicit freight budget cap.")
        )

        # Opening offer
        r1_text = (
            f"{vname} ({vtype}, {item['capacity_kg']:,.0f} kg, {util:.0f}% load) at {loc}. "
            f"Opening quote for {origin} → {destination} ({dist:.0f} km): ₹{base:,.0f} (₹{rate:.2f}/km)."
        )
        if style_variant == 1 and item["refrigerated"]:
            r1_text = f"Refrigerated run available from {loc}: {vname} ({item['capacity_kg']:,.0f} kg). Asking ₹{base:,.0f} (₹{rate:.2f}/km) for {dist:.0f} km."
        elif style_variant == 2:
            r1_text = f"Quote from {loc} for {qty:,.0f} kg payload on {vname}: ₹{base:,.0f} total across {dist:.0f} km (₹{rate:.2f}/km)."
        r1_source = "deterministic_fallback"
        r1_prov = None
        r1_model = None
        if llm_client and llm_calls_made < llm_call_budget:
            llm_calls_made += 1
            llm_r1 = llm_client.structured_negotiation_turn(
                role=f"Carrier ({vname})",
                system_context=carrier_ctx,
                conversation_history=[],
                allowed_actions=("OFFER",),
            )
            if llm_r1.get("llm_used") and llm_r1.get("message"):
                r1_text = llm_r1["message"]
                r1_source = "llm"
                r1_prov = llm_r1.get("provider")
                r1_model = llm_r1.get("model")
                u = llm_r1.get("usage") or {}
                total_prompt_tokens += int(u.get("prompt_tokens") or 0)
                total_completion_tokens += int(u.get("completion_tokens") or 0)
                total_tokens_used += int(u.get("total_tokens") or 0)
                used_provider = r1_prov
                used_model = r1_model
                llm_turns += 1
            else:
                fallback_turns += 1
        else:
            fallback_turns += 1

        msgs.append({
            "id": f"tr_{item['vehicle_id']}_r1_carrier",
            "sender": f"{vname} Agent",
            "sender_role": "seller",
            "text": r1_text,
            "price": base,
            "round": 1,
            "decision": "OFFER",
            "source": r1_source,
            "provider": r1_prov,
            "model": r1_model,
            "time": now,
        })

        def _validate_accept(proposed_action: str, proposed_price: Optional[float], prev_price: float) -> tuple[str, float]:
            """Enforce rule #11: ACCEPT MUST match the exact previous offered price; otherwise COUNTER."""
            if proposed_action == "ACCEPT":
                if proposed_price is not None and abs(proposed_price - prev_price) > 0.01:
                    return "COUNTER", round(proposed_price, 2)
                return "ACCEPT", round(prev_price, 2)
            return proposed_action, round(proposed_price if proposed_price is not None else prev_price, 2)

        # Adaptive round limit per candidate (1 to 3 rounds based on spread & policy variant)
        spread = base - buyer_target
        max_r = 3 if (spread > 4000 or style_variant == 1) else 2
        if max_freight_budget is not None and base <= max_freight_budget * 0.88:
            # Immediate agreement (1 round)
            item["final_freight"] = base
            item["outcome"] = "DEAL"
            item["status"] = "Accepted (Round 1)"
            item["rounds_count"] = 1
            item["rejection_reason"] = None
            item["llm_turns"] = llm_turns
            item["fallback_turns"] = fallback_turns + 1
            item["llm_provider"] = used_provider
            item["llm_model"] = used_model
            msgs.append({
                "id": f"tr_{item['vehicle_id']}_r1_buyer",
                "sender": "Buyer Agent",
                "sender_role": "buyer",
                "text": f"₹{base:,.0f} fits our haulage target for {dist:.0f} km. Accepted as-is.",
                "price": base,
                "round": 1,
                "decision": "ACCEPT",
                "source": "deterministic_fallback",
                "provider": None,
                "model": None,
                "time": now,
            })
            item["chat_messages"] = msgs
            continue

        current_ask = base
        rounds_done = 0
        settled = False
        rejected = False
        rejection_note = None
        concession_rate_carrier = 0.42 + (style_variant * 0.11)  # 0.42, 0.53, or 0.64
        concession_rate_buyer = 0.36 + ((2 - style_variant) * 0.10)  # 0.56, 0.46, or 0.36

        for r in range(1, max_r + 1):
            rounds_done = r
            # --- Buyer Turn ---
            raw_buyer_bid = buyer_target if r == 1 else min(
                carrier_floor,
                round(last_buyer_bid + max(150.0, (current_ask - last_buyer_bid) * concession_rate_buyer), 2)
            )
            if max_freight_budget is not None:
                raw_buyer_bid = min(raw_buyer_bid, max_freight_budget)

            b_action = "COUNTER"
            b_price = round(raw_buyer_bid, 2)
            b_source = "deterministic_fallback"
            b_prov = None
            b_model = None
            if r == 1:
                if near:
                    b_txt = f"Since {vname} is already at {loc}, can we do ₹{b_price:,.0f} (₹{b_price / dist:.2f}/km) for {qty:,.0f} kg?"
                elif item["refrigerated"]:
                    b_txt = f"We need {qty:,.0f} kg moved {dist:.0f} km. Factoring in reefer rate, our opening counter is ₹{b_price:,.0f}."
                else:
                    b_txt = f"Our target for {dist:.0f} km ({util:.0f}% load) is ₹{b_price:,.0f} (₹{b_price / dist:.2f}/km)."
            elif r == max_r and abs(current_ask - b_price) <= 350 and (max_freight_budget is None or current_ask <= max_freight_budget):
                b_action = "ACCEPT"
                b_price = current_ask
                b_txt = f"Matching your ₹{current_ask:,.0f} quote for {vname}. Agreed."
            else:
                b_txt = f"Moving up to ₹{b_price:,.0f} (₹{b_price / dist:.2f}/km) — ₹{current_ask - b_price:,.0f} apart."

            if llm_client and llm_calls_made < llm_call_budget:
                llm_calls_made += 1
                llm_b = llm_client.structured_negotiation_turn(
                    role="Buyer Procurement",
                    system_context=buyer_ctx,
                    conversation_history=msgs,
                    allowed_actions=("COUNTER", "ACCEPT", "REJECT", "REQUEST_INFORMATION"),
                )
                if llm_b.get("llm_used") and llm_b.get("message"):
                    prop_a = llm_b.get("action") or b_action
                    prop_p = llm_b.get("proposed_price")
                    # Deterministic guardrail: never exceed max_freight_budget
                    if prop_p is not None and max_freight_budget is not None and prop_p > max_freight_budget:
                        prop_p = max_freight_budget
                        if prop_a == "ACCEPT":
                            prop_a = "COUNTER"
                    prop_a, prop_p = _validate_accept(prop_a, prop_p, current_ask)
                    b_action, b_price, b_txt = prop_a, prop_p, llm_b["message"]
                    b_source = "llm"
                    b_prov = llm_b.get("provider")
                    b_model = llm_b.get("model")
                    u = llm_b.get("usage") or {}
                    total_prompt_tokens += int(u.get("prompt_tokens") or 0)
                    total_completion_tokens += int(u.get("completion_tokens") or 0)
                    total_tokens_used += int(u.get("total_tokens") or 0)
                    used_provider = b_prov
                    used_model = b_model
                    llm_turns += 1
                else:
                    fallback_turns += 1
            else:
                fallback_turns += 1

            last_buyer_bid = b_price
            msgs.append({
                "id": f"tr_{item['vehicle_id']}_r{r}_buyer",
                "sender": "Buyer Agent",
                "sender_role": "buyer",
                "text": b_txt,
                "price": b_price,
                "round": r,
                "decision": b_action,
                "source": b_source,
                "provider": b_prov,
                "model": b_model,
                "time": now,
            })

            if b_action == "ACCEPT":
                current_ask = b_price  # guaranteed equal to previous carrier ask by _validate_accept
                settled = True
                break
            if b_action == "REJECT":
                rejected = True
                rejection_note = f"Buyer rejected quote ₹{current_ask:,.0f} in round {r}."
                break

            # --- Carrier Turn ---
            if max_freight_budget is not None and max_freight_budget < carrier_floor and r >= 2:
                rejected = True
                rejection_note = f"Lowest carrier quote ₹{carrier_floor:,.0f} exceeded freight budget ₹{max_freight_budget:,.0f}."
                msgs.append({
                    "id": f"tr_{item['vehicle_id']}_r{r}_carrier",
                    "sender": f"{vname} Agent",
                    "sender_role": "seller",
                    "text": f"Cannot go below ₹{carrier_floor:,.0f} (₹{carrier_floor / dist:.2f}/km) on this {dist:.0f} km run.",
                    "price": carrier_floor,
                    "round": r,
                    "decision": "REJECT",
                    "source": "deterministic_fallback",
                    "provider": None,
                    "model": None,
                    "time": now,
                })
                fallback_turns += 1
                break

            next_ask = max(carrier_floor, round(current_ask - (current_ask - carrier_floor) * concession_rate_carrier, 2))
            if r == max_r and last_buyer_bid >= carrier_floor:
                # Carrier accepts buyer's exact previous bid — NO price change on ACCEPT!
                c_action = "ACCEPT"
                c_price = last_buyer_bid
                c_txt = f"Accepted your exact bid of ₹{last_buyer_bid:,.0f} for {vname} ({origin} → {destination})."
            elif r == max_r and next_ask > last_buyer_bid:
                c_action = "COUNTER"
                c_price = carrier_floor
                c_txt = f"Final counter for {vname}: ₹{c_price:,.0f} (₹{c_price / dist:.2f}/km) is as low as we can go."
            else:
                c_action = "COUNTER"
                c_price = next_ask
                c_txt = f"Revising quote for {vname} to ₹{c_price:,.0f} (₹{c_price / dist:.2f}/km) for {dist:.0f} km."

            c_source = "deterministic_fallback"
            c_prov = None
            c_model = None
            if llm_client and llm_calls_made < llm_call_budget:
                llm_calls_made += 1
                llm_c = llm_client.structured_negotiation_turn(
                    role=f"Carrier ({vname})",
                    system_context=carrier_ctx,
                    conversation_history=msgs,
                    allowed_actions=("COUNTER", "ACCEPT", "REJECT", "REQUEST_INFORMATION"),
                )
                if llm_c.get("llm_used") and llm_c.get("message"):
                    prop_a = llm_c.get("action") or c_action
                    prop_p = llm_c.get("proposed_price")
                    # Deterministic guardrail: never go below private carrier_floor
                    if prop_p is not None and prop_p < carrier_floor:
                        prop_p = carrier_floor
                        if prop_a == "ACCEPT":
                            prop_a = "COUNTER"
                    prop_a, prop_p = _validate_accept(prop_a, prop_p, last_buyer_bid)
                    c_action, c_price, c_txt = prop_a, prop_p, llm_c["message"]
                    c_source = "llm"
                    c_prov = llm_c.get("provider")
                    c_model = llm_c.get("model")
                    u = llm_c.get("usage") or {}
                    total_prompt_tokens += int(u.get("prompt_tokens") or 0)
                    total_completion_tokens += int(u.get("completion_tokens") or 0)
                    total_tokens_used += int(u.get("total_tokens") or 0)
                    used_provider = c_prov
                    used_model = c_model
                    llm_turns += 1
                else:
                    fallback_turns += 1
            else:
                fallback_turns += 1

            current_ask = c_price
            msgs.append({
                "id": f"tr_{item['vehicle_id']}_r{r}_carrier",
                "sender": f"{vname} Agent",
                "sender_role": "seller",
                "text": c_txt,
                "price": c_price,
                "round": r,
                "decision": c_action,
                "source": c_source,
                "provider": c_prov,
                "model": c_model,
                "time": now,
            })

            if c_action == "ACCEPT":
                current_ask = last_buyer_bid  # exact match enforced
                settled = True
                break
            if c_action == "REJECT":
                rejected = True
                rejection_note = f"Carrier declined buyer bid ₹{last_buyer_bid:,.0f} in round {r}."
                break

        # On final unresolved counter where buyer didn't explicitly accept yet, record honest final counter
        if not settled and not rejected and (max_freight_budget is None or current_ask <= max_freight_budget):
            final_outcome = "COUNTER"
            final_status = "Max Rounds (Unresolved)"
        elif settled:
            final_outcome = "DEAL"
            final_status = "Offer Agreed"
        else:
            final_outcome = "REJECT"
            final_status = "Rejected / Above Budget"

        item["final_freight"] = round(current_ask, 2)
        item["outcome"] = final_outcome
        item["status"] = final_status
        item["rounds_count"] = rounds_done
        item["rejection_reason"] = rejection_note
        item["llm_turns"] = llm_turns
        item["fallback_turns"] = fallback_turns
        item["llm_provider"] = used_provider
        item["llm_model"] = used_model
        item["chat_messages"] = msgs

    # 3. Real normalized multi-factor scoring across ALL candidates (no hardcoded 98 - idx * 4!)
    eligible = [x for x in prelim if x["outcome"] == "DEAL" and x["is_capacity_fit"]]
    lowest_eligible_freight = min((x["final_freight"] for x in eligible), default=min(x["final_freight"] for x in prelim))

    for item in prelim:
        # Weighting: 45% freight cost efficiency, 25% capacity utilization fit, 15% origin proximity, 15% carrier rating
        f_ratio = lowest_eligible_freight / max(1.0, item["final_freight"])
        cost_score = min(100.0, f_ratio * 100.0) * 0.45

        if not item["is_capacity_fit"]:
            cap_score = 0.0
        elif 1.0 <= item["overage_ratio"] <= 1.8:
            cap_score = 25.0
        elif item["overage_ratio"] <= 3.0:
            cap_score = 20.0
        else:
            cap_score = 13.0

        prox_score = 15.0 if item["near_origin"] else 7.0
        rating_val = item["rating"] if item["rating"] is not None else 4.0
        rat_score = min(15.0, max(0.0, (rating_val / 5.0) * 15.0))
        if item["perishable_bonus"]:
            rat_score = min(15.0, rat_score + 2.0)

        total_score = round(cost_score + cap_score + prox_score + rat_score, 1)
        if not item["is_capacity_fit"]:
            total_score = min(total_score, 39.0)
        item["match_score"] = int(round(max(1.0, min(99.0, total_score))))
        item["score_breakdown"] = {
            "cost_points": round(cost_score, 1),
            "capacity_points": round(cap_score, 1),
            "proximity_points": round(prox_score, 1),
            "rating_points": round(rat_score, 1),
        }

    # Sort eligible first by match_score desc, then lower freight asc (allow DEAL and valid COUNTER candidates)
    prelim.sort(key=lambda x: (
        0 if (x["outcome"] == "DEAL" and x["is_capacity_fit"]) else (1 if x["is_capacity_fit"] else 2),
        -x["match_score"],
        x["final_freight"],
    ))

    # Pick diverse top_k (keep cheapest eligible in the slice if available!)
    top = prelim[:top_k]
    if eligible:
        cheapest_eligible = min(eligible, key=lambda x: x["final_freight"])
        if cheapest_eligible not in top and len(top) >= top_k:
            top[-1] = cheapest_eligible

    # Re-sort final slice deterministically
    top.sort(key=lambda x: (
        0 if (x["outcome"] == "DEAL" and x["is_capacity_fit"]) else (1 if x["is_capacity_fit"] else 2),
        -x["match_score"],
        x["final_freight"],
    ))

    top_eligible = [x for x in top if x["outcome"] == "DEAL" and x["is_capacity_fit"]]
    winner = top_eligible[0] if top_eligible else None
    lowest_cost = min(top_eligible, key=lambda x: x["final_freight"]) if top_eligible else None

    out_candidates: List[Dict[str, Any]] = []
    for idx, item in enumerate(top):
        is_winner = bool(winner and item["vehicle_id"] == winner["vehicle_id"])
        is_lowest = bool(lowest_cost and item["vehicle_id"] == lowest_cost["vehicle_id"])
        if is_winner and is_lowest:
            selection_label = "Lowest Freight & Best Match"
        elif is_winner:
            selection_label = "Best Overall Match"
        elif is_lowest:
            selection_label = "Lowest Freight"
        else:
            selection_label = None

        category = classify_outcome_category(
            is_winner=is_winner,
            is_valid_deal=(item["outcome"] == "DEAL" and item["is_capacity_fit"]),
            outcome=item["outcome"],
            rejection_reason=item["rejection_reason"],
            rounds_count=item["rounds_count"],
        )

        strengths: List[str] = []
        limitations: List[str] = []
        if is_lowest:
            strengths.append(f"Lowest freight quote among eligible carriers (₹{item['final_freight']:,.0f}).")
        if item["near_origin"]:
            strengths.append(f"Vehicle stationed near origin ({item['current_location']}).")
        else:
            limitations.append(f"Stationed away from origin ({item['current_location']}).")
        if item["is_capacity_fit"]:
            strengths.append(f"Payload fits ({item['capacity_kg']:,.0f} kg cap, {item['utilization_pct']:.0f}% utilized).")
            if item["overage_ratio"] >= 4.0:
                limitations.append("Oversized vehicle for this payload increases per-km cost.")
        else:
            limitations.append(f"Insufficient capacity ({item['capacity_kg']:,.0f} kg < {qty:,.0f} kg).")
        if item["rating"] is not None:
            strengths.append(f"Carrier rating: {item['rating']:.2f}/5.")

        if is_winner:
            if is_lowest:
                why_text = f"Won both lowest freight (₹{item['final_freight']:,.0f}) and overall score ({item['match_score']}%)."
            else:
                diff = item["final_freight"] - (lowest_cost["final_freight"] if lowest_cost else item["final_freight"])
                why_text = (
                    f"Won Best Overall Match ({item['match_score']}%) despite costing ₹{diff:,.0f} more than "
                    f"{lowest_cost['vehicle_name'] if lowest_cost else 'lowest'} due to "
                    f"{'origin proximity (' + item['current_location'] + '), ' if item['near_origin'] else ''}"
                    f"better payload fit ({item['utilization_pct']:.0f}%) and carrier rating."
                )
            comparison = "This carrier is the confirmed winner."
        elif winner:
            diff = item["final_freight"] - winner["final_freight"]
            sign = "+" if diff >= 0 else "-"
            comparison = f"{sign}₹{abs(diff):,.0f} freight vs {winner['vehicle_name']} (score {item['match_score']}% vs {winner['match_score']}%)."
            if category == "ELIGIBLE_NOT_SELECTED":
                if diff < 0:
                    why_text = (
                        f"Cheaper by ₹{abs(diff):,.0f}, but scored lower ({item['match_score']}% vs {winner['match_score']}%) "
                        f"on proximity/capacity fit/rating."
                    )
                else:
                    why_text = f"Eligible, but ₹{diff:,.0f} higher than {winner['vehicle_name']}."
            else:
                why_text = item["rejection_reason"] or f"Not selected ({item['status']})."
        else:
            comparison = "No eligible winning carrier found."
            why_text = item["rejection_reason"] or f"Outcome: {item['status']}."

        mandatory_checks = [
            {
                "label": "Payload capacity fit",
                "passed": item["is_capacity_fit"],
                "detail": f"{item['capacity_kg']:,.0f} kg vs {qty:,.0f} kg needed",
            },
            {
                "label": "Freight budget check",
                "passed": True if max_freight_budget is None else item["final_freight"] <= max_freight_budget,
                "detail": f"₹{item['final_freight']:,.0f}" + (f" vs ₹{max_freight_budget:,.0f} limit" if max_freight_budget is not None else " (no explicit cap)"),
            },
            {
                "label": "Negotiation outcome",
                "passed": item["outcome"] == "DEAL",
                "detail": item["status"],
            },
        ]

        out_candidates.append({
            "index": idx,
            "vehicle_id": item["vehicle_id"],
            "vehicle_name": item["vehicle_name"],
            "vehicle_type": item["vehicle_type"],
            "capacity_kg": item["capacity_kg"],
            "utilization_pct": item["utilization_pct"],
            "ratePerKm": item["rate_per_km"],
            "rating": item["rating"],
            "refrigerated": item["refrigerated"],
            "isCapacityFit": item["is_capacity_fit"],
            "current_location": item["current_location"],
            "distance_km": dist,
            "initial_freight": item["initial_freight"],
            "total_freight": item["final_freight"],
            "match": item["match_score"],
            "score_breakdown": item["score_breakdown"],
            "is_best": is_winner,
            "is_winner": is_winner,
            "is_lowest_cost": is_lowest,
            "selection_label": selection_label,
            "status": "Deal Confirmed" if is_winner else ("Eligible (Not Selected)" if category == "ELIGIBLE_NOT_SELECTED" else item["status"]),
            "outcome": item["outcome"],
            "rounds_count": item["rounds_count"],
            "chat_messages": item["chat_messages"],
            "decision_summary": {
                "outcome_category": category,
                "selection_label": selection_label or category.replace("_", " ").title(),
                "initial_quote": item["initial_freight"],
                "final_offer": item["final_freight"] if item["outcome"] == "DEAL" else None,
                "rounds_count": item["rounds_count"],
                "mandatory_satisfied": all(c["passed"] for c in mandatory_checks),
                "mandatory_checks": mandatory_checks,
                "strengths": strengths,
                "limitations": limitations or ["None flagged."],
                "why_text": why_text,
                "comparison_vs_winner": comparison,
                "score_breakdown": item["score_breakdown"],
            },
        })

    total_llm_turns = sum(int(c.get("llm_turns") or 0) for c in top)
    total_fallback_turns = sum(int(c.get("fallback_turns") or 0) for c in top)
    used_providers = sorted({c.get("llm_provider") for c in top if c.get("llm_provider")})
    used_models = sorted({c.get("llm_model") for c in top if c.get("llm_model")})
    return {
        "candidates": out_candidates,
        "winner_vehicle_id": winner["vehicle_id"] if winner else None,
        "lowest_cost_vehicle_id": lowest_cost["vehicle_id"] if lowest_cost else None,
        "origin": origin,
        "destination": destination,
        "distance_km": dist,
        "quantity_kg": qty,
        "llm_meta": {
            "llm_driven": total_llm_turns > 0,
            "llm_turns": total_llm_turns,
            "fallback_turns": total_fallback_turns,
            "providers_used": used_providers,
            "models_used": used_models,
            "token_usage": {
                "prompt_tokens": total_prompt_tokens,
                "completion_tokens": total_completion_tokens,
                "total_tokens": total_tokens_used,
            },
            "execution_time_sec": round(_time.monotonic() - _t0, 2),
            "notice": (
                f"Negotiation used {', '.join(used_providers)} ({', '.join(used_models)}) — {total_llm_turns} LLM turns, {total_fallback_turns} deterministic turns, {total_tokens_used:,} tokens in {_time.monotonic() - _t0:.1f}s."
                if total_llm_turns > 0
                else "Deterministic fallback used (no GROQ_API_KEY or GEMINI_API_KEY configured; local Ollama qwen2.5:1.5b CPU inference disabled for parallel transport runs)."
            ),
        },
    }
