# sector_etf_map.py
# Maps sector names (GICS & Yahoo Finance aliases) to representative SPDR sector ETFs.

SECTOR_ETF_MAP = {
    "technology": "XLK",
    "information technology": "XLK",
    "health care": "XLV",
    "healthcare": "XLV",
    "financials": "XLF",
    "financial services": "XLF",
    "consumer discretionary": "XLY",
    "consumer cyclical": "XLY",
    "consumer staples": "XLP",
    "consumer defensive": "XLP",
    "energy": "XLE",
    "industrials": "XLI",
    "materials": "XLB",
    "basic materials": "XLB",
    "utilities": "XLU",
    "real estate": "XLRE",
    "communication services": "XLC",
}


def get_etf_for_sector(sector):
    """Return the SPDR sector ETF ticker for a sector name, or None if unknown."""
    if not sector:
        return None
    return SECTOR_ETF_MAP.get(str(sector).strip().lower())

