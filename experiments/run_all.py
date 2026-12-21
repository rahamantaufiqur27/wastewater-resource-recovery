"""Reproduce every number and figure in the README.

    python experiments/run_all.py

Downloads EPA's national NPDES export (about 360 MB) on first run, cached under data/.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from wwrecover import data, recovery

ROOT = Path(__file__).resolve().parents[1]
ORDER = [label for _, label in recovery.SIZE_CLASSES]
BLUE, GREY, MAROON = "#1565c0", "#9e9e9e", "#7a1f2b"

# U.S. EPA (2011), Tables 3, 4 and 7: plants over 1 MGD without CHP, from the 2008 survey.
EPA_2011 = {"plants_over_1mgd_without_chp": 3171, "their_flow_mgd": 26150,
            "with_digesters": 1351, "their_flow_with_digesters_mgd": 15795,
            "technical_potential_mw": 411, "plants_with_chp_in_2011": 104}


def main() -> dict:
    records = data.load_bulk(cache_dir=ROOT / "data")
    works = data.treatment_works(records)
    plants = recovery.assess(works, "medium")
    total = recovery.summarize(plants).iloc[0]
    by_size = recovery.summarize(plants, by="size_class").set_index("size_class").reindex(ORDER)
    by_state = recovery.summarize(plants, by="state").sort_values("electric_mw_expected", ascending=False)
    low = recovery.summarize(recovery.assess(works, "low")).iloc[0]
    high = recovery.summarize(recovery.assess(works, "high")).iloc[0]
    potw = records[records["facility_type"] == "POTW"]

    result = {
        "permit_records": int(len(records)),
        "potw_permits_by_status": potw["permit_status"].value_counts().to_dict(),
        "treatment_works": int(len(works)),
        "states_covered": int(works["state"].nunique()),
        "states_without_a_plant_in_force": sorted(set(data.STATES) - set(works["state"])),
        "sewer_system_permits_excluded": works.attrs["sewer_system_permits_excluded"],
        "flow_basis": works["flow_basis"].value_counts().to_dict(),
        "measured_utilization": works.attrs["utilization"],
        "records_repaired": int(works["flow_repaired"].sum()),
        "total_flow_mgd": float(total["flow_mgd"]),
        "plants_1mgd_plus": int(total["plants_1mgd_plus"]),
        "flow_1mgd_plus": float(total["flow_1mgd_plus"]),
        "electric_mw_upper": float(total["electric_mw_upper"]),
        "electric_mw_expected": float(total["electric_mw_expected"]),
        "thermal_mmbtu_day_upper": float(total["thermal_mmbtu_day_upper"]),
        "annual_gwh_expected": float(total["electric_mw_expected"] * 8760 / 1000),
        "nitrogen_tons_yr": {"low": float(low["nitrogen_tons_yr"]), "medium": float(total["nitrogen_tons_yr"]),
                             "high": float(high["nitrogen_tons_yr"])},
        "phosphorus_tons_yr": {"low": float(low["phosphorus_tons_yr"]),
                               "medium": float(total["phosphorus_tons_yr"]),
                               "high": float(high["phosphorus_tons_yr"])},
        "by_size_class": by_size.reset_index().round(2).to_dict("records"),
        "top_states": by_state.head(10).round(2).to_dict("records"),
        "epa_2011_for_comparison": EPA_2011,
    }

    figures = ROOT / "docs" / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.3), constrained_layout=True)

    ax = axes[0]
    ax.bar(by_size.index, by_size["plants"], color=GREY)
    ax.set_yscale("log")
    for i, value in enumerate(by_size["plants"]):
        ax.text(i, value * 1.12, f"{int(value):,}", ha="center", fontsize=8)
    ax.set_xlabel("average flow (MGD)")
    ax.set_ylabel("treatment works (log scale)")
    ax.set_title("Plants by size")
    ax.tick_params(axis="x", labelsize=8, rotation=20)

    ax = axes[1]
    share = 100 * by_size["flow_mgd"] / by_size["flow_mgd"].sum()
    ax.bar(by_size.index, share, color=BLUE)
    for i, value in enumerate(share):
        ax.text(i, value + 0.6, f"{value:.0f}%", ha="center", fontsize=8)
    ax.set_xlabel("average flow (MGD)")
    ax.set_ylabel("share of national flow (%)")
    ax.set_title("Where the wastewater is")
    ax.tick_params(axis="x", labelsize=8, rotation=20)

    ax = axes[2]
    top = by_state.head(12).iloc[::-1]
    ax.barh(top["state"], top["electric_mw_upper"], color="#cfd8dc", label="if every plant had digesters")
    ax.barh(top["state"], top["electric_mw_expected"], color=MAROON, label="weighted by EPA's digester share")
    ax.set_xlabel("digester-gas CHP capacity (MW)")
    ax.set_title("Energy potential by state")
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    for ax in axes:
        ax.grid(alpha=0.25)
    fig.savefig(figures / "national_potential.png", dpi=150)
    plt.close(fig)

    (ROOT / "results").mkdir(exist_ok=True)
    by_state.round(3).to_csv(ROOT / "results" / "by_state.csv", index=False)
    (ROOT / "results" / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    out = main()
    print(json.dumps({k: v for k, v in out.items() if k not in ("top_states",)}, indent=1))
    for row in out["top_states"]:
        print(row["state"], row["plants"], round(row["flow_mgd"]), row["electric_mw_expected"])
