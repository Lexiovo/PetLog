"""insight 规则引擎单测（直接测 mock_insight，不走 HTTP）。"""
from app.services.insight import InsightInput, mock_insight


def make_input(**over) -> InsightInput:
    base = dict(
        pet_name="可乐", species="cat", breed="英短", age_years=3, weight_kg=4.2,
        neutered=True, today="2025-09-10",
        weight_log=[
            {"date": "2025-06-01", "kg": 4.0},
            {"date": "2025-09-01", "kg": 4.2},
        ],
        records=[],
    )
    base.update(over)
    return InsightInput(**base)


def test_temp_out_of_range_is_danger():
    ins = mock_insight(make_input(records=[
        {"kind": "temp", "title": "t", "date": "2025-09-05", "tempC": 39.8},
    ]))
    assert ins["priority"] == "P0"
    assert ins["signals"][0]["level"] == "danger"
    assert "39.8" in ins["summary"]


def test_overdue_vaccine_is_danger():
    ins = mock_insight(make_input(records=[
        {"kind": "vaccine", "title": "猫三联", "date": "2024-11-20", "nextDueDate": "2025-08-01"},
    ]))
    assert ins["priority"] == "P0"
    assert any(s["id"] == "vaccine-overdue" for s in ins["signals"])


def test_stable_profile_high_score():
    ins = mock_insight(make_input(records=[
        {"kind": "temp", "title": "t", "date": "2025-09-05", "tempC": 38.5},
        {"kind": "poop", "title": "p", "date": "2025-09-08", "stoolScore": 3},
        {"kind": "deworm", "title": "驱虫", "date": "2025-08-15", "dewormScope": "both"},
    ]))
    assert ins["priority"] == "P1"
    assert ins["score"] >= 8


def test_no_weight_data_warns():
    ins = mock_insight(make_input(weight_log=[]))
    assert any(s["id"] == "weight-no-data" for s in ins["signals"])
