"""In-memory call metrics with payment method tracking."""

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
    # Payment method breakdown
    free_tier: int = 0
    api_key: int = 0
    x402_paid: int = 0
    payment_required: int = 0  # 402s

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
            "free_tier": self.free_tier,
            "api_key": self.api_key,
            "x402_paid": self.x402_paid,
            "payment_required": self.payment_required,
        }


class MetricsCollector:
    def __init__(self):
        self._endpoints: dict[str, EndpointMetrics] = defaultdict(EndpointMetrics)
        self._lock = Lock()
        self._started_at = time.time()
        self._unique_ips: set[str] = set()
        self._status_codes: dict[int, int] = defaultdict(int)

    def record_call(
        self,
        endpoint: str,
        response_ms: float,
        price_usd: float,
        cached: bool = False,
        error: bool = False,
        payer: str = "",
        payment_method: str = "",
        status_code: int = 200,
        client_ip: str = "",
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

            if payment_method == "free-tier":
                m.free_tier += 1
            elif payment_method == "api-key":
                m.api_key += 1
            elif payment_method == "x402":
                m.x402_paid += 1
            elif status_code == 402:
                m.payment_required += 1

            self._status_codes[status_code] += 1
            if client_ip:
                self._unique_ips.add(client_ip)

    def get_metrics(self) -> dict:
        with self._lock:
            totals_free = sum(m.free_tier for m in self._endpoints.values())
            totals_api = sum(m.api_key for m in self._endpoints.values())
            totals_x402 = sum(m.x402_paid for m in self._endpoints.values())
            totals_402 = sum(m.payment_required for m in self._endpoints.values())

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
                        ) if self._endpoints else set()
                    ),
                    "free_tier": totals_free,
                    "api_key": totals_api,
                    "x402_paid": totals_x402,
                    "payment_required_402": totals_402,
                },
                "unique_ips": len(self._unique_ips),
                "status_codes": dict(self._status_codes),
            }


metrics = MetricsCollector()
