"""Optimal reference allocation by linear programming.

``lp_risk_optimal`` maximises the risk-weighted population served (demand weighted by heat exposure x social
vulnerability, the quantity the greedy ``vulnerability_first`` rule is trying to raise), subject to usable shelter
capacity, neighbourhood demand and the reach limit. Among allocations with the same risk-weighted total it prefers
shorter distances (a small secondary cost). Solved with SciPy's HiGHS backend; quantities are continuous, like the
greedy rules' divisible demand blocks.

It is an upper bound for the risk-weighted metric, so the gap between it and a rule shows how much a rule leaves on
the table.
"""
from __future__ import annotations

from typing import List, Optional

import numpy as np
from scipy.optimize import linprog

DISTANCE_WEIGHT = 1e-4  # per km: only breaks ties, never trades risk-weighted coverage for distance


def allocate_lp(neighbourhoods, shelters, capacity_scale: float = 1.0,
                max_distance_km: Optional[float] = None) -> List[dict]:
    from .core import _distance, effective_capacity

    N, S = len(neighbourhoods), len(shelters)
    dist = np.array([[_distance(n, s) for s in shelters] for n in neighbourhoods])
    allowed = np.ones((N, S), bool) if max_distance_km is None else dist <= max_distance_km
    idx = [(i, j) for i in range(N) for j in range(S) if allowed[i, j]]
    if not idx:
        return []
    w = np.array([n.heat_exposure * n.social_vulnerability for n in neighbourhoods])
    c = np.array([-(w[i] - DISTANCE_WEIGHT * dist[i, j]) for i, j in idx])
    A, b = [], []
    for i in range(N):
        A.append([1.0 if ii == i else 0.0 for ii, _ in idx])
        b.append(float(neighbourhoods[i].population_demand))
    for j in range(S):
        A.append([1.0 if jj == j else 0.0 for _, jj in idx])
        b.append(effective_capacity(shelters[j], capacity_scale))
    r = linprog(c, A_ub=np.array(A), b_ub=np.array(b), bounds=[(0, None)] * len(idx), method="highs")
    if not r.success:
        raise RuntimeError(r.message)
    rows = []
    for (i, j), x in zip(idx, r.x):
        if x <= 1e-6:
            continue
        n, s = neighbourhoods[i], shelters[j]
        rows.append({
            "scenario_id": n.scenario_id, "neighbourhood_id": n.neighbourhood_id, "shelter_id": s.shelter_id,
            "demand": n.population_demand, "served": float(x), "distance_km": round(float(dist[i, j]), 4),
            "heat_exposure": n.heat_exposure, "social_vulnerability": n.social_vulnerability,
            "mobility_barrier": n.mobility_barrier, "women_safety_barrier": n.women_safety_barrier,
            "power_reliability": s.power_reliability, "water_reliability": s.water_reliability,
            "accessibility": s.accessibility, "women_safe_access": s.women_safe_access,
        })
    return rows
