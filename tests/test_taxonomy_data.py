"""Tests for the real taxonomy file: counts, ids and the hard-rule flags."""

import json

from courtside.taxonomy import Method, Status, Tier, load_taxonomy

EXPECTED_IDS = (
    {"A1", "A2", "A3"}
    | {f"B{i}" for i in range(1, 7)}
    | {f"C{i}" for i in range(1, 7)}
    | {f"D{i}" for i in range(1, 9)}
    | {"D10", "D11", "D12", "D13"}
    | {"ADV1"}
)


# Every URL listed in the PRD Sources section (copied as written). The file's URLs must stay inside this set.
ALLOWED_URLS = {
    "https://secure.in.gov/courts/iocs/files/2024-indiana-judicial-service-report.pdf",
    "https://www.in.gov/courts/iocs/statistics/trial-probation/2024",
    "https://www.in.gov/dA/cd7b969ee5/courtmgmt-2025-weighted-caseload-measures.pdf?language_id=1",
    "https://www.in.gov/courts/iocs/files/judicial-resources-report-2026.pdf",
    "https://www.in.gov/dA/46835f4279/rpts-ijs-2024-methods-of-disposition.xlsx",
    "https://www.in.gov/courts/iocs/files/rpts-ijs-2025-methods-of-disposition.xlsx",
    "https://www.in.gov/dA/fb4c66e78f/rpts-ijs-2024-pending-incoming-disposed-miscellaneous.xlsx",
    "https://www.in.gov/courts/iocs/files/court-frm-icor-qcsr-application.guide.pdf",
    "https://rules.incourts.gov/Content/trial/rule6/current.htm",
    "https://rules.incourts.gov/Content/trial/rule10/current.htm",
    "https://rules.incourts.gov/Content/trial/rule87/current.htm",
    "https://rules.incourts.gov/Content/trial/rule88/current.htm",
    "https://rules.incourts.gov/Content/trial/rule86/current.htm",
    "https://rules.incourts.gov/Content/trial/rule82/current.htm",
    "https://rules.incourts.gov/Content/child-support/guideline3b/current.htm",
    "https://www.in.gov/courts/iocs/files/pubs-trial-court-acr-rule-5.pdf",
    "https://rules.incourts.gov/Content/admin/rule8/current.htm",
    "https://rules.incourts.gov/Content/admin/rule9/current.htm",
    "https://www.in.gov/courts/files/order-rules-2026-26S-MS-8.pdf",
    "https://iga.in.gov/ic/2026/Title_31.html",
    "https://public.courts.in.gov/Decisions/api/Document/Opinion?Id=YJVxfWsjdbh3vEMInRDKIueSFZ_cp56C6nc_PPKeNHVysChqkjN8kWmV59GTKUIR0",
    "https://www.in.gov/courts/files/efiling-user-guide.pdf",
    "https://secure.in.gov/courts/efiling/2025",
    "https://times.courts.in.gov/2025/08/06/writing-a-new-chapter",
    "https://times.courts.in.gov/2026/02/17/ai-toolkit",
    "https://image.subscription.in.gov/lib/fe2d11747364047b721072/m/1/6fd00fdb-390c-4343-a211-a6144b4ba82f.pdf",
    "https://www.in.gov/courts/iocs/files/pubs-trial-court-filing.pdf",
    "https://www.in.gov/dA/562fa743b5/legal-future?language_id=1",
    "https://www.in.gov/dA/7ec200cb33/cca-annual-report-2018.pdf?language_id=1",
    "https://www.in.gov/courts/clerk/about/jnc-elections/nancarrow",
    "https://indianalegalhelp.org/wp-content/uploads/2025/02/Divorce-With-Children-When-Spouses-Agree-202509.pdf",
    "https://www.allencounty.in.gov/DocumentCenter/View/11863",
    "https://www.allencounty.in.gov/1097/Dissolution-of-Marriage",
    "https://www.allencounty.in.gov/1082/Divorce",
    "https://www.allencounty.in.gov/1079/Child-Support",
    "https://www.allencounty.in.gov/1076/Family-Court-Forms",
    "https://allencounty.in.gov/DocumentCenter/View/11861/Civil-Local-Rules-Effective-07012026-PDF?bidId=",
    "https://allencountyclerk.in.gov/wp-content/uploads/2026/07/Compilation-E-Filing-Updates-1-2022.7-2026.pdf",
    "https://secure.in.gov/courts/files/order-local-rules-2022-22S-MS-244.pdf",
    "https://www.courts.Oregon.gov/services/online/Documents/eFile/OJD-Policy-and-Standards-for-Acceptance-of-Electronic-Filings-in-the-Oregon-Circuit-Courts.pdf",
    "https://theindianalawyer.com/?p=139146",
    "https://iaals.du.edu/sites/default/files/documents/publications/cases_without_counsel_research_report.pdf",
    "https://iaals.du.edu/sites/default/files/documents/publications/fji-landscape-report.pdf",
    "https://www.ncsc.org/sites/default/files/media/document/KeyConsiderations.pdf",
}

LR = "LR02-TR58-20"
ILH = "ILH Divorce with Children packet"
IC_13 = "IC 31-15-2-13"
ILH_CAPTION = "Instruction: 'Fill out this top section to match the other court forms filed in this case'"

# (code, instrument, pinpoint) for every source marked verified, per the PRD [verified] tags
EXPECTED_VERIFIED = (
    {(c, "TR 88", "(A)(1)") for c in ("A1", "A2", "A3")}
    | {(f"B{i}", "TR 88", "(A)(2)") for i in range(1, 7)}
    | {
        ("D1", ILH, "p.3, p.26"),
        ("D1", "TR 6", "(H)"),
        ("D1", IC_13, "At least sixty (60) days after a petition is filed"),
        ("D1", "Allen County: Divorce page", "can only be filed sixty (60) days after the petition for dissolution has been filed"),
        ("D2", IC_13, "(1) written waiver of final hearing"),
        ("D3", LR, "(A)"),
        ("D4", "Child Support Guideline 3B", "when the court is asked to order support"),
        ("D4", "Allen County: Divorce page", "child support obligation worksheet must be completed and signed by all parties"),
        ("D4", "Allen County: Child Support page", "the court may not approve your Agreed Entry, and your case will be delayed"),
        ("D7", ILH, ILH_CAPTION),
        ("D10", "LR02-TR4-4", "(C), (A)(2)"),
        ("D11", LR, "(A)"),
        ("D11", "TR 82", "sufficient under the rules and must be accepted for filing subject to Rule 88"),
        ("D12", LR, "(B)"),
        ("D13", LR, "(C)"),
        ("ADV1", "LR02-FL00-36", "shall be ordered to attend"),
    }
)

OUTCOME_BY_TIER = {
    Tier.A: "Rejected",
    Tier.B: "Returned, 3 business days to cure",
    Tier.C: "Returned by the clerk for correction",
    Tier.D: "Court cure order or refusal",
    Tier.ADVISORY: "Advisory only; never blocks",
}

MANUAL = {"A1", "A2", "A3", "C3", "ADV1"}
HYBRID = {"D3", "D7", "D8", "D13"}
NOT_RAISED = {"A1", "A2", "A3", "C3", "ADV1"}
PRECEDENCE = {"C5": 2, "D2": 1, "D3": 1, "D5": 1}


def by_code():
    return {c.code: c for c in load_taxonomy().codes}


def test_verified_sources_match_snapshot():
    actual = {
        (c.code, s.instrument, s.pinpoint)
        for c in load_taxonomy().codes
        for s in c.sources
        if s.verified
    }
    assert actual == EXPECTED_VERIFIED


def test_all_urls_are_in_prd_sources():
    urls = {s.url for c in load_taxonomy().codes for s in c.sources if s.url}
    assert urls <= ALLOWED_URLS


def test_method_per_code():
    for code, c in by_code().items():
        if code in MANUAL:
            expected = Method.MANUAL
        elif code in HYBRID:
            expected = Method.HYBRID
        else:
            expected = Method.RULE
        assert c.method == expected, code


def test_prescan_may_raise_per_code():
    for code, c in by_code().items():
        assert c.prescan_may_raise == (code not in NOT_RAISED), code


def test_precedence_per_code():
    for code, c in by_code().items():
        assert c.precedence == PRECEDENCE.get(code), code


def test_outcome_matches_tier():
    for c in load_taxonomy().codes:
        assert c.outcome == OUTCOME_BY_TIER[c.tier], c.code


def test_adv1_status_is_advisory():
    assert by_code()["ADV1"].status == Status.ADVISORY


def test_provisional_templates_do_not_assert_a_requirement():
    # D11/D12 may not apply to this packet, so the wording stays neutral
    for c in load_taxonomy().codes:
        if c.status == Status.PROVISIONAL:
            for banned in ("is missing", "is needed", "must"):
                assert banned not in c.comment_template, f"{c.code}: {banned!r}"


def test_d10_d11_d12_templates():
    codes = by_code()
    assert codes["D10"].comment_template == (
        "A return of service is missing. "
        "This is not needed if the Allen County Sheriff served the papers."
    )
    assert codes["D11"].comment_template == (
        "Allen's local rule LR02-TR58-20(A) asks for a separate proposed order "
        "in imperative form. Court staff will confirm whether it applies to this packet."
    )
    assert codes["D12"].comment_template == (
        "Allen's local rule LR02-TR58-20(B) asks for a Notice of Trial Calendar Status. "
        "Court staff will confirm whether it applies to this packet."
    )


def ids(codes) -> set[str]:
    return {c.code for c in codes}


def test_default_file_loads_with_version():
    assert load_taxonomy().taxonomy_version == "0.1.0"


def test_counts_27_coded_plus_1_advisory():
    codes = load_taxonomy().codes
    assert len([c for c in codes if c.tier != Tier.ADVISORY]) == 27
    advisory = [c for c in codes if c.tier == Tier.ADVISORY]
    assert ids(advisory) == {"ADV1"}


def test_expected_id_set():
    assert ids(load_taxonomy().codes) == EXPECTED_IDS


def test_critical_codes_are_d1_d2_d4():
    assert ids(c for c in load_taxonomy().codes if c.critical) == {"D1", "D2", "D4"}


def test_d9_is_not_reused():
    assert "D9" not in ids(load_taxonomy().codes)


def test_provisional_codes_are_d11_d12():
    prov = [c for c in load_taxonomy().codes if c.status == Status.PROVISIONAL]
    assert ids(prov) == {"D11", "D12"}


def test_verified_sources_have_pinpoint():
    # a subsection, page or exact quote, so a reader can find the verified text
    for code in load_taxonomy().codes:
        for src in code.sources:
            if src.verified:
                assert src.pinpoint, f"{code.code}: {src.instrument}"


def test_load_taxonomy_accepts_explicit_path(tmp_path):
    tiny = {
        "taxonomy_version": "0.0.1",
        "codes": [
            {
                "code": "B1",
                "tier": "B",
                "outcome": "x",
                "title": "t",
                "defect": "d",
                "sources": [
                    {"instrument": "TR 88", "pinpoint": "(A)(2)", "url": None, "verified": False}
                ],
                "method": "rule",
                "status": "active",
                "critical": False,
                "prescan_may_raise": True,
                "open_question": None,
                "comment_template": "c",
                "precedence": None,
            }
        ],
    }
    path = tmp_path / "tiny.json"
    path.write_text(json.dumps(tiny))
    tax = load_taxonomy(path)
    assert tax.taxonomy_version == "0.0.1"
    assert ids(tax.codes) == {"B1"}
