"""Indirect macro-event hypotheses. No calibrated trade probabilities."""
import re
from event_engine import folded

# Direct producer exposure only; integrated/refining/shipping effects are ambiguous.
EXPOSURES = dict.fromkeys(("EQNR.OL","AKRBP.OL","VAR.OL","BNOR.OL","DNO.OL",
                          "XOM","CVX","COP","EOG","TTE.PA","ENI.MI","SHEL.L","BP.L","WDS.AX",
                          "BZ=F","CL=F","USO"),1)

def classify_hormuz(title):
    t = folded(title)
    if "hormuz" not in t or "?" in t:
        return None
    if re.search(r"\b(may|might|could|would|if|threat\w*|fear\w*|risk\w*|reportedly|denies|avoids|no|not|never|avviser|unngår|kan|truer|frykt\w*|ikke|dersom|mulig)\b", t):
        return None
    closed = bool(re.search(r"\b(closed|closes|closure|shut|blocks|blocked|blockade|stengt|stenger|blokker\w*)\b", t))
    opened = bool(re.search(r"\b(reopen\w*|opens|opened|lift\w*|gjenåpn\w*|åpnet|åpner)\b", t))
    if closed and re.search(r"\b(lift\w*|ends?|ending|over|oppheve\w*)\b",t):
        return None
    if closed == opened:
        return None
    return 1 if closed else -1
