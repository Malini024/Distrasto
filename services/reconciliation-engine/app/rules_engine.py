from decimal import Decimal
from datetime import date, timedelta
from typing import Optional

from shared.models import CanonicalTrade, MatchingRule


class RulesEngine:
    def __init__(self, rules: Optional[list[MatchingRule]] = None):
        self._rules = rules or []
        self._default_rule = MatchingRule(
            rule_id="default",
            match_key="trade_id",
            fallback_keys=["symbol", "quantity", "price", "settlement_date"],
            price_tolerance_pct=0.01,
            quantity_tolerance=0,
            date_tolerance_days=0,
        )

    def load_rules(self, rules: list[dict]):
        self._rules = [MatchingRule(**r) for r in rules]

    def get_rule_for(self, internal: CanonicalTrade, external: CanonicalTrade) -> MatchingRule:
        for rule in self._rules:
            if not rule.enabled:
                continue
            if rule.counterparty and rule.counterparty != internal.counterparty:
                continue
            if rule.source and rule.source != external.source.value:
                continue
            return rule
        return self._default_rule

    def match(self, internal: CanonicalTrade, external: CanonicalTrade) -> tuple[bool, str, float]:
        rule = self.get_rule_for(internal, external)

        if rule.match_key == "trade_id":
            if internal.trade_id == external.trade_id:
                return True, "exact_trade_id", 1.0

        n_components = 4
        score = 0.0
        weight = 1.0 / n_components

        if internal.symbol == external.symbol:
            score += weight
        else:
            return False, "symbol_mismatch", 0.0

        qty_diff = abs(internal.quantity - external.quantity)
        if qty_diff <= rule.quantity_tolerance:
            score += weight
        elif qty_diff / max(internal.quantity, Decimal("0.000001")) <= Decimal("0.01"):
            score += weight * 0.8
        else:
            return False, "quantity_mismatch", 0.0

        price_diff = abs(internal.price - external.price)
        max_price = max(internal.price, external.price, Decimal("0.000001"))
        price_diff_pct = float(price_diff / max_price) * 100
        if price_diff_pct <= rule.price_tolerance_pct:
            score += weight
        else:
            return False, "price_mismatch", 0.0

        sd_internal = internal.settlement_date
        sd_external = external.settlement_date
        if rule.date_tolerance_days > 0:
            if abs((sd_internal - sd_external).days) <= rule.date_tolerance_days:
                score += weight
        elif sd_internal == sd_external:
            score += weight
        else:
            return False, "settlement_date_mismatch", 0.0

        return True, "tolerance_fallback", round(score, 4)
