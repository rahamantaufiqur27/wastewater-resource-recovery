"""Command line interface.

    wwrecover plant --flow 9.1
    wwrecover states --states TX LA OK
    wwrecover national
"""

from __future__ import annotations

import argparse

from . import data, recovery


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wwrecover", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache", default="data", help="folder for downloaded ECHO records")
    sub = parser.add_subparsers(dest="command", required=True)

    plant = sub.add_parser("plant", help="potential of one plant from its flow")
    plant.add_argument("--flow", type=float, required=True, help="average flow, MGD")
    plant.add_argument("--strength", choices=list(recovery.STRENGTHS), default="medium")

    states = sub.add_parser("states", help="totals for chosen states")
    states.add_argument("--states", nargs="+", required=True)
    states.add_argument("--strength", choices=list(recovery.STRENGTHS), default="medium")

    national = sub.add_parser("national", help="totals for every state, from EPA's bulk export")
    national.add_argument("--strength", choices=list(recovery.STRENGTHS), default="medium")

    args = parser.parse_args(argv)
    if args.command == "plant":
        s = recovery.STRENGTHS[args.strength]
        kw = recovery.electric_capacity_kw(args.flow)
        print(f"Flow: {args.flow:g} MGD")
        if kw:
            print(f"Digester-gas CHP, if the plant has anaerobic digesters: {kw:,.0f} kW electric, "
                  f"{recovery.thermal_mmbtu_per_day(args.flow):,.1f} MMBtu/day heat")
            print(f"Share of flow at plants this size that have digesters (EPA): "
                  f"{recovery.digester_share(args.flow):.0%}")
        else:
            print("Below EPA's 1 MGD lower limit for digester-gas CHP.")
        print(f"Influent nutrients at {s.name} strength: "
              f"{recovery.nutrient_load_tons_per_year(args.flow, s.total_nitrogen):,.0f} tons N/yr, "
              f"{recovery.nutrient_load_tons_per_year(args.flow, s.total_phosphorus):,.0f} tons P/yr")
        return 0
    if args.command == "national":
        records = data.load_bulk(cache_dir=args.cache)        # one 360 MB download, then cached
    else:
        records = data.load([s.upper() for s in args.states], args.cache)
    plants = recovery.assess(data.treatment_works(records), args.strength)
    table = recovery.summarize(plants, by="state").sort_values("electric_mw_expected", ascending=False)
    print(table.to_string(index=False, float_format=lambda v: f"{v:,.1f}"))
    print()
    print(recovery.summarize(plants).to_string(index=False, float_format=lambda v: f"{v:,.1f}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
