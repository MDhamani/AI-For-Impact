# Filing Field Helper — Design Decisions

Oct 30, 2026 · @Rishi Srikaanth

One record per design decision (ADR). Requirements live in the PRD.

## ADR-001: Field identification

**Decision (2026-10-30):** build a field catalog once from a blank form, then identify the clicked field at runtime by matching its on-page box against that catalog. The widget never reads iFiller's server responses while the user works.

**Context.** iFiller (vendor: Formatta) draws each page as image tiles. Fields have no name or label in the page, but each one has an invisible click target with an exact box, and one floating editor moves onto whichever field is clicked. On load, iFiller fetches a form definition that lists every field's name, box, tooltip and input mask.

**Options tested on the live form:**

| Option | Result | Why not / why |
| --- | --- | --- |
| A. Position only | Works | No names; every box labeled by hand |
| B. Parse the definition at runtime | Works | Later responses carry the user's answers (dummy "ZZTEST" came back for `Caption1`), breaking D3 |
| **C. Catalog built once + position match** | **Works** | **Named fields, never touches user data** |
| D. Vendor field-focus hook | Not available | No public API on the page, no docs online |

**How C works**

1. One-off: load a blank form, decode its definition into `catalog/<form-version>.json` (page, field name, box, label), hand-label generic names like `EditBox17`.
2. Runtime: when the editor moves, read its box, find the catalog field on that page with the same box (a few px tolerance), show that field's explanation.
3. Drift check: on each page, compare the click-target boxes in the page with the catalog. Any mismatch turns help off for that page (FR3). Click-target boxes never contain answers.

**Consequences.** Names give stable content keys across languages. A form edit by the county means re-running the one-off catalog step. Matching depends on iFiller's page offsets (+98 px, +64 px between definition and page), which the catalog step records rather than hard-codes.

## One bundle, two loaders

&#91;embedded content: architecture · one bundle, two loaders\]

Only the loader on the left changes between demo and production; the widget, content files and chat API stay the same.

## Portability rules (proposed)

If the demo works through a plain script tag in our tests, the production version is the same file with a different loader.

1. **One bundle.** All widget code ships as one self-contained `widget.js` that runs in the page itself. No browser-extension APIs inside it.
2. **Thin loaders.** The demo extension does exactly one thing: insert `<script src=".../widget.js" data-…>` into the iFiller page. Production is the county or Formatta adding that same tag.
3. **Config through the tag.** Content URL, chat API URL, form version and default language come from the tag's `data-` attributes. Nothing hard-coded.
4. **Isolated UI.** The panel renders inside a Shadow DOM container, so iFiller's styles and ours cannot break each other.
5. **Content as versioned static files.** Field catalog and explanations (EN, ES, MY) are JSON fetched from a URL, keyed by form version and language.
6. **Separate chat API.** The LLM key lives only on our server. The API accepts requests only from the iFiller origin. No secrets in `widget.js`.
7. **No storage.** Nothing saved in the browser or extension storage (privacy requirement, and it keeps both loaders identical).
8. **Fail quiet.** Missing config, content or API means "help unavailable" in the panel; iFiller keeps working untouched.
9. **Test the production path.** Automated tests load the real form and inject `widget.js` with a plain script tag, never through the extension.
10. **Security policy.** iFiller sends no Content-Security-Policy today. If the county adds one, our script and API domains must be on its allowlist.

## Next decisions and open questions

Chat architecture is next, because it drives hosting, cost and the advice-line guardrails.

- [ ] ADR-002: chat — which LLM, retrieval vs. whole source set in the prompt, where the API runs
- [ ] ADR-003: widget stack — plain TypeScript vs. a small UI library, inside the one-bundle rule
- [ ] ADR-004: hosting for `widget.js` and content JSON (demo and production)
- [ ] Ask the county / Formatta: can a script tag be added, and can reviewed explanations go into iFiller's native field tooltips?
- [ ] Production: who hosts `widget.js`, the county or us?
