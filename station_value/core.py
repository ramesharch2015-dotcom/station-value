# Station Value - QGIS plugin. GPL-2.0-or-later, see LICENSE.
"""Core statistics, free of QGIS so they can be tested on their own.

Model (within-station, fixed effects):
    log(price_ij) = a_j + b * minutes_ij + c' * controls_ij + e_ij
for point i at station j. Each point is compared only with points at the same station,
so differences between stations (city centre vs suburb) do not enter b.
Change per 5 minutes = exp(5 b) - 1.
Uncertainty: bootstrap that resamples whole stations (points at one station are not independent).
"""
import math
import numpy as np


def _demean(groups, *arrays):
    """Subtract the group mean from each array (within transformation)."""
    _, inv = np.unique(groups, return_inverse=True)
    counts = np.bincount(inv).astype(float)
    out = []
    for a in arrays:
        a = np.asarray(a, dtype=float)
        if a.ndim == 1:
            m = np.bincount(inv, weights=a) / counts
            out.append(a - m[inv])
        else:
            cols = [a[:, k] - (np.bincount(inv, weights=a[:, k]) / counts)[inv] for k in range(a.shape[1])]
            out.append(np.column_stack(cols) if cols else a)
    return out


def usable(station, minutes, price, max_minutes, min_points):
    """Mask of points that enter the model: valid values, within the walk limit,
    at stations with at least min_points points and some spread in minutes."""
    station = np.asarray(station, dtype=object)
    minutes = np.asarray(minutes, dtype=float)
    price = np.asarray(price, dtype=float)
    ok = np.isfinite(minutes) & np.isfinite(price) & (price > 0) & (minutes >= 0) & (minutes <= max_minutes)
    ok &= np.array([s is not None and str(s).strip() != '' for s in station])
    keep = ok.copy()
    for s in set(station[ok]):
        m = ok & (station == s)
        if m.sum() < min_points or np.ptp(minutes[m]) <= 0:
            keep[m] = False
    return keep


def fit(station, minutes, price, controls=None):
    """Within-station slope of log price on minutes. Returns b (per minute) and the control coefficients."""
    y = np.log(np.asarray(price, dtype=float))
    X = np.asarray(minutes, dtype=float)[:, None]
    if controls is not None and np.size(controls):
        X = np.column_stack([X, np.asarray(controls, dtype=float)])
    yd, Xd = _demean(station, y, X)
    coef, *_ = np.linalg.lstsq(Xd, yd, rcond=None)
    return float(coef[0]), coef[1:]


def per5(b):
    return math.exp(5.0 * b) - 1.0


def bootstrap(station, minutes, price, controls=None, reps=500, seed=1):
    """Cluster bootstrap by station. Returns array of per-5-minute changes."""
    rng = np.random.default_rng(seed)
    station = np.asarray(station, dtype=object)
    names = np.array(sorted(set(station)), dtype=object)
    idx = {s: np.where(station == s)[0] for s in names}
    out = []
    for _ in range(reps):
        pick = rng.choice(len(names), size=len(names), replace=True)
        rows, labels = [], []
        for k, p in enumerate(pick):
            r = idx[names[p]]
            rows.append(r)
            labels.append(np.full(len(r), k))       # a station drawn twice counts as two stations
        rows = np.concatenate(rows)
        lab = np.concatenate(labels)
        c = None if controls is None or not np.size(controls) else np.asarray(controls)[rows]
        b, _ = fit(lab, np.asarray(minutes)[rows], np.asarray(price)[rows], c)
        out.append(per5(b))
    return np.array(out)


def station_table(station, minutes, price, city_b):
    """Per-station slope (simple log-linear fit) and how close it is to the city slope."""
    station = np.asarray(station, dtype=object)
    minutes = np.asarray(minutes, dtype=float)
    price = np.asarray(price, dtype=float)
    rows = []
    for s in sorted(set(station)):
        m = station == s
        mm, pp = minutes[m], price[m]
        b = np.polyfit(mm, np.log(pp), 1)[0] if len(mm) >= 2 and np.ptp(mm) > 0 else float('nan')
        rows.append(dict(station=str(s), n=int(m.sum()), min_from=float(mm.min()), min_to=float(mm.max()),
                         price_min=float(pp.min()), price_max=float(pp.max()),
                         change_5min=per5(b) if np.isfinite(b) else float('nan'),
                         gap_to_city=abs(per5(b) - per5(city_b)) if np.isfinite(b) else float('nan')))
    return rows


def binned_profile(station, minutes, price, b, width=2.0, max_minutes=20.0):
    """Average within-station log price by minute bin, as % of the station's own level at minute 0."""
    y = np.log(np.asarray(price, dtype=float))
    minutes = np.asarray(minutes, dtype=float)
    station = np.asarray(station, dtype=object)
    # station level at minute 0 implied by the common slope
    _, inv = np.unique(station, return_inverse=True)
    a = np.bincount(inv, weights=y - b * minutes) / np.bincount(inv)
    rel = np.exp(y - a[inv]) * 100
    edges = np.arange(0, max_minutes + width, width)
    out = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (minutes >= lo) & (minutes < hi)
        if m.sum() >= 3:
            out.append(((lo + hi) / 2, float(np.exp(np.mean(np.log(rel[m])))), int(m.sum())))
    return out
