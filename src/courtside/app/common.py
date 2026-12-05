"""Shared helpers for the dashboard pages (ADR 0013). Pages stay thin; logic lives here or in store/metrics."""

import json
import os
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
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
# menu and page names; plain words, so the menu alone says what each page is for
PAGE_TITLES = {
    "intake": "Load packets",
    "review": "Review",
    "adjudication": "Settle disagreements",
    "metrics": "Results",
    "taxonomy": "Reason codes",
    "guide": "Guide",
    "login": "Account",
}
# "referee": the person who settles a reviewer-vs-AI disagreement without knowing which is which
ROLE_LABELS = {"reviewer": "Reviewer", "adjudicator": "Referee", "admin": "Admin"}
TIER_LABELS = {
    Tier.A: "Group A: the clerk would reject the filing",
    Tier.B: "Group B: the clerk can't process the filing",
    Tier.C: "Group C: filing details the clerk fixes or returns",
    Tier.D: "Group D: the decree packet is incomplete",
    Tier.ADVISORY: "Advisory: worth noting, not a defect",
}
# the value proposition, in one place: login, the Guide and the README say the same thing
TAGLINE = "Catch incomplete filings. Know what the AI misses."
AUDIENCE = "For Indiana courts handling agreed divorces with children."
# (icon, title, one line): short enough to read at a glance
VALUE = [
    ("fact_check", "Flags incomplete packets", "Missing or mismatched documents, with a note for the filer."),
    ("visibility_off", "Measures what it misses", "People check first, then see the AI's flags."),
    ("gavel", "People decide", "The AI never rejects a filing. Every check cites a court rule."),
]
VALUE_POINTS = "\n".join(f"- **{title}.** {line}" for _, title, line in VALUE)
# shown on the login page and the Guide, so every term is explained before it's used
KEY_TERMS = """
- **Decree packet**: the documents filed to finish an agreed divorce with children.
- **Reason code**: an ID for one kind of problem, like **D7** (names or case number don't match).
  Each cites its court rule or form.
- **Flag**: the AI saying a problem may be there. It never rejects anything.
- **Picked for review**: the random share of packets people check, so the AI is measured fairly.
- **Referee**: settles a reviewer–AI disagreement without knowing which answer is the AI's.
"""
# neutral icon for empty states; the brand stays in the logo and colours
EMPTY_ICON = ":material/inbox:"


def themed_asset(stem: str) -> str:
    """Path to the light or dark variant of an SVG in assets/, matching the active theme."""
    mode = "dark" if st.context.theme.type == "dark" else "light"
    return str(ASSETS_DIR / f"{stem}-{mode}.svg")


# a visible Copy button: Streamlit's only built-in copy icon appears on hover, which users missed.
# The text comes from admin-edited reason codes, so it only ever reaches the clipboard, never the DOM as HTML.
_COPY_BUTTON = st.components.v2.component(
    "courtside_copy_button",
    html='<button type="button" class="copy"><span class="label">Copy</span></button>',
    css="""
.copy {
  font: inherit; font-size: 1rem; cursor: pointer;
  padding: 0.45rem 1.1rem; min-height: 2.5rem;
  color: var(--st-primary-color); background: var(--st-background-color);
  border: 1px solid var(--st-primary-color); border-radius: var(--st-button-radius);
}
.copy:hover { background: var(--st-secondary-background-color); }
.copy:focus-visible { outline: 2px solid var(--st-primary-color); outline-offset: 2px; }
""",
    js="""
export default function (component) {
  const { data, parentElement } = component
  const button = parentElement.querySelector(".copy")
  const label = parentElement.querySelector(".label")
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(data?.text ?? "")
      label.textContent = "Copied"
    } catch {
      label.textContent = "Copy failed: select the text instead"
    }
    setTimeout(() => { label.textContent = "Copy" }, 2000)
  }
}
""",
)


def copy_button(text: str, key: str) -> None:
    """A plain 'Copy' button that puts this text on the clipboard."""
    _COPY_BUTTON(data={"text": text}, key=key)


def plural(n: int, word: str) -> str:
    """'1 packet', '3 packets'."""
    return f"{n} {word}{'' if n == 1 else 's'}"


def show_value(columns: bool = False) -> None:
    """The three value points with icons: stacked on login, side by side on the Guide."""
    slots = st.columns(len(VALUE)) if columns else [st.container() for _ in VALUE]
    for slot, (icon, title, line) in zip(slots, VALUE):
        with slot:
            st.markdown(f"**:primary[:material/{icon}:] {title}**  \n{line}")


def page_header(name: str, title: str, caption: str | None = None) -> None:
    """Same title + one-line purpose on every page, so the app reads as one product."""
    st.title(title, icon=PAGE_ICONS[name])
    if caption:
        st.markdown(caption)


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
        st.error(
            f"This page is for the {ROLE_LABELS[role]} role. You are logged in as "
            f"{ROLE_LABELS[user['role']]}. Use the menu on the left to find your pages."
        )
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
        st.error(f"That didn't go through: {exc}. Reload the page and try again.")
    except sqlite3.Error:
        st.error("That didn't save. Reload the page and try again.")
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
        return None, f"{name} isn't a packet file this app can read ({'; '.join(problems)})."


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


def tier_label(tier: Tier) -> str:
    return TIER_LABELS.get(tier, f"Group {tier.value}")


def short_source(code: ReasonCode) -> str:
    """The first source, short enough for a checklist line: 'TR 88 (A)(1)', 'Child Support Guideline 3B'.

    Pinpoints that are phrases rather than section marks stay in the full source line.
    """
    if not code.sources:
        return ""
    s = code.sources[0]
    # section marks like '(A)(1)' or 'p.3, p.26'; anything longer is a phrase
    if s.pinpoint and s.pinpoint.startswith(("(", "p.")) and len(s.pinpoint) <= 12:
        return f"{s.instrument} {s.pinpoint}"
    return s.instrument


def sources_line(code: ReasonCode) -> str:
    parts = []
    for s in code.sources:
        parts.append(f"{s.instrument} {s.pinpoint}" if s.pinpoint else s.instrument)
    return "; ".join(parts)


SERVICE_LABELS = {
    "certified_mail": "certified mail",
    "sheriff": "by the sheriff",
    "process_server": "by a process server",
}
REPRESENTATION_LABELS = {
    "both_self": "both spouses represent themselves",
    "one_attorney": "one spouse has a lawyer",
    "both_attorney": "both spouses have lawyers",
}


def doc_label(value: str | None) -> str:
    """'child_support_obligation_worksheet' -> 'Child support obligation worksheet'."""
    return value.replace("_", " ").capitalize() if value else ""


def field_label(field: str | None) -> str:
    """Where a flag points, in words: 'caption.petitioner' -> 'petitioner's name in the caption'."""
    words = {
        "caption.petitioner": "petitioner's name in the caption",
        "caption.respondent": "respondent's name in the caption",
        "caption.case_number": "case number in the caption",
        "caption.court": "court name in the caption",
        "signatures": "signatures",
        "packet_filed": "date the packet was filed",
    }
    return words.get(field or "", (field or "").replace("_", " ").replace(".", " "))


def fmt_date(value) -> str:
    """'2026-12-01T19:02:55.58+00:00' -> 'Dec 1, 2026, 2:02 PM EST' in the viewer's time zone.

    Dates stay dates; None -> ''. Falls back to UTC when the browser's zone is unknown.
    """
    if not value:
        return ""
    try:
        moment = datetime.fromisoformat(str(value))
    except ValueError:
        return str(value)
    if len(str(value)) <= 10:
        return f"{moment:%b} {moment.day}, {moment.year}"
    try:
        zone = ZoneInfo(st.context.timezone or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        zone = ZoneInfo("UTC")
    local = moment.astimezone(zone)
    return f"{local:%b} {local.day}, {local.year}, {local.hour % 12 or 12}:{local:%M %p %Z}"


def render_packet(packet: Packet) -> None:
    """Show a packet readably. It holds no flags, so this is safe during the blind pass."""
    m = packet.metadata
    st.markdown(f"**Packet {packet.packet_id}**")
    st.table(
        {
            "Petition filed": [fmt_date(m.petition_filed)],
            "Decree packet filed": [fmt_date(m.packet_filed)],
            "Child support ordered": ["yes" if m.support_ordered else "no"],
            "Respondent served": [SERVICE_LABELS.get(m.service_method.value, m.service_method.value)],
            "Lawyers": [
                REPRESENTATION_LABELS.get(m.representation.value, m.representation.value)
            ],
        }
    )
    st.markdown("Click each document below to open it.")
    for i, doc in enumerate(packet.documents, 1):
        with st.expander(f"{i}. {doc_label(doc.type.value)}", expanded=False):
            c = doc.caption
            # the caption is the heading block at the top of a court form
            st.write(
                f"Caption (the heading at the top): {c.petitioner} v. {c.respondent}, "
                f"case {c.case_number}, {c.court}"
            )
            if doc.signatures:
                st.write(
                    "Signatures: "
                    + ", ".join(
                        f"{s.party.value} {'signed' if s.signed else 'did NOT sign'}"
                        for s in doc.signatures
                    )
                )
            else:
                st.write("Signatures: this document has no signature lines")
            if doc.text:
                st.write(doc.text)


def fmt_prop(rate: float | None, ci, short: bool = False) -> str:
    """'83% (likely 52–98%)'; 'not enough data yet' when there's nothing to measure.

    The range is the 95% confidence interval, worded for people who don't use the term.
    short drops 'likely' for table cells whose column header already says it.
    """
    if rate is None or ci is None:
        return "not enough data yet"
    if short:
        return f"{rate:.0%} ({ci[0] * 100:.0f}–{ci[1]:.0%})"
    return f"{rate:.0%} (likely {ci[0]:.0%}–{ci[1]:.0%})"


def tech_details(rows: dict, note: str | None = None) -> None:
    """Traceability details (versions, commits, settings) kept one click away, not on the page."""
    with st.expander("Technical details", icon=":material/info:"):
        if note:
            st.caption(note)
        st.table({"detail": list(rows), "value": [str(v) for v in rows.values()]})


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
# plain column names for the per-code tables, shared by both results tabs
CAUGHT, MISSED, FALSE_ALARMS, CLEAR = "caught", "missed", "false alarms", "clean, not flagged"


def summarize_phase_a(path: Path) -> dict:
    """Read a Phase A results file into what the page shows. Raises ValueError if it is unusable."""
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
        details = {
            "results file": path.name,
            "rules version": result["rules_version"],
            "code version (commit)": result["commit_sha"],
            "reason code list version": result["taxonomy_version"],
            "test set version": result["benchmark_version"],
            "run at": fmt_date(result["created"]),
        }
        pooled = result["pooled"]

        def prop(d: dict, short: bool = True) -> str:
            return fmt_prop(d["rate"], d["ci"], short)

        rows = [
            {
                "reason code": c,
                CAUGHT: v["tp"], MISSED: v["fn"], FALSE_ALARMS: v["fp"],
                "% caught (likely)": prop(v["recall"]),
                "% flags right": prop(v["precision"]),
                "new kinds caught": prop(v["held_out_recall"]),
            }
            for c, v in result["per_code"].items()
        ]
        return {
            "details": details,
            "warnings": list(result["warnings"]),
            "pooled": (
                f"The AI caught **{prop(pooled['recall'], False)}** of the problems put in on purpose, "
                f"and **{prop(pooled['precision'], False)}** of its flags were right."
            ),
            "rows": rows,
        }
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"The test set results file {path.name} can't be read ({type(exc).__name__}).") from exc
