"""Outside-caller funnel from the call logs (data/call_logs/calls-*.jsonl).

Leaves out our own health monitor: records marked internal=true (from Dec 28,
2026), and before that the monitor's signature (python-httpx client, hashed IP
8511f262c68f79a7, which is 127.0.0.1 under the default salt, on the 7 monitor paths).

Usage (on OVH): .venv/bin/python scripts/funnel_report.py [days]
"""

import collections
import json
import sys
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent.parent / "data" / "call_logs"
MONITOR_IP = "8511f262c68f79a7"
MONITOR_PATHS = {"/price/crypto/btc", "/price/stock/AAPL", "/weather/42.36,-71.06", "/web/extract",
                 "/entity/search", "/sanctions/screen", "/market/search"}


def is_monitor(d: dict) -> bool:
    if d.get("internal"):
        return True
    return (d.get("ip") == MONITOR_IP and d.get("ua", "").startswith("python-httpx")
            and d.get("path") in MONITOR_PATHS)


def main(days: int) -> None:
    files = sorted(LOG_DIR.glob("calls-*.jsonl"))[-days:]
    print(f"{'day':<11}{'all':>7}{'ours':>7}{'outside':>8}{'callers':>8}{'402':>7}{'trials':>7}"
          f"{'keyed':>6}{'x402':>5}{'4xx_tpl':>8}")
    tot = collections.Counter()
    for f in files:
        c = collections.Counter()
        callers, keyed_callers = set(), set()
        for line in f.open():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            c["all"] += 1
            if is_monitor(d):
                c["ours"] += 1
                continue
            c["outside"] += 1
            callers.add(d.get("ip"))
            c["402"] += d.get("status") == 402
            c["trials"] += bool(d.get("trial_issued"))
            if d.get("key"):
                c["keyed"] += 1
                keyed_callers.add(d.get("ip"))
            c["x402"] += bool(d.get("x402")) and d.get("status") == 200
            c["tpl"] += d.get("status") == 400 and (":" in d.get("path", "") or "{" in d.get("path", ""))
        c["callers"] = len(callers)
        tot.update(c)
        print(f"{f.stem[6:]:<11}{c['all']:>7}{c['ours']:>7}{c['outside']:>8}{c['callers']:>8}{c['402']:>7}"
              f"{c['trials']:>7}{c['keyed']:>6}{c['x402']:>5}{c['tpl']:>8}")
    print(f"{'total':<11}{tot['all']:>7}{tot['ours']:>7}{tot['outside']:>8}{'':>8}{tot['402']:>7}"
          f"{tot['trials']:>7}{tot['keyed']:>6}{tot['x402']:>5}{tot['tpl']:>8}")
    print("callers = distinct hashed IPs per day; keyed = calls with an API key; "
          "x402 = paid on-chain calls served; 4xx_tpl = 400s on literal template paths (indexers).")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 14)
