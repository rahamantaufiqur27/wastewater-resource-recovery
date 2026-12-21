from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from wwrecover import data, recovery

CSV = ('"CWPName","SourceID","FacCountyName","FacLat","FacLong","CWPTotalDesignFlowNmbr",'
       '"CWPActualAverageFlowNmbr","CWPFacilityTypeIndicator","CWPPermitStatusDesc",'
       '"CWPMajorMinorStatusFlag","CWPFIPSCode"\n'
       '"CITY OF ALPHA","XX0000001","ADAMS","30.1","-94.1","12","9.1","POTW","Effective","M","48001"\n'
       '"TOWN OF BETA","XX0000002","ADAMS","30.2","-94.2","0.5","","POTW","Admin Continued","N","48001"\n'
       '"GAMMA CHEMICAL","XX0000003","BAKER","30.3","-94.3","3","2","NON-POTW","Effective","M","48003"\n'
       '"OLD DELTA PLANT","XX0000004","BAKER","30.4","-94.4","4","3","POTW","Terminated","N","48003"\n'
       '"EPSILON MUD","XX0000005","BAKER","30.5","-94.5","","","POTW","Effective","N","48003"\n'
       '"CITY OF ALPHA","XX0000001","ADAMS","30.1","-94.1","12","9.1","POTW","Effective","M","48001"\n')


def test_treatment_works_keeps_active_potws_with_flow():
    works = data.treatment_works(data.parse(CSV, "xx"))
    assert list(works["permit_id"]) == ["XX0000001", "XX0000002"]     # duplicates and others dropped
    assert (works["state"] == "XX").all()
    alpha, beta = works.iloc[0], works.iloc[1]
    assert alpha["flow_mgd"] == 9.1 and alpha["flow_basis"] == "reported average"
    # Beta reports no average: design flow times the utilization measured from Alpha (9.1 / 12)
    assert works.attrs["utilization"] == pytest.approx(9.1 / 12)
    assert beta["flow_mgd"] == pytest.approx(0.5 * 9.1 / 12)
    assert beta["flow_basis"] == "design x utilization"
    fixed = data.treatment_works(data.parse(CSV, "xx"), utilization=1.0)
    assert fixed.iloc[1]["flow_mgd"] == 0.5


def facility(permit, name, design, average, status="Effective", kind="POTW"):
    return {"permit_id": permit, "state": "XX", "name": name, "county": "", "latitude": "30",
            "longitude": "-94", "design_flow_mgd": design, "average_flow_mgd": average,
            "facility_type": kind, "permit_status": status, "major_minor": "M", "county_fips": ""}


def test_unit_errors_and_incredible_averages_are_repaired():
    frame = pd.DataFrame([
        facility("A", "CITY WWTP", "8360000", ""),            # gallons per day in an MGD field
        facility("B", "SCHOOL WWTP", "0.0035", "1497"),       # average 400,000 times the design
        facility("C", "TOWN STP", "2", "1.5"),
        facility("D", "CITY COMBINED SEWER OVERFLOWS", "100", ""),      # not a plant
        facility("E", "RIVER WWTP & COMBINED SEWER SYSTEM", "40", "30"),  # a plant, kept
    ])
    works = data.treatment_works(frame, utilization=1.0).set_index("permit_id")
    assert "D" not in works.index and "E" in works.index
    assert works.attrs["sewer_system_permits_excluded"] == 1
    assert works.loc["A", "flow_mgd"] == pytest.approx(8.36)
    assert works.loc["B", "flow_mgd"] == pytest.approx(0.0035)
    assert works.loc["B", "flow_basis"] == "design x utilization"
    assert works["flow_repaired"].to_dict() == {"A": True, "B": True, "C": False, "E": False}


def test_bulk_export_uses_the_version_in_force_and_backfills_flows():
    permits = pd.DataFrame([
        # renewal sits at "expired" while the previous version is administratively continued
        ("AA0000001", "3", "POTW", "NPD", "M", "ADC", "450", "", "CITY PLANT"),
        ("AA0000001", "4", "POTW", "NPD", "M", "EXP", "450", "219", "CITY PLANT"),
        # flow only on an old version
        ("AA0000002", "2", "POTW", "NPD", "M", "EXP", "930", "", "BIG PLANT"),
        ("AA0000002", "4", "POTW", "NPD", "M", "ADC", "", "", "BIG PLANT"),
        ("AA0000003", "1", "POTW", "NPD", "N", "TRM", "5", "4", "CLOSED PLANT"),
        ("AA0000004", "1", "POTW", "GPC", "N", "EFF", "5", "4", "GENERAL PERMIT"),
        ("ZZ0000005", "1", "POTW", "NPD", "N", "EFF", "5", "4", "TERRITORY PLANT"),
    ], columns=["EXTERNAL_PERMIT_NMBR", "VERSION_NMBR", "FACILITY_TYPE_INDICATOR", "PERMIT_TYPE_CODE",
                "MAJOR_MINOR_STATUS_FLAG", "PERMIT_STATUS_CODE", "TOTAL_DESIGN_FLOW_NMBR",
                "ACTUAL_AVERAGE_FLOW_NMBR", "PERMIT_NAME"])
    facilities = pd.DataFrame({
        "NPDES_ID": ["AA0000001", "AA0000002", "AA0000003"],
        "FACILITY_NAME": ["CITY WWTP", "BIG WWTP", "CLOSED WWTP"], "COUNTY_CODE": ["AA001"] * 3,
        "STATE_CODE": ["AL", "AL", "AL"], "GEOCODE_LATITUDE": ["30"] * 3, "GEOCODE_LONGITUDE": ["-88"] * 3})
    table = data.combine_bulk(permits, facilities).set_index("permit_id")
    assert set(table.index) == {"AA0000001", "AA0000002", "AA0000003"}   # GPC and ZZ dropped
    assert table.loc["AA0000001", "permit_status"] == "Admin Continued"
    assert table.loc["AA0000001", "average_flow_mgd"] == "219"            # backfilled from v4
    assert table.loc["AA0000002", "design_flow_mgd"] == "930"             # backfilled from v2
    works = data.treatment_works(table.reset_index())
    assert set(works["permit_id"]) == {"AA0000001", "AA0000002"}          # terminated plant excluded


def test_epa_rule_of_thumb_reproduces_the_modelled_plant():
    # EPA's modelled 9.1 MGD plant: 234 kW electric, about 22 MMBtu/day heat.
    assert recovery.electric_capacity_kw(9.1) == pytest.approx(234, abs=3)
    assert recovery.thermal_mmbtu_per_day(9.1) == pytest.approx(22, abs=0.5)


def test_epa_national_estimate_is_reproduced():
    # EPA Table 7: 15,795 MGD at plants with digesters and no CHP -> 411 MW, 37,908 MMBtu/day.
    assert 15_795 * recovery.KW_PER_MGD / 1000 == pytest.approx(411, abs=1)
    assert 15_795 * recovery.MMBTU_PER_DAY_PER_MGD == pytest.approx(37_908, abs=1)


def test_no_chp_below_one_mgd():
    assert recovery.electric_capacity_kw(0.99) == 0.0
    assert recovery.electric_capacity_kw(1.0) == 26.0
    assert list(recovery.electric_capacity_kw([0.2, 2.0])) == [0.0, 52.0]


def test_digester_share_follows_epa_size_classes():
    flows = [0.5, 1.0, 4.9, 5.0, 15, 30, 60, 80, 150, 250]
    expected = [0.0, 0.41, 0.41, 0.51, 0.57, 0.60, 0.73, 0.68, 0.77, 0.76]
    assert list(recovery.digester_share(flows)) == pytest.approx(expected)
    assert recovery.digester_share(12.0) == 0.57


def test_nutrient_load_arithmetic():
    # 1 MGD at 1 mg/L is 8.34 lb/day -> 8.34 * 365 / 2000 short tons a year
    assert recovery.nutrient_load_tons_per_year(1.0, 1.0) == pytest.approx(1.52205)
    assert recovery.nutrient_load_tons_per_year(10.0, 40.0) == pytest.approx(608.82)


def test_assess_and_summarize():
    plants = pd.DataFrame({"state": ["AA", "AA", "BB"], "flow_mgd": [0.5, 10.0, 100.0]})
    assessed = recovery.assess(plants, "medium")
    assert list(assessed["size_class"]) == ["under 1", "10 to 20", "100 and over"]
    assert list(assessed["chp_eligible"]) == [False, True, True]
    total = recovery.summarize(assessed).iloc[0]
    assert total["plants"] == 3 and total["plants_1mgd_plus"] == 2
    assert total["electric_mw_upper"] == pytest.approx(110 * 26 / 1000)
    assert total["electric_mw_expected"] == pytest.approx((10 * 0.57 + 100 * 0.77) * 26 / 1000)
    assert total["electric_mw_expected"] < total["electric_mw_upper"]
    by_state = recovery.summarize(assessed, by="state").set_index("state")
    assert by_state.loc["AA", "plants"] == 2
    assert by_state["flow_mgd"].sum() == pytest.approx(110.5)
    stronger = recovery.assess(plants, "high")
    assert (stronger["phosphorus_tons_yr"] > assessed["phosphorus_tons_yr"]).all()
    assert np.isclose(stronger["electric_kw"], assessed["electric_kw"]).all()
