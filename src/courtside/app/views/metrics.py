"""Results page (admin): live reviews from the store, test set results from the newest results file."""

import streamlit as st

from courtside import metrics
from courtside.app import common
from courtside.metrics import clopper_pearson
from courtside.taxonomy_edit import version_history

common.require_role("admin")
tax = common.taxonomy()
# where each code's count and the miss rate restart after taxonomy edits (ADR 0011)
history = version_history(common.taxonomy_dir())
since = metrics.recount_since(history)
# codes whose count restarted after the first list version; usually none
restarted = {c: v for c, v in since.codes.items() if v != history[0].taxonomy_version}


def codes_text(codes: list[str] | None) -> str | None:
    """A list of reason codes as one cell; None (blank) when it isn't known yet."""
    if codes is None:
        return None
    return ", ".join(codes) or "none"


common.page_header(
    "metrics",
    common.PAGE_TITLES["metrics"],
    "How much the AI catches and misses, per kind of problem.",
)
live, test_set, log = st.tabs(["Live reviews", "Test set results", "Review log"])

with common.open_store() as store:
    with live:
        pending = store.pending_adjudications()
        if not store.review_comment_flags():
            st.info("Nothing to measure yet. Results appear once a reviewer submits.", icon=common.EMPTY_ICON)
        else:
            recall = metrics.per_code_recall(store, tax, since)
            if pending:
                st.markdown(f"{common.plural(len(pending), 'disagreement')} waiting for a referee, counted once settled.")
            st.dataframe(
                [
                    {"reason code": common.code_title(tax, c), "caught": v["tp"], "missed": v["fn"],
                     "% caught (likely range)": common.fmt_prop(v["recall"], v["ci"], short=True),
                     "waiting for referee": v["pending"]}
                    for c, v in recall.items()
                ]
                or [{"reason code": "none yet", "caught": 0, "missed": 0,
                     "% caught (likely range)": common.fmt_prop(None, None), "waiting for referee": 0}],
                width="stretch",
            )
            # everything past the headline: one click away, not on the first screen
            with st.expander("More measures", icon=":material/query_stats:"):
                st.markdown("**How often the AI's flags were right**")
                st.dataframe(
                    [
                        {"reason code": common.code_title(tax, c), "right": v["confirmed"],
                         "AI flags": v["flagged"], "% right (likely range)": common.fmt_prop(v["value"], v["ci"]),
                         "waiting for referee": v["pending"]}
                        for c, v in metrics.per_code_precision(store, tax, since).items()
                    ]
                    or [{"reason code": "none yet", "right": 0, "AI flags": 0,
                         "% right (likely range)": common.fmt_prop(None, None), "waiting for referee": 0}],
                    width="stretch",
                )
                st.caption(
                    "The likely range narrows as reviews add up. A code's count restarts when its meaning changes"
                    + (": " + ", ".join(f"{c} counts since list version {v}" for c, v in restarted.items())
                       if restarted else ".")
                )
                miss = metrics.field_miss_rate(store, tax, since)
                st.markdown(f"**Share of problems the AI missed:** {common.fmt_prop(miss['rate'], miss['ci'])}")
                st.caption(
                    f"{miss['missed']} missed of {miss['defective']} found, in "
                    f"{common.plural(miss['packets_with_miss'], 'packet')} with a miss, since list version {since.miss_rate}."
                )
                st.caption("The measures below count every list version.")
                nc = metrics.not_checked_by_ai(store, tax)
                st.markdown(
                    "**Found by reviewers in codes the AI doesn't check:** "
                    + (", ".join(f"{c}: {n}" for c, n in nc["by_code"].items()) or "none")
                )
                if nc["errored"]:
                    st.warning(f"The AI's check broke {common.plural(nc['errored'], 'time')}; those codes weren't checked there.")
                bias = metrics.automation_bias(store)
                if bias["changes"]:
                    share = bias["wrong"] / bias["changes"]
                    st.markdown(
                        f"**Did the AI sway reviewers?** {common.plural(bias['changes'], 'answer')} changed to match the AI; "
                        f"a referee judged {bias['wrong']} wrong "
                        f"({common.fmt_prop(share, clopper_pearson(bias['wrong'], bias['changes']))})."
                    )
                else:
                    st.markdown("**Did the AI sway reviewers?** No answer has changed to match the AI yet.")
                llm_stats = metrics.llm_label_acceptance(store)
                st.markdown("**Reviewer reactions to AI explanations (D7)**")
                st.dataframe(
                    [
                        # labels are snake_case ids; show them as words
                        {"explanation type": label.replace("_", " "),
                         "agreed": v["confirmed"], "disagreed": v["dismissed"], "mixed": v["mixed"],
                         "share agreed": common.fmt_prop(v["rate"], v["ci"])}
                        for label, v in llm_stats["by_label"].items()
                    ],
                    width="stretch",
                )
                st.caption(
                    "Reactions, not correctness. The explanation never changes a flag and isn't part of "
                    f"the test set score. Undecided: {llm_stats['undecided']}; failed: "
                    f"{llm_stats['errored']}; off: {llm_stats['not_run']}."
                )
                cc = metrics.comment_count(store)
                st.markdown(
                    f"**Problems no reason code covers:** {cc['doesnt_fit']} of {common.plural(cc['total_reviews'], 'review')}. "
                    "Notes are on the Reason codes page."
                )

    with test_set:
        st.markdown(
            "Practice packets with problems put in on purpose, so the right answers are known. "
            "The AI's rules were finished before its builders saw these packets, so they couldn't "
            "be tuned to pass."
        )
        path = common.newest_phase_a(common.results_dir())
        if path is None:
            st.info("No test set results yet. See Technical details.", icon=common.EMPTY_ICON)
            common.tech_details(
                {"command": "uv run python -m courtside.eval benchmark",
                 "results folder": str(common.results_dir())},
            )
        else:
            try:
                summary = common.summarize_phase_a(path)
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.markdown(summary["pooled"])
                # the honest read of a perfect score on clean data; keep it next to the number
                st.markdown(
                    "Clean practice data: this shows the rules work as defined, not how they'd do "
                    "on real filings."
                )
                for warning in summary["warnings"]:
                    st.warning(warning)
                for row in summary["rows"]:
                    row["reason code"] = common.code_title(tax, row["reason code"])
                # full names in the main table; the new-wording breakdown is one click away
                new_kinds = [{"reason code": r["reason code"], "% caught": r.pop("new kinds caught")}
                             for r in summary["rows"]]
                st.dataframe(summary["rows"], width="stretch", hide_index=True)
                with st.expander("Problems worded in new ways"):
                    st.caption("Wording the rules' builders never saw. A harder test of the same rules.")
                    st.dataframe(new_kinds, width="stretch", hide_index=True)
                common.tech_details(summary["details"])

    with log:
        st.caption("Every review: who, when, what the AI flagged, what was decided.")
        rows = store.accountability_log()
        if rows:
            st.dataframe(
                [
                    {
                        "review": r["review_id"],
                        "packet": r["packet_id"],
                        "reviewer": r["reviewer"],
                        "finished": common.fmt_date(r["finalized_at"]),
                        "AI flagged": codes_text(r["ai_flagged_codes"]),
                        "agreed with AI": codes_text(r["accepted_codes"]),
                        "disagreed with AI": codes_text(r["rejected_codes"]),
                        "final reason codes": codes_text(r["final_codes"]),
                    }
                    for r in rows
                ],
                width="stretch", hide_index=True,
            )
            if any(r["finalized_at"] is None for r in rows):
                st.caption("Blank cells fill in as a review moves on.")
            with st.expander("Technical details", icon=":material/info:"):
                st.caption("Exact versions behind each review, so any result can be traced.")
                st.dataframe(
                    [
                        {
                            "review": r["review_id"], "started": common.fmt_date(r["opened_at"]),
                            "answers submitted": common.fmt_date(r["locked_at"]), "check run": r["run_id"],
                            "rules version": r["rules_version"], "code commit": r["commit_sha"],
                            "reason code list version": r["taxonomy_version"],
                            "chance of being picked": r["sample_rate"], "random seed": r["sample_seed"],
                            "AI explanations": common.fmt_llm(r["llm"]),
                        }
                        for r in rows
                    ],
                    width="stretch",
                )
        else:
            st.info("No reviews yet.", icon=common.EMPTY_ICON)
