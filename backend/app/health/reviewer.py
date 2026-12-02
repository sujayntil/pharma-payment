"""Customer health, step 2: judge one fact sheet.

Gemini reads the exact fact sheet (facts.py) and returns a strict JSON
answer: four measure ratings, a band and score, reasons from a fixed list,
what moves the score, and three short texts (Admin line, MR line, story).
The server never trusts it blindly:

* The answer must match the shape below, or it is retried, then replaced.
* Every number in the texts must be one of the sheet's numbers (or a plain
  rounding of one, like "22k" or "₹1.2 lakh"); otherwise the texts are
  replaced with plain rule-based ones.
* Safety floors: money past credit by 60+ days, or 2+ bounced payments while
  owing, is never better than "At risk", whatever the AI says.
* Busy or failing models: a few retries, then the next model in the chain
  (GEMINI_MODEL, then GEMINI_FALLBACK_MODELS). If all fail, the rule-based
  review is used, so nothing ever breaks.

Settings (Render > Environment): GEMINI_API_KEY, GEMINI_MODEL,
GEMINI_FALLBACK_MODELS (comma list), GEMINI_PRICE_IN / GEMINI_PRICE_OUT
(US$ per 1M tokens, for the cost estimate), USD_INR.
HEALTH_AI_FAKE=1 makes a stand-in reviewer (rule-based answers labelled as
AI) for local development without a key.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator

BANDS = ["healthy", "watch", "at_risk", "critical", "not_enough_data"]
SEVERITY = {"healthy": 0, "not_enough_data": 0, "watch": 1, "at_risk": 2, "critical": 3}
LEVELS = ["good", "slipping", "weak", "bad", "unknown"]
REASONS = {
    "stopped_ordering": "Stopped ordering",
    "ordering_less_often": "Ordering less often",
    "smaller_orders": "Smaller orders",
    "buying_less": "Buying less",
    "paying_slower": "Paying slower",
    "overdue": "Overdue",
    "bounced_payment": "Bounced payment",
    "new_not_reordered": "New, not reordered",
    "seasonal_dip": "Seasonal dip",
    "steady": "Steady",
}
RETRY_STATUS = {429, 500, 502, 503, 504}
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

INSTRUCTIONS = """You review the health of one business customer of an Indian pharma distributor
(customers are distributors, chemists, doctors and hospitals buying on credit).
You get an exact fact sheet as JSON. Judge it like an experienced sales manager:
compare the customer with THEIR OWN usual pattern (gaps between orders, monthly buying,
order size, days to pay) and with the same months last year (seasonal patterns are normal).
A short gap that is normal for one customer can be alarming for another.
Combinations matter: buying less AND paying slower AND a bounced payment is much worse
than any one alone. Customers with very little history get band "not_enough_data".

Return ONLY a JSON object with exactly these keys:
{
 "measures": {"buying": L, "ordering": L, "paying": L, "risk": L},   L = good | slipping | weak | bad | unknown
 "band": "healthy" | "watch" | "at_risk" | "critical" | "not_enough_data",
 "score": integer 0-100 (100 = perfectly healthy),
 "reasons": up to 3 of: stopped_ordering, ordering_less_often, smaller_orders, buying_less,
            paying_slower, overdue, bounced_payment, new_not_reordered, seasonal_dip, steady,
 "factors": up to 5 items {"text": short phrase, "impact": integer -40..+20} (negative pulls the score down),
 "line": one sentence (max 30 words) for the owner: what is happening and why it matters,
 "mr_line": one short sentence (max 16 words) for the sales rep: what to check on the call,
 "story": 2-4 plain sentences: the pattern, the likely cause (say "probably"/"likely" when inferring),
          and a suggested next step,
 "confidence": "high" | "medium" | "low"
}
Rules for the texts: use ONLY numbers that appear in the fact sheet (you may round them,
e.g. 21,800 -> 22k). Never invent amounts, dates or counts. Write "this customer", never a name.
Rupee amounts use the ₹ sign. Plain, calm business English, no exclamation marks."""


class Measures(BaseModel):
    buying: str
    ordering: str
    paying: str
    risk: str

    @field_validator("*")
    @classmethod
    def _level(cls, v):
        v = str(v).lower().strip()
        if v not in LEVELS:
            raise ValueError(f"unknown level {v}")
        return v


class Factor(BaseModel):
    text: str = Field(max_length=120)
    impact: int = Field(ge=-60, le=40)


class Review(BaseModel):
    measures: Measures
    band: str
    score: int = Field(ge=0, le=100)
    reasons: list[str] = Field(default_factory=list, max_length=5)
    factors: list[Factor] = Field(default_factory=list, max_length=8)
    line: str = Field(max_length=400)
    mr_line: str = Field(max_length=250)
    story: str = Field(max_length=1500)
    confidence: str = "medium"

    @field_validator("band")
    @classmethod
    def _band(cls, v):
        v = str(v).lower().strip().replace(" ", "_").replace("-", "_")
        if v not in BANDS:
            raise ValueError(f"unknown band {v}")
        return v

    @field_validator("reasons")
    @classmethod
    def _reasons(cls, v):
        return [r for r in (str(x).lower().strip() for x in v) if r in REASONS][:3]


class ConfigError(Exception):
    """Key missing / rejected: no point trying more customers."""


@dataclass
class Result:
    review: dict
    source: str                 # "ai" or "rules"
    model: str | None = None
    cost_inr: float = 0.0
    text_checked: bool = True   # False: AI texts failed the number check and were replaced
    floored: bool = False       # True: a safety floor raised the band
    notes: list = field(default_factory=list)


# ---------------------------------------------------------------- rule-based review

def _ratio(a, b):
    return (a / b) if a is not None and b else None


def rules_review(f: dict) -> dict:
    """Plain rules on the same facts: the safety net (and the stand-in AI)."""
    o, s, pay, m = f["ordering"], f["order_size"], f["paying"], f["money"]
    usual, recent = f.get("usual_month"), f.get("recent_month")
    factors, reasons = [], []

    if o["order_days_last_12_months"] < 3 and f["months_as_customer"] < 3:
        return {"measures": {"buying": "unknown", "ordering": "unknown", "paying": "unknown", "risk": "unknown"},
                "band": "not_enough_data", "score": 70, "reasons": ["new_not_reordered"] if o["order_days_last_12_months"] < 2 else [],
                "factors": [], "line": "Too little history to judge yet.", "mr_line": "New customer: keep in touch.",
                "story": "This customer has only a short buying history, so there is not enough to compare with yet.",
                "confidence": "low"}

    # Ordering
    since, high, gap = o["days_since_last_order"], (o["usual_gap_days"] or [None, None])[1], o["typical_gap_days"]
    if since is None:
        ordering = "unknown"
    elif gap and since > max(round(high * 1.5), gap + 14, 21):
        ordering = "bad"
        reasons.append("stopped_ordering")
        factors.append({"text": f"No order for {since} days", "impact": -30})
    elif high and since > high:
        ordering = "weak"
        reasons.append("ordering_less_often")
        factors.append({"text": f"{since} days since the last order", "impact": -10})
    elif o["orders_previous_90_days"] and o["orders_last_90_days"] < 0.6 * o["orders_previous_90_days"]:
        ordering = "slipping"
        reasons.append("ordering_less_often")
        factors.append({"text": f"{o['orders_last_90_days']} order days in 90 days, was {o['orders_previous_90_days']}", "impact": -8})
    else:
        ordering = "good"

    # Buying
    r = _ratio(recent, usual)
    if usual is None or usual < 2000 or r is None:
        buying = "unknown"
    elif r < 0.4:
        buying = "bad"
        reasons.append("buying_less")
        factors.append({"text": f"₹{recent:,} a month lately, usually ₹{usual:,}", "impact": -25})
    elif r < 0.6:
        buying = "weak"
        reasons.append("buying_less")
        factors.append({"text": f"₹{recent:,} a month lately, usually ₹{usual:,}", "impact": -15})
    elif r < 0.85:
        buying = "slipping"
        factors.append({"text": f"₹{recent:,} a month lately, usually ₹{usual:,}", "impact": -6})
    else:
        buying = "good"
    size_r = _ratio(s["average_bill_last_3_months"], s["average_bill_previous_9_months"])
    if size_r is not None and size_r < 0.6 and s["bills_last_3_months"] >= 2:
        reasons.append("smaller_orders")
        factors.append({"text": f"Average bill ₹{s['average_bill_last_3_months']:,}, was ₹{s['average_bill_previous_9_months']:,}", "impact": -12})
        if buying in ("good", "slipping"):
            buying = "weak"

    # Paying
    past, recent_pay, before_pay = m["oldest_days_past_credit"], pay["average_days_to_pay_last_4_months"], pay["average_days_to_pay_before_that"]
    if past is not None and past > 60:
        paying = "bad"
        reasons.append("overdue")
        factors.append({"text": f"₹{m['overdue']:,} overdue, {past} days past credit", "impact": -25})
    elif m["overdue"] > 0:
        paying = "weak"
        reasons.append("overdue")
        factors.append({"text": f"₹{m['overdue']:,} overdue", "impact": -12})
    elif recent_pay and before_pay and recent_pay > before_pay * 1.3 and recent_pay - before_pay >= 7:
        paying = "slipping"
        reasons.append("paying_slower")
        factors.append({"text": f"Pays in {recent_pay} days, was {before_pay}", "impact": -10})
    else:
        paying = "good"

    # Risk events
    bounces = pay["bounced_or_reversed_payments_6_months"]
    if bounces >= 2:
        risk = "bad"
        reasons.append("bounced_payment")
        factors.append({"text": f"{bounces} bounced or reversed payments in 6 months", "impact": -20})
    elif bounces == 1:
        risk = "weak"
        reasons.append("bounced_payment")
        factors.append({"text": "1 bounced or reversed payment in 6 months", "impact": -12})
    else:
        risk = "good"

    if f["months_as_customer"] >= 24:
        factors.append({"text": "Customer for 2+ years", "impact": 8})
    levels = [buying, ordering, paying, risk]
    bad, weak = levels.count("bad"), levels.count("weak")
    if bad >= 2 or (ordering == "bad" and (weak or paying == "bad" or risk == "bad")):
        band = "critical"
    elif bad or weak >= 2:
        band = "at_risk"
    elif weak or "slipping" in levels:
        band = "watch"
    else:
        band = "healthy"
    score = max(0, min(100, 100 + sum(x["impact"] for x in factors)))
    if not reasons:
        reasons = ["steady"]
    labels = [REASONS[x].lower() for x in reasons[:3]]
    line = (factors[0]["text"] + "." if factors and band != "healthy" else "Buying and paying as usual.")
    return {"measures": {"buying": buying, "ordering": ordering, "paying": paying, "risk": risk},
            "band": band, "score": score, "reasons": reasons[:3], "factors": factors[:5],
            "line": line, "mr_line": line if len(line) < 90 else (labels[0].capitalize() + "."),
            "story": " ".join(x["text"] + "." for x in factors[:3]) or "Buying and paying as usual.",
            "confidence": "medium"}


# ---------------------------------------------------------------- checks

# Score and band always agree (the band is the decision; the score sits inside its range).
SCORE_RANGE = {"critical": (0, 34), "at_risk": (35, 54), "watch": (55, 74), "healthy": (75, 100), "not_enough_data": (0, 100)}


def align_score(review: dict) -> None:
    low, high = SCORE_RANGE[review["band"]]
    review["score"] = max(low, min(high, int(review["score"])))


def floor_band(review: dict, f: dict) -> bool:
    """Safety floors the AI can't go below. Returns True when it raised the band."""
    m, pay = f["money"], f["paying"]
    need = None
    if (m["oldest_days_past_credit"] or 0) > 60:
        need = "at_risk"
    if pay["bounced_or_reversed_payments_6_months"] >= 2 and m["owed"] > 0:
        need = "at_risk"
    if need and review["band"] not in ("at_risk", "critical"):
        review["band"] = need
        return True
    return False


def _fact_numbers(obj) -> set[float]:
    out = set()
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.add(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            out |= _fact_numbers(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            out |= _fact_numbers(v)
    elif isinstance(obj, str) and re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", obj):
        out |= {float(x) for x in obj.split("-")}
    return out


_NUM = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(k|K|lakh|lakhs|L|l|%)?")


def numbers_ok(texts: list[str], f: dict) -> bool:
    """Every number in the texts must be a fact (or a plain rounding of one)."""
    facts = _fact_numbers(f)
    # Differences and ratios people naturally say ("half", "twice") have no digits;
    # small counts (weeks, months, 1-31) and the facts' own derived values are allowed.
    for text in texts:
        for raw, unit in _NUM.findall(text or ""):
            value = float(raw.replace(",", ""))
            if value <= 31:
                continue
            scale = {"k": 1000, "K": 1000, "lakh": 100000, "lakhs": 100000, "L": 100000, "l": 100000}.get(unit or "", 1)
            if unit == "%":
                if value <= 100:
                    continue
                return False
            target = value * scale
            if not any(abs(target - x) <= max(0.06 * x, 1) for x in facts if x > 0):
                return False
    return True


# ---------------------------------------------------------------- Gemini

@dataclass
class Gemini:
    key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())
    models: list[str] = field(default_factory=lambda: _model_chain())
    price_in: float = field(default_factory=lambda: float(os.getenv("GEMINI_PRICE_IN", "0.75")))
    price_out: float = field(default_factory=lambda: float(os.getenv("GEMINI_PRICE_OUT", "3.75")))
    usd_inr: float = field(default_factory=lambda: float(os.getenv("USD_INR", "86")))
    fake: bool = field(default_factory=lambda: os.getenv("HEALTH_AI_FAKE", "") == "1")
    sleep: callable = time.sleep
    client: httpx.Client | None = None

    @property
    def ready(self) -> bool:
        return self.fake or bool(self.key)

    def _call(self, model: str, facts: dict) -> tuple[dict, float, str]:
        body = {
            "systemInstruction": {"parts": [{"text": INSTRUCTIONS}]},
            "contents": [{"role": "user", "parts": [{"text": json.dumps(facts, ensure_ascii=False)}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }
        client = self.client or httpx.Client(timeout=90)
        try:
            r = client.post(API.format(model=model), headers={"x-goog-api-key": self.key}, json=body)
        finally:
            if self.client is None:
                client.close()
        if r.status_code in (401, 403):
            raise ConfigError(_error_text(r))
        if r.status_code != 200:
            raise _Retry(r.status_code, _error_text(r))
        data = r.json()
        usage = data.get("usageMetadata") or {}
        cost = ((usage.get("promptTokenCount") or 0) * self.price_in
                + ((usage.get("candidatesTokenCount") or 0) + (usage.get("thoughtsTokenCount") or 0)) * self.price_out) / 1e6 * self.usd_inr
        parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        return _json_object(text), cost, data.get("modelVersion") or model

    def review(self, facts: dict) -> Result:
        """Review one fact sheet. Never raises except ConfigError."""
        if self.fake:
            review = rules_review(facts)
            floored = floor_band(review, facts)
            align_score(review)
            return Result(review=review, source="ai", model="stand-in (local)", floored=floored, notes=["stand-in"])
        notes, cost = [], 0.0
        for model in self.models:
            for attempt in range(3):
                try:
                    raw, spent, version = self._call(model, facts)
                    cost += spent
                    review = Review.model_validate(raw).model_dump()
                except ConfigError:
                    raise
                except _Retry as e:
                    notes.append(f"{model}: {e.status}")
                    if e.status in RETRY_STATUS and attempt < 2:
                        self.sleep((2, 6)[attempt])
                        continue
                    break                                  # next model
                except (ValidationError, ValueError, KeyError) as e:
                    notes.append(f"{model}: bad answer")
                    if attempt < 1:
                        continue
                    break
                except httpx.HTTPError as e:
                    notes.append(f"{model}: {type(e).__name__}")
                    if attempt < 2:
                        self.sleep((2, 6)[attempt])
                        continue
                    break
                result = Result(review=review, source="ai", model=version, cost_inr=cost, notes=notes)
                texts = [review["line"], review["mr_line"], review["story"]] + [x["text"] for x in review["factors"]]
                if not numbers_ok(texts, facts):
                    plain = rules_review(facts)
                    review.update({k: plain[k] for k in ("line", "mr_line", "story", "factors")})
                    result.text_checked = False
                result.floored = floor_band(review, facts)
                align_score(review)
                return result
        review = rules_review(facts)
        result = Result(review=review, source="rules", cost_inr=cost, notes=notes + ["all models failed"])
        result.floored = floor_band(review, facts)
        align_score(review)
        return result


class _Retry(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _error_text(r: httpx.Response) -> str:
    try:
        return (r.json().get("error") or {}).get("message") or r.text[:200]
    except Exception:
        return r.text[:200]


def _json_object(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(json)?|```$", "", text, flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("no JSON object")
    return json.loads(text[start:end + 1])


def _model_chain() -> list[str]:
    main = os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite"
    extra = [m.strip() for m in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-3.7-flash,gemini-3.5-flash-lite").split(",") if m.strip()]
    chain = []
    for m in [main, *extra]:
        if m not in chain:
            chain.append(m)
    return chain
