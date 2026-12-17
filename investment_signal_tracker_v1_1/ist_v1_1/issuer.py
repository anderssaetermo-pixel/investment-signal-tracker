"""Known shared economic exposures. Avoid fuzzy matches of unrelated issuers."""
GROUPS=(
    ("ODF.OL","ODFB.OL"),
    ("WWI.OL","WWIB.OL"),
    ("CADLR.OL","CDLR.OL"),
    ("QEC.OL","QGAS.OL"),
    ("RIO.L","RIO.AX"),
)
_INDEX={s:group for group in GROUPS for s in group}


def issuer(symbol):
    return _INDEX[symbol][0] if symbol in _INDEX else symbol


def exclusions(symbols):
    return {s for name in symbols for s in _INDEX.get(name,(name,))}
