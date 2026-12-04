"""Results page (admin): live reviews from the store, test set results from the newest results file."""

import streamlit as st

from courtside import metrics
from courtside.app import common
from courtside.metrics import clopper_pearson
from courtside.taxonomy_edit import version_history

common.require_role("admin")
tax = common.taxonomy()
# where each code's count and the miss rate restart after taxonomy edits (ADR 0011)
since = metrics.recount_since(version_history(common.taxonomy_dir()))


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
        st.caption("From reviews submitted here. A referee settles disagreements.")
        pending = store.pending_adjudications()
        st.metric("Disagreements waiting for a referee", len(pending))
        st.caption("Not counted below until settled.")
        if not store.review_comment_flags():
            st.info("Nothing to measure yet. Results appear once a reviewer submits.", icon=common.EMPTY_ICON)
        else:
            st.caption("Each share comes with a likely range, which narrows as reviews add up.")
            recall = metrics.per_code_recall(store, tax, since)
            st.subheader("How much the AI caught, by reason code")
            st.caption("Of problems reviewers found, how many the AI also flagged.")
            st.dataframe(
                [
                    {"reason code": common.code_title(tax, c), "caught": v["tp"], "missed": v["fn"],
                     "share caught": common.fmt_prop(v["recall"], v["ci"]),
                     "waiting for referee": v["pending"],
                     "counted since list version": since.codes.get(c, "")}
                    for c, v in recall.items()
                ]
                or [{"reason code": "none yet", "caught": 0, "missed": 0,
                     "share caught": common.fmt_prop(None, None), "waiting for referee": 0,
                     "counted since list version": ""}],
                width="stretch",
            )
            st.subheader("How often AI flags were right, by reason code")
            st.caption("Of the AI's flags, how many were real problems.")
            st.dataframe(
                [
                    {"reason code": common.code_title(tax, c), "right": v["confirmed"],
                     "AI flags": v["flagged"], "share right": common.fmt_prop(v["value"], v["ci"]),
                     "waiting for referee": v["pending"],
                     "counted since list version": since.codes.get(c, "")}
                    for c, v in metrics.per_code_precision(store, tax, since).items()
                ]
                or [{"reason code": "none yet", "right": 0, "AI flags": 0,
                     "share right": common.fmt_prop(None, None), "waiting for referee": 0,
                     "counted since list version": ""}],
                width="stretch",
            )
            st.caption("A code's count restarts when its meaning changes ('counted since').")
            miss = metrics.field_miss_rate(store, tax, since)
            st.subheader("Problems the AI missed, overall")
            st.metric("Share of problems the AI missed", common.fmt_prop(miss["rate"], miss["ci"]))
            st.caption(
                f"{miss['missed']} missed of {miss['defective']} found, in {miss['packets_with_miss']} "
                f"packet(s), since list version {since.miss_rate}. {miss['pending']} waiting for a referee."
            )
            st.caption("The sections below count every list version.")
            nc = metrics.not_checked_by_ai(store, tax)
            st.subheader("Problems the AI doesn't look for")
            st.caption("Codes only people check, and how often reviewers found them:")
            st.write(
                ", ".join(f"{common.code_title(tax, c)}: {n}" for c, n in nc["by_code"].items())
                or "None so far."
            )
            if nc["errored"]:
                st.warning(
                    f"The AI's check broke {nc['errored']} time(s); those codes weren't checked there."
                )
            bias = metrics.automation_bias(store)
            st.subheader("Did the AI sway reviewers?")
            if bias["changes"]:
                share = bias["wrong"] / bias["changes"]
                st.write(
                    f"Reviewers changed {bias['changes']} answer(s) to match the AI; a referee judged "
                    f"{bias['wrong']} of those wrong "
                    f"({common.fmt_prop(share, clopper_pearson(bias['wrong'], bias['changes']))})."
                )
            else:
                st.write("No reviewer has changed an answer to match the AI yet.")
            llm_stats = metrics.llm_label_acceptance(store)
            st.subheader("AI explanations on name and case-number flags (D7)")
            st.dataframe(
                [
                    {"explanation type": label,
                     "agreed": v["confirmed"], "disagreed": v["dismissed"], "mixed": v["mixed"],
                     "share agreed": common.fmt_prop(v["rate"], v["ci"])}
                    for label, v in llm_stats["by_label"].items()
                ],
                width="stretch",
            )
            st.caption(
                "How often reviewers agreed with D7 flags, by explanation type. This shows reactions, "
                "not correctness: the explanation may sway them. It never changes a flag and isn't "
                "part of the test set score. 'Mixed' reviews are left out. "
                f"Undecided: {llm_stats['undecided']}; failed: {llm_stats['errored']}; "
                f"off: {llm_stats['not_run']}."
            )
            cc = metrics.comment_count(store)
            st.subheader("Problems no reason code covers")
            st.write(
                f"{cc['doesnt_fit']} of {cc['total_reviews']} review(s). Notes are on the Reason codes page."
            )

    with test_set:
        st.caption(
            "Made-up packets with planted problems, so the right answers are known. The rules were "
            "frozen before their author saw these packets."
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
                st.caption(
                    "These packets are clean, structured data. A high score shows the rules match "
                    "their definitions, not how the AI would do on real filings."
                )
                for warning in summary["warnings"]:
                    st.warning(warning)
                for row in summary["rows"]:
                    row["reason code"] = common.code_title(tax, row["reason code"])
                st.dataframe(summary["rows"], width="stretch")
                st.caption(
                    "False alarms: flags where nothing was planted. New variations: kinds of problem "
                    "the rules' author never saw. Couldn't check: the AI's check broke."
                )
                common.tech_details(summary["details"])

    with log:
        st.caption("Every review: who, when, what the AI flagged, what was decided. Times in UTC.")
        rows = store.accountability_log()
        if rows:
            st.dataframe(
                [
                    {
                        "review": r["review_id"],
                        "packet": r["packet_id"],
                        "reviewer": r["reviewer"],
                        "started": common.fmt_date(r["opened_at"]),
                        "answers submitted": common.fmt_date(r["locked_at"]),
                        "finished": common.fmt_date(r["finalized_at"]),
                        "AI flagged": codes_text(r["ai_flagged_codes"]),
                        "agreed with AI": codes_text(r["accepted_codes"]),
                        "disagreed with AI": codes_text(r["rejected_codes"]),
                        "final reason codes": codes_text(r["final_codes"]),
                    }
                    for r in rows
                ],
                width="stretch",
            )
            st.caption("Blank cells fill in as a review moves on.")
            with st.expander("Technical details", icon=":material/info:"):
                st.caption("Exact versions behind each review, so any result can be traced.")
                st.dataframe(
                    [
                        {
                            "review": r["review_id"], "check run": r["run_id"],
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
