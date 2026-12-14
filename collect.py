"""Collect the cheapest fare (Google Flights + Ryanair) for each route in routes.json -> prices.json."""
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from fast_flights import FlightQuery, Passengers, create_query, get_flights

ROOT = Path(__file__).parent
cfg = json.loads((ROOT / "routes.json").read_text(encoding="utf-8"))
cur = cfg.get("currency", "EUR")
ALLOWED = [a.lower() for a in cfg.get("airlines", [])]  # empty = any airline
old = {}
try:
    old = {r["id"]: r for r in json.loads((ROOT / "prices.json").read_text(encoding="utf-8")).get("routes", [])}
except Exception:
    pass


def rid(r):
    return "-".join([r["from"], r["to"], r["date"], r.get("return", "")]).strip("-")


def link(r):
    q = f"Flights from {r['from']} to {r['to']} on {r['date']}"
    q += f" through {r['return']}" if r.get("return") else " one way"
    return "https://www.google.com/travel/flights?q=" + q.replace(" ", "%20") + f"&curr={cur}"


CODES = {"wizz air": "W6", "ryanair": "FR"}
AIR = [CODES[a] for a in ALLOWED if a in CODES]  # asked of Google itself, so its hidden cheap fares show up


def allowed(names):
    return not ALLOWED or all(any(a in n.lower() for a in ALLOWED) for n in names)


def google(r):
    legs = [FlightQuery(date=r["date"], from_airport=r["from"], to_airport=r["to"], airlines=AIR or None)]
    trip = "one-way"
    if r.get("return"):
        legs.append(FlightQuery(date=r["return"], from_airport=r["to"], to_airport=r["from"], airlines=AIR or None))
        trip = "round-trip"
    q = create_query(flights=legs, trip=trip, seat="economy", passengers=Passengers(adults=1), currency=cur, language="en-US")
    res = None
    for attempt in range(3):  # Google sometimes answers "not found" by mistake
        try:
            res = get_flights(q)
            break
        except Exception as e:
            if attempt == 2:
                if type(e).__name__ == "FlightsNotFound":
                    return None
                raise
            time.sleep(4)
    found = [f for f in res if allowed(f.airlines)]
    if not found:
        return None
    best = min(found, key=lambda f: f.price)
    first = best.flights[0]
    d, t = first.departure.date, first.departure.time
    return {
        "price": best.price,
        "airline": ", ".join(best.airlines)[:40],
        "stops": len(best.flights) - 1,
        "dep": "%04d-%02d-%02d %02d:%02d" % (d[0], d[1], d[2], t[0], t[1] if len(t) > 1 else 0),
    }


def ryanair(r):
    """Ryanair is not on Google Flights, so ask its public fare finder."""
    if ALLOWED and not any("ryanair" in a for a in ALLOWED):
        return None
    p = {"departureAirportIataCode": r["from"], "arrivalAirportIataCode": r["to"], "currency": cur,
         "outboundDepartureDateFrom": r["date"], "outboundDepartureDateTo": r["date"]}
    if r.get("return"):
        kind = "roundTripFares"
        p.update({"inboundDepartureDateFrom": r["return"], "inboundDepartureDateTo": r["return"]})
    else:
        kind = "oneWayFares"
    url = "https://services-api.ryanair.com/farfnd/v4/%s?%s" % (kind, urllib.parse.urlencode(p))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    fares = json.load(urllib.request.urlopen(req, timeout=25)).get("fares", [])
    if not fares:
        return None
    f = min(fares, key=lambda x: (x.get("summary") or {}).get("price", {}).get("value", 1e9) if r.get("return") else x["outbound"]["price"]["value"])
    price = f["summary"]["price"]["value"] if r.get("return") else f["outbound"]["price"]["value"]
    page = "https://www.ryanair.com/gb/en/trip/flights/select?adults=1&teens=0&children=0&infants=0&originIata=%s&destinationIata=%s&dateOut=%s&isReturn=%s" % (
        r["from"], r["to"], r["date"], "true" if r.get("return") else "false")
    if r.get("return"):
        page += "&dateIn=" + r["return"]
    return {"price": round(price), "airline": "Ryanair", "stops": 0, "dep": f["outbound"]["departureDate"].replace("T", " ")[:16], "link": page}


def cheapest(r):
    got, err = [], None
    for fn in (google, ryanair):
        try:
            x = fn(r)
            if x:
                got.append(x)
        except Exception as e:
            err = e
            print("source", fn.__name__, "failed", type(e).__name__, str(e)[:100], file=sys.stderr)
    if got:
        return min(got, key=lambda x: x["price"])
    if err:
        raise err
    return {"price": None, "airline": "", "stops": 0, "dep": ""}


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
