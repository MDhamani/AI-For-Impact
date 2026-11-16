"""Explain-only LLM check for D7 (ADR 0010).

The model labels a D7 flag the rules already raised. It adds no flags and removes none,
and a failed call is recorded as errored, never raised. Only the flag's own evidence string
and its field and document labels go to the model, never the packet.

Hard rule: packet content never leaves the machine. Settings accept only loopback URLs, calls
ignore proxy environment variables and redirects are refused.

Worst case for one packet: the first connection error or timeout stops all further calls for
that packet (the rest are recorded as skipped), so intake waits at most the /version lookup
(3 s) plus one request timeout, not one timeout per flag.

Model note: the prompt is one system message. Gemma 2 chat templates reject the system role;
use Gemma 3 or later, or merge the prompt into the user message.
"""

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
import urllib.parse
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import Field

from courtside._base import Strict
from courtside.prescan import Flag
from courtside.rules._helpers import DOC_LABELS, FIELD_LABELS

# bump deliberately when the prompt file changes; the SHA-256 in each trace catches edits that forget
PROMPT_VERSION = "d7-explain-v2"
# this file is <repo>/src/courtside/llm.py, so parents[2] is the repo root (same as the taxonomy loader)
PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / f"{PROMPT_VERSION}.md"

# a label and one sentence fit well inside this; a small cap keeps a rambling model cheap
MAX_TOKENS = 200
TEMPERATURE = 0
SCHEMA_NAME = "d7_annotation"
# long evidence (many documents) is cut here so the request stays small
MAX_EVIDENCE_CHARS = 500
# /version is a nicety; never let it hold up intake for long
VERSION_TIMEOUT = 3.0
# the only hosts a packet may be sent to (hard rule: packet content never leaves the machine)
LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}


@dataclass(frozen=True)
class LLMSettings:
    """Where the local model lives and how to call it. Built from the environment."""

    url: str  # base URL, e.g. http://127.0.0.1:8000
    model: str | None  # sent as-is; left out of the request when None
    timeout: float
    seed: int
    runtime_note: str | None  # free text, e.g. the vLLM-Metal version, if the API can't say

    def __post_init__(self) -> None:
        # checked here, not only in from_env, so no code path can build settings for a remote host
        parts = urllib.parse.urlsplit(self.url)
        if parts.scheme not in ("http", "https") or parts.hostname not in LOCAL_HOSTS:
            raise ValueError(
                f"COURTSIDE_LLM_URL must be an http(s) address on this machine (127.0.0.1, ::1 or "
                f"localhost), got {self.url!r}. This is the hard rule: packet content never goes to a remote LLM."
            )

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "LLMSettings | None":
        """Settings from COURTSIDE_LLM_*; None when no URL is set (the check is then not run)."""
        env = os.environ if environ is None else environ
        url = env.get("COURTSIDE_LLM_URL", "").strip()
        if not url:
            return None

        def number(name: str, default: str, kind: type) -> float | int:
            try:
                return kind(env.get(name, default))
            except ValueError as exc:
                raise ValueError(f"{name} must be a number, got {env.get(name)!r}") from exc

        return cls(
            url=url.rstrip("/"),
            model=env.get("COURTSIDE_LLM_MODEL", "").strip() or None,
            timeout=float(number("COURTSIDE_LLM_TIMEOUT", "30", float)),
            seed=int(number("COURTSIDE_LLM_SEED", "0", int)),
            runtime_note=env.get("COURTSIDE_RUNTIME_NOTE", "").strip() or None,
        )


class AnnotationLabel(StrEnum):
    TYPO = "typo"
    MIDDLE_NAME_OR_INITIAL = "middle_name_or_initial"
    LIKELY_DIFFERENT_PERSON = "likely_different_person"
    UNCLEAR = "unclear"


class Annotation(Strict):
    """What the model returns. No confidence on purpose: self-reported confidence isn't calibrated."""

    label: AnnotationLabel = Field(description="Which of the four explanations fits the two values.")
    reason: str = Field(description="One short sentence pointing at what led to the label.")


class AnnotationResult(Strict):
    flag_index: int = Field(description="Position of the flag in the list given to annotate_d7.")
    code: str
    document: str | None
    field: str | None
    status: Literal["ok", "errored", "not_run"]
    annotation: Annotation | None = None
    error: str | None = None
    trace: dict = Field(
        default_factory=dict,
        description="Model, runtime, prompt, options and raw response, so the output can be traced.",
    )


def _inline_refs(node, defs: dict):
    """Replace every {"$ref": "#/$defs/X"} with the definition itself."""
    if isinstance(node, list):
        return [_inline_refs(n, defs) for n in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        target = defs[node["$ref"].rsplit("/", 1)[-1]]
        # siblings of the $ref (a field's description) win over the definition's own
        return _inline_refs({**target, **{k: v for k, v in node.items() if k != "$ref"}}, defs)
    return {k: _inline_refs(v, defs) for k, v in node.items()}


def request_schema() -> dict:
    """Annotation's JSON schema with no $defs or $ref, which some structured-output backends reject."""
    schema = Annotation.model_json_schema()
    defs = schema.pop("$defs", {})
    return _inline_refs(schema, defs)


def schema_sha256() -> str:
    """Hash of the schema actually sent, with sorted keys so the hash doesn't depend on order."""
    return hashlib.sha256(json.dumps(request_schema(), sort_keys=True).encode("utf-8")).hexdigest()


def prompt_sha256() -> str:
    return hashlib.sha256(PROMPT_PATH.read_bytes()).hexdigest()


def _is_target(flag: Flag) -> bool:
    # superseded flags are overruled on the same document, so there is nothing to explain
    return flag.code == "D7" and flag.superseded_by is None


def _model_input(flag: Flag) -> dict:
    """The only data the model sees: labels plus the rule's own evidence (it quotes both values)."""
    key = (flag.field or "").removeprefix("caption.")
    return {
        "field": FIELD_LABELS.get(key, flag.field),
        "document": DOC_LABELS.get(flag.document, flag.document.value) if flag.document else None,
        "evidence": flag.evidence[:MAX_EVIDENCE_CHARS],
    }


def _not_sent_reason(flag: Flag) -> str | None:
    """Why a flag stays out of the model, or None if it may go (prompt v2 handles party names only)."""
    if flag.field not in ("caption.petitioner", "caption.respondent"):
        return "only party names are explained"
    # the rule's evidence quotes each compared value; a blank field quotes fewer than two
    if len(re.findall(r'"[^"]*"', flag.evidence)) < 2:
        return "the evidence quotes fewer than two values to compare"
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # a redirect could send the packet text somewhere else, so any redirect is an error
        raise urllib.error.HTTPError(req.full_url, code, f"redirect refused (to {newurl})", headers, fp)


def _request(method: str, url: str, timeout: float, payload: dict | None = None) -> str:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    # empty ProxyHandler: HTTP_PROXY and friends in the environment are ignored
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    with opener.open(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8")


def _runtime_version(settings: LLMSettings) -> str | None:
    """vLLM answers GET /version with {"version": ...}; anything else means unknown."""
    try:
        version = json.loads(_request("GET", f"{settings.url}/version", min(VERSION_TIMEOUT, settings.timeout)))["version"]
    except Exception:
        return None
    return version if isinstance(version, str) else None


def _result(index: int, flag: Flag, status: str, **extra) -> AnnotationResult:
    return AnnotationResult(
        flag_index=index, code=flag.code, document=flag.document.value if flag.document else None,
        field=flag.field, status=status, **extra,
    )


def _annotate_one(
    index: int, flag: Flag, settings: LLMSettings, system: str, trace: dict
) -> tuple[AnnotationResult, bool]:
    """One call. Returns the result and whether the server couldn't be reached (or timed out)."""
    result = _result(index, flag, "errored")
    trace = {**trace, "model": None, "raw_response": None, "requested_at": datetime.now(UTC).isoformat()}
    payload = {
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(_model_input(flag))},
        ],
        "temperature": TEMPERATURE,
        "seed": settings.seed,
        "max_tokens": MAX_TOKENS,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": SCHEMA_NAME, "schema": request_schema()},
        },
    }
    if settings.model:
        payload["model"] = settings.model
    unreachable = False
    try:
        try:
            raw = _request("POST", f"{settings.url}/v1/chat/completions", settings.timeout, payload)
        except urllib.error.HTTPError as exc:
            # keep the server's own error text in the trace; the server did answer
            trace["raw_response"] = exc.read().decode("utf-8", errors="replace")
            raise
        trace["raw_response"] = raw
        body = json.loads(raw)
        trace["model"] = body.get("model")
        content = body["choices"][0]["message"]["content"]
        result.annotation = Annotation.model_validate_json(content)
        result.status = "ok"
    except Exception as exc:
        # the check is add-only: any failure leaves the rule's flag alone and says so here
        result.error = f"{type(exc).__name__}: {exc}"
        # HTTPError is a URLError too, but it means the server answered
        unreachable = isinstance(exc, (urllib.error.URLError, OSError)) and not isinstance(
            exc, urllib.error.HTTPError
        )
    result.trace = trace
    return result, unreachable


def annotate_d7(flags: list[Flag], settings: LLMSettings | None) -> list[AnnotationResult]:
    """Label each live D7 flag. One result per such flag; never raises and never changes `flags`.

    Flags the model can't help with (not a party name, or fewer than two quoted values) are
    not_run with "not sent: <reason>" and cost no call. After the first connection error or
    timeout the remaining flags are recorded as errored without calling.
    """
    targets = [(i, f) for i, f in enumerate(flags) if _is_target(f)]
    if settings is None:
        return [_result(i, f, "not_run") for i, f in targets]
    if not targets:
        return []
    trace = {
        "base_url": settings.url,
        "requested_model": settings.model,
        "runtime_note": settings.runtime_note,
        "prompt_version": PROMPT_VERSION,
        "schema_sha256": schema_sha256(),
        "options": {"temperature": TEMPERATURE, "seed": settings.seed, "max_tokens": MAX_TOKENS},
    }
    skipped = {i: _not_sent_reason(f) for i, f in targets}
    sendable = [(i, f) for i, f in targets if skipped[i] is None]
    try:
        system = PROMPT_PATH.read_text(encoding="utf-8")
        trace["prompt_sha256"] = prompt_sha256()
    except OSError as exc:
        system = None
        read_error = f"Could not read the prompt file: {type(exc).__name__}: {exc}"
    if sendable and system is not None:
        # once per call, not per flag: the runtime can't change in the middle of a packet
        trace["runtime_version"] = _runtime_version(settings)
    results = []
    down = False
    for i, f in targets:
        if skipped[i] is not None:
            results.append(_result(i, f, "not_run", error=f"not sent: {skipped[i]}"))
        elif system is None:
            results.append(_result(i, f, "errored", error=read_error, trace=trace))
        elif down:
            results.append(
                _result(i, f, "errored", error="skipped after earlier failure", trace=trace)
            )
        else:
            result, down = _annotate_one(i, f, settings, system, trace)
            results.append(result)
    return results
