"""Quickstart: screen a handful of treatment works for energy and nutrient potential.

    python examples/quickstart.py

Runs offline in a few seconds. The permit records below are synthetic: seven
invented permits in the column layout that ``wwrecover.data.load`` and
``wwrecover.data.load_bulk`` return. They are not EPA data.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from wwrecover import data, recovery


def record(permit, state, name, design, average, kind="POTW", status="Effective"):
    """One synthetic permit record. Flows are text, as they are in EPA's files."""
    return {"permit_id": permit, "state": state, "name": name, "county": "",
            "latitude": "30.0", "longitude": "-94.0", "design_flow_mgd": design,
            "average_flow_mgd": average, "facility_type": kind, "permit_status": status,
            "major_minor": "M", "county_fips": ""}


# Synthetic inputs, chosen so that each rule in data.treatment_works is exercised.
RECORDS = [
    record("AA0000001", "AA", "RIVERSIDE WWTP", "150", "118"),
    record("AA0000002", "AA", "NORTH CITY WRF", "12", "9.1"),
    record("AA0000003", "AA", "MILL CREEK STP", "0.8", "", status="Admin Continued"),  # no average
    record("BB0000004", "BB", "LAKEVIEW WWTP", "6500000", ""),        # gallons per day in an MGD field
    record("BB0000005", "BB", "HARBOR COMBINED SEWER OVERFLOWS", "40", ""),   # sewer system, not a plant
    record("BB0000006", "BB", "EASTSIDE CHEMICAL WORKS", "3", "2", kind="NON-POTW"),
    record("BB0000007", "BB", "OLD TOWN WWTP", "4", "3", status="Terminated"),
]


def main() -> None:
    # 1. One plant, from its average flow alone.
    flow = 9.1
    medium = recovery.STRENGTHS["medium"]
    print(f"One plant at {flow} MGD")
    print(f"  CHP electric capacity, if it has digesters: {recovery.electric_capacity_kw(flow):,.0f} kW")
    print(f"  CHP heat, if it has digesters: {recovery.thermal_mmbtu_per_day(flow):,.1f} MMBtu/day")
    print(f"  Share of flow at plants this size with digesters: {recovery.digester_share(flow):.0%}")
    print(f"  Influent nitrogen, medium strength: "
          f"{recovery.nutrient_load_tons_per_year(flow, medium.total_nitrogen):,.0f} tons/yr")
    print(f"  Influent phosphorus, medium strength: "
          f"{recovery.nutrient_load_tons_per_year(flow, medium.total_phosphorus):,.0f} tons/yr")

    # 2. Permit records to treatment works with a flow estimate.
    works = data.treatment_works(pd.DataFrame(RECORDS, columns=data.NAMES))
    print(f"\nTreatment works kept: {len(works)} of {len(RECORDS)} permit records")
    print(f"Sewer-system permits excluded: {works.attrs['sewer_system_permits_excluded']}")
    print(f"Measured utilization (average / design): {works.attrs['utilization']:.3f}")
    print(works[["permit_id", "name", "flow_mgd", "flow_basis", "flow_repaired"]]
          .to_string(index=False, float_format=lambda v: f"{v:,.2f}"))

    # 3. Per-plant potential, then totals.
    plants = recovery.assess(works, "medium")
    columns = ["permit_id", "size_class", "electric_kw", "expected_electric_kw", "nitrogen_tons_yr"]
    print("\nPer-plant potential")
    print(plants[columns].to_string(index=False, float_format=lambda v: f"{v:,.1f}"))

    total = recovery.summarize(plants).iloc[0]
    print("\nTotals")
    print(f"  Plants: {int(total['plants'])}, of which 1 MGD or more: {int(total['plants_1mgd_plus'])}")
    print(f"  Flow: {total['flow_mgd']:,.1f} MGD")
    print(f"  CHP capacity, upper bound: {total['electric_mw_upper']:.2f} MW")
    print(f"  CHP capacity, expected: {total['electric_mw_expected']:.2f} MW")
    print(f"  Heat, upper bound: {total['thermal_mmbtu_day_upper']:,.0f} MMBtu/day")

    by_state = recovery.summarize(plants, by="state")
    print("\nBy state")
    print(by_state[["state", "plants", "flow_mgd", "electric_mw_expected"]]
          .to_string(index=False, float_format=lambda v: f"{v:,.2f}"))

    # 4. The nutrient range across the three default influent strengths.
    print("\nInfluent phosphorus by assumed strength")
    for name in recovery.STRENGTHS:
        load = recovery.summarize(recovery.assess(works, name)).iloc[0]["phosphorus_tons_yr"]
        print(f"  {name}: {load:,.0f} tons/yr")


if __name__ == "__main__":
    main()
