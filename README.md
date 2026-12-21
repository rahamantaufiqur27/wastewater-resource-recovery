# Wastewater resource recovery

[![tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)

A national screening of how much energy and how much nitrogen and phosphorus
pass through U.S. publicly owned wastewater treatment works, built from EPA's
discharge-permit records.

A treatment plant is usually described by what it removes. It can also be
described by what it could give back: biogas from its solids, and the
nutrients in its influent. This project puts a first number on both for every
plant in the country, and is explicit about how rough that number is.

## Method

**Inventory.** EPA's national export of Clean Water Act permits holds every
reissued version of every permit. For each permit the version actually in
force is selected, flow fields left blank on that version are filled from the
most recent version that has them, and permits that cover a sewer system
rather than a plant are set aside.

**Flow.** A plant's average flow is its reported actual average where there
is a credible one. Otherwise it is the design flow multiplied by a utilization
factor measured from the plants that report both (0.74).

**Energy.** EPA's Combined Heat and Power Partnership reduced its model of
digester-gas CHP to a rule of thumb: 1 MGD of flow supports 26 kW of electric
capacity and 2.4 MMBtu/day of heat, for plants of 1 MGD and larger with
anaerobic digesters. Permit records do not say which plants have digesters,
so two figures are given: an upper bound in which every plant does, and an
expected value weighted by EPA's published digester share for each size class
(from 41 percent of flow at 1–5 MGD to 76 percent above 200 MGD).

**Nutrients.** Influent load is flow times concentration. The concentrations
are inputs, with defaults for low, medium and high strength domestic
wastewater (total nitrogen 20, 40, 70 mg/L; total phosphorus 4, 7, 12 mg/L).
The result is the load arriving at the plant, which is the ceiling on what any
recovery process could reclaim. It is not an amount recovered.

## Results

From EPA's export of 13 December 2026. Reproduce with
`python experiments/run_all.py`.

![National potential](docs/figures/national_potential.png)

| | |
|---|---|
| Treatment works with a permit in force | 14,393 |
| Estimated average flow | 38,800 MGD |
| Plants of 1 MGD or more | 3,981 (28% of plants, 94% of flow) |
| Digester-gas CHP capacity, expected | 578 MW |
| Digester-gas CHP capacity, upper bound | 945 MW |
| Heat, upper bound | 87,200 MMBtu/day |
| Nitrogen in influent, medium strength | 2.4 million tons a year (1.2 to 4.1) |
| Phosphorus in influent, medium strength | 414,000 tons a year (236,000 to 709,000) |

The resource is concentrated. Forty-eight plants of 100 MGD or more carry 26
percent of the national flow, and the 10,412 plants under 1 MGD carry under 7
percent.

| Average flow (MGD) | Plants | Flow (MGD) | Expected CHP (MW) |
|---|---|---|---|
| under 1 | 10,412 | 2,509 | 0 |
| 1 to 5 | 2,698 | 6,226 | 66 |
| 5 to 10 | 601 | 4,138 | 55 |
| 10 to 20 | 353 | 4,843 | 72 |
| 20 to 50 | 222 | 6,753 | 105 |
| 50 to 100 | 59 | 4,086 | 75 |
| 100 and over | 48 | 10,288 | 204 |

California (56 MW), Illinois (55), Texas (53) and New York (48) lead the
expected potential.

### Against EPA's own estimate

EPA's 2011 study, using its 2008 survey, found 411 MW of technical potential
at 1,351 plants that had digesters but no CHP, on top of 190 MW already
installed: about 600 MW of digester-gas capacity either existing or feasible.
The expected figure here, from a different and later data source, is 578 MW.

The two are not the same quantity, and the agreement should not be
over-read. This inventory counts more plants of 1 MGD or more (3,981 against
EPA's 3,275) and more flow, partly because fifteen years have passed and
partly because 44 percent of its flows are estimated from design capacity.
The digester shares applied are EPA's 2008 values.

### What the records themselves revealed

- **Unit errors.** 39 plants had a flow corrected: values entered in gallons
  per day in a field defined as million gallons per day, or a reported
  average hundreds of times the design flow. Left alone, one of them made a
  single plant in South Carolina appear seven thousand times larger than the
  largest plant in the country.
- **Stale versions.** Taking the newest version of each permit, the obvious
  choice, drops the Los Angeles and Detroit plants, whose renewals are filed
  as expired while the previous version remains in force.
- **Backlog.** Of 14,891 treatment-works permits in force, 12,407 are
  administratively continued, meaning the permit has passed its expiry date
  and is still operating under the old terms. Only 2,484 are within their
  term.
- **Wyoming** has no treatment-works permit recorded as in force.

## Use

```bash
pip install -e ".[dev]"
pytest                               # 10 tests, offline
python experiments/run_all.py        # national analysis (360 MB download on first run)

wwrecover plant --flow 9.1
wwrecover national
wwrecover states --states TX LA OK   # a few states through EPA's web service
```

```text
$ wwrecover plant --flow 9.1
Flow: 9.1 MGD
Digester-gas CHP, if the plant has anaerobic digesters: 237 kW electric, 21.8 MMBtu/day heat
Share of flow at plants this size that have digesters (EPA): 51%
Influent nutrients at medium strength: 554 tons N/yr, 97 tons P/yr
```

## Limitations

- **A rule of thumb, not a design.** Biogas yield depends on solids loading,
  digester operation and co-digestion. EPA derived 26 kW per MGD from one
  modelled plant.
- **Which plants have digesters is unknown here.** The expected value uses
  size-class shares from 2008.
- **Flow is estimated for 44 percent of plants.** Design capacity, especially
  at plants built for wet-weather peaks, overstates average flow even after
  the utilization factor.
- **Existing CHP is not subtracted.** The figures are total potential, not
  untapped potential.
- **Nutrient concentrations are assumed.** Real influent varies by plant; the
  low-to-high range is given for that reason.
- **Economics are not considered.** EPA found CHP economically attractive at a
  minority of the technically feasible sites.
- **EPA's web service and its bulk export do not agree exactly** on flows for
  the same permits. This project uses the bulk export with the rules above.

## Sources

- U.S. EPA Combined Heat and Power Partnership (2011). *Opportunities for
  Combined Heat and Power at Wastewater Treatment Facilities: Market Analysis
  and Lessons from the Field.*
- U.S. EPA, Enforcement and Compliance History Online, NPDES data downloads.
  <https://echo.epa.gov/tools/data-downloads>

EPA publications and data are public U.S. Government works. This project is
not affiliated with or endorsed by EPA.

## Background

The screening applies the energy-recovery and resource-reclamation framework
in:

> Rahaman, T., Siddikui, A., Abid, A. A., & Ahmed, Z. (2024). Exploring the
> Viability of Circular Economy in Wastewater Treatment Plants: Energy
> Recovery and Resource Reclamation. *Well Testing Journal*, 33(S2), 433–454.

## More

- [Methods note](docs/METHODS.md)
- [Runnable example](examples/quickstart.py)
- [Changelog](CHANGELOG.md)

## License

MIT. See [LICENSE](LICENSE).
