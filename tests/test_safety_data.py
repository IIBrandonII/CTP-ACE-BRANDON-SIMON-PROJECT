"""Tests for the scoring in safety_data.py. Run with: python -m pytest"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import safety_data as sd  # noqa: E402


def test_haversine_one_degree_of_latitude():
    assert sd.haversine(40.0, -74.0, 41.0, -74.0) == pytest.approx(69.1, abs=0.1)


def test_severity_weights():
    assert sd.severity(1, 0, 0) == sd.W_INVOLVED
    assert sd.severity(1, 1, 0) == sd.W_INVOLVED + sd.W_INJURED
    assert sd.severity(2, 1, 1) == 2 * sd.W_INVOLVED + sd.W_INJURED + sd.W_KILLED


def test_percentile_score_lower_is_better():
    scores = sd.percentile_score(pd.Series([5.0, 50.0, 500.0, np.nan]))
    assert scores[0] == 100  # fewest crashes gets exactly 100
    assert scores[0] > scores[1] > scores[2]
    assert np.isnan(scores[3])  # missing data stays missing


def test_percentile_score_ties_share_a_score():
    scores = sd.percentile_score(pd.Series([10.0, 10.0, 20.0]))
    assert scores[0] == scores[1] == 100
    assert scores[2] < 100


@pytest.mark.parametrize("date, time, expected", [
    ("2024-10-07", "07:45", True),   # Monday morning in October
    ("2024-10-07", "7:32", True),    # times in the data aren't always zero-padded
    ("2024-10-07", "15:10", True),   # afternoon dismissal
    ("2024-10-07", "12:00", False),  # midday
    ("2024-10-07", "09:00", False),  # window end is exclusive
    ("2024-10-05", "07:45", False),  # Saturday
    ("2024-07-08", "07:45", False),  # summer break
])
def test_is_commute(date, time, expected):
    result = sd.is_commute(pd.Series(pd.to_datetime([date])), pd.Series([time]))
    assert bool(result.iloc[0]) is expected


def test_name_key_matches_loose_spellings():
    assert sd.name_key("Urban Assembly Academy of Government and Law, The") == \
        sd.name_key("The Urban Assembly Academy of Government and Law")
    assert sd.name_key("I.S. 30") == sd.name_key("IS 30")


def test_count_within_radius_and_weights():
    schools = pd.DataFrame({"lat": [40.70, 40.80], "lon": [-74.00, -74.00]})
    # one point right at school 0, one about 0.14 mi away, one far from both
    lat = np.array([40.700, 40.702, 40.750])
    lon = np.array([-74.000, -74.000, -74.000])
    assert sd.count_within(schools, lat, lon, 0.25).tolist() == [2, 0]
    assert sd.count_within(schools, lat, lon, 0.25, weights=[1, 5, 9]).tolist() == [6, 0]


def test_rank_orders_by_nearby_crashes_then_zip_rate():
    schools = pd.DataFrame({
        "name": ["A", "B", "C"], "zip": [1, 2, 3],
        "near_weighted": [30.0, 10.0, 10.0],
    })
    zips = pd.DataFrame({"zip_involved": [5, 9, 2], "zip_injured": [0, 0, 0], "zip_killed": [0, 0, 0],
                         "zip_ped_or_bike": [0, 0, 0], "zip_children": [1000, 1000, 1000],
                         "zip_rate": [5.0, 9.0, 2.0]}, index=[1, 2, 3])
    ranked = sd.rank(schools, zips)
    assert ranked["name"].tolist() == ["C", "B", "A"]  # B and C tie nearby; C's ZIP has the lower rate
    assert ranked["safety_rank"].tolist() == [1, 2, 3]
    assert ranked.loc[0, "safety_score"] == 100


def test_focus_tags():
    assert "STEM" in sd.focus_tags("High School for Math, Science and Engineering")
    assert sd.focus_tags("P.S. 123") == "General academics"


def test_monthly_trend_drops_partial_months():
    dates = pd.to_datetime(["2024-01-15", "2024-02-01", "2024-02-20", "2024-03-01", "2024-04-10"])
    victims = pd.DataFrame({"date": dates, "borough": ["Queens"] * 5})
    trend = sd.monthly_trend(victims)
    # January starts mid-month and April ends mid-month, so only February and March are kept
    assert trend["months"] == ["2024-02", "2024-03"]
    assert trend["series"]["Queens"] == [2, 1]
