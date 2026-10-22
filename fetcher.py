import json
import logging
import urllib.request
import urllib.error
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

def fetch_fx_market() -> Optional[float]:
    """
    Fetches real-time intraday FX market rate (COP=X) from Yahoo Finance.
    Returns float rate (e.g. 3184.48) or None if request failed.
    """
    url = "https://query1.finance.yahoo.com/v8/finance/chart/COP=X?interval=1m&range=1d"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            if response.status == 200:
                data = json.loads(response.read().decode("utf-8"))
                result = data.get("chart", {}).get("result", [])
                if result:
                    meta = result[0].get("meta", {})
                    price = meta.get("regularMarketPrice")
                    if price:
                        return float(price)
    except Exception as e:
        logger.warning(f"Failed to fetch live FX rate from Yahoo Finance: {e}")
    return None

def fetch_spot_rate() -> Optional[float]:
    """
    Fetches the interbank spot exchange rate for USD to COP from open.er-api.com.
    Returns float rate (e.g. 3173.54) or None if request failed.
    """
    url = "https://open.er-api.com/v6/latest/USD"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            if response.status == 200:
                data = json.loads(response.read().decode("utf-8"))
                rate = data.get("rates", {}).get("COP")
                if rate:
                    return float(rate)
    except Exception as e:
        logger.warning(f"Failed to fetch spot rate from open.er-api.com: {e}")
    return None

def fetch_official_trm() -> Optional[Dict[str, Any]]:
    """
    Fetches official TRM (Tasa Representativa del Mercado) from Datos Abiertos Colombia (Superfinanciera).
    Returns dict with trm and valid_to, or None.
    """
    url = "https://www.datos.gov.co/resource/32sa-8pi3.json?$limit=1&$order=vigenciahasta%20DESC"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            if response.status == 200:
                data = json.loads(response.read().decode("utf-8"))
                if data and len(data) > 0:
                    item = data[0]
                    return {
                        "trm": float(item["valor"]),
                        "valid_to": item.get("vigenciahasta", "")[:10]
                    }
    except Exception as e:
        logger.warning(f"Failed to fetch official TRM from datos.gov.co: {e}")
    return None

def get_current_rates() -> Dict[str, Any]:
    """
    Retrieves all 3 indices:
    1. FX Market (Yahoo Finance) - Primary
    2. Spot Rate (Open ER-API) - Interbank benchmark
    3. Official TRM (Datos Abiertos Colombia) - Legal / daily reference

    Primary rate priority: FX Market -> Spot Rate -> Official TRM
    """
    fx = fetch_fx_market()
    spot = fetch_spot_rate()
    official = fetch_official_trm()

    if fx is not None:
        primary_rate = fx
        source = "FX Market (Yahoo Finance)"
    elif spot is not None:
        primary_rate = spot
        source = "Spot (open.er-api.com)"
    elif official is not None:
        primary_rate = official["trm"]
        source = "Official TRM (datos.gov.co)"
    else:
        primary_rate = None
        source = "unavailable"

    return {
        "rate": primary_rate,
        "fx_market": fx,
        "spot": spot,
        "official_trm": official["trm"] if official else None,
        "official_date": official["valid_to"] if official else None,
        "source": source
    }
