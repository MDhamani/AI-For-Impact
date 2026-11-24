"""Assemble the 260-packet benchmark from a seed (ADR 0009 counts).

| Set           | Count                        |
| ------------- | ---------------------------- |
| single defect | 30 per code x 6 codes = 180  |
| clean         | 60                           |
| multi defect  | 20, with 2-3 codes each      |

Per code, 20 single-defect instances use visible variants and 10 use held-out ones.
"""

import random
from dataclasses import dataclass

from pydantic import BaseModel

from courtside.benchgen.build import build_clean
from courtside.benchgen.variants import APPLY_ORDER, INCOMPATIBLE, MVP_CODES, VARIANTS, Variant
from courtside.packet import Packet

PER_CODE = 30
HELD_OUT_PER_CODE = 10
CLEAN = 60
MULTI = 20


class PlantedDefect(BaseModel):
    code: str
    variant: str
    held_out: bool
    document: str | None


class Label(BaseModel):
    packet_id: str
    set: str  # "clean", "single" or "multi"
    defects: list[PlantedDefect]


@dataclass
class Benchmark:
    seed: int
    packets: list[Packet]
    labels: list[Label]


def spread(variants: list[Variant], n: int) -> list[Variant]:
    # cycle through variants so each gets an even share of the n instances
    return [variants[i % len(variants)] for i in range(n)]


def merged_requirements(variants: list[Variant]) -> dict[str, bool] | None:
    """Combine build_clean inputs; None if two variants need opposite things."""
    merged: dict[str, bool] = {}
    for v in variants:
        for key, value in v.requires.items():
            if merged.get(key, value) != value:
                return None
            merged[key] = value
    return merged


def single_plans() -> list[tuple[str, list[Variant]]]:
    plans = []
    for code in MVP_CODES:
        visible = [v for v in VARIANTS[code] if not v.held_out]
        held_out = [v for v in VARIANTS[code] if v.held_out]
        chosen = spread(visible, PER_CODE - HELD_OUT_PER_CODE) + spread(held_out, HELD_OUT_PER_CODE)
        plans += [("single", [v]) for v in chosen]
    return plans


def multi_plan(rng: random.Random) -> list[Variant]:
    while True:
        codes = rng.sample(MVP_CODES, rng.choice([2, 2, 3]))
        if any(pair <= set(codes) for pair in INCOMPATIBLE):
            continue
        variants = [rng.choice(VARIANTS[c]) for c in codes]
        if merged_requirements(variants) is not None:
            return sorted(variants, key=lambda v: APPLY_ORDER.index(v.code))


def new_id(rng: random.Random, taken: set[str]) -> str:
    # opaque IDs: nothing in the ID hints at the set or code
    while (packet_id := f"bm-{rng.getrandbits(32):08x}") in taken:
        pass
    taken.add(packet_id)
    return packet_id


def plant(rng: random.Random, packet_id: str, set_name: str, variants: list[Variant]) -> tuple[Packet, Label]:
    requires = merged_requirements(variants)
    assert requires is not None, "plans are built compatible"
    packet = build_clean(rng, packet_id, **requires)
    defects = []
    for v in sorted(variants, key=lambda v: APPLY_ORDER.index(v.code)):
        touched = v.apply(packet, rng)
        defects.append(PlantedDefect(code=v.code, variant=v.name, held_out=v.held_out, document=touched))
    # re-validate: mutation skips pydantic, so prove the result is still a valid packet
    packet = Packet.model_validate(packet.model_dump())
    return packet, Label(packet_id=packet_id, set=set_name, defects=defects)


def generate(seed: int) -> Benchmark:
    rng = random.Random(seed)
    plans = single_plans()
    plans += [("clean", []) for _ in range(CLEAN)]
    plans += [("multi", multi_plan(rng)) for _ in range(MULTI)]
    rng.shuffle(plans)

    taken: set[str] = set()
    packets, labels = [], []
    for set_name, variants in plans:
        packet, label = plant(rng, new_id(rng, taken), set_name, variants)
        packets.append(packet)
        labels.append(label)
    return Benchmark(seed=seed, packets=packets, labels=labels)
