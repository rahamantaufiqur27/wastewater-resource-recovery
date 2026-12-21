# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- `examples/quickstart.py`: an offline example on synthetic permit records.
- `tests/test_examples.py`: runs the example and checks that it prints output.
- `docs/METHODS.md`: methods note covering formulas, constants, assumptions
  and known failure modes.
- `CHANGELOG.md`.
- README: a "More" section linking to the three files above.

## [0.1.0] - 2026-12-20

Initial release.

### Added

- `wwrecover.data`: loaders for EPA ECHO permit records, from the web service
  state by state or from the national bulk export, with selection of the
  permit version in force and backfilling of blank flow fields.
- `wwrecover.data.treatment_works`: active publicly owned treatment works with
  an average-flow estimate, repair of unit errors, and exclusion of
  sewer-system permits.
- `wwrecover.recovery`: digester-gas CHP capacity and heat from EPA's rule of
  thumb, digester share by size class, influent nitrogen and phosphorus
  loads, and totals by state or size class.
- `wwrecover` command line interface with `plant`, `states` and `national`
  commands.
- `experiments/run_all.py`, which reproduces the README figures, with its
  outputs under `results/` and `docs/figures/`.
- Nine offline tests and a GitHub Actions workflow that runs them.
