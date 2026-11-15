"""The demo samples load, and the pre-scan flags what samples/README.md says it does."""

import re
from pathlib import Path

import pytest

from courtside.packet import load_packet
from courtside.prescan import run_prescan
from courtside.taxonomy import load_taxonomy

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
TAXONOMY = load_taxonomy()


def readme_rows() -> dict[str, set[str]]:
    """File name -> codes from the README table's last column ('none' means empty)."""
    rows = {}
    for line in (SAMPLES / "README.md").read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 3 and cells[0].endswith(".json"):
            flagged = cells[2].split()[0]
            rows[cells[0]] = set() if flagged == "none" else set(flagged.split(","))
    return rows


def test_every_sample_is_in_the_readme_and_back():
    files = {p.name for p in SAMPLES.glob("*.json")}
    assert files == set(readme_rows())
    assert len(files) >= 8


@pytest.mark.parametrize("name", sorted(readme_rows()))
def test_sample_loads_and_prescan_matches_readme(name):
    packet = load_packet(SAMPLES / name)
    assert packet.packet_id == name.removesuffix(".json")
    flags, record = run_prescan(packet, TAXONOMY)
    assert not record.errored
    assert {f.code for f in flags if f.superseded_by is None} == readme_rows()[name]


def test_packet_ids_are_opaque():
    # an ID shown to a blind reviewer must not name a code or hint at the defect (contract section 2)
    code_token = re.compile(r"^(?:[a-d]\d{1,2}|adv\d+)$", re.IGNORECASE)
    hint_words = ("clean", "miss", "defect", "waiver", "worksheet", "caption", "arrear", "early", "unsigned")
    for path in SAMPLES.glob("*.json"):
        packet_id = load_packet(path).packet_id
        for token in re.split(r"[^A-Za-z0-9]+", packet_id):
            assert not code_token.match(token), packet_id
        assert not any(w in packet_id.lower() for w in hint_words), packet_id
        assert re.fullmatch(r"demo-\d\d", packet_id), packet_id
