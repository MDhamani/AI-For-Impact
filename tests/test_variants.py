"""Tests for the defect variants and name pools (benchgen/variants.py, benchgen/names.py).

test_benchgen checks the frozen 260-packet benchmark as a whole. These check each
variant on its own, across many seeds, so a variant that stops planting its defect
(or plants a second one) fails with its name in the test id.
"""

import random

import pytest

from courtside.benchgen.build import COURTS, build_clean
from courtside.benchgen.names import FIRST_NAMES, SURNAMES
from courtside.benchgen.variants import (
    APPLY_ORDER,
    D13_CLAUSES,
    INCOMPATIBLE,
    MVP_CODES,
    VARIANTS,
    Variant,
    case_number_digit,
    case_number_month,
    court_swap,
    middle_initial_added,
    parties_swapped,
    typo,
)
from courtside.packet import Caption, DocType
from courtside.prescan import run_prescan
from courtside.rules import load_rules
from courtside.taxonomy import load_taxonomy

SEEDS = range(25)
ALL_VARIANTS = [v for vs in VARIANTS.values() for v in vs]
TAXONOMY = load_taxonomy()


def flagged(packet) -> set[str]:
    load_rules()
    flags, _ = run_prescan(packet, TAXONOMY)
    return {f.code for f in flags}


def planted(variant: Variant, seed: int):
    rng = random.Random(seed)
    packet = build_clean(rng, f"t-{seed:04d}", **variant.requires)
    touched = variant.apply(packet, rng)
    return packet, touched


def caption(**over) -> Caption:
    base = dict(
        petitioner="Avery Miller",
        respondent="Jordan Reyes",
        case_number="02D08-2603-DC-000123",
        court=next(iter(COURTS)),
    )
    return Caption(**{**base, **over})


# --- registry shape ---


def test_registry_codes_match_mvp_scope():
    assert set(MVP_CODES) == {"D1", "D2", "D4", "D5", "D7", "D13"}


def test_apply_order_covers_every_code_once():
    assert sorted(APPLY_ORDER) == sorted(MVP_CODES)
    assert APPLY_ORDER[-1] == "D7"


def test_variant_names_unique_per_code():
    for code, variants in VARIANTS.items():
        names = [v.name for v in variants]
        assert len(names) == len(set(names)), code
        assert all(v.code == code for v in variants)


def test_every_code_has_visible_and_held_out_variants():
    for code, variants in VARIANTS.items():
        assert any(not v.held_out for v in variants), code
        assert any(v.held_out for v in variants), code


def test_incompatible_pairs_are_real_codes():
    for pair in INCOMPATIBLE:
        assert pair <= set(MVP_CODES)


# --- each variant plants exactly its own code ---


@pytest.mark.parametrize("variant", ALL_VARIANTS, ids=lambda v: f"{v.code}-{v.name}")
def test_variant_plants_only_its_code(variant):
    for seed in SEEDS:
        packet, _ = planted(variant, seed)
        assert flagged(packet) == {variant.code}, (variant.name, seed)


@pytest.mark.parametrize("variant", ALL_VARIANTS, ids=lambda v: f"{v.code}-{v.name}")
def test_variant_reports_a_real_doc_type(variant):
    valid = {t.value for t in DocType}
    for seed in SEEDS:
        _, touched = planted(variant, seed)
        if variant.code == "D1":
            assert touched is None  # metadata-only defect
        else:
            assert touched in valid


@pytest.mark.parametrize("variant", ALL_VARIANTS, ids=lambda v: f"{v.code}-{v.name}")
def test_variant_is_deterministic_per_seed(variant):
    a, _ = planted(variant, 7)
    b, _ = planted(variant, 7)
    assert a == b


def test_clean_packets_with_variant_requirements_flag_nothing():
    for requires in ({}, {"support_ordered": True}, {"money_judgment": False}):
        for seed in SEEDS:
            packet = build_clean(random.Random(seed), f"c-{seed:04d}", **requires)
            assert flagged(packet) == set(), (requires, seed)


# --- caption edits ---


def test_typo_changes_one_surname_letter():
    for seed in SEEDS:
        out = typo("Avery Miller", random.Random(seed))
        first, last = out.split(" ")
        assert first == "Avery" and len(last) == len("Miller")
        diffs = [i for i, (x, y) in enumerate(zip(last, "Miller")) if x != y]
        assert len(diffs) == 1 and diffs[0] > 0  # first letter is never touched


def test_typo_keeps_multi_word_first_names():
    out = typo("Ana Rosa Garcia", random.Random(1))
    assert out.startswith("Ana Rosa ") and out != "Ana Rosa Garcia"


def test_case_number_digit_changes_one_sequence_digit():
    for seed in SEEDS:
        c = caption()
        case_number_digit(c, random.Random(seed))
        head, seq = c.case_number.rsplit("-", 1)
        assert head == "02D08-2603-DC"
        assert sum(x != y for x, y in zip(seq, "000123")) == 1


@pytest.mark.parametrize(
    "before, after",
    [
        ("02D08-2603-DC-000123", "02D08-2604-DC-000123"),
        ("02D08-2612-DC-000123", "02D08-2701-DC-000123"),  # December rolls the year
        ("02D08-2601-DC-000123", "02D08-2602-DC-000123"),
    ],
)
def test_case_number_month(before, after):
    c = caption(case_number=before)
    case_number_month(c, random.Random(0))
    assert c.case_number == after


def test_court_swap_picks_another_known_court():
    for court in COURTS:
        c = caption(court=court)
        court_swap(c, random.Random(0))
        assert c.court != court and c.court in COURTS


def test_parties_swapped():
    c = caption()
    parties_swapped(c, random.Random(0))
    assert (c.petitioner, c.respondent) == ("Jordan Reyes", "Avery Miller")


def test_middle_initial_added_touches_one_party():
    for seed in SEEDS:
        c = caption()
        middle_initial_added(c, random.Random(seed))
        changed = [n for n, orig in ((c.petitioner, "Avery Miller"), (c.respondent, "Jordan Reyes")) if n != orig]
        assert len(changed) == 1
        first, initial, last = changed[0].split(" ")
        assert len(initial) == 2 and initial.endswith(".") and initial[0].isupper()


# --- D13 text ---


def test_d13_clauses_fill_every_placeholder():
    for name, template in D13_CLAUSES.items():
        out = template.format(payer="Petitioner", payee="Respondent", amount="1,000.00")
        assert "{" not in out and "}" not in out, name


# --- name pools ---


@pytest.mark.parametrize("pool", [FIRST_NAMES, SURNAMES], ids=["first", "surname"])
def test_name_pool_is_clean(pool):
    assert len(pool) == len(set(pool))
    assert all(n.isalpha() and n[0].isupper() for n in pool)


def test_surnames_long_enough_to_typo():
    # typo() picks an index from 1 to len-1, so a one-letter surname would crash it
    assert all(len(s) >= 2 for s in SURNAMES)
