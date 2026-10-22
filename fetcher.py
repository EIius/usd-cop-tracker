import json
import logging
import urllib.request
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"


def _fetch_json(url: str, label: str) -> Optional[Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            if response.status == 200:
                return json.loads(response.read().decode("utf-8"))
    except Exception as e:
        logger.warning(f"Failed to fetch {label}: {e}")
    return None


def fetch_fx_market() -> Optional[float]:
    """Real-time intraday FX market rate (COP=X) from Yahoo Finance."""
    data = _fetch_json(
        "https://query1.finance.yahoo.com/v8/finance/chart/COP=X?interval=1m&range=1d",
        "live FX rate from Yahoo Finance",
    )
    result = (data or {}).get("chart", {}).get("result", [])
    price = result[0].get("meta", {}).get("regularMarketPrice") if result else None
    return float(price) if price else None


def fetch_spot_rate() -> Optional[float]:
    """Interbank spot rate for USD to COP from open.er-api.com."""
    data = _fetch_json("https://open.er-api.com/v6/latest/USD", "spot rate from open.er-api.com")
    rate = (data or {}).get("rates", {}).get("COP")
    return float(rate) if rate else None


def fetch_official_trm() -> Optional[Dict[str, Any]]:
    """Official TRM from Datos Abiertos Colombia (Superfinanciera)."""
    data = _fetch_json(
        "https://www.datos.gov.co/resource/32sa-8pi3.json?$limit=1&$order=vigenciahasta%20DESC",
        "official TRM from datos.gov.co",
    )
    if data and len(data) > 0:
        item = data[0]
        return {"trm": float(item["valor"]), "valid_to": item.get("vigenciahasta", "")[:10]}
    return None


def get_current_rates() -> Dict[str, Any]:
    """Retrieve all 3 indices. Primary priority: FX Market -> Spot -> Official TRM."""
    fx = fetch_fx_market()
    spot = fetch_spot_rate()
    official = fetch_official_trm()

    if fx is not None:
        primary_rate, source = fx, "FX Market (Yahoo Finance)"
    elif spot is not None:
        primary_rate, source = spot, "Spot (open.er-api.com)"
    elif official is not None:
        primary_rate, source = official["trm"], "Official TRM (datos.gov.co)"
    else:
        primary_rate, source = None, "unavailable"

    return {
        "rate": primary_rate,
        "fx_market": fx,
        "spot": spot,
        "official_trm": official["trm"] if official else None,
        "official_date": official["valid_to"] if official else None,
        "source": source,
    }
