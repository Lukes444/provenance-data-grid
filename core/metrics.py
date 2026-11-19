"""In-memory call metrics with periodic flush to PostgreSQL."""

import time
from collections import defaultdict
from dataclasses import dataclass, field
from threading import Lock


@dataclass
class EndpointMetrics:
    calls: int = 0
    errors: int = 0
    cache_hits: int = 0
    total_response_ms: float = 0
    revenue_usd: float = 0
    unique_payers: set = field(default_factory=set)

    @property
    def avg_response_ms(self) -> float:
        return self.total_response_ms / self.calls if self.calls else 0

    @property
    def error_rate(self) -> float:
        return self.errors / self.calls if self.calls else 0

    @property
    def cache_rate(self) -> float:
        return self.cache_hits / self.calls if self.calls else 0

    def to_dict(self) -> dict:
        return {
            "calls": self.calls,
            "errors": self.errors,
            "cache_hits": self.cache_hits,
            "avg_response_ms": round(self.avg_response_ms, 1),
            "error_rate": round(self.error_rate, 4),
            "cache_rate": round(self.cache_rate, 4),
            "revenue_usd": round(self.revenue_usd, 6),
            "unique_payers": len(self.unique_payers),
        }


class MetricsCollector:
    def __init__(self):
        self._endpoints: dict[str, EndpointMetrics] = defaultdict(EndpointMetrics)
        self._lock = Lock()
        self._started_at = time.time()

    def record_call(
        self,
        endpoint: str,
        response_ms: float,
        price_usd: float,
        cached: bool = False,
        error: bool = False,
        payer: str = "",
    ):
        with self._lock:
            m = self._endpoints[endpoint]
            m.calls += 1
            m.total_response_ms += response_ms
            m.revenue_usd += price_usd
            if cached:
                m.cache_hits += 1
            if error:
                m.errors += 1
            if payer:
                m.unique_payers.add(payer)

    def get_metrics(self) -> dict:
        with self._lock:
            return {
                "uptime_seconds": round(time.time() - self._started_at),
                "endpoints": {
                    ep: m.to_dict() for ep, m in self._endpoints.items()
                },
                "totals": {
                    "calls": sum(m.calls for m in self._endpoints.values()),
                    "revenue_usd": round(
                        sum(m.revenue_usd for m in self._endpoints.values()), 6
                    ),
                    "unique_payers": len(
                        set().union(
                            *(m.unique_payers for m in self._endpoints.values())
                        )
                    ),
                },
            }


metrics = MetricsCollector()
