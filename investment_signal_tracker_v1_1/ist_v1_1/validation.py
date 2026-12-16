"""Out-of-sample paired losses. No tuning on the evaluation window."""
from math import erfc, sqrt
import numpy as np
import pandas as pd


def diagnostics(pred, actual, base, horizon, dates):
    p, y, b = map(np.asarray, (pred, actual, base))
    gain = (b-y)**2 - (p-y)**2
    n = len(gain)
    block = max(21, 2*horizon)
    # Circular blocks preserve adjacent outcomes. Fix the seed for reproducible reports.
    rng = np.random.default_rng(440)
    lengths = np.minimum(block, n-np.arange(0, n, block))
    starts = rng.integers(0, n, (2000, len(lengths)))
    cs = np.r_[0., np.tile(gain, 2).cumsum()]
    samples = (cs[starts+lengths] - cs[starts]).sum(axis=1)/n
    lo, hi = np.quantile(samples, [.025, .975])
    se = samples.std(ddof=1)
    # Approximate one-sided normal test, not an exact finite-sample p-value.
    tail = .5*erfc(gain.mean()/(sqrt(2)*se)) if se > 1e-12 else 1.
    clipped = p.clip(1e-12, 1-1e-12)
    losses = pd.DataFrame({'Dato':dates, 'P':p, 'Utfall':y, 'Basis':b, 'Brier-gevinst':gain})
    return dict(skill=float(gain.mean()/np.mean((b-y)**2)), interval=(float(lo),float(hi)),
                blocks=n//block, block=block, tail=tail,
                stable=all(x.mean()>0 for x in np.array_split(gain, 2)),
                nonoverlap=float(gain[::horizon].mean()), count_nonoverlap=len(gain[::horizon]),
                logloss=float(-np.mean(y*np.log(clipped)+(1-y)*np.log1p(-clipped))),
                bias=float((p-y).mean()), observations=losses)


def passes(model, family):
    """Conservative exploratory gate. Family covers all tickers x horizons in this scan."""
    return (model['better'] and model['blocks'] >= 12 and model['stable']
            and model['interval'][0] > 0 and model['nonoverlap'] > 0
            and model['tail'] <= .05/max(1, family))
