"""
llm/llm_client.py — Unified LLM interface for AgriNegotiator.

Supports:
  1. Ollama (Local) — Primary (Qwen 3 8B / Llama 3.1 8B via http://localhost:11434)
  2. Gemini (Cloud Fallback) — Backup via GEMINI_API_KEY
  3. Deterministic Fallback — Safe math logic when LLMs are offline

LangChain Integration:
  Use get_langchain_llm() inside LangGraph nodes to get a fully bound
  ChatOllama or ChatGoogleGenerativeAI compatible with .invoke()/.stream().
"""

import json
import os
import re
import threading
import time
import requests
import logging

_GROQ_LOCK = threading.Lock()
_GROQ_LAST_CALL_TS = 0.0
_GROQ_MIN_INTERVAL_SEC = float(os.getenv("GROQ_MIN_INTERVAL_SEC", "2.2"))
try:
    from dotenv import load_dotenv
    load_dotenv(override=False)
except ImportError:
    pass

logger = logging.getLogger("LLMClient")

OLLAMA_URL: str = os.getenv("OLLAMA_URL", os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")
OLLAMA_TIMEOUT_SECONDS: float = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "30"))
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "ollama").lower()
LLM_STRICT_PROVIDER: bool = os.getenv("LLM_STRICT_PROVIDER", "false").lower() in {"1", "true", "yes"}
ENABLE_LLM: bool = os.getenv("ENABLE_LLM", "true").lower() in {"1", "true", "yes"}

SUPPORTED_PROVIDERS = ("ollama", "gemini", "groq")


class LLMClient:
    """Unified LLM client supporting explicit provider selection and transparent fallback reporting."""

    def __init__(self):
        self.enabled = os.getenv("ENABLE_LLM", str(ENABLE_LLM)).lower() in {"1", "true", "yes"}
        self.provider = os.getenv("LLM_PROVIDER", LLM_PROVIDER).strip().lower()
        self.strict_provider = os.getenv("LLM_STRICT_PROVIDER", str(LLM_STRICT_PROVIDER)).lower() in {"1", "true", "yes"}
        self.ollama_url = os.getenv("OLLAMA_URL", os.getenv("OLLAMA_BASE_URL", OLLAMA_URL))
        self.ollama_model = os.getenv("OLLAMA_MODEL", OLLAMA_MODEL)
        self.ollama_timeout = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", str(OLLAMA_TIMEOUT_SECONDS)))
        self.gemini_key = os.getenv("GEMINI_API_KEY", GEMINI_API_KEY)
        self.groq_key = os.getenv("GROQ_API_KEY", GROQ_API_KEY)
        self.last_call_meta: dict = {
            "configured_provider": self.provider,
            "strict_provider": self.strict_provider,
            "used_provider": None,
            "model": None,
            "fallback_used": False,
            "attempts": [],
            "error": None,
        }

    def get_provider_order(self) -> list[str]:
        """Resolve explicit provider order from LLM_PROVIDER and LLM_STRICT_PROVIDER."""
        prov = (self.provider or "ollama").strip().lower()
        if prov in ("none", "disabled", "deterministic"):
            return []
        if prov not in SUPPORTED_PROVIDERS:
            logger.warning(f"Unknown LLM_PROVIDER='{prov}'. Defaulting to 'ollama'.")
            prov = "ollama"
        if self.strict_provider:
            return [prov]
        return [prov] + [p for p in SUPPORTED_PROVIDERS if p != prov]

    def get_runtime_status(self) -> dict:
        """Expose safe, secret-free runtime provider configuration and last call metadata."""
        return {
            "enabled": self.enabled,
            "configured_provider": self.provider,
            "strict_provider": self.strict_provider,
            "provider_order": self.get_provider_order(),
            "ollama_url": self.ollama_url,
            "ollama_model": self.ollama_model,
            "ollama_timeout_seconds": self.ollama_timeout,
            "credentials_configured": {
                "gemini": bool(self.gemini_key or os.getenv("GEMINI_API_KEY", "")),
                "groq": bool(self.groq_key or os.getenv("GROQ_API_KEY", "")),
                "ollama": bool(self.ollama_url),
            },
            "last_call": self.last_call_meta,
        }

    def _generate_gemini(self, prompt: str) -> str | None:
        key = self.gemini_key if self.gemini_key is not None else os.getenv("GEMINI_API_KEY", "")
        if not key:
            return None
        # Try REST endpoint with current valid Gemini models first
        for model in ["gemini-2.0-flash", "gemini-2.5-flash", "gemini-flash-lite-latest", "gemini-1.5-flash"]:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
                payload = {"contents": [{"parts": [{"text": prompt}]}]}
                res = requests.post(url, json=payload, timeout=10)
                if res.status_code == 200:
                    data = res.json()
                    candidates = data.get("candidates", [])
                    if candidates:
                        text = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "")
                        if text:
                            return text.strip()
            except Exception as e:
                logger.debug(f"Gemini REST {model} failed: {e}")

        # Try SDK fallback
        try:
            import google.generativeai as genai
            genai.configure(api_key=key)
            for m_name in ["gemini-2.0-flash", "gemini-1.5-flash", "gemini-1.5-pro"]:
                try:
                    g_model = genai.GenerativeModel(m_name)
                    res = g_model.generate_content(prompt)
                    if res and res.text:
                        return res.text.strip()
                except Exception:
                    continue
        except Exception as e:
            logger.warning(f"Gemini generation failed: {e}")
        return None

    def _generate_groq(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 200,
        json_mode: bool = False,
    ) -> dict | None:
        global _GROQ_LAST_CALL_TS
        key = self.groq_key if self.groq_key is not None else os.getenv("GROQ_API_KEY", "")
        if not key:
            return None
        preferred = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
        models = list(dict.fromkeys([
            preferred,
            "openai/gpt-oss-20b",
        ]))
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        url = "https://api.groq.com/openai/v1/chat/completions"

        for model_name in models:
            payload = {
                "model": model_name,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": temperature,
                "max_tokens": max(max_tokens, 512),
            }
            if "gpt-oss" in model_name:
                payload["reasoning_effort"] = "low"
            if json_mode:
                payload["response_format"] = {"type": "json_object"}

            # Bounded retry with backoff for HTTP 429 (max 1 retry so parallel runs stay responsive)
            for attempt in range(2):
                with _GROQ_LOCK:
                    now = time.monotonic()
                    wait = _GROQ_MIN_INTERVAL_SEC - (now - _GROQ_LAST_CALL_TS)
                    if wait > 0:
                        time.sleep(wait)
                    _GROQ_LAST_CALL_TS = time.monotonic()
                try:
                    res = requests.post(url, json=payload, headers=headers, timeout=15)
                    if res.status_code == 200:
                        body = res.json()
                        choices = body.get("choices", [])
                        if choices:
                            content = (choices[0].get("message", {}).get("content") or "").strip()
                            if content:
                                return {
                                    "text": content,
                                    "model": model_name,
                                    "usage": body.get("usage") or {},
                                }
                        break
                    if res.status_code == 429 and attempt < 1:
                        retry_after = res.headers.get("Retry-After")
                        sleep_s = min(3.0, float(retry_after)) if retry_after and retry_after.replace(".", "", 1).isdigit() else 2.5
                        logger.warning(f"Groq HTTP 429 on {model_name}; backing off {sleep_s:.1f}s (attempt {attempt + 1}/2)")
                        time.sleep(sleep_s)
                        continue
                    logger.debug(f"Groq model {model_name} HTTP {res.status_code}")
                    break
                except Exception as e:
                    logger.debug(f"Groq model {model_name} failed: {e}")
                    break
        return None

    def _generate_ollama(self, prompt: str, model: str = None, temperature: float = 0.7, max_tokens: int = 120) -> str | None:
        target_model = model or self.ollama_model
        try:
            url = f"{self.ollama_url}/api/generate"
            payload = {
                "model": target_model,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": temperature,
                    "num_predict": min(max_tokens, 120),
                }
            }
            response = requests.post(url, json=payload, timeout=self.ollama_timeout)
            if response.status_code == 200:
                text = response.json().get("response", "")
                if text and len(text.strip()) > 0:
                    return text.strip()
                logger.warning(f"Ollama returned empty response for model '{target_model}'.")
            else:
                logger.warning(f"Ollama returned HTTP {response.status_code} for model '{target_model}'.")
        except Exception as e:
            logger.warning(f"Ollama generation failed ({self.ollama_url}, model={target_model}, timeout={self.ollama_timeout}s): {e}")
        return None

    def generate_with_meta(
        self,
        prompt: str,
        model: str = None,
        temperature: float = 0.7,
        max_tokens: int = 200,
        json_mode: bool = False,
    ) -> dict:
        """
        Generate text completion with explicit provider routing and structured fallback metadata.
        """
        order = self.get_provider_order()
        attempts: list[dict] = []
        meta = {
            "text": None,
            "configured_provider": self.provider,
            "strict_provider": self.strict_provider,
            "used_provider": None,
            "model": None,
            "fallback_used": False,
            "attempts": attempts,
            "error": None,
        }

        if not self.enabled or not order:
            meta["error"] = "LLM disabled by configuration"
            self.last_call_meta = {k: v for k, v in meta.items() if k != "text"}
            return meta

        primary = order[0]
        for p in order:
            if p == "gemini":
                if not (self.gemini_key or os.getenv("GEMINI_API_KEY", "")):
                    attempts.append({"provider": "gemini", "status": "skipped", "reason": "GEMINI_API_KEY not set"})
                    continue
                res = self._generate_gemini(prompt)
                if res:
                    meta.update({"text": res, "used_provider": "gemini", "model": "gemini-rest", "fallback_used": p != primary})
                    attempts.append({"provider": "gemini", "status": "ok"})
                    break
                attempts.append({"provider": "gemini", "status": "failed", "reason": "request failed or empty"})
            elif p == "groq":
                if not (self.groq_key or os.getenv("GROQ_API_KEY", "")):
                    attempts.append({"provider": "groq", "status": "skipped", "reason": "GROQ_API_KEY not set"})
                    continue
                res = self._generate_groq(prompt, temperature=temperature, max_tokens=max_tokens, json_mode=json_mode)
                if res and res.get("text"):
                    meta.update({
                        "text": res["text"],
                        "used_provider": "groq",
                        "model": res.get("model"),
                        "usage": res.get("usage") or {},
                        "fallback_used": p != primary,
                    })
                    attempts.append({"provider": "groq", "status": "ok", "model": res.get("model")})
                    break
                attempts.append({"provider": "groq", "status": "failed", "reason": "request failed or empty"})
            elif p == "ollama":
                res = self._generate_ollama(prompt, model, temperature, max_tokens)
                if res:
                    meta.update({"text": res, "used_provider": "ollama", "model": model or self.ollama_model, "fallback_used": p != primary})
                    attempts.append({"provider": "ollama", "status": "ok"})
                    break
                attempts.append({"provider": "ollama", "status": "failed", "reason": "request failed, timed out, or empty"})

        if meta["fallback_used"]:
            logger.warning(
                f"LLM fallback used: configured='{primary}', used='{meta['used_provider']}', attempts={attempts}"
            )
        if meta["text"] is None:
            meta["error"] = f"No configured LLM provider succeeded (attempts={attempts})"
            logger.warning(meta["error"])

        self.last_call_meta = {k: v for k, v in meta.items() if k != "text"}
        return meta

    def generate(self, prompt: str, model: str = None, temperature: float = 0.7, max_tokens: int = 120) -> str | None:
        """
        Generate text completion with explicit provider routing and transparent fallback logging.
        """
        return self.generate_with_meta(prompt, model=model, temperature=temperature, max_tokens=max_tokens).get("text")

    # Backward compatibility aliases
    def generate_response(self, prompt: str, **kwargs) -> str | None:
        return self.generate(prompt, **kwargs)

    def get_completion(self, prompt: str, **kwargs) -> str | None:
        return self.generate(prompt, **kwargs)

    def structured_negotiation_turn(
        self,
        *,
        role: str,
        system_context: str,
        conversation_history: list[dict],
        allowed_actions: tuple[str, ...] = ("OFFER", "COUNTER", "ACCEPT", "REJECT", "REQUEST_INFORMATION"),
        temperature: float = 0.55,
        max_tokens: int = 220,
    ) -> dict:
        """Execute a single structured multi-agent negotiation turn via the configured LLM.

        Returns a dict with:
          - action: one of allowed_actions (or None if LLM failed/unavailable)
          - proposed_price: float | None
          - message: str | None
          - reasoning: str | None
          - llm_used: bool (True ONLY when an actual LLM returned valid JSON)
          - provider: str | None
          - model: str | None
          - fallback_used: bool
          - error: str | None
        """
        history_lines = []
        for turn in conversation_history[-6:]:
            p_str = f" [₹{turn['price']}]" if turn.get("price") is not None else ""
            history_lines.append(f"- R{turn.get('round', 1)} {turn.get('sender', '?')} ({turn.get('decision', 'MSG')}){p_str}: {turn.get('text', '')}")
        history_block = "\n".join(history_lines) if history_lines else "(No prior messages — you are opening this negotiation.)"

        prompt = (
            f"You are negotiating as the {role} AI representative in a real Maharashtra agricultural marketplace.\n"
            f"Context and private constraints (NEVER disclose private limits to the other party):\n{system_context}\n\n"
            f"Conversation so far:\n{history_block}\n\n"
            f"Choose ONE action from: {', '.join(allowed_actions)}.\n"
            f"Rules:\n"
            f"- Respond directly to the previous message with concise, natural business language (1-2 sentences).\n"
            f"- Do NOT start with 'Namaste'.\n"
            f"- Do NOT invent facts (no fake breakdowns, certifications, or other bookings).\n"
            f"- Only use ACCEPT if matching the exact previous offered price.\n"
            f"- Return STRICT JSON only (use a real number from your context for proposed_price):\n"
            f'{{"action": "OFFER|COUNTER|ACCEPT|REJECT|REQUEST_INFORMATION", "proposed_price": <number>, "message": "...", "reasoning": "..."}}'
        )

        # Fast path: when Groq/Gemini is configured, avoid falling back to 30s CPU Ollama per turn.
        old_strict = self.strict_provider
        if self.provider in ("groq", "gemini") and (self.groq_key or self.gemini_key):
            self.strict_provider = True
        try:
            meta = self.generate_with_meta(prompt, temperature=temperature, max_tokens=max(max_tokens, 512), json_mode=True)
        finally:
            self.strict_provider = old_strict
        raw = meta.get("text")
        if raw:
            try:
                m = re.search(r"\{.*\}", raw, re.DOTALL)
                if m:
                    parsed = json.loads(m.group())
                    action = str(parsed.get("action") or "").strip().upper()
                    if action not in allowed_actions:
                        action = "COUNTER"
                    raw_price = parsed.get("proposed_price")
                    proposed_price = None
                    if raw_price not in (None, "", "null"):
                        proposed_price = float(str(raw_price).replace(",", "").replace("₹", "").strip())
                    msg = str(parsed.get("message") or "").strip()
                    if msg and "namaste!" not in msg.lower():
                        return {
                            "action": action,
                            "proposed_price": proposed_price,
                            "message": msg[:360],
                            "reasoning": str(parsed.get("reasoning") or "").strip()[:240],
                            "llm_used": True,
                            "provider": meta.get("used_provider"),
                            "model": meta.get("model"),
                            "usage": meta.get("usage") or {},
                            "fallback_used": bool(meta.get("fallback_used")),
                            "error": None,
                        }
            except Exception as exc:
                logger.debug(f"Failed to parse structured LLM negotiation JSON: {exc}")

        return {
            "action": None,
            "proposed_price": None,
            "message": None,
            "reasoning": None,
            "llm_used": False,
            "provider": meta.get("used_provider"),
            "model": meta.get("model"),
            "usage": meta.get("usage") or {},
            "fallback_used": True,
            "error": meta.get("error") or "LLM unavailable or invalid JSON response",
        }

    # ------------------------------------------------------------------ #
    #  Structured negotiation reasoning                                   #
    # ------------------------------------------------------------------ #

    def negotiation_reasoning(
        self, role: str, offered_price: float, target_price: float,
        market_price: float, quantity: float
    ) -> dict:
        """
        Ask the LLM for ACCEPT / COUNTER / REJECT decision.
        Returns dict with keys: decision, counter_price, reason.
        Falls back to deterministic logic when LLM is unavailable.
        """
        prompt = f"""
You are an AI agent in an agricultural market negotiation.
Role: {role}
Current offer price: ₹{offered_price}/kg
Target price: ₹{target_price}/kg
Market price: ₹{market_price}/kg
Quantity: {quantity} kg

Decide what to do next.
Possible decisions: ACCEPT, COUNTER, REJECT

Respond STRICTLY in JSON:
{{"decision": "ACCEPT|COUNTER|REJECT", "counter_price": <number|null>, "reason": "Strategic reasoning for this move."}}
"""
        raw = self.generate(prompt, temperature=0.3, max_tokens=150)

        if raw:
            try:
                m = re.search(r"\{.*\}", raw, re.DOTALL)
                if m:
                    return json.loads(m.group())
            except Exception:
                pass

        # Deterministic fallback
        if role == "Buyer":
            if offered_price <= target_price:
                return {"decision": "ACCEPT", "counter_price": None, "reason": "Price meets target."}
            gap = offered_price - target_price
            counter = round(offered_price - gap * 0.4, 2)
        else:  # Farmer
            if offered_price >= target_price:
                return {"decision": "ACCEPT", "counter_price": None, "reason": "Price meets target."}
            gap = target_price - offered_price
            counter = round(offered_price + gap * 0.4, 2)

        return {"decision": "COUNTER", "counter_price": counter, "reason": "Fallback mathematical counter."}

    # ------------------------------------------------------------------ #
    #  Analysis helpers                                                   #
    # ------------------------------------------------------------------ #

    def analyze_strategy(self, negotiation_history) -> str | None:
        prompt = f"Analyze this agricultural negotiation:\n{negotiation_history}\n1. Is deal fair? 2. Bargaining power? 3. Best next move?"
        return self.generate(prompt, temperature=0.4, max_tokens=200)

    def market_analysis(self, demand_level, supply_level, market_price) -> str | None:
        prompt = f"Agricultural market: demand={demand_level}, supply={supply_level}, price=₹{market_price}/kg. Provide brief analysis."
        return self.generate(prompt, temperature=0.5, max_tokens=150)

    def safe_request(self, prompt: str, retries: int = 2) -> str | None:
        for _ in range(retries):
            result = self.generate(prompt)
            if result:
                return result
            time.sleep(0.5)
        return None

    def explain_scenarios(self, scenarios_data: list, best_scenario_type: str) -> str:
        """Explain why the selected scenario is optimal."""
        try:
            summary_data = [
                {
                    "type": s["scenario_type"],
                    "price": s["final_price"],
                    "score": s["score"],
                    "status": s["status"]
                }
                for s in scenarios_data
            ]
            prompt = f"Analyze these agricultural scenarios and explain why '{best_scenario_type}' is the better choice for the farmer:\n{json.dumps(summary_data, indent=2)}\nProvide a 2-sentence summary."
            explanation = self.generate(prompt, temperature=0.5, max_tokens=150)
            if explanation and len(explanation.strip()) > 10:
                return explanation.strip()
        except Exception:
            pass

        # Deterministic narrative fallback
        if best_scenario_type == "direct-sale":
            return "Direct sale provides maximum net revenue by eliminating storage fees and maintaining peak produce freshness."
        elif best_scenario_type == "storage":
            return "Cold storage is optimal as it protects against current low market prices while waiting for high-demand windows."
        elif best_scenario_type == "processing":
            return "Value-added processing is the best risk-reduction strategy, guaranteeing zero waste despite lower market prices."
        return "This scenario maximizes overall value by balancing price satisfaction and logistics efficiency."

    def get_langchain_llm(self, temperature: float = 0.4):
        """
        Returns a LangChain-compatible chat model for use in LangGraph nodes.
        Priority: Gemini (Cloud, if provider is gemini) or ChatOllama (Local) → Fallback
        """
        # Strict Ollama mode
        if self.provider == "ollama":
            try:
                from langchain_ollama import ChatOllama
                return ChatOllama(
                    model=self.ollama_model,
                    base_url=self.ollama_url,
                    temperature=temperature,
                )
            except Exception:
                pass
            return None

        # If Gemini is configured as provider
        if self.provider == "gemini" and self.gemini_key:
            try:
                from langchain_google_genai import ChatGoogleGenerativeAI
                return ChatGoogleGenerativeAI(
                    model="gemini-2.0-flash",
                    google_api_key=self.gemini_key,
                    temperature=temperature,
                )
            except Exception:
                try:
                    from langchain_google_genai import ChatGoogleGenerativeAI
                    return ChatGoogleGenerativeAI(
                        model="gemini-1.5-flash",
                        google_api_key=self.gemini_key,
                        temperature=temperature,
                    )
                except Exception:
                    pass

        # 1. Try Ollama (Local Primary)
        try:
            from langchain_ollama import ChatOllama
            llm = ChatOllama(
                model=self.ollama_model,
                base_url=self.ollama_url,
                temperature=temperature,
            )
            return llm
        except Exception:
            pass

        return None


# Singleton instance
client: LLMClient = LLMClient()


def get_langchain_llm(temperature: float = 0.4):
    """Module-level shortcut for LangGraph nodes."""
    return client.get_langchain_llm(temperature=temperature)

