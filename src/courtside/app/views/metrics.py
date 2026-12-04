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
    "What a court needs to know before relying on the AI: how much it catches and misses, for "
    "each kind of problem. Measured on reviews people submit here, and on a made-up test set "
    "where the right answers are known.",
)
live, test_set, log = st.tabs(["Live reviews", "Test set results", "Review log"])

with common.open_store() as store:
    with live:
        st.caption(
            "Built from the reviews submitted on the Review page. Where a reviewer and the AI "
            "disagree, a referee decides which is right."
        )
        pending = store.pending_adjudications()
        st.metric("Disagreements waiting for a referee", len(pending))
        st.caption("These aren't counted in the numbers below until a referee settles them.")
        if not store.review_comment_flags():
            st.info(
                "Nothing to measure yet. Results appear once a reviewer submits answers on the "
                "Review page.",
                icon=common.EMPTY_ICON,
            )
        else:
            st.caption(
                "Percentages come with a likely range: with only a few reviews the true value could "
                "be anywhere in it, and the range narrows as reviews add up."
            )
            recall = metrics.per_code_recall(store, tax, since)
            st.subheader("How much the AI caught, by reason code")
            st.caption("Of the problems reviewers found, how many the AI had also flagged.")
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
            st.caption("Of the AI's flags, how many the reviewer (or a referee) agreed were real problems.")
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
            st.caption(
                "Counts restart for a reason code when its meaning changes on the Reason codes page; "
                "'counted since' shows the version of the reason code list where counting began."
            )
            miss = metrics.field_miss_rate(store, tax, since)
            st.subheader("Problems the AI missed, overall")
            st.metric("Share of problems the AI missed", common.fmt_prop(miss["rate"], miss["ci"]))
            st.caption(
                f"Counted since reason code list version {since.miss_rate}, the last time a meaning "
                f"changed or a code was added. {miss['missed']} missed out of {miss['defective']} "
                f"problems found; {miss['packets_with_miss']} packet(s) had at least one miss; "
                f"{miss['pending']} waiting for a referee."
            )
            st.caption(
                "The next three sections count every version of the reason code list, not just the "
                "latest."
            )
            nc = metrics.not_checked_by_ai(store, tax)
            st.subheader("Problems the AI doesn't look for")
            st.caption(
                "Some reason codes are checked only by people. Problems reviewers found under those codes:"
            )
            st.write(
                ", ".join(f"{common.code_title(tax, c)}: {n}" for c, n in nc["by_code"].items())
                or "None so far."
            )
            if nc["errored"]:
                st.warning(
                    f"{nc['errored']} time(s) the AI's check broke on a packet, so that reason code "
                    "wasn't checked there."
                )
            bias = metrics.automation_bias(store)
            st.subheader("Did the AI sway reviewers?")
            if bias["changes"]:
                share = bias["wrong"] / bias["changes"]
                st.write(
                    f"After seeing the AI's flags, reviewers changed {bias['changes']} of their own "
                    f"answers to match the AI. A referee judged {bias['wrong']} of those changes wrong "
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
                "For each type of explanation, how often reviewers agreed with the D7 flags that "
                "carried it. 'Mixed' means a reviewer agreed with some of those flags and not others; "
                "mixed reviews are left out of the share. This shows how reviewers reacted, not whether "
                "the explanation was correct: they read it before deciding, so it may have swayed them. "
                "Only flags the reviewer hadn't found themselves are counted. The explanation never "
                "changes a flag and isn't part of the test set score. "
                f"Shown but not yet decided: {llm_stats['undecided']}; failed: {llm_stats['errored']}; "
                f"not run because AI explanations were off: {llm_stats['not_run']}."
            )
            cc = metrics.comment_count(store)
            st.subheader("Problems no reason code covers")
            st.write(
                f"{cc['doesnt_fit']} of {cc['total_reviews']} submitted review(s) found a problem that no "
                "reason code covers. Reviewers' notes are listed on the Reason codes page."
            )

    with test_set:
        st.caption(
            "A set of made-up packets with problems planted on purpose, so the right answers are known. "
            "The AI's rules were finished and frozen before anyone on the rules side saw these packets, "
            "so this is a fair test."
        )
        path = common.newest_phase_a(common.results_dir())
        if path is None:
            st.info(
                "No test set results yet. A developer runs the test set; see Technical details.",
                icon=common.EMPTY_ICON,
            )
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
                for warning in summary["warnings"]:
                    st.warning(warning)
                for row in summary["rows"]:
                    row["reason code"] = common.code_title(tax, row["reason code"])
                st.dataframe(summary["rows"], width="stretch")
                st.caption(
                    "Caught: planted problems the AI flagged. Missed: planted problems it didn't flag. "
                    "False alarms: flags where nothing was planted. Correctly clear: no problem and no "
                    "flag. New variations: kinds of problems the rules' author never saw while writing "
                    "the rules. Couldn't check: packets where the AI's check broke."
                )
                common.tech_details(summary["details"])

    with log:
        st.caption(
            "Every review, for accountability: who reviewed which packet and when, what the AI "
            "flagged, and what they decided. Times are in UTC."
        )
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
            st.caption("Blank cells fill in as the review moves on: AI flags show only after the reviewer submits.")
            with st.expander("Technical details", icon=":material/info:"):
                st.caption(
                    "What ran for each review, so any result can be traced to exact versions: the AI "
                    "check's rules version and code commit, the reason code list version, the chance "
                    "of being picked and the random seed, and the AI explanation summary."
                )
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
