"""Tests for the D7 explain-only LLM check (ADR 0010). A fake local server stands in for the model."""

import copy
import hashlib
import json
import time
from pathlib import Path

import pytest

from conftest import GOOD, chat_body
from courtside import llm
from courtside.llm import Annotation, AnnotationLabel, LLMSettings, annotate_d7
from courtside.packet import Packet
from courtside.prescan import Flag, run_prescan
from courtside.taxonomy import load_taxonomy

FIXTURE = Path(__file__).parent / "fixtures" / "sample-clean.json"
TAXONOMY = load_taxonomy()


def settings_for(fake, **over) -> LLMSettings:
    args = dict(url=fake.url, model="gemma-test", timeout=5.0, seed=7, runtime_note="vllm-metal 0.0-test")
    args.update(over)
    return LLMSettings(**args)


def packet_with_name_typo() -> Packet:
    data = copy.deepcopy(json.loads(FIXTURE.read_text(encoding="utf-8")))
    data["packet_id"] = "p-secret-id"
    for d in data["documents"]:
        if d["type"] == "settlement_agreement_and_decree":
            d["caption"]["petitioner"] = "Dana Exampel"
            d["text"] = "ZZ-PRIVATE-DECREE-TEXT"
    return Packet.model_validate(data)


def d7_flags() -> list[Flag]:
    flags, _ = run_prescan(packet_with_name_typo(), TAXONOMY)
    assert [f.code for f in flags] == ["D7"]
    return flags


# settings


def test_settings_from_env_none_without_url():
    assert LLMSettings.from_env({}) is None
    assert LLMSettings.from_env({"COURTSIDE_LLM_URL": "  "}) is None


def test_settings_from_env_defaults_and_overrides():
    s = LLMSettings.from_env({"COURTSIDE_LLM_URL": "http://127.0.0.1:8000/"})
    assert (s.url, s.model, s.timeout, s.seed, s.runtime_note) == (
        "http://127.0.0.1:8000", None, 30.0, 0, None,
    )
    s = LLMSettings.from_env(
        {
            "COURTSIDE_LLM_URL": "http://127.0.0.1:8000",
            "COURTSIDE_LLM_MODEL": "gemma",
            "COURTSIDE_LLM_TIMEOUT": "12.5",
            "COURTSIDE_LLM_SEED": "42",
            "COURTSIDE_RUNTIME_NOTE": "vLLM-Metal 0.1",
        }
    )
    assert (s.model, s.timeout, s.seed, s.runtime_note) == ("gemma", 12.5, 42, "vLLM-Metal 0.1")


def test_settings_bad_number_is_a_plain_error():
    with pytest.raises(ValueError, match="COURTSIDE_LLM_TIMEOUT"):
        LLMSettings.from_env({"COURTSIDE_LLM_URL": "http://x", "COURTSIDE_LLM_TIMEOUT": "soon"})
    with pytest.raises(ValueError, match="COURTSIDE_LLM_SEED"):
        LLMSettings.from_env({"COURTSIDE_LLM_URL": "http://x", "COURTSIDE_LLM_SEED": "1.5"})


# prompt file


def test_prompt_file_is_versioned_and_hashed():
    assert llm.PROMPT_VERSION == "d7-explain-v2"
    assert llm.PROMPT_PATH.name == "d7-explain-v2.md"
    # the v1 file stays, so older traces can still be checked against it
    assert (llm.PROMPT_PATH.parent / "d7-explain-v1.md").exists()
    text = llm.PROMPT_PATH.read_text(encoding="utf-8")
    for label in AnnotationLabel:
        assert label.value in text
    # explain-only: the prompt must say it never advises
    assert "advice" in text.lower() or "advise" in text.lower()
    assert llm.prompt_sha256() == hashlib.sha256(llm.PROMPT_PATH.read_bytes()).hexdigest()


# the annotation model


def test_annotation_schema_and_validation():
    assert {l.value for l in AnnotationLabel} == {
        "typo", "middle_name_or_initial", "likely_different_person", "unclear",
    }
    schema = Annotation.model_json_schema()
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"label", "reason"}
    with pytest.raises(ValueError):
        Annotation.model_validate({"label": "banana", "reason": "x"})
    with pytest.raises(ValueError):
        Annotation.model_validate({"label": "typo", "reason": "x", "confidence": 0.9})


# ok path


def test_ok_path_returns_annotation_and_trace(fake):
    flags = d7_flags()
    (res,) = annotate_d7(flags, settings_for(fake))
    assert res.status == "ok" and res.error is None
    assert res.annotation == Annotation(label=AnnotationLabel.TYPO, reason=GOOD["reason"])
    assert res.flag_index == 0
    assert (res.code, res.document, res.field) == ("D7", flags[0].document.value, "caption.petitioner")
    t = res.trace
    assert t["model"] == "fake-gemma"  # what the response reported, not what we asked for
    assert t["runtime_version"] == "0.11.0"
    assert t["runtime_note"] == "vllm-metal 0.0-test"
    assert t["prompt_version"] == "d7-explain-v2"
    assert t["prompt_sha256"] == llm.prompt_sha256()
    assert t["options"] == {"temperature": 0, "seed": 7, "max_tokens": llm.MAX_TOKENS}
    assert json.loads(t["raw_response"])["model"] == "fake-gemma"
    assert t["requested_at"]
    # flags are never changed
    assert flags == d7_flags()


def test_request_body_pins_options_and_schema(fake):
    annotate_d7(d7_flags(), settings_for(fake))
    (post,) = [r for r in fake.requests if r["path"] == "/v1/chat/completions"]
    body = post["body"]
    assert body["temperature"] == 0 and body["seed"] == 7 and body["model"] == "gemma-test"
    assert body["max_tokens"] == llm.MAX_TOKENS
    fmt = body["response_format"]
    assert fmt["type"] == "json_schema"
    assert fmt["json_schema"]["name"] == "d7_annotation"
    assert fmt["json_schema"]["schema"] == llm.request_schema()


def test_request_sends_only_the_flag_data_never_the_packet(fake):
    flags = d7_flags()
    annotate_d7(flags, settings_for(fake))
    (post,) = [r for r in fake.requests if r["path"] == "/v1/chat/completions"]
    system, user = post["body"]["messages"]
    assert system["role"] == "system" and system["content"] == llm.PROMPT_PATH.read_text(encoding="utf-8")
    assert user["role"] == "user"
    sent = json.loads(user["content"])
    # exactly three fields: the labels and the rule's own evidence string
    assert sent == {
        "field": "Petitioner's name",
        "document": "Settlement Agreement and Decree",
        "evidence": flags[0].evidence,
    }
    assert "Dana Exampel" in sent["evidence"]
    # nothing else from the packet is in the request: free text, id, metadata, signatures
    raw = json.dumps(post["body"])
    for secret in ("ZZ-PRIVATE-DECREE-TEXT", "p-secret-id", "2026-03-01", "certified_mail",
                   "both_self", "support_ordered", "Sam Example"):
        assert secret not in raw


def test_model_omitted_when_not_set(fake):
    annotate_d7(d7_flags(), settings_for(fake, model=None))
    (post,) = [r for r in fake.requests if r["path"] == "/v1/chat/completions"]
    assert "model" not in post["body"]


# failures: never raise, never change flags


@pytest.mark.parametrize(
    "content",
    ["not json at all", "[]", json.dumps({"label": "typo"}), json.dumps({"label": "banana", "reason": "x"})],
)
def test_bad_content_is_errored(fake, content):
    fake.chat = (200, chat_body(content))
    flags = d7_flags()
    (res,) = annotate_d7(flags, settings_for(fake))
    assert res.status == "errored" and res.annotation is None and res.error
    assert res.trace["model"] == "fake-gemma"
    assert json.loads(res.trace["raw_response"])["choices"][0]["message"]["content"] == content
    assert flags == d7_flags()


def test_response_without_choices_is_errored(fake):
    fake.chat = (200, {"model": "m"})
    (res,) = annotate_d7(d7_flags(), settings_for(fake))
    assert res.status == "errored" and res.error


def test_non_json_http_body_is_errored(fake):
    fake.chat = (200, "<html>oops</html>")
    (res,) = annotate_d7(d7_flags(), settings_for(fake))
    assert res.status == "errored"
    assert res.trace["raw_response"] == "<html>oops</html>"


def test_http_500_is_errored(fake):
    fake.chat = (500, {"error": "boom"})
    (res,) = annotate_d7(d7_flags(), settings_for(fake))
    assert res.status == "errored" and "500" in res.error
    assert res.trace["prompt_version"] == "d7-explain-v2"


def test_timeout_is_errored(fake):
    fake.chat_delay = 1.5
    start = time.monotonic()
    (res,) = annotate_d7(d7_flags(), settings_for(fake, timeout=0.3))
    assert res.status == "errored" and res.error
    assert time.monotonic() - start < 1.4


def test_server_down_is_errored():
    # port 1 on loopback: nothing listens
    s = LLMSettings(url="http://127.0.0.1:1", model="m", timeout=1.0, seed=0, runtime_note=None)
    (res,) = annotate_d7(d7_flags(), s)
    assert res.status == "errored" and res.error


def test_prompt_file_missing_is_errored(fake, monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "PROMPT_PATH", tmp_path / "nope.md")
    (res,) = annotate_d7(d7_flags(), settings_for(fake))
    assert res.status == "errored" and "prompt" in res.error.lower()
    assert fake.requests == []


# /version


@pytest.mark.parametrize("version", [(404, {"detail": "no"}), (200, "not json"), (200, {"x": 1})])
def test_version_absent_is_none_and_not_an_error(fake, version):
    fake.version = version
    (res,) = annotate_d7(d7_flags(), settings_for(fake))
    assert res.status == "ok"
    assert res.trace["runtime_version"] is None


# not configured and filtering


def test_not_configured_gives_not_run_and_no_calls(fake):
    flags = d7_flags()
    (res,) = annotate_d7(flags, None)
    assert res.status == "not_run" and res.annotation is None and res.error is None
    assert res.flag_index == 0
    assert fake.requests == []


PAIR = 'Petitioner\'s name on the Decree ("Dana Exampel") doesn\'t match the petition ("Dana Example").'


def _flag(code="D7", superseded_by=None, doc=None, field="caption.petitioner", evidence=PAIR) -> Flag:
    return Flag(
        code=code, document=doc, field=field, evidence=evidence, rules_version="r",
        superseded_by=superseded_by,
    )


def test_only_unsuperseded_d7_flags_are_annotated(fake):
    flags = [
        _flag("D2", field=None), _flag("D7", superseded_by="D1"), _flag("D7"),
        _flag("D7", field="caption.respondent"),
    ]
    results = annotate_d7(flags, settings_for(fake))
    # indexes point into the list that was passed in
    assert [r.flag_index for r in results] == [2, 3]
    assert all(r.status == "ok" for r in results)
    posts = [r for r in fake.requests if r["path"] == "/v1/chat/completions"]
    assert len(posts) == 2
    # one /version lookup per call, not per flag
    assert len([r for r in fake.requests if r["path"] == "/version"]) == 1


def test_no_d7_flags_means_no_calls(fake):
    assert annotate_d7([_flag("D2", field=None)], settings_for(fake)) == []
    assert fake.requests == []


# only party-name flags with two or more quoted values go to the model (prompt v2)

BLANK = 'Petitioner\'s name is blank on the Decree; the petition shows "Dana Example".'
PETITION_BLANK = "Petitioner's name is blank on the Petition."
ALL_PAIRS = (
    "Petitioner's name differs across documents: \"Dana Example\" (Decree); "
    "\"Dana Exampel\" (Waiver); \"D. Example\" (Worksheet)."
)


@pytest.mark.parametrize(
    "field, evidence, why",
    [
        ("caption.case_number", PAIR, "party names"),
        ("caption.court", PAIR, "party names"),
        ("caption.petitioner", BLANK, "two"),
        ("caption.petitioner", PETITION_BLANK, "two"),
        (None, PAIR, "party names"),
    ],
)
def test_ineligible_flags_are_not_sent(fake, field, evidence, why):
    (res,) = annotate_d7([_flag(field=field, evidence=evidence)], settings_for(fake))
    assert res.status == "not_run" and res.annotation is None
    assert res.error.startswith("not sent: ") and why in res.error
    assert fake.requests == []


def test_all_pairs_evidence_is_sent_whole(fake):
    (res,) = annotate_d7([_flag(evidence=ALL_PAIRS)], settings_for(fake))
    assert res.status == "ok"
    (post,) = [r for r in fake.requests if r["path"] == "/v1/chat/completions"]
    assert json.loads(post["body"]["messages"][1]["content"])["evidence"] == ALL_PAIRS


def test_evidence_is_capped_at_500_chars(fake):
    long = PAIR + " " + "x" * 2000
    annotate_d7([_flag(evidence=long)], settings_for(fake))
    (post,) = [r for r in fake.requests if r["path"] == "/v1/chat/completions"]
    assert len(json.loads(post["body"]["messages"][1]["content"])["evidence"]) == 500


def test_v2_prompt_covers_several_values():
    text = llm.PROMPT_PATH.read_text(encoding="utf-8").lower()
    assert "all" in text and "same party" in text


# local only (hard rule), no proxies, no redirects


@pytest.mark.parametrize(
    "url", ["http://example.com", "https://api.openai.com", "file:///etc/passwd", "ftp://127.0.0.1",
            "http://10.0.0.5:8000", "http://127.0.0.1.evil.com", "127.0.0.1:8000"],
)
def test_non_local_urls_are_rejected(url):
    with pytest.raises(ValueError, match="hard rule"):
        LLMSettings.from_env({"COURTSIDE_LLM_URL": url})
    with pytest.raises(ValueError, match="hard rule"):
        LLMSettings(url=url, model=None, timeout=1.0, seed=0, runtime_note=None)


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1:8000", "http://localhost:8000", "http://[::1]:8000", "https://localhost"]
)
def test_loopback_urls_pass(url):
    assert LLMSettings.from_env({"COURTSIDE_LLM_URL": url}).url == url


def test_proxy_environment_is_ignored(fake, monkeypatch):
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    (res,) = annotate_d7(d7_flags(), settings_for(fake))
    assert res.status == "ok"


def test_redirects_are_refused(fake):
    fake.redirect_to = fake.url + "/elsewhere"
    (res,) = annotate_d7(d7_flags(), settings_for(fake))
    assert res.status == "errored" and "redirect" in res.error.lower()
    assert not any(r["path"] == "/elsewhere" for r in fake.requests)


# circuit breaker


def test_one_timeout_then_the_rest_are_skipped(fake):
    fake.chat_delay = 1.5
    flags = [_flag(), _flag(field="caption.respondent"), _flag(evidence=ALL_PAIRS)]
    start = time.monotonic()
    results = annotate_d7(flags, settings_for(fake, timeout=0.3))
    assert time.monotonic() - start < 1.2  # one timeout, not three
    assert [r.status for r in results] == ["errored"] * 3
    assert "skipped after earlier failure" in results[1].error
    assert "skipped after earlier failure" in results[2].error
    assert len([r for r in fake.requests if r["path"] == "/v1/chat/completions"]) == 1


def test_server_down_skips_after_the_first_failure():
    s = LLMSettings(url="http://127.0.0.1:1", model="m", timeout=1.0, seed=0, runtime_note=None)
    results = annotate_d7([_flag(), _flag(field="caption.respondent")], s)
    assert "skipped after earlier failure" in results[1].error


def test_bad_content_does_not_trip_the_breaker(fake):
    fake.chat = (200, chat_body("not json"))
    results = annotate_d7([_flag(), _flag(field="caption.respondent")], settings_for(fake))
    assert len([r for r in fake.requests if r["path"] == "/v1/chat/completions"]) == 2
    assert all("skipped" not in r.error for r in results)


def test_version_lookup_has_a_short_timeout(fake, monkeypatch):
    seen = []
    real = llm._request

    def spy(method, url, timeout, payload=None):
        seen.append((url.rsplit("/", 1)[-1], timeout))
        return real(method, url, timeout, payload)

    monkeypatch.setattr(llm, "_request", spy)
    annotate_d7(d7_flags(), settings_for(fake, timeout=30.0))
    assert ("version", 3.0) in seen and ("completions", 30.0) in seen


# the schema sent and the trace of it


def test_sent_schema_is_inline_and_hashed(fake):
    annotate_d7(d7_flags(), settings_for(fake))
    (post,) = [r for r in fake.requests if r["path"] == "/v1/chat/completions"]
    sent = post["body"]["response_format"]["json_schema"]["schema"]
    assert "$ref" not in json.dumps(sent) and "$defs" not in json.dumps(sent)
    assert sent["properties"]["label"]["enum"] == [l.value for l in AnnotationLabel]
    assert sent["additionalProperties"] is False and set(sent["required"]) == {"label", "reason"}
    res = annotate_d7(d7_flags(), settings_for(fake))[0]
    assert res.trace["schema_sha256"] == hashlib.sha256(
        json.dumps(sent, sort_keys=True).encode()
    ).hexdigest()


def test_trace_records_requested_model_and_base_url(fake):
    (res,) = annotate_d7(d7_flags(), settings_for(fake))
    assert res.trace["requested_model"] == "gemma-test"
    assert res.trace["base_url"] == fake.url
    # and on a failure too, so errored rows can still be traced
    fake.chat = (500, {})
    (bad,) = annotate_d7(d7_flags(), settings_for(fake))
    assert bad.trace["base_url"] == fake.url and bad.trace["schema_sha256"]
