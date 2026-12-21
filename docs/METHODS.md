# Methods

What the code in `src/wwrecover` computes, step by step. Results are in the
README and are not repeated here.

Symbols: `Q` estimated average flow of a plant (MGD); `Qd` design flow (MGD);
`Qa` reported actual average flow (MGD); `u` utilization factor; `s(Q)` share
of flow at plants with anaerobic digesters; `C` concentration (mg/L).

## 1. Permit records (`data.py`)

Both loaders return the same twelve text columns, listed in `data.NAMES`.

**Web service** (`load`, `fetch_state`, `parse`). One query per state for
individual permits (type `NPD`), then a CSV download of the ten columns in
`COLUMNS`. Each state is cached as `echo_cwa_<STATE>.csv` and is not requested
again. `_get` pauses 2 s before every request and makes up to 4 attempts. A
429 status, or `"Error"` in the first 300 characters of the response, counts
as throttling: it waits 120 s, and raises `Throttled` if the attempts run out.

**Bulk export** (`load_bulk`, `combine_bulk`). Reads `ICIS_PERMITS.csv` and
`ICIS_FACILITIES.csv` from the zip file, then:

1. Keeps rows with `PERMIT_TYPE_CODE == "NPD"`.
2. For each `EXTERNAL_PERMIT_NMBR`, chooses the version with the highest
   `VERSION_NMBR` among those in force (`IN_FORCE`: status `EFF` or `ADC`). If
   no version is in force, the highest version number is chosen.
3. Where design or average flow is blank on the chosen version, takes it from
   the highest-numbered version that has a value. That version can be newer
   than the one in force.
4. Left-joins the facility table (first row per `NPDES_ID`). State is
   `STATE_CODE` when it has two characters, otherwise the first two characters
   of the permit number. Status codes are mapped through `STATUS_CODES`.
5. Keeps rows whose state is in `STATES` (50 states and D.C.).

## 2. Treatment works and flow (`data.treatment_works`)

The steps run in this order.

1. Keep `facility_type == "POTW"` with `permit_status` in `ACTIVE_STATUSES`
   (`"Effective"`, `"Admin Continued"`).
2. Set aside sewer-system permits: the upper-cased name matches `_SEWER_ONLY`
   (`COMBINED SEWER`, `CSO`, `CSS`, `COLLECTION SYSTEM`, `SEWER SYSTEM`,
   `OVERFLOW`, `WWCTS`) and does not match `_PLANT_WORD` (`WWTP`, `WWTF`,
   `WPCP`, `WPCF`, `WRRF`, `WRF`, `WRP`, `STP`, `POTW`, `PLANT`, `TREATMENT`,
   `LAGOON`, `RECLAMATION`).
3. `clean_flow` on both flow fields: non-numeric, zero and negative values
   become missing. A value at or above `MAX_PLAUSIBLE_MGD` is read as gallons
   per day and divided by 1,000,000.
4. Where both flows exist and `Qa > MAX_AVERAGE_TO_DESIGN * Qd`, `Qa` is set
   aside as not credible.
5. Utilization over the rows that still have both flows:
   `u = min(sum(Qa) / sum(Qd), 1.0)`, or 1.0 if no row has both. A value
   passed as the `utilization` argument is used as given instead.
6. Flow estimate: `Q = Qa` where `Qa` is present (`flow_basis` is
   `"reported average"`), otherwise `Q = Qd * u` (`"design x utilization"`).
7. Drop rows with no `Q`, then keep the first row per `permit_id`.

`flow_repaired` is true where step 3 divided a value or step 4 set one aside.
The table's `attrs` carry `utilization` and `sewer_system_permits_excluded`.

## 3. Energy (`recovery.py`)

For one plant, valid only if it has anaerobic digesters:

```text
electric_capacity_kw(Q)   = 26.0 * Q   if Q >= 1.0, else 0     (kW)
thermal_mmbtu_per_day(Q)  = 2.4 * Q    if Q >= 1.0, else 0     (MMBtu/day)
expected_electric_kw      = s(Q) * electric_capacity_kw(Q)
```

`digester_share` returns `s(Q)` from `DIGESTER_SHARE`, by lower bound of the
size class, and 0 below 1 MGD:

| Q from (MGD) | 1 | 5 | 10 | 20 | 50 | 75 | 100 | 200 |
|---|---|---|---|---|---|---|---|---|
| s(Q) | 0.41 | 0.51 | 0.57 | 0.60 | 0.73 | 0.68 | 0.77 | 0.76 |

For a group of plants, `summarize` reports the upper bound `sum(kW) / 1000`
and the expected value `sum(s(Q) * kW) / 1000`, both in MW, and the upper
bound for heat. No expected value is computed for heat.

## 4. Nutrients (`recovery.nutrient_load_tons_per_year`)

```text
load = Q * C * 8.34 * 365 / 2000        (short tons per year)
```

8.34 is the pounds in a million gallons at 1 mg/L and 2000 the pounds in a
short ton. There is no size limit: plants under 1 MGD are included.
`STRENGTHS` holds the default concentrations as total nitrogen and total
phosphorus in mg/L: low 20 and 4, medium 40 and 7, high 70 and 12. `assess`
also accepts a `Strength` object with other values.

## 5. Constants

| Name | Value | Where |
|---|---|---|
| `KW_PER_MGD` | 26.0 | `recovery.py`, used by `electric_capacity_kw` |
| `MMBTU_PER_DAY_PER_MGD` | 2.4 | `recovery.py`, used by `thermal_mmbtu_per_day` |
| `MIN_CHP_FLOW_MGD` | 1.0 | `recovery.py`, both functions above and `assess` |
| `LB_PER_MG_PER_MG_L` | 8.34 | `recovery.py`, `nutrient_load_tons_per_year` |
| `LB_PER_SHORT_TON` | 2000.0 | `recovery.py`, `nutrient_load_tons_per_year` |
| `MAX_PLAUSIBLE_MGD` | 1500.0 | `data.py`, used by `clean_flow` |
| `MAX_AVERAGE_TO_DESIGN` | 10.0 | `data.py`, used by `treatment_works` |

`SIZE_CLASSES` (`recovery.py`, used by `size_class`) sets the reporting
classes, with lower bounds 0, 1, 5, 10, 20, 50 and 100 MGD. They are not the
classes of `DIGESTER_SHARE`, which also split at 75 and 200 MGD.

## 6. Assumptions

- Every plant of 1 MGD or more could support CHP at the rule-of-thumb rate
  (upper bound), or does so in proportion to the digester share of its size
  class (expected value).
- A flow value of 1,500 or more is in gallons per day. The code comment gives
  the reason: no U.S. treatment works is designed for more than about 1,440
  MGD.
- One utilization factor, weighted by flow, applies to every plant that
  reports no credible average.
- Influent concentrations are the same at every plant.
- `experiments/run_all.py` converts expected capacity to annual energy as
  `MW * 8760 / 1000` GWh, which is every hour of the year at full capacity.

## 7. Known failure modes

- **Name matching.** Plant words are matched anywhere in the name, including
  inside a longer word, so a sewer-system permit whose name contains one is
  kept as a plant. A plant named with a sewer phrase and no plant word is set
  aside.
- **Unit errors below the threshold.** A gallons-per-day entry under 1,500 is
  not repaired by `clean_flow`. It is caught only if it is an average more
  than ten times a design flow. A wrong design flow with no reported average
  passes through as `Qd * u`.
- **Average without design.** A reported average is used as given when the
  design flow is missing, because the credibility check needs both.
- **Duplicates.** `u` and the sewer-system count are computed before duplicate
  permits are dropped, so duplicate rows count twice.
- **Blank facility names.** `combine_bulk` falls back to the permit name only
  where no facility row matched, not where the facility name is blank.
- **Version numbers.** A non-numeric `VERSION_NMBR` is treated as 0.
- **Caches are never refreshed.** State files and the bulk zip are reused if
  present. An interrupted bulk download leaves a partial zip that has to be
  deleted by hand.
- **Inputs to `recovery` are not validated.** A missing flow gives zero energy
  and a missing nutrient load; a negative flow gives a negative load. An
  unknown strength name raises `KeyError`.
