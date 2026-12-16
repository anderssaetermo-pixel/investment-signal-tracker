"""Curated starter universe. This is not an exhaustive global market scan."""

UNIVERSE = {
    "USA": {
        "AAPL": "Apple", "MSFT": "Microsoft", "NVDA": "Nvidia", "AMZN": "Amazon",
        "GOOGL": "Alphabet", "META": "Meta", "AVGO": "Broadcom", "JPM": "JPMorgan",
        "LLY": "Eli Lilly", "XOM": "Exxon Mobil", "CAT": "Caterpillar", "COST": "Costco",
        "TSLA": "Tesla", "AMD": "AMD", "UNH": "UnitedHealth",
    },
    "Europa": {
        "ASML.AS": "ASML", "SAP.DE": "SAP", "NOVO-B.CO": "Novo Nordisk",
        "NESN.SW": "Nestlé", "MC.PA": "LVMH", "SHEL.L": "Shell",
        "AZN.L": "AstraZeneca", "NDA-FI.HE": "Nordea", "EQNR.OL": "Equinor",
        "DNB.OL": "DNB", "VOLV-B.ST": "Volvo", "SU.PA": "Schneider Electric",
    },
    "Asia": {
        "7203.T": "Toyota", "6758.T": "Sony", "9988.HK": "Alibaba",
        "0700.HK": "Tencent", "005930.KS": "Samsung Electronics", "000660.KS": "SK Hynix",
        "RELIANCE.NS": "Reliance Industries", "TCS.NS": "Tata Consultancy Services",
    },
    "Råvarer (futuresindikatorer)": {
        "GC=F": "Gull", "SI=F": "Sølv", "HG=F": "Kobber", "CL=F": "WTI-olje",
        "BZ=F": "Brent-olje", "NG=F": "Naturgass", "ZC=F": "Mais", "ZW=F": "Hvete",
        "KC=F": "Kaffe",
    },
}


def all_symbols():
    return {symbol.strip(): name for group in UNIVERSE.values() for symbol, name in group.items()}
