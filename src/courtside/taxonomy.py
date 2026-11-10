"""Pydantic models for the reason-code taxonomy (ADR 0008).

Bad tiers, typos and broken hard rules fail when the JSON is loaded.
"""

import json
from collections import Counter
from enum import StrEnum
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

# one regex source: Pydantic enforces it and it lands in the JSON Schema
SEMVER_PATTERN = r"^\d+\.\d+\.\d+$"

# this file is <repo>/src/courtside/taxonomy.py, so parents[2] is the repo root
# assumes the repo layout (editable install); apps should pass their own path
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "taxonomy" / "reason-codes-v0.1.json"
# generated JSON Schema sits beside the data file
SCHEMA_PATH = DEFAULT_PATH.parent / "reason-codes.schema.json"


class Tier(StrEnum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"
    ADVISORY = "advisory"


class Method(StrEnum):
    RULE = "rule"
    LLM = "llm"
    HYBRID = "hybrid"
    MANUAL = "manual"


class Status(StrEnum):
    ACTIVE = "active"
    PROVISIONAL = "provisional"
    ADVISORY = "advisory"
    RETIRED = "retired"


class _Strict(BaseModel):
    # extra="forbid" so a typo'd key in the JSON fails instead of being dropped
    model_config = ConfigDict(extra="forbid")


class Source(_Strict):
    instrument: str = Field(
        description="The rule, statute or form this code comes from, e.g. 'TR 88'."
    )
    pinpoint: str | None = Field(
        description="Exact subsection or page, e.g. '(A)(2)'. Null if none."
    )
    url: str | None = Field(description="Link to the official text. Null if none.")
    verified: bool = Field(
        description="True once the citation was checked against the official source."
    )


class ReasonCode(_Strict):
    """One defect code.

    Cross-field rules (tier A must be manual, critical only if active, advisory
    tier and status go together) are enforced at load time in Python. They are
    not expressible in the exported JSON Schema, which checks structure only.
    """

    code: str = Field(description="Short unique ID for the code, e.g. 'D4'.")
    tier: Tier = Field(description="Tier of the code: A, B, C, D or advisory.")
    outcome: str = Field(
        description="What happens to the packet when this code applies."
    )
    title: str = Field(description="Short name of the defect.")
    defect: str = Field(description="Plain-language description of the defect.")
    sources: list[Source] = Field(
        description="Rules or forms that back this code. At least one is required."
    )
    method: Method = Field(
        description="How the check is done: rule, llm, hybrid or manual."
    )
    status: Status = Field(
        description="active, provisional, advisory or retired."
    )
    critical: bool = Field(
        default=False,
        description="Counts toward the critical-code recall gate (D1, D2, D4). Active codes only.",
    )
    prescan_may_raise: bool = Field(
        description="Whether the AI pre-scan may flag this code. Always false for tier A."
    )
    open_question: str | None = Field(
        description="Unresolved question about this code. Null if none."
    )
    comment_template: str = Field(
        description="Wording staff can use when they cite this code."
    )
    precedence: int | None = Field(
        description="Lower wins when codes overlap; null if no overlap."
    )

    @model_validator(mode="after")
    def _check_hard_rules(self) -> Self:
        # no source, no code
        if not self.sources:
            raise ValueError(f"{self.code}: needs at least one source")
        # pre-scan never raises tier A; staff code those by hand
        if self.tier == Tier.A:
            if self.method != Method.MANUAL:
                raise ValueError(f"{self.code}: tier A must use method 'manual'")
            if self.prescan_may_raise:
                raise ValueError(f"{self.code}: tier A needs prescan_may_raise false")
        # only active codes can enter the D1/D2/D4 recall gate
        if self.critical and self.status != Status.ACTIVE:
            raise ValueError(f"{self.code}: critical codes must be active")
        # tier and status agree on what 'advisory' means
        if (self.tier == Tier.ADVISORY) != (self.status == Status.ADVISORY):
            raise ValueError(
                f"{self.code}: tier advisory and status advisory go together"
            )
        return self


class Taxonomy(_Strict):
    taxonomy_version: str = Field(
        pattern=SEMVER_PATTERN,
        description="Version of this taxonomy as MAJOR.MINOR.PATCH, e.g. '0.1.0'.",
    )
    codes: list[ReasonCode] = Field(
        description="Every reason code in this version. Code IDs must be unique."
    )

    @model_validator(mode="after")
    def _check_file_level(self) -> Self:
        counts = Counter(c.code for c in self.codes)
        dupes = sorted(i for i, n in counts.items() if n > 1)
        if dupes:
            raise ValueError(f"Duplicate code IDs: {', '.join(dupes)}")
        return self


def load_taxonomy(path: Path | None = None) -> Taxonomy:
    """Read and validate a taxonomy file; defaults to the repo's v0.1 file."""
    return Taxonomy.model_validate_json((path or DEFAULT_PATH).read_text(encoding="utf-8"))


def build_schema() -> dict:
    """JSON Schema for the taxonomy file, generated from the models."""
    schema = Taxonomy.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["description"] = (
        "Courtside Assist reason-code taxonomy. Structure only: cross-field rules "
        "(tier A is manual and never raised by the pre-scan, critical only on active "
        "codes, advisory tier and status together, unique code IDs) "
        "are enforced by the Python loader (courtside.taxonomy)."
    )
    return schema


def export_schema(path: Path = SCHEMA_PATH) -> Path:
    """Write the schema to disk; sorted keys keep the diff stable."""
    text = json.dumps(build_schema(), indent=2, sort_keys=True, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    print(f"Wrote {export_schema()}")
