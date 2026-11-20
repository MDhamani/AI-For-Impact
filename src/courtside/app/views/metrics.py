"""Metrics page (admin): Phase B from the live store, Phase A from the newest results file."""

import streamlit as st

from courtside import metrics
from courtside.app import common
from courtside.metrics import clopper_pearson
from courtside.taxonomy_edit import version_history

common.require_role("admin")
tax = common.taxonomy()
# where each code's count and the miss rate restart after taxonomy edits (ADR 0011)
since = metrics.recount_since(version_history(common.taxonomy_dir()))

common.page_header(
    "metrics", "Metrics", "How often the pre-scan agrees with reviewers, and what it misses."
)
phase_b, phase_a, log = st.tabs(["Phase B (reviews)", "Phase A (benchmark)", "Accountability log"])

with common.open_store() as store:
    with phase_b:
        pending = store.pending_adjudications()
        st.metric("Pending adjudications", len(pending))
        st.caption("Pending cells are left out of recall, miss rate and precision until decided.")
        if not store.review_comment_flags():
            st.info("No locked reviews yet, so there is nothing to measure.", icon=common.EMPTY_ICON)
        else:
            recall = metrics.per_code_recall(store, tax, since)
            st.subheader("Recall by code")
            st.dataframe(
                [
                    {"code": c, "caught": v["tp"], "missed": v["fn"],
                     "recall (95% CI)": common.fmt_prop(v["recall"], v["ci"]), "pending": v["pending"],
                     "counting since": since.codes.get(c, "")}
                    for c, v in recall.items()
                ]
                or [{"code": "none", "caught": 0, "missed": 0, "recall (95% CI)": "n/a", "pending": 0,
                  "counting since": ""}],
                width="stretch",
            )
            st.subheader("Precision by code")
            st.dataframe(
                [
                    {"code": c, "confirmed": v["confirmed"], "flagged": v["flagged"],
                     "precision (95% CI)": common.fmt_prop(v["value"], v["ci"]), "pending": v["pending"],
                     "counting since": since.codes.get(c, "")}
                    for c, v in metrics.per_code_precision(store, tax, since).items()
                ]
                or [{"code": "none", "confirmed": 0, "flagged": 0, "precision (95% CI)": "n/a", "pending": 0,
                  "counting since": ""}],
                width="stretch",
            )
            miss = metrics.field_miss_rate(store, tax, since)
            st.subheader("Field miss rate")
            st.metric("Missed over defective cells", common.fmt_prop(miss["rate"], miss["ci"]))
            st.caption(
                f"Counting since v{since.miss_rate} (the last definition change or new code). "
                f"{miss['missed']} missed of {miss['defective']} defective cells; "
                f"{miss['packets_with_miss']} packet(s) with a miss; {miss['pending']} pending."
            )
            st.caption(
                "Pooled precision, not-checked and automation bias span all taxonomy versions."
            )
            nc = metrics.not_checked_by_ai(store, tax)
            st.subheader("Not checked by AI")
            st.write(
                ", ".join(f"{c}: {n}" for c, n in nc["by_code"].items()) or "No defects in unchecked codes."
            )
            if nc["errored"]:
                st.warning(f"{nc['errored']} cell(s) where a rule errored.")
            bias = metrics.automation_bias(store)
            st.subheader("Automation bias")
            if bias["changes"]:
                share = bias["wrong"] / bias["changes"]
                st.write(
                    f"{bias['changes']} change(s) toward the AI after the reveal; {bias['wrong']} judged wrong "
                    f"({common.fmt_prop(share, clopper_pearson(bias['wrong'], bias['changes']))})."
                )
            else:
                st.write("No changes toward the AI yet.")
            llm_stats = metrics.llm_label_acceptance(store)
            st.subheader("AI note labels (D7)")
            st.dataframe(
                [
                    {"label": label,
                     "accepted": v["confirmed"], "dismissed": v["dismissed"], "mixed": v["mixed"],
                     "acceptance (95% CI)": common.fmt_prop(v["rate"], v["ci"])}
                    for label, v in llm_stats["by_label"].items()
                ],
                width="stretch",
            )
            st.caption(
                "The AI note is explain-only and not scored in Phase A (ADR 0010). Acceptance is the "
                "share of reviews, per label, where the reviewer accepted every D7 flag with that label "
                "(one count per review and label; reviews with both accepted and dismissed flags are "
                "'mixed' and left out of the rate). Acceptance is not label accuracy: the note is shown before the "
                "decision and may sway it; only flags the reviewer marked absent are counted. "
                f"{llm_stats['undecided']} shown and undecided; {llm_stats['errored']} errored; "
                f"{llm_stats['not_run']} not run."
            )
            cc = metrics.comment_count(store)
            st.subheader("Comment box")
            st.write(f"{cc['doesnt_fit']} of {cc['total_reviews']} locked review(s) say a defect doesn't fit a code.")

    with phase_a:
        path = common.newest_phase_a(common.results_dir())
        if path is None:
            st.info("No Phase A results yet. Run `python -m courtside.eval <benchmark_dir>`.", icon=common.EMPTY_ICON)
        else:
            try:
                summary = common.summarize_phase_a(path)
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.caption(f"{path.name}: {summary['header']}")
                for warning in summary["warnings"]:
                    st.warning(warning)
                st.write(summary["pooled"])
                st.dataframe(summary["rows"], width="stretch")

    with log:
        rows = store.accountability_log()
        if rows:
            # the LLM summary is a dict; show it as one line so the table stays flat
            st.dataframe([{**r, "llm": common.fmt_llm(r["llm"])} for r in rows], width="stretch")
        else:
            st.info("No reviews yet.", icon=common.EMPTY_ICON)
