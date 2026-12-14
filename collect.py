"""Collect the cheapest Google Flights fare for each route in routes.json -> prices.json."""
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from fast_flights import FlightQuery, Passengers, create_query, get_flights

ROOT = Path(__file__).parent
cfg = json.loads((ROOT / "routes.json").read_text(encoding="utf-8"))
cur = cfg.get("currency", "EUR")
old = {}
try:
    old = {r["id"]: r for r in json.loads((ROOT / "prices.json").read_text(encoding="utf-8")).get("routes", [])}
except Exception:
    pass


def rid(r):
    return "-".join([r["from"], r["to"], r["date"], r.get("return", "")]).strip("-")


def link(r):
    q = f"Flights from {r['from']} to {r['to']} on {r['date']}"
    if r.get("return"):
        q += f" through {r['return']}"
    return "https://www.google.com/travel/flights?q=" + q.replace(" ", "%20") + f"&curr={cur}"


def cheapest(r):
    legs = [FlightQuery(date=r["date"], from_airport=r["from"], to_airport=r["to"])]
    trip = "one-way"
    if r.get("return"):
        legs.append(FlightQuery(date=r["return"], from_airport=r["to"], to_airport=r["from"]))
        trip = "round-trip"
    q = create_query(flights=legs, trip=trip, seat="economy", passengers=Passengers(adults=1), currency=cur, language="en-US")
    best = min(get_flights(q), key=lambda f: f.price)
    first, last = best.flights[0], best.flights[-1]
    d, t = first.departure.date, first.departure.time
    return {
        "price": best.price,
        "airline": ", ".join(best.airlines)[:40],
        "stops": len(best.flights) - 1,
        "dep": "%04d-%02d-%02d %02d:%02d" % (d[0], d[1], d[2], t[0], t[1] if len(t) > 1 else 0),
    }


out, failed, errs = [], 0, []
for r in cfg["routes"][:12]:
    item = {"id": rid(r), "from": r["from"], "to": r["to"], "date": r["date"], "ret": r.get("return", ""), "link": link(r)}
    try:
        for attempt in range(3):
            try:
                item.update(cheapest(r))
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(5 * (attempt + 1))
        item["ok"] = True
    except Exception as e:  # keep the last good price, mark it stale
        failed += 1
        errs.append(item["id"] + ": " + type(e).__name__ + " " + str(e)[:160])
        print("failed", item["id"], type(e).__name__, file=sys.stderr)
        item.update({k: old[item["id"]][k] for k in ("price", "airline", "stops", "dep") if item["id"] in old and k in old[item["id"]]})
        item["ok"] = False
    out.append(item)
    time.sleep(3)

(ROOT / "prices.json").write_text(
    json.dumps({"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "cur": cur, "routes": out, "errors": errs}, ensure_ascii=False, indent=1) + "\n",
    encoding="utf-8",
)
print("done, failed:", failed)
sys.exit(0)
# trigger run
