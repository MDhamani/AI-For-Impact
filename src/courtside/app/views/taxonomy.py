"""Taxonomy page (admin): edit wording and definitions, add codes, read the edit log (ADR 0011).

The page only builds a draft and shows the version bump it would cause. Every rule (locked
fields, admin-added code limits, validators, atomic save) lives in courtside.taxonomy_edit.
"""

import json

import streamlit as st

from courtside import metrics, taxonomy_edit
from courtside.app import common
from courtside.taxonomy import Method, ReasonCode, Source, Status, Tier
from courtside.taxonomy_edit import TaxonomyEditError

user = common.require_role("admin")
tax = common.taxonomy()
version = tax.taxonomy_version
# editable statuses; any other status (advisory, retired) is shown but not changed here
EDITABLE_STATUSES = [Status.ACTIVE.value, Status.PROVISIONAL.value]
STATUS_LABELS = {
    "active": "In use",
    "provisional": "On trial (not yet confirmed, left out of the headline results)",
    "advisory": "Advisory (worth noting, not a defect)",
    "retired": "Retired (no longer used)",
}
# change-history field names, worded like the form labels above them
FIELD_LABELS = {
    "defect": "what the problem is", "outcome": "what happens to the filing",
    "comment_template": "comment wording", "title": "title", "sources": "sources",
    "status": "status", "added": "code added",
}

common.page_header(
    "taxonomy",
    common.PAGE_TITLES["taxonomy"],
    f"The list of problems reviewers can tick and the AI can flag, each tied to the court rule or "
    f"form it comes from. This is version {version} of the list. Small wording fixes keep the "
    "results counting; changing what a code means, or adding a code, restarts that code's count. "
    "Removing a code or moving it to another group is a developer job.",
)

flash = st.session_state.pop("taxonomy-flash", None)
if flash:
    st.success(flash)


def shown(stored: str | None) -> str | None:
    """A logged value as people read it: JSON text values lose their quotes; lists stay JSON."""
    if stored is None:
        return None
    try:
        value = json.loads(stored)
    except ValueError:
        return stored
    return value if isinstance(value, str) else stored


def saved(new_version: str) -> None:
    """Show the result after the rerun, and drop the page's widget state so it starts fresh."""
    st.session_state["taxonomy-flash"] = f"Saved. The reason code list is now version {new_version}."
    for key in list(st.session_state):
        if key.startswith(("edit-", "add-")):
            del st.session_state[key]
    st.rerun()


def source_inputs(code: ReasonCode, k: str) -> list[Source]:
    """Inputs for each source (link, pinpoint, remove) plus one optional new source."""
    out = []
    for i, s in enumerate(code.sources):
        flag = "checked against the official text" if s.verified else "not yet checked"
        st.markdown(f"**Source {i + 1}: {s.instrument}** ({flag})")
        pinpoint = st.text_input("Section or page", s.pinpoint or "", key=f"{k}-pinpoint-{i}")
        url = st.text_input("Link", s.url or "", key=f"{k}-url-{i}")
        if not st.checkbox("Remove this source", key=f"{k}-remove-{i}"):
            out.append(s.model_copy(update={"pinpoint": pinpoint or None, "url": url or None}))
    st.markdown("**Add a source** (marked 'not yet checked' until someone checks the official text)")
    instrument = st.text_input(
        "Rule or document", placeholder="e.g. TR 88 (Indiana Trial Rule 88)", key=f"{k}-new-instrument"
    ).strip()
    pinpoint = st.text_input("Section or page", placeholder="e.g. (A)(2)", key=f"{k}-new-pinpoint")
    url = st.text_input("Link", placeholder="https://…", key=f"{k}-new-url")
    if instrument:
        out.append(
            Source(instrument=instrument, pinpoint=pinpoint or None, url=url or None, verified=False)
        )
    return out


with common.open_store() as store:
    for orphan in taxonomy_edit.unlogged_versions(common.taxonomy_dir(), store):
        st.warning(
            f"Version {orphan} of the list has no change history (a save may have been "
            "interrupted). Saving is blocked until a developer checks it."
        )
    st.subheader("Edit a reason code")
    by_code = {c.code: c for c in tax.codes}
    chosen = st.selectbox(
        "Reason code", list(by_code), format_func=lambda c: common.code_title(tax, c), key="tax-code"
    )
    code = by_code[chosen]
    k = f"edit-{code.code}"
    st.caption(
        f"{common.tier_label(code.tier)}. Checked by: "
        f"{'the AI and reviewers' if code.prescan_may_raise else 'reviewers only'}."
    )
    title = st.text_input("Title", code.title, key=f"{k}-title", help="The short name reviewers see.")
    defect = st.text_area(
        "What the problem is", code.defect, key=f"{k}-defect",
        help="Changing this changes what the code means, so its count restarts.",
    )
    outcome = st.text_input(
        "What happens to the filing", code.outcome, key=f"{k}-outcome",
        help="What the clerk or court does when this problem is found.",
    )
    template = st.text_area(
        "Comment wording", code.comment_template, key=f"{k}-template",
        help="Text a reviewer can copy into a note to the filer.",
    )
    if code.status.value in EDITABLE_STATUSES:
        status = Status(
            st.selectbox(
                "Status", EDITABLE_STATUSES, index=EDITABLE_STATUSES.index(code.status.value),
                key=f"{k}-status", format_func=STATUS_LABELS.get,
            )
        )
    else:
        status = code.status
        st.caption(f"Status: {STATUS_LABELS.get(code.status.value, code.status.value)} (can't be changed here)")
    sources = source_inputs(code, k)

    # an unvalidated draft is fine for showing the bump; apply_edit validates before it saves
    draft_code = code.model_copy(
        update={
            "title": title, "defect": defect, "outcome": outcome,
            "comment_template": template, "status": status, "sources": sources,
        }
    )
    draft = tax.model_copy(
        update={"codes": [draft_code if c.code == code.code else c for c in tax.codes]}
    )
    level, next_version = taxonomy_edit.bump_for(tax, draft)
    if level is None:
        st.caption("No changes yet. Edit a field above to see what saving would do.")
    elif level == "patch":
        st.info(
            f"Small wording fix: the list goes from version {version} to {next_version}, and all "
            "results keep counting."
        )
    elif level == "minor":
        st.warning(
            f"Meaning change: the list goes from version {version} to {next_version}. Counting "
            f"restarts for {code.code} and for the overall share of problems the AI missed."
        )
    else:
        st.error("This change is too big to make here (for example, removing a code). Ask a developer.")
    reason = st.text_input("Reason for the change (required)", key="edit-reason")
    if st.button("Save changes", type="primary", icon=":material/save:"):
        try:
            new_version = taxonomy_edit.apply_edit(
                tax, draft, user["name"], reason, common.taxonomy_dir(), store
            )
        except TaxonomyEditError as exc:
            st.error(str(exc))
        else:
            saved(new_version)

    st.subheader("Add a reason code")
    st.caption(
        "Found a kind of problem the list doesn't cover? Add it here. A new code is checked by "
        "reviewers only: the AI can't flag it until developers write a check for it, so it isn't "
        "counted in the AI's results. It needs a source (the rule or form it comes from). Adding "
        f"one moves the list from version {version} to {taxonomy_edit.bumped(version, 'minor')}."
    )
    with st.form("add-code"):
        new_id = st.text_input("Code ID", placeholder="e.g. B7", key="add-code-id")
        new_tier = st.selectbox(
            "Group", [t.value for t in (Tier.B, Tier.C, Tier.D)], key="add-tier",
            format_func=lambda t: common.tier_label(Tier(t)),
        )
        new_title = st.text_input("Title", key="add-title")
        new_defect = st.text_area("What the problem is", key="add-defect")
        new_outcome = st.text_input("What happens to the filing", key="add-outcome")
        new_template = st.text_area("Comment wording", key="add-template")
        new_instrument = st.text_input(
            "Source: rule or document", placeholder="e.g. TR 88 (Indiana Trial Rule 88)",
            key="add-src-instrument",
        )
        new_pinpoint = st.text_input("Source: section or page", placeholder="e.g. (A)(2)", key="add-src-pinpoint")
        new_url = st.text_input("Source: link", placeholder="https://…", key="add-src-url")
        new_reason = st.text_input("Reason for adding it (required)", key="add-reason")
        add_clicked = st.form_submit_button("Add reason code")
    if add_clicked:
        instrument = new_instrument.strip()
        # model_construct skips validation on purpose: apply_edit runs the validators and
        # gives plain messages (a missing source, a duplicate ID)
        added = ReasonCode.model_construct(
            code=new_id.strip(), tier=Tier(new_tier), outcome=new_outcome.strip(),
            title=new_title.strip(), defect=new_defect.strip(),
            sources=[
                Source(
                    instrument=instrument, pinpoint=new_pinpoint or None, url=new_url or None,
                    verified=False,
                )
            ] if instrument else [],
            method=Method.MANUAL, status=Status.PROVISIONAL, critical=False,
            prescan_may_raise=False, open_question=None,
            comment_template=new_template.strip(), precedence=None,
        )
        try:
            new_version = taxonomy_edit.apply_edit(
                tax, tax.model_copy(update={"codes": [*tax.codes, added]}), user["name"],
                new_reason, common.taxonomy_dir(), store,
            )
        except TaxonomyEditError as exc:
            st.error(str(exc))
        else:
            saved(new_version)

    st.subheader("Change history")
    # changes saved in this app, plus any a developer committed with the code
    log = sorted(
        [*taxonomy_edit.committed_edits(common.taxonomy_dir()), *store.taxonomy_edits()],
        key=lambda r: r["edited_at"],
    )
    if log:
        st.dataframe(
            [
                {
                    "when": common.fmt_date(r["edited_at"]), "who": r["editor"], "reason code": r["code"],
                    "what changed": FIELD_LABELS.get(r["field"], r["field"].replace("_", " ")), "before": shown(r["old_value"]),
                    "after": shown(r["new_value"]),
                    "list version": f"{r['old_version']} to {r['new_version']}", "reason": r["reason"],
                }
                for r in log
            ],
            width="stretch",
        )
    else:
        st.info("No changes yet. Every saved change is listed here.", icon=common.EMPTY_ICON)

    st.subheader("Problems reviewers found that no reason code covers")
    cc = metrics.comment_count(store)
    st.write(
        f"{cc['doesnt_fit']} of {cc['total_reviews']} submitted review(s) found a problem that no "
        "reason code covers. Their notes are below; they're the place to look for new codes."
    )
    notes = store.doesnt_fit_notes()
    if notes:
        st.dataframe(
            [
                {"when": common.fmt_date(n["created_at"]), "packet": n["packet_id"],
                 "reviewer": n["reviewer"], "note": n["text"] or "(no note written)"}
                for n in notes
            ],
            width="stretch",
        )
