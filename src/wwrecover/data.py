"""Wastewater treatment facilities from EPA's Enforcement and Compliance History Online (ECHO).

Service documentation: https://echo.epa.gov/tools/web-services

ECHO lists every facility holding a Clean Water Act discharge permit. Publicly
owned treatment works (POTWs) are identified by the facility type indicator,
and each carries its design flow and its reported actual average flow in
million gallons per day (MGD).

Two ways in
    ``load_bulk``  reads EPA's national bulk export (one 360 MB download, every
                   state). This is the route for national work, and the one
                   EPA asks heavy users to take.
    ``load``       asks the web service state by state. It is convenient for a
                   few states but is limited to 300 requests an hour.
"""

from __future__ import annotations

import io
import time
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd
import requests

BASE = "https://echodata.epa.gov/echo/cwa_rest_services."

# ECHO column IDs (from the service's metadata endpoint) and the names used here.
COLUMNS = {
    1: ("CWPName", "name"), 13: ("FacCountyName", "county"), 26: ("FacLat", "latitude"),
    27: ("FacLong", "longitude"), 28: ("CWPTotalDesignFlowNmbr", "design_flow_mgd"),
    29: ("CWPActualAverageFlowNmbr", "average_flow_mgd"),
    30: ("CWPFacilityTypeIndicator", "facility_type"),
    53: ("CWPPermitStatusDesc", "permit_status"), 62: ("CWPMajorMinorStatusFlag", "major_minor"),
    199: ("CWPFIPSCode", "county_fips"),
}
RENAME = {echo: ours for echo, ours in COLUMNS.values()} | {"SourceID": "permit_id"}
NAMES = ["permit_id", "state"] + [ours for _, ours in COLUMNS.values()]
ACTIVE_STATUSES = ("Effective", "Admin Continued")

STATES = ("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV "
          "NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY").split()


class Throttled(RuntimeError):
    """ECHO's hourly or daily request limit was reached."""


def _get(endpoint: str, params: dict, retries: int = 4, pause: float = 2.0) -> requests.Response:
    """GET with a pause before every request, and a long wait when ECHO throttles.

    ECHO allows 300 requests an hour. Hammering it after a 429 only extends the
    block, so a throttled request waits two minutes before each retry and then
    gives up with a clear message. States already downloaded stay cached.
    """
    last = None
    for attempt in range(retries):
        time.sleep(pause)
        try:
            resp = requests.get(BASE + endpoint, params=params, timeout=300,
                                headers={"User-Agent": "wwrecover/0.1 (research)"})
        except requests.RequestException as exc:
            last = exc
            time.sleep(10 * (attempt + 1))
            continue
        throttled = resp.status_code == 429 or '"Error"' in resp.text[:300]
        if not throttled:
            resp.raise_for_status()
            return resp
        last = Throttled(resp.text[:200])
        time.sleep(120)
    if isinstance(last, Throttled):
        raise Throttled("ECHO is throttling requests (limit: 300 an hour). The states already "
                        "downloaded are cached; run the command again later to continue.")
    raise RuntimeError(f"ECHO {endpoint} failed: {last}")


def parse(csv_text: str, state: str) -> pd.DataFrame:
    frame = pd.read_csv(io.StringIO(csv_text), dtype=str, keep_default_na=False)
    frame = frame.rename(columns=RENAME)
    frame["state"] = state.upper()
    return frame.reindex(columns=NAMES)


def fetch_state(state: str) -> pd.DataFrame:
    """Every individually permitted discharger ECHO lists for one state."""
    query = _get("get_facilities", {"output": "JSON", "p_st": state.upper(), "p_ptype": "NPD"}).json()
    qid = query["Results"]["QueryID"]
    download = _get("get_download", {"output": "CSV", "qid": qid,
                                     "qcolumns": ",".join(str(c) for c in COLUMNS)})
    return parse(download.text, state)


# No U.S. treatment works is designed for more than about 1,440 MGD (Stickney, Chicago).
# A larger figure in a flow field is a value entered in gallons per day.
MAX_PLAUSIBLE_MGD = 1500.0
MAX_AVERAGE_TO_DESIGN = 10.0


def clean_flow(values: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Flows in MGD with unit errors repaired, and a flag for the rows that were repaired.

    Permit records are typed in by hand, and some carry gallons per day in a
    field defined as million gallons per day. Anything at or above
    ``MAX_PLAUSIBLE_MGD`` is treated as gallons per day and divided by a million.
    """
    flow = pd.to_numeric(values, errors="coerce")
    flow = flow.where(flow > 0)
    wrong_unit = flow >= MAX_PLAUSIBLE_MGD
    return flow.where(~wrong_unit, flow / 1_000_000.0), wrong_unit.fillna(False)


# Some POTW-type permits cover a sewer system or its overflow points rather than a plant.
# They are recognised by name: a sewer-system phrase with no word for a treatment plant.
_SEWER_ONLY = r"COMBINED SEWER|\bCSO\b|\bCSS\b|COLLECTION SYSTEM|SEWER SYSTEM|OVERFLOW|WWCTS"
_PLANT_WORD = r"WWTP|WWTF|WPCP|WPCF|WRRF|WRF|WRP|STP|POTW|PLANT|TREATMENT|LAGOON|RECLAMATION"


def treatment_works(facilities: pd.DataFrame, utilization: float | None = None) -> pd.DataFrame:
    """Active treatment works with a usable flow estimate, one row per permit.

    ``flow_mgd`` is an estimate of average flow:

    - the reported actual average, where there is a credible one (an average
      more than ten times the design flow is not credible and is set aside);
    - otherwise the design flow times ``utilization``. Left as None,
      ``utilization`` is measured from this very table: total reported average
      over total design flow, across the plants that report both.

    ``flow_basis`` says which applied, ``flow_repaired`` marks rows where a unit
    error or an incredible average was corrected, and the measured utilization
    is stored in ``DataFrame.attrs["utilization"]``.
    """
    potw = facilities[(facilities["facility_type"] == "POTW")
                      & facilities["permit_status"].isin(ACTIVE_STATUSES)].copy()
    name = potw["name"].fillna("").str.upper()
    sewer_only = name.str.contains(_SEWER_ONLY, regex=True) & ~name.str.contains(_PLANT_WORD, regex=True)
    potw = potw[~sewer_only]
    for column in ("latitude", "longitude"):
        potw[column] = pd.to_numeric(potw[column], errors="coerce")
    potw["design_flow_mgd"], design_fixed = clean_flow(potw["design_flow_mgd"])
    potw["average_flow_mgd"], average_fixed = clean_flow(potw["average_flow_mgd"])
    design, actual = potw["design_flow_mgd"], potw["average_flow_mgd"]
    incredible = actual.notna() & design.notna() & (actual > MAX_AVERAGE_TO_DESIGN * design)
    actual = actual.where(~incredible)
    if utilization is None:
        both = actual.notna() & design.notna()
        utilization = float(actual[both].sum() / design[both].sum()) if both.any() else 1.0
        utilization = min(utilization, 1.0)
    potw["flow_mgd"] = actual.fillna(design * utilization)
    potw["flow_basis"] = actual.notna().map({True: "reported average", False: "design x utilization"})
    potw["flow_repaired"] = (design_fixed | average_fixed | incredible).to_numpy()
    potw = potw.dropna(subset=["flow_mgd"]).drop_duplicates("permit_id").reset_index(drop=True)
    potw.attrs["utilization"] = utilization
    potw.attrs["sewer_system_permits_excluded"] = int(sewer_only.sum())
    return potw


def load(states=STATES, cache_dir: str | Path = "data") -> pd.DataFrame:
    """Download (or read cached) permit records for the given states."""
    cache = Path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    frames = []
    for state in states:
        path = cache / f"echo_cwa_{state.upper()}.csv"
        if path.exists():
            frame = pd.read_csv(path, dtype=str, keep_default_na=False)
        else:
            frame = fetch_state(state)
            frame.to_csv(path, index=False)
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------------------- bulk export
BULK_URL = "https://echo.epa.gov/files/echodownloads/npdes_downloads.zip"
STATUS_CODES = {"EFF": "Effective", "ADC": "Admin Continued", "EXP": "Expired",
                "TRM": "Terminated", "RET": "Retired", "NON": "Not Needed", "PND": "Pending"}


def download_bulk(cache_dir: str | Path = "data") -> Path:
    """Fetch EPA's national NPDES export once (about 360 MB) and keep it."""
    path = Path(cache_dir) / "npdes_downloads.zip"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(BULK_URL, headers={"User-Agent": "wwrecover/0.1 (research)"})
        with urllib.request.urlopen(request, timeout=3600) as response, path.open("wb") as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
    return path


IN_FORCE = ("EFF", "ADC")


def combine_bulk(permits: pd.DataFrame, facilities: pd.DataFrame) -> pd.DataFrame:
    """Join the bulk permit and facility tables into the same layout ``load`` returns.

    The export holds every reissued version of every permit, and the newest
    version is not always the one in force: a renewal can sit at "expired"
    while the previous version is administratively continued. For each permit
    the version in force (effective or administratively continued) with the
    highest version number is used, or the newest version if none is in force.

    Flow fields are often filled on one version and left blank on the next, so
    a blank flow is taken from the most recent version that has one.
    Only individual permits (type NPD) in the 50 states and D.C. are kept.
    """
    permits = permits[permits["PERMIT_TYPE_CODE"] == "NPD"].copy()
    permits["version"] = pd.to_numeric(permits["VERSION_NMBR"], errors="coerce").fillna(0)
    permits["in_force"] = permits["PERMIT_STATUS_CODE"].isin(IN_FORCE)
    key = "EXTERNAL_PERMIT_NMBR"
    chosen = permits.sort_values(["in_force", "version"]).drop_duplicates(key, keep="last").set_index(key)
    for column in ("TOTAL_DESIGN_FLOW_NMBR", "ACTUAL_AVERAGE_FLOW_NMBR"):
        filled = permits[permits[column].astype(str).str.strip() != ""]
        latest = filled.sort_values("version").drop_duplicates(key, keep="last").set_index(key)[column]
        blank = chosen[column].astype(str).str.strip() == ""
        chosen.loc[blank, column] = latest.reindex(chosen.index[blank]).fillna("").to_numpy()
    chosen = chosen.reset_index()

    facilities = facilities.drop_duplicates("NPDES_ID")
    merged = chosen.merge(facilities, left_on=key, right_on="NPDES_ID", how="left")
    state = merged["STATE_CODE"].where(merged["STATE_CODE"].astype(str).str.len() == 2,
                                       merged[key].str[:2])
    out = pd.DataFrame({
        "permit_id": merged[key],
        "state": state,
        "name": merged["FACILITY_NAME"].fillna(merged["PERMIT_NAME"]),
        "county": merged["COUNTY_CODE"],
        "latitude": merged["GEOCODE_LATITUDE"],
        "longitude": merged["GEOCODE_LONGITUDE"],
        "design_flow_mgd": merged["TOTAL_DESIGN_FLOW_NMBR"],
        "average_flow_mgd": merged["ACTUAL_AVERAGE_FLOW_NMBR"],
        "facility_type": merged["FACILITY_TYPE_INDICATOR"],
        "permit_status": merged["PERMIT_STATUS_CODE"].map(STATUS_CODES).fillna(merged["PERMIT_STATUS_CODE"]),
        "major_minor": merged["MAJOR_MINOR_STATUS_FLAG"],
        "county_fips": "",
    })
    return out[out["state"].isin(STATES)].reindex(columns=NAMES).reset_index(drop=True)


def load_bulk(zip_path: str | Path | None = None, cache_dir: str | Path = "data") -> pd.DataFrame:
    """Every individually permitted discharger in the country, from the bulk export."""
    path = Path(zip_path) if zip_path else download_bulk(cache_dir)
    with zipfile.ZipFile(path) as archive:
        with archive.open("ICIS_PERMITS.csv") as handle:
            permits = pd.read_csv(handle, dtype=str, keep_default_na=False, encoding="latin-1", usecols=[
                "EXTERNAL_PERMIT_NMBR", "VERSION_NMBR", "FACILITY_TYPE_INDICATOR", "PERMIT_TYPE_CODE",
                "MAJOR_MINOR_STATUS_FLAG", "PERMIT_STATUS_CODE", "TOTAL_DESIGN_FLOW_NMBR",
                "ACTUAL_AVERAGE_FLOW_NMBR", "PERMIT_NAME"])
        with archive.open("ICIS_FACILITIES.csv") as handle:
            facilities = pd.read_csv(handle, dtype=str, keep_default_na=False, encoding="latin-1", usecols=[
                "NPDES_ID", "FACILITY_NAME", "COUNTY_CODE", "STATE_CODE", "GEOCODE_LATITUDE",
                "GEOCODE_LONGITUDE"])
    return combine_bulk(permits, facilities)
