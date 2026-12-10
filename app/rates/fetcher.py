import json
import logging
import time
import urllib.request
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
_SPOT_CACHE_SECONDS = 60 * 60
_TRM_CACHE_SECONDS = 12 * 60 * 60
_spot_cache: Optional[float] = None
_spot_cache_time: Optional[float] = None
_trm_cache: Optional[Dict[str, Any]] = None
_trm_cache_time: Optional[float] = None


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
    global _spot_cache, _spot_cache_time
    now = time.monotonic()
    if _spot_cache_time is not None and now - _spot_cache_time < _SPOT_CACHE_SECONDS:
        return _spot_cache

    _spot_cache_time = now
    data = _fetch_json("https://open.er-api.com/v6/latest/USD", "spot rate from open.er-api.com")
    rate = (data or {}).get("rates", {}).get("COP")
    if rate:
        _spot_cache = float(rate)
    return _spot_cache


def fetch_official_trm() -> Optional[Dict[str, Any]]:
    """Official TRM from Datos Abiertos Colombia (Superfinanciera)."""
    global _trm_cache, _trm_cache_time
    now = time.monotonic()
    if _trm_cache_time is not None and now - _trm_cache_time < _TRM_CACHE_SECONDS:
        return dict(_trm_cache) if _trm_cache else None

    _trm_cache_time = now
    data = _fetch_json(
        "https://www.datos.gov.co/resource/32sa-8pi3.json?$limit=1&$order=vigenciahasta%20DESC",
        "official TRM from datos.gov.co",
    )
    if data and len(data) > 0:
        item = data[0]
        _trm_cache = {"trm": float(item["valor"]), "valid_to": item.get("vigenciahasta", "")[:10]}
    return dict(_trm_cache) if _trm_cache else None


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
