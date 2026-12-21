"""Energy and nutrient potential of a wastewater treatment works, from its flow.

Energy
    EPA's Combined Heat and Power Partnership modelled digester-gas CHP at a
    typical plant and reduced the result to a rule of thumb: 1 MGD of influent
    flow supports 26 kW of electric capacity and 2.4 MMBtu/day of thermal
    energy (U.S. EPA, 2011, *Opportunities for Combined Heat and Power at
    Wastewater Treatment Facilities*, section 4.1). EPA applied it to plants of
    1 MGD and larger, and that lower limit is kept here.

    The rule assumes the plant has anaerobic digesters. EPA's inventory found
    that the share of flow going to plants with digesters rises with plant
    size, from 41 percent at 1-5 MGD to 76 percent above 200 MGD (same report,
    Table 4). Permit records do not say which plants have digesters, so three
    figures are reported for any group of plants:

    ``upper``      every plant of 1 MGD or more has digesters and CHP
    ``expected``   flow weighted by EPA's digester share for the size class
    ``per plant``  the rule applied to one plant, valid only if it has digesters

Nutrients
    The nitrogen and phosphorus arriving at a plant set the ceiling on what
    any recovery process could reclaim. The load is flow times concentration.
    Concentrations are inputs; the defaults are commonly cited values for
    untreated domestic wastewater of low, medium and high strength and should
    be replaced with plant data where it exists. What is reported is the load
    in the influent, not an amount recovered.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

KW_PER_MGD = 26.0                 # electric capacity
MMBTU_PER_DAY_PER_MGD = 2.4       # recoverable heat
MIN_CHP_FLOW_MGD = 1.0

# Share of flow at plants with anaerobic digestion, by size class (EPA 2011, Table 4).
DIGESTER_SHARE = [  # (lower bound MGD, share)
    (200.0, 0.76), (100.0, 0.77), (75.0, 0.68), (50.0, 0.73),
    (20.0, 0.60), (10.0, 0.57), (5.0, 0.51), (1.0, 0.41),
]

SIZE_CLASSES = [(0.0, "under 1"), (1.0, "1 to 5"), (5.0, "5 to 10"), (10.0, "10 to 20"),
                (20.0, "20 to 50"), (50.0, "50 to 100"), (100.0, "100 and over")]

LB_PER_MG_PER_MG_L = 8.34         # pounds in a million gallons at 1 mg/L
LB_PER_SHORT_TON = 2000.0


@dataclass(frozen=True)
class Strength:
    """Influent nutrient concentrations in mg/L."""
    name: str
    total_nitrogen: float
    total_phosphorus: float


STRENGTHS = {
    "low": Strength("low", 20.0, 4.0),
    "medium": Strength("medium", 40.0, 7.0),
    "high": Strength("high", 70.0, 12.0),
}


def digester_share(flow_mgd):
    """EPA's share of flow at plants with digesters for a plant of this size (0 below 1 MGD)."""
    flow = np.asarray(flow_mgd, dtype=float)
    share = np.zeros_like(flow)
    for lower, value in sorted(DIGESTER_SHARE):        # ascending, so larger classes overwrite
        share = np.where(flow >= lower, value, share)
    return share if share.ndim else float(share)


def size_class(flow_mgd) -> pd.Series:
    flow = pd.Series(flow_mgd, dtype=float)
    labels = pd.Series(SIZE_CLASSES[0][1], index=flow.index, dtype=object)
    for lower, label in SIZE_CLASSES[1:]:
        labels[flow >= lower] = label
    return labels


def electric_capacity_kw(flow_mgd):
    """Digester-gas CHP capacity for a plant with digesters; zero below EPA's 1 MGD limit."""
    flow = np.asarray(flow_mgd, dtype=float)
    out = np.where(flow >= MIN_CHP_FLOW_MGD, flow * KW_PER_MGD, 0.0)
    return out if out.ndim else float(out)


def thermal_mmbtu_per_day(flow_mgd):
    flow = np.asarray(flow_mgd, dtype=float)
    out = np.where(flow >= MIN_CHP_FLOW_MGD, flow * MMBTU_PER_DAY_PER_MGD, 0.0)
    return out if out.ndim else float(out)


def nutrient_load_tons_per_year(flow_mgd, concentration_mg_l: float):
    """Short tons per year carried by ``flow_mgd`` at a concentration in mg/L."""
    flow = np.asarray(flow_mgd, dtype=float)
    out = flow * concentration_mg_l * LB_PER_MG_PER_MG_L * 365.0 / LB_PER_SHORT_TON
    return out if out.ndim else float(out)


def assess(plants: pd.DataFrame, strength: str | Strength = "medium") -> pd.DataFrame:
    """Add per-plant energy and nutrient columns to a table that has ``flow_mgd``."""
    s = STRENGTHS[strength] if isinstance(strength, str) else strength
    out = plants.copy()
    flow = out["flow_mgd"].to_numpy(dtype=float)
    out["size_class"] = size_class(flow).to_numpy()
    out["chp_eligible"] = flow >= MIN_CHP_FLOW_MGD
    out["electric_kw"] = electric_capacity_kw(flow)
    out["thermal_mmbtu_day"] = thermal_mmbtu_per_day(flow)
    out["digester_share"] = digester_share(flow)
    out["expected_electric_kw"] = out["electric_kw"] * out["digester_share"]
    out["nitrogen_tons_yr"] = nutrient_load_tons_per_year(flow, s.total_nitrogen)
    out["phosphorus_tons_yr"] = nutrient_load_tons_per_year(flow, s.total_phosphorus)
    return out


def summarize(assessed: pd.DataFrame, by: str | None = None) -> pd.DataFrame:
    """Totals for all plants, or grouped by a column such as ``state`` or ``size_class``."""
    def totals(group: pd.DataFrame) -> pd.Series:
        eligible = group[group["chp_eligible"]]
        return pd.Series({
            "plants": len(group),
            "flow_mgd": group["flow_mgd"].sum(),
            "plants_1mgd_plus": len(eligible),
            "flow_1mgd_plus": eligible["flow_mgd"].sum(),
            "electric_mw_upper": group["electric_kw"].sum() / 1000.0,
            "electric_mw_expected": group["expected_electric_kw"].sum() / 1000.0,
            "thermal_mmbtu_day_upper": group["thermal_mmbtu_day"].sum(),
            "nitrogen_tons_yr": group["nitrogen_tons_yr"].sum(),
            "phosphorus_tons_yr": group["phosphorus_tons_yr"].sum(),
        })
    if by is None:
        return totals(assessed).to_frame().T
    return assessed.groupby(by, sort=False).apply(totals, include_groups=False).reset_index()
