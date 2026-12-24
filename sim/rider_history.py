"""Synthetic historical rider deviation logs & learned zone preference penalties.

Models real Bengaluru rider friction (narrow lanes, parking, security gate queues)
that textbook shortest-path routing misses.
"""

from __future__ import annotations

from typing import Any

import numpy as np

# True underlying friction multiplier (>1.0 = riders consistently spend longer / detour)
TRUE_ZONE_FRICTION = {
    "560034": 1.02,  # Koramangala main blocks — wide roads
    "560095": 1.05,
    "560102": 1.00,  # HSR grid layout — predictable
    "560038": 1.14,  # Indiranagar 100ft parking & one-ways
    "560047": 1.28,  # Ejipura narrow lanes + flyover bottleneck
    "560068": 1.20,  # Madiwala / BTM market congestion
    "560103": 1.16,  # Bellandur gate entry delays / ORR merge
}

ZONE_NOTES = {
    "560034": "Smooth main roads, standard gate clearance",
    "560095": "Moderate inner-road traffic near cafes",
    "560102": "Planned sector grid, rider-preferred",
    "560038": "One-ways & scarce 2W parking on 100ft Rd",
    "560047": "Ejipura narrow lanes + market congestion",
    "560068": "Madiwala signal queues & mixed traffic",
    "560103": "Long gated-society security check-ins",
}


def learn_zone_penalties(seed: int = 777, days: int = 14) -> dict[str, dict[str, Any]]:
    """Simulate 14 days of planned-vs-actual GPS traces and infer per-zone penalties."""
    rng = np.random.default_rng(seed)
    penalties: dict[str, dict[str, Any]] = {}
    for pincode, true_mult in TRUE_ZONE_FRICTION.items():
        # ~35 rider-zone trips per day over 14 days
        n_obs = days * 35
        ratios = rng.normal(loc=true_mult, scale=0.09, size=n_obs)
        ratios = np.clip(ratios, 0.85, 1.80)
        mean_ratio = float(np.mean(ratios))
        # Deviation probability: riders deviate from textbook plan when friction is high
        dev_prob = float(np.clip((mean_ratio - 0.98) * 1.9, 0.04, 0.72))
        penalties[pincode] = {
            "pincode": pincode,
            "multiplier": round(mean_ratio, 3),
            "deviation_rate": round(dev_prob, 3),
            "trips_observed": n_obs,
            "note": ZONE_NOTES.get(pincode, ""),
        }
    return penalties
