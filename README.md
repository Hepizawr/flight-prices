# flight-prices

Every 6 hours GitHub Actions runs `collect.py`, which asks Google Flights (via the `fast-flights` library) for the cheapest fare of each route in `routes.json` and writes `prices.json`. The Android widget reads `prices.json`.

Add a route by editing `routes.json` (on github.com or in the GitHub app):

    { "from": "TIA", "to": "VIE", "date": "2027-01-20" }
    { "from": "TIA", "to": "WAW", "date": "2027-01-20", "return": "2027-01-27" }

Codes are IATA airport codes, dates are YYYY-MM-DD, at most 12 routes. A push to `routes.json` refreshes prices right away. Past dates return nothing.
