"""Taxonomy page (admin): edit wording and definitions, add codes, read the edit log (ADR 0011).

The page only builds a draft and shows the version bump it would cause. Every rule (locked
fields, admin-added code limits, validators, atomic save) lives in courtside.taxonomy_edit.
"""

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

common.page_header(
    "taxonomy",
    "Taxonomy",
    f"Active version {version}. Wording edits (title, comment, links) continue the study. "
    "Definition edits and new codes restart the affected counts. Removing or re-tiering a "
    "code is a developer job."
)

flash = st.session_state.pop("taxonomy-flash", None)
if flash:
    st.success(flash)


def saved(new_version: str) -> None:
    """Show the result after the rerun, and drop the page's widget state so it starts fresh."""
    st.session_state["taxonomy-flash"] = f"Saved taxonomy version {new_version}."
    for key in list(st.session_state):
        if key.startswith(("edit-", "add-")):
            del st.session_state[key]
    st.rerun()


def source_inputs(code: ReasonCode, k: str) -> list[Source]:
    """Inputs for each source (link, pinpoint, remove) plus one optional new source."""
    out = []
    for i, s in enumerate(code.sources):
        flag = "verified" if s.verified else "not verified"
        st.markdown(f"**Source {i + 1}: {s.instrument}** ({flag})")
        pinpoint = st.text_input("Pinpoint", s.pinpoint or "", key=f"{k}-pinpoint-{i}")
        url = st.text_input("URL", s.url or "", key=f"{k}-url-{i}")
        if not st.checkbox("Remove this source", key=f"{k}-remove-{i}"):
            out.append(s.model_copy(update={"pinpoint": pinpoint or None, "url": url or None}))
    st.markdown("**Add a source** (starts as not verified)")
    instrument = st.text_input("Instrument, e.g. TR 88", key=f"{k}-new-instrument").strip()
    pinpoint = st.text_input("New pinpoint", key=f"{k}-new-pinpoint")
    url = st.text_input("New URL", key=f"{k}-new-url")
    if instrument:
        out.append(
            Source(instrument=instrument, pinpoint=pinpoint or None, url=url or None, verified=False)
        )
    return out


with common.open_store() as store:
    for orphan in taxonomy_edit.unlogged_versions(common.taxonomy_dir(), store):
        st.warning(
            f"Version {orphan} has no edit log (a save may have been interrupted). "
            "Saving is blocked until a developer checks it."
        )
    st.subheader("Edit a code")
    by_code = {c.code: c for c in tax.codes}
    chosen = st.selectbox(
        "Code", list(by_code), format_func=lambda c: common.code_title(tax, c), key="tax-code"
    )
    code = by_code[chosen]
    k = f"edit-{code.code}"
    title = st.text_input("Title", code.title, key=f"{k}-title")
    defect = st.text_area("Defect", code.defect, key=f"{k}-defect")
    outcome = st.text_input("Outcome", code.outcome, key=f"{k}-outcome")
    template = st.text_area("Comment template", code.comment_template, key=f"{k}-template")
    if code.status.value in EDITABLE_STATUSES:
        status = Status(
            st.selectbox(
                "Status", EDITABLE_STATUSES, index=EDITABLE_STATUSES.index(code.status.value),
                key=f"{k}-status",
            )
        )
    else:
        status = code.status
        st.caption(f"Status: {code.status.value} (not editable here)")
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
        st.caption("No changes yet.")
    elif level == "patch":
        st.info(
            f"This edit is a patch (wording only): version {version} becomes {next_version}. "
            "The study continues."
        )
    elif level == "minor":
        st.warning(
            f"This edit is a minor change (a definition changed): version {version} becomes "
            f"{next_version}. It restarts the count (recount) for {code.code} and the overall miss rate."
        )
    else:
        st.error("This edit is a major change. Ask a developer.")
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

    st.subheader("Add a code")
    st.caption(
        "New codes are reviewer-only: manual method, never raised by the AI, not critical, and "
        "left out of AI recall until developers build a rule. They need a source. "
        f"Adding one is a minor change (version {version} becomes "
        f"{taxonomy_edit.bumped(version, 'minor')})."
    )
    with st.form("add-code"):
        new_id = st.text_input("Code ID, e.g. B7", key="add-code-id")
        new_tier = st.selectbox("Tier", [t.value for t in (Tier.B, Tier.C, Tier.D)], key="add-tier")
        new_title = st.text_input("Title", key="add-title")
        new_defect = st.text_area("Defect", key="add-defect")
        new_outcome = st.text_input("Outcome", key="add-outcome")
        new_template = st.text_area("Comment template", key="add-template")
        new_instrument = st.text_input("Source instrument, e.g. TR 88", key="add-src-instrument")
        new_pinpoint = st.text_input("Source pinpoint", key="add-src-pinpoint")
        new_url = st.text_input("Source URL", key="add-src-url")
        new_reason = st.text_input("Reason for adding it (required)", key="add-reason")
        add_clicked = st.form_submit_button("Add code")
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

    st.subheader("Edit log")
    log = store.taxonomy_edits()
    if log:
        st.dataframe(
            [
                {
                    "when": r["edited_at"], "who": r["editor"], "code": r["code"],
                    "field": r["field"], "old": r["old_value"], "new": r["new_value"],
                    "version": f"{r['old_version']} to {r['new_version']}", "reason": r["reason"],
                }
                for r in log
            ],
            width="stretch",
        )
    else:
        st.info("No edits yet.", icon=common.EMPTY_ICON)

    st.subheader("Reviews that say a defect doesn't fit a code")
    cc = metrics.comment_count(store)
    st.write(f"{cc['doesnt_fit']} of {cc['total_reviews']} locked review(s) say a defect doesn't fit a code.")
