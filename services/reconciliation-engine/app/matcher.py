import asyncio
import logging
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal

from shared.models import CanonicalTrade, MatchResult, MatchStatus, TradeSource

from app.rules_engine import RulesEngine

logger = logging.getLogger(__name__)


class TradeMatcher:
    def __init__(self, rules_engine: RulesEngine):
        self.rules_engine = rules_engine
        self._internal_buffer: dict[str, list[CanonicalTrade]] = defaultdict(list)
        self._external_buffer: dict[str, list[CanonicalTrade]] = defaultdict(list)
        self._lock = asyncio.Lock()

    async def add_trade(self, trade: CanonicalTrade):
        async with self._lock:
            if trade.source == TradeSource.INTERNAL:
                self._internal_buffer[trade.settlement_date.isoformat()].append(trade)
            else:
                self._external_buffer[trade.settlement_date.isoformat()].append(trade)

    async def match_pending(self, cutoff_seconds: int = 300) -> list[MatchResult]:
        results = []
        async with self._lock:
            now = datetime.utcnow()
            cutoff = now - timedelta(seconds=cutoff_seconds)

            settlement_dates = set(self._internal_buffer.keys()) | set(self._external_buffer.keys())
            for sd in settlement_dates:
                internals = self._internal_buffer.get(sd, [])
                externals = self._external_buffer.get(sd, [])
                if not internals or not externals:
                    continue

                internals = [t for t in internals if t.ingested_at <= cutoff]
                externals = [t for t in externals if t.ingested_at <= cutoff]

                new_results = self._match_batch(internals, externals)
                results.extend(new_results)

                processed_ids = set()
                for r in new_results:
                    processed_ids.add(r.internal_trade_id)
                    processed_ids.add(r.external_trade_id)

                self._internal_buffer[sd] = [t for t in internals if t.trade_id not in processed_ids]
                self._external_buffer[sd] = [t for t in externals if t.trade_id not in processed_ids]

        return results

    def _match_batch(
        self, internals: list[CanonicalTrade], externals: list[CanonicalTrade]
    ) -> list[MatchResult]:
        results = []
        external_by_id = {t.trade_id: t for t in externals}
        used_external = set()

        for internal in internals:
            matched = False

            if internal.trade_id in external_by_id and internal.trade_id not in used_external:
                external = external_by_id[internal.trade_id]
                ok, match_type, score = self.rules_engine.match(internal, external)
                if ok:
                    results.append(MatchResult(
                        internal_trade_id=internal.trade_id,
                        external_trade_id=external.trade_id,
                        status=MatchStatus.MATCHED,
                        match_type=match_type,
                        match_score=score,
                    ))
                    used_external.add(external.trade_id)
                    matched = True
                    continue

            for ext_id, external in external_by_id.items():
                if ext_id in used_external:
                    continue
                ok, match_type, score = self.rules_engine.match(internal, external)
                if ok:
                    results.append(MatchResult(
                        internal_trade_id=internal.trade_id,
                        external_trade_id=external.trade_id,
                        status=MatchStatus.MATCHED,
                        match_type=match_type,
                        match_score=score,
                    ))
                    used_external.add(ext_id)
                    matched = True
                    break

            if not matched:
                results.append(MatchResult(
                    internal_trade_id=internal.trade_id,
                    external_trade_id="",
                    status=MatchStatus.UNMATCHED,
                    match_type="no_match",
                    match_score=0.0,
                ))

        for ext_id, external in external_by_id.items():
            if ext_id not in used_external:
                results.append(MatchResult(
                    internal_trade_id="",
                    external_trade_id=ext_id,
                    status=MatchStatus.UNMATCHED,
                    match_type="no_match",
                    match_score=0.0,
                ))

        return results
