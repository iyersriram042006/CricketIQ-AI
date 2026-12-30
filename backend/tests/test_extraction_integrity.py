"""Regression tests for extract_match_squads.py and extract_player_of_match.py."""
import csv
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
EXTRACTION_DIR = BACKEND / "scripts" / "Extraction"


def _load_module(name):
    path = EXTRACTION_DIR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


squads_mod = _load_module("extract_match_squads")
potm_mod = _load_module("extract_player_of_match")


def _write_match(raw_dir: Path, match_id: str, info: dict):
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"{match_id}.json").write_text(json.dumps({"info": info}))


def _read_csv(path: Path):
    with path.open(newline="") as handle:
        reader = csv.reader(handle)
        return next(reader), list(reader)


def test_match_squads_valid_dedup_and_cross_match_variants(tmp_path):
    raw = tmp_path / "raw"
    out = tmp_path / "processed" / "match_squads.csv"
    _write_match(
        raw,
        "100",
        {
            "players": {
                "Team A": ["Alpha", "Alpha", "Harmeet"],
                "Team B": ["Beta"],
            },
            "registry": {"people": {"Alpha": "p1", "Harmeet": "h1", "Beta": "p2"}},
        },
    )
    _write_match(
        raw,
        "101",
        {
            "players": {"Team A": ["A. Alpha", "Harmeet"]},
            "registry": {"people": {"A. Alpha": "p1", "Harmeet": "h2"}},
        },
    )

    result = squads_mod.extract_match_squads(str(raw), str(out))
    assert result == {"files": 2, "rows": 5, "deduped": 1}

    header, rows = _read_csv(out)
    assert header == ["Match ID", "Team Name", "Player ID", "Player Name"]
    assert rows == [
        ["100", "Team A", "p1", "Alpha"],
        ["100", "Team A", "h1", "Harmeet"],
        ["100", "Team B", "p2", "Beta"],
        ["101", "Team A", "p1", "A. Alpha"],
        ["101", "Team A", "h2", "Harmeet"],
    ]


@pytest.mark.parametrize(
    ("registry_people", "player_name", "expected_msg"),
    [
        ({}, "Alpha", "Match 200.*missing registry ID.*'Alpha'"),
        ({"Alpha": ""}, "Alpha", "Match 200.*invalid registry ID.*'Alpha'"),
        ({"Alpha": "   "}, "Alpha", "Match 200.*invalid registry ID.*'Alpha'"),
        ({"Alpha": None}, "Alpha", "Match 200.*invalid registry ID.*'Alpha'"),
        ({"Alpha": 12345}, "Alpha", "Match 200.*invalid registry ID.*'Alpha'"),
        ({"Alpha": "p1 "}, "Alpha", "Match 200.*invalid registry ID.*'Alpha'"),
        ({"Alpha": "p 1"}, "Alpha", "Match 200.*invalid registry ID.*'Alpha'"),
    ],
)
def test_match_squads_rejects_missing_or_invalid_registry_id_and_preserves_output(
    tmp_path, registry_people, player_name, expected_msg
):
    raw = tmp_path / "raw"
    out = tmp_path / "processed" / "match_squads.csv"
    out.parent.mkdir(parents=True)
    out.write_text("Match ID,Team Name,Player ID,Player Name\n1,Team A,keep1,Keep\n")
    original = out.read_text()

    _write_match(
        raw,
        "200",
        {
            "players": {"Team A": [player_name]},
            "registry": {"people": registry_people},
        },
    )

    with pytest.raises(ValueError, match=expected_msg):
        squads_mod.extract_match_squads(str(raw), str(out))

    assert out.read_text() == original
    assert list(out.parent.iterdir()) == [out]


@pytest.mark.parametrize(
    ("players_map", "registry_people", "expected_msg"),
    [
        (
            {"Team A": ["Alpha", "Alpha Alt"]},
            {"Alpha": "p1", "Alpha Alt": "p1"},
            "Match 300.*conflicting squad record for player ID 'p1'",
        ),
        (
            {"Team A": ["Alpha"], "Team B": ["Alpha"]},
            {"Alpha": "p1"},
            "Match 300.*conflicting squad record for player ID 'p1'",
        ),
        (
            {"Team A": ["Alpha"], "Team B": ["Alpha Alt"]},
            {"Alpha": "p1", "Alpha Alt": "p1"},
            "Match 300.*conflicting squad record for player ID 'p1'",
        ),
    ],
)
def test_match_squads_rejects_conflicting_player_id_records(
    tmp_path, players_map, registry_people, expected_msg
):
    raw = tmp_path / "raw"
    out = tmp_path / "processed" / "match_squads.csv"
    out.parent.mkdir(parents=True)
    out.write_text("EXISTING")

    _write_match(
        raw,
        "300",
        {"players": players_map, "registry": {"people": registry_people}},
    )

    with pytest.raises(ValueError, match=expected_msg):
        squads_mod.extract_match_squads(str(raw), str(out))
    assert out.read_text() == "EXISTING"


def test_match_squads_rejects_conflicting_player_name_mapping(tmp_path):
    """If duplicate (match_id, player_name) resolves to distinct player_ids, reject it."""
    raw = tmp_path / "raw"
    out = tmp_path / "processed" / "match_squads.csv"
    out.parent.mkdir(parents=True)
    out.write_text("EXISTING")

    class FlippingDict(dict):
        def __init__(self):
            super().__init__({"Alpha": "p1"})
            self._calls = 0

        def __getitem__(self, key):
            self._calls += 1
            return "p1" if self._calls == 1 else "p2"

    # Patch json.load to simulate a parsed payload returning distinct IDs for the same name.
    _write_match(raw, "301", {"players": {"Team A": ["Alpha"], "Team B": ["Alpha"]}})
    orig_load = squads_mod.json.load
    squads_mod.json.load = lambda _f: {
        "info": {
            "players": {"Team A": ["Alpha"], "Team B": ["Alpha"]},
            "registry": {"people": FlippingDict()},
        }
    }
    try:
        with pytest.raises(ValueError, match="Match 301.*conflicting squad record for player name 'Alpha'"):
            squads_mod.extract_match_squads(str(raw), str(out))
    finally:
        squads_mod.json.load = orig_load

    assert out.read_text() == "EXISTING"


def test_match_squads_cli_failure_exits_nonzero_and_preserves_file(tmp_path):
    project = tmp_path / "project"
    shutil.copytree(BACKEND / "scripts", project / "backend" / "scripts")
    raw = project / "data" / "raw"
    out = project / "data" / "processed" / "match_squads.csv"
    out.parent.mkdir(parents=True)
    out.write_text("KEEP_ME\n")
    _write_match(raw, "400", {"players": {"Team A": ["Ghost"]}, "registry": {"people": {}}})

    proc = subprocess.run(
        [sys.executable, str(project / "backend" / "scripts" / "Extraction" / "extract_match_squads.py")],
        cwd=project / "backend",
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "Match 400" in proc.stderr and "Ghost" in proc.stderr
    assert out.read_text() == "KEEP_ME\n"


def test_player_of_match_valid_dedup_joint_awards_and_skips_missing(tmp_path):
    raw = tmp_path / "raw"
    out = tmp_path / "processed" / "player_of_match.csv"
    _write_match(
        raw,
        "500",
        {
            "player_of_match": ["Alpha", "Beta", "Alpha"],
            "registry": {"people": {"Alpha": "p1", "Beta": "p2"}},
        },
    )
    _write_match(raw, "501", {"player_of_match": [], "registry": {"people": {}}})
    _write_match(raw, "502", {"registry": {"people": {}}})

    result = potm_mod.extract_player_of_match(str(raw), str(out))
    assert result == {"files": 3, "rows": 2, "deduped": 1}

    header, rows = _read_csv(out)
    assert header == ["Match ID", "Player ID", "Player Name"]
    assert rows == [
        ["500", "p1", "Alpha"],
        ["500", "p2", "Beta"],
    ]


@pytest.mark.parametrize(
    ("registry_people", "player_name", "expected_msg"),
    [
        ({}, "Alpha", "Match 600.*missing registry ID.*'Alpha'"),
        ({"Alpha": ""}, "Alpha", "Match 600.*invalid registry ID.*'Alpha'"),
        ({"Alpha": "  "}, "Alpha", "Match 600.*invalid registry ID.*'Alpha'"),
        ({"Alpha": None}, "Alpha", "Match 600.*invalid registry ID.*'Alpha'"),
        ({"Alpha": 99}, "Alpha", "Match 600.*invalid registry ID.*'Alpha'"),
    ],
)
def test_player_of_match_rejects_missing_or_invalid_registry_id_and_preserves_output(
    tmp_path, registry_people, player_name, expected_msg
):
    raw = tmp_path / "raw"
    out = tmp_path / "processed" / "player_of_match.csv"
    out.parent.mkdir(parents=True)
    out.write_text("Match ID,Player ID,Player Name\n1,keep1,Keep\n")
    original = out.read_text()

    _write_match(
        raw,
        "600",
        {"player_of_match": [player_name], "registry": {"people": registry_people}},
    )

    with pytest.raises(ValueError, match=expected_msg):
        potm_mod.extract_player_of_match(str(raw), str(out))

    assert out.read_text() == original
    assert list(out.parent.iterdir()) == [out]


def test_player_of_match_rejects_conflicting_name_for_same_player_id(tmp_path):
    raw = tmp_path / "raw"
    out = tmp_path / "processed" / "player_of_match.csv"
    out.parent.mkdir(parents=True)
    out.write_text("EXISTING")

    _write_match(
        raw,
        "700",
        {
            "player_of_match": ["Alpha", "Alpha Alt"],
            "registry": {"people": {"Alpha": "p1", "Alpha Alt": "p1"}},
        },
    )

    with pytest.raises(
        ValueError,
        match="Match 700.*conflicting Player of the Match record for player ID 'p1'",
    ):
        potm_mod.extract_player_of_match(str(raw), str(out))

    assert out.read_text() == "EXISTING"


def test_player_of_match_cli_failure_exits_nonzero_and_preserves_file(tmp_path):
    project = tmp_path / "project"
    shutil.copytree(BACKEND / "scripts", project / "backend" / "scripts")
    raw = project / "data" / "raw"
    out = project / "data" / "processed" / "player_of_match.csv"
    out.parent.mkdir(parents=True)
    out.write_text("KEEP_ME\n")
    _write_match(raw, "800", {"player_of_match": ["Ghost"], "registry": {"people": {}}})

    proc = subprocess.run(
        [sys.executable, str(project / "backend" / "scripts" / "Extraction" / "extract_player_of_match.py")],
        cwd=project / "backend",
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "Match 800" in proc.stderr and "Ghost" in proc.stderr
    assert out.read_text() == "KEEP_ME\n"
