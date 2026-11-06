// Netlify Edge Function: POST /api/screen
// Holds the Anthropic API key, fills the fixed prompt for the requested stage,
// and streams Claude's answer back to the page as server-sent events.
//
// Environment variables (Site configuration > Environment variables):
//   ANTHROPIC_API_KEY  required
//   ACCESS_CODE        required: shared code users enter on the Settings tab
//   STAGE1_MODEL       optional, default claude-sonnet-5-5
//   STAGE2_MODEL       optional, default claude-opus-5-5
//   STAGE2_MAX_TOKENS  optional, default 16000
//   TEMPERATURE        optional, default 0; set to "none" to omit
//
// Why an edge function: edge functions count only CPU time (50 ms), not time spent
// waiting on Claude, and must start their response within 40 s. Streaming starts
// the response at once, so long reviews are not cut off.

import { PROMPTS } from "./prompts.js";

const MAX_INPUT_BYTES = 900_000;
const DEFAULT_MODEL = { 1: "claude-sonnet-5-5", 2: "claude-opus-5-5" };
const MAX_TOKENS = { 1: 2000, 2: 16000 };

const env = (k) => (typeof Netlify !== "undefined" ? Netlify.env.get(k) : undefined);
const json = (obj, status) =>
  new Response(JSON.stringify(obj), { status, headers: { "content-type": "application/json", "cache-control": "no-store" } });

function sameSecret(a, b) {
  const x = new TextEncoder().encode(a), y = new TextEncoder().encode(b);
  let diff = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) diff |= (x[i] || 0) ^ (y[i] || 0);
  return diff === 0;
}

// Settings > Check connection: one tiny request per stage model, reporting any API error verbatim.
async function checkModel(stage, apiKey, temp) {
  const model = env(`STAGE${stage}_MODEL`) || DEFAULT_MODEL[stage];
  const payload = { model, max_tokens: 5, messages: [{ role: "user", content: "Reply with only the word OK." }] };
  if (temp !== "none") payload.temperature = temp === undefined || temp === "" ? 0 : Number(temp);
  try {
    const r = await fetch("https://api.anthropic.com/v1/messages", {
      method: "POST",
      headers: { "x-api-key": apiKey, "anthropic-version": "2023-06-01", "content-type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (r.ok) return { stage, model, ok: true };
    let msg = ""; try { msg = (await r.json())?.error?.message || ""; } catch {}
    const hint = r.status === 401 ? "Check ANTHROPIC_API_KEY."
      : r.status === 404 ? `Set STAGE${stage}_MODEL to a model your API account can use.`
      : /temperature/i.test(msg) ? "Set TEMPERATURE to none."
      : /credit|billing/i.test(msg) ? "Add credits to the API account in the Claude Console."
      : "";
    return { stage, model, ok: false, status: r.status, message: msg.slice(0, 300), hint };
  } catch {
    return { stage, model, ok: false, message: "Couldn't reach the Claude API." };
  }
}

export default async (req) => {
  if (req.method !== "POST") return json({ code: "method_not_allowed" }, 405);
  const apiKey = env("ANTHROPIC_API_KEY"), access = env("ACCESS_CODE");
  if (!apiKey || !access) return json({ code: "server_not_configured", message: "The server needs ANTHROPIC_API_KEY and ACCESS_CODE." }, 500);
  if (!sameSecret(req.headers.get("x-access-code") || "", access)) return json({ code: "unauthorized" }, 401);

  const len = Number(req.headers.get("content-length") || 0);
  if (len > MAX_INPUT_BYTES) return json({ code: "prompt_too_large" }, 413);
  let body;
  try { body = await req.json(); } catch { return json({ code: "invalid_request", message: "Body must be JSON." }, 400); }

  const stage = String(body && body.stage);
  const temp = env("TEMPERATURE");
  if (stage === "check") return json({ checks: await Promise.all(["1", "2"].map((s) => checkModel(s, apiKey, temp))) }, 200);
  const spec = PROMPTS[stage];
  if (!spec) return json({ code: "invalid_request", message: "stage must be 1 or 2" }, 400);
  const inputs = (body && body.inputs) || {};
  let prompt = spec.template, total = 0;
  for (const k of spec.keys) {
    const v = inputs[k];
    if (typeof v !== "string") return json({ code: "invalid_request", message: `missing input ${k}` }, 400);
    total += v.length;
    prompt = prompt.split("{{" + k + "}}").join(v);
  }
  if (total > MAX_INPUT_BYTES) return json({ code: "prompt_too_large" }, 413);

  const payload = {
    model: env(`STAGE${stage}_MODEL`) || DEFAULT_MODEL[stage],
    max_tokens: Number(env(`STAGE${stage}_MAX_TOKENS`)) || MAX_TOKENS[stage],
    stream: true,
    messages: [{ role: "user", content: prompt }],
  };
  if (temp !== "none") payload.temperature = temp === undefined || temp === "" ? 0 : Number(temp);

  let upstream;
  try {
    upstream = await fetch("https://api.anthropic.com/v1/messages", {
      method: "POST",
      headers: { "x-api-key": apiKey, "anthropic-version": "2023-06-01", "content-type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    return json({ code: "upstream_error", message: "Couldn't reach the Claude API." }, 502);
  }
  if (!upstream.ok) {
    let detail = ""; try { detail = (await upstream.json())?.error?.message || ""; } catch {}
    const s = upstream.status;
    const code = s === 429 || s === 529 ? "rate_limited"
      : s === 401 || s === 403 ? "server_not_configured"
      : s === 413 || /too long|too large/i.test(detail) ? "prompt_too_large"
      : s === 400 ? "invalid_request" : "upstream_error";
    const message = code === "server_not_configured" ? "The Claude API rejected the server's API key." : detail.slice(0, 300);
    return json({ code, message }, s === 401 || s === 403 ? 500 : s);
  }
  return new Response(upstream.body, {
    status: 200,
    headers: { "content-type": "text/event-stream", "cache-control": "no-store", "x-content-type-options": "nosniff" },
  });
};
