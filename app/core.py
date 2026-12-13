"""Deterministic math for the Karigar Ledger.

This is the ONLY place where gold weights, wastage, balances, trust scores and
payment amounts are computed. Agents never do arithmetic; they call tools that
end up here. Everything uses Decimal so 30.000 - 28.765 is exactly 1.235.
"""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from urllib.parse import quote

MG = Decimal("0.001")
PAISA = Decimal("0.01")
DEFAULT_TOLERANCE_G = "0.020"
MAX_TOLERANCE_G = Decimal("0.500")  # an order may agree a tolerance up to 500 mg


class LedgerInputError(ValueError):
    """Bad input. The message is safe to show to a user."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def parse_decimal(name: str, value, *, max_decimals: int, minimum: Decimal | None = Decimal(0),
                  maximum: Decimal | None = None) -> Decimal:
    """Parse a number given as a string (preferred) or number. Never rounds silently."""
    if value is None or (isinstance(value, str) and not value.strip()):
        raise LedgerInputError("missing_value", f"{name} is missing.")
    if isinstance(value, float):
        value = repr(value)  # keep the digits the caller wrote, avoid binary noise
    try:
        d = Decimal(str(value).strip())
    except InvalidOperation:
        raise LedgerInputError("not_a_number", f"{name} is not a number: {value!r}.") from None
    if not d.is_finite():
        raise LedgerInputError("not_a_number", f"{name} is not a finite number.")
    if d.as_tuple().exponent < -max_decimals:
        raise LedgerInputError(
            "too_many_decimals",
            f"{name} has more than {max_decimals} decimal places ({value}). It will not be rounded; please confirm the exact value.",
        )
    if minimum is not None and d < minimum:
        raise LedgerInputError("out_of_range", f"{name} must be at least {minimum}.")
    if maximum is not None and d > maximum:
        raise LedgerInputError("out_of_range", f"{name} must be at most {maximum}.")
    return d


def parse_weight(name: str, value) -> Decimal:
    return parse_decimal(name, value, max_decimals=3, maximum=Decimal("100000"))


def parse_pct(name: str, value) -> Decimal:
    if isinstance(value, str) and value.strip().endswith("%"):  # agents often send "4%"
        value = value.strip()[:-1]
    return parse_decimal(name, value, max_decimals=3, maximum=Decimal("100"))


def g3(d: Decimal) -> str:
    """Grams to 3 decimals, as a string (30 -> '30.000')."""
    return str(d.quantize(MG, rounding=ROUND_HALF_UP))


def to_mg(d: Decimal) -> int:
    return int((d.quantize(MG, rounding=ROUND_HALF_UP) * 1000).to_integral_value())


def calculate_balance(issued_g, returned_g, agreed_wastage_pct, tolerance_g=DEFAULT_TOLERANCE_G) -> dict:
    """Compare the gold returned with the gold expected back after agreed wastage.

    allowed_wastage = issued x pct / 100   (rounded half-up to 1 mg)
    expected_return = issued - allowed_wastage
    balance         = returned - expected_return   (negative = deficit, positive = surplus)
    |balance| <= tolerance -> WITHIN_TOLERANCE
    """
    issued = parse_weight("issued_g", issued_g)
    returned = parse_weight("returned_g", returned_g)
    pct = parse_pct("agreed_wastage_pct", agreed_wastage_pct)
    tol = parse_weight("tolerance_g", tolerance_g)
    if issued == 0:
        raise LedgerInputError("out_of_range", "issued_g must be greater than 0.")

    allowed = (issued * pct / Decimal(100)).quantize(MG, rounding=ROUND_HALF_UP)
    expected = issued - allowed
    signed = returned - expected
    magnitude = abs(signed)
    if magnitude <= tol:
        status = "WITHIN_TOLERANCE"
    elif signed < 0:
        status = "DEFICIT"
    else:
        status = "SURPLUS"

    sign = "+" if signed >= 0 else "-"
    formula = (
        f"allowed wastage = {g3(issued)} x {pct}% = {g3(allowed)} g; "
        f"expected return = {g3(issued)} - {g3(allowed)} = {g3(expected)} g; "
        f"balance = {g3(returned)} - {g3(expected)} = {sign}{g3(magnitude)} g"
    )
    return {
        "issued_g": g3(issued),
        "returned_g": g3(returned),
        "agreed_wastage_pct": str(pct),
        "allowed_wastage_g": g3(allowed),
        "expected_return_g": g3(expected),
        "balance_g": g3(magnitude),
        "balance_mg": to_mg(magnitude),
        "balance_signed_g": f"{sign}{g3(magnitude)}",
        "tolerance_g": g3(tol),
        "status": status,
        "formula": formula,
    }


def trust_score(late: int, disputes_lost: int, deficits_over_tolerance: int, completed: int) -> dict:
    raw = 100 - late * 5 - disputes_lost * 10 - deficits_over_tolerance * 3 + min(completed, 20)
    score = max(0, min(100, raw))
    return {
        "trust_score": score,
        "components": {
            "late": late,
            "disputes_lost": disputes_lost,
            "deficits_over_tolerance": deficits_over_tolerance,
            "completed": completed,
        },
        "formula": (
            f"100 - ({late} x 5) - ({disputes_lost} x 10) - ({deficits_over_tolerance} x 3) "
            f"+ min({completed}, 20) = {raw}, capped 0-100 = {score}"
        ),
    }


UPI_ID_RE = re.compile(r"^[A-Za-z0-9.\-_]{2,256}@[A-Za-z][A-Za-z0-9]{1,63}$")


def parse_inr(name: str, value) -> Decimal:
    amt = parse_decimal(name, value, max_decimals=2, maximum=Decimal("10000000"))
    if amt <= 0:
        raise LedgerInputError("out_of_range", f"{name} must be greater than 0.")
    return amt


def upi_link(upi_id: str, payee_name: str, amount_inr, order_id: str) -> dict:
    if not upi_id or not UPI_ID_RE.match(upi_id):
        raise LedgerInputError("bad_upi_id", "The payee UPI ID is missing or not valid.")
    amt = parse_inr("amount_inr", amount_inr).quantize(PAISA)
    note = f"Majdoori order {order_id}"
    link = (
        f"upi://pay?pa={quote(upi_id, safe='@.-_')}&pn={quote(payee_name)}"
        f"&am={amt}&cu=INR&tn={quote(note)}"
    )
    return {"upi_link": link, "amount_inr": str(amt), "payee_upi_id": upi_id, "note": note}
