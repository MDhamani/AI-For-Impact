"""Shared helpers for the dashboard pages (ADR 0013). Pages stay thin; logic lives here or in store/metrics."""

import json
import os
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import streamlit as st
from pydantic import ValidationError

from courtside.packet import Packet
from courtside.store import BlindPassNotLocked, MissingRun, Store
from courtside.taxonomy import ReasonCode, Taxonomy, Tier, load_taxonomy
from courtside.taxonomy_edit import latest_taxonomy_path

ROLES = ("reviewer", "adjudicator", "admin")
# repo root: this file is <repo>/src/courtside/app/common.py
REPO_ROOT = Path(__file__).resolve().parents[3]
SAMPLES_DIR = REPO_ROOT / "samples"
TIER_ORDER = (Tier.A, Tier.B, Tier.C, Tier.D, Tier.ADVISORY)


def db_path() -> Path:
    return Path(os.environ.get("COURTSIDE_DB", "data/courtside.db"))


def results_dir() -> Path:
    return Path(os.environ.get("COURTSIDE_RESULTS", "results"))


def taxonomy_dir() -> Path:
    return Path(os.environ.get("COURTSIDE_TAXONOMY_DIR", REPO_ROOT / "taxonomy"))


def taxonomy() -> Taxonomy:
    """The active taxonomy: the highest-version file in the folder (ADR 0011)."""
    return load_taxonomy(latest_taxonomy_path(taxonomy_dir()))


@contextmanager
def open_store() -> Iterator[Store]:
    """A store for one script run. sqlite3 connections can't cross threads, so no sharing."""
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    store = Store(path)
    try:
        store.create_schema()
        yield store
    finally:
        store.close()


# branding: colors live in .streamlit/config.toml, these are the bits config can't do

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
PAGE_ICONS = {
    "review": ":material/rate_review:",
    "adjudication": ":material/gavel:",
    "intake": ":material/inbox:",
    "metrics": ":material/monitoring:",
    "taxonomy": ":material/category:",
    "guide": ":material/menu_book:",
    "login": ":material/person:",
}
ROLE_LABELS = {"reviewer": "Reviewer", "adjudicator": "Adjudicator", "admin": "Admin"}
# the one playful touch on empty states; the wording stays plain
EMPTY_ICON = ":material/sports_basketball:"


def themed_asset(stem: str) -> str:
    """Path to the light or dark variant of an SVG in assets/, matching the active theme."""
    mode = "dark" if st.context.theme.type == "dark" else "light"
    return str(ASSETS_DIR / f"{stem}-{mode}.svg")


def page_header(name: str, title: str, caption: str | None = None) -> None:
    """Same title + one-line purpose on every page, so the app reads as one product."""
    st.title(title, icon=PAGE_ICONS[name])
    if caption:
        st.caption(caption)


# login (demo only: identity is self-declared, ADR 0013)


def current_user() -> dict | None:
    return st.session_state.get("user")


def require_role(role: str) -> dict:
    """Stop the page unless the logged-in user has this role. Pages call this first."""
    user = current_user()
    if user is None:
        st.error("Please log in first.")
        st.stop()
    if user["role"] != role:
        st.error(f"This page is for the {role} role. You are logged in as {user['role']}.")
        st.stop()
    return user


def attempt(fn: Callable, *args, **kwargs) -> tuple[bool, object]:
    """Run a store write. On a refusal show a plain error (no traceback) and return (False, None).

    Covers stale tabs and double submits: the store says no, the page says so politely.
    st.rerun() must stay outside this call, since it works by raising.
    """
    try:
        return True, fn(*args, **kwargs)
    except (ValueError, BlindPassNotLocked, MissingRun) as exc:
        st.error(f"{exc}. If this page looks out of date, reload it.")
    except sqlite3.Error:
        st.error("The database refused that change. Reload the page and try again.")
    return False, None


def clean_name(raw: str) -> str:
    """Trim and collapse spaces, so 'Dana  Lee ' and 'Dana Lee' count as one person."""
    return " ".join(raw.split())


# packets


def parse_packet(name: str, raw: bytes) -> tuple[Packet | None, str | None]:
    """Validate one uploaded file. Returns (packet, None) or (None, plain error message)."""
    try:
        return Packet.model_validate_json(raw), None
    except ValidationError as exc:
        # first few problems only, as 'where: what', not a traceback
        problems = [
            f"{'.'.join(str(p) for p in e['loc']) or 'file'}: {e['msg']}" for e in exc.errors()[:3]
        ]
        return None, f"{name} is not a valid packet ({'; '.join(problems)})."


def code_title(tax: Taxonomy, code: str) -> str:
    match = next((c for c in tax.codes if c.code == code), None)
    return f"{code}: {match.title}" if match else code


def codes_by_tier(tax: Taxonomy, wanted: list[str]) -> list[tuple[Tier, list[ReasonCode]]]:
    """The wanted codes grouped by tier, in tier order. Codes not in the taxonomy are skipped."""
    by_code = {c.code: c for c in tax.codes}
    groups = []
    for tier in TIER_ORDER:
        members = [by_code[c] for c in wanted if c in by_code and by_code[c].tier == tier]
        if members:
            groups.append((tier, members))
    return groups


def sources_line(code: ReasonCode) -> str:
    parts = []
    for s in code.sources:
        parts.append(f"{s.instrument} {s.pinpoint}" if s.pinpoint else s.instrument)
    return "; ".join(parts)


def render_packet(packet: Packet) -> None:
    """Show a packet readably. It holds no flags, so this is safe during the blind pass."""
    m = packet.metadata
    st.markdown(f"**Packet {packet.packet_id}**")
    st.table(
        {
            "Petition filed": [str(m.petition_filed)],
            "Packet filed": [str(m.packet_filed)],
            "Support ordered": ["yes" if m.support_ordered else "no"],
            "Service": [m.service_method.value.replace("_", " ")],
            "Representation": [m.representation.value.replace("_", " ")],
        }
    )
    for i, doc in enumerate(packet.documents, 1):
        with st.expander(f"{i}. {doc.type.value.replace('_', ' ').title()}", expanded=False):
            c = doc.caption
            st.write(
                f"Caption: {c.petitioner} v. {c.respondent}, case {c.case_number}, {c.court}"
            )
            if doc.signatures:
                st.write(
                    "Signatures: "
                    + ", ".join(
                        f"{s.party.value} {'signed' if s.signed else 'NOT signed'}"
                        for s in doc.signatures
                    )
                )
            else:
                st.write("Signatures: none on this document")
            if doc.text:
                st.write(doc.text)


def fmt_prop(rate: float | None, ci) -> str:
    """'0.83 (0.52 to 0.98)'; 'n/a' when there are no cells to measure."""
    if rate is None or ci is None:
        return "n/a"
    return f"{rate:.2f} ({ci[0]:.2f} to {ci[1]:.2f})"


def fmt_llm(summary: dict | None) -> str | None:
    """One line for the log table: 'ok 1, errored 1; fake-gemma; d7-explain-v1'. None before the lock."""
    if summary is None:
        return None
    counts = ", ".join(f"{k} {n}" for k, n in summary["statuses"].items()) or "no notes"
    return "; ".join(x for x in (counts, summary["model"], summary["prompt_version"]) if x)


def _phase_a_created(path: Path) -> str:
    # unreadable files sort first; summarize_phase_a reports them if one is ever picked
    try:
        return str(json.loads(path.read_text(encoding="utf-8")).get("created", ""))
    except (OSError, ValueError, AttributeError):
        return ""


def newest_phase_a(directory: Path) -> Path | None:
    """The phase-a-*.json with the latest 'created' time inside it, or None.

    Not file mtime: a git clone (e.g. on Streamlit Cloud) gives every file the same mtime.
    """
    files = sorted(directory.glob("phase-a-*.json"), key=lambda p: (_phase_a_created(p), p.name))
    return files[-1] if files else None


PHASE_A_KEYS = (
    "rules_version", "commit_sha", "taxonomy_version", "benchmark_version",
    "created", "warnings", "per_code", "pooled",
)


def summarize_phase_a(path: Path) -> dict:
    """Read a Phase A results file into what the page shows. Raises ValueError if it is unusable."""
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
        header = ", ".join(f"{k.replace('_', ' ')} {result[k]}" for k in PHASE_A_KEYS[:5])
        pooled = result["pooled"]

        def prop(d: dict) -> str:
            return fmt_prop(d["rate"], d["ci"])

        rows = [
            {
                "code": c,
                "tp": v["tp"], "fn": v["fn"], "fp": v["fp"], "tn": v["tn"],
                "recall (95% CI)": prop(v["recall"]),
                "precision (95% CI)": prop(v["precision"]),
                "held-out recall": prop(v["held_out_recall"]),
                "not checked": v["not_checked"],
            }
            for c, v in result["per_code"].items()
        ]
        return {
            "header": header,
            "warnings": list(result["warnings"]),
            "pooled": (
                f"Pooled recall {prop(pooled['recall'])}; precision {prop(pooled['precision'])}; "
                f"{pooled['not_checked']} cell(s) not checked."
            ),
            "rows": rows,
        }
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"{path.name} can't be read as Phase A results ({type(exc).__name__}).") from exc
