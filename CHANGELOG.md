# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow [SemVer](https://semver.org/).

## [Unreleased]

## [1.1.5] - 2026-12-07

### Security
- **A name right after an escape written out is masked.** Text that holds a line break or a tab
  written out as a backslash and a letter, `\r\n` or `\t` (a JSON or a log pasted into the chat,
  a note imported so, a mail from a form that writes its escapes), hid the name after it from
  polanon: "Katarzyna Testowska" after `\r\n` and "Jan Testowski" after `\t` went to the model
  whole by default, and their first names with NER mode on. polanon 0.4.4 reads such escapes as
  the characters they stand for. A line break stored as one, in a tool result too, was masked
  before.
- **With NER mode on, a surname after a token's colon is masked.** PolSales keeps the chat
  history with real values and masks it with polanon's `plain_input=True`, which writes
  token-shaped text in square brackets before reading it. A message in the history with a surname
  right after a token's colon, `<OSOBA_4:Kubiak>`, became `[OSOBA_4:Kubiak]`, the spaCy model read
  that as one word, and the surname went to the model with every request of the conversation.
  polanon 0.4.7 masks it, `[OSOBA_4:<OSOBA_1>]`, restored as `[OSOBA_4:Kubiak]`. Without NER mode
  nothing changes here: the rules find no surname on its own, after a colon or not, and a first
  name after the colon was masked before.

### Changed
- polanon 0.4.7 or later is required (from 0.4.3), for the `ner` extra too, so no install that
  meets the requirement lacks the fixes above. A Docker deployment gets it with
  `docker compose up -d --build` after the update: the changed `pyproject.toml` rebuilds the
  backend image's dependency layer. An image built before keeps the polanon it had.
- In NER mode, polanon's ML filter reviews a history sent again only once (0.4.5): masking the
  same 80 messages on a later request took about 0.10 s instead of 0.16 s. The arbiter that 0.4.5
  added, FastPDN beside the spaCy model, stays off: PolSales does not turn it on.

## [1.1.4] - 2026-11-22

### Fixed
- **A surname first recognised later in the history is masked in the earlier messages too.**
  The history was masked message by message, so "Czy Kowalczyk dzwonił?" went to the model in
  clear when only a later message named "Adam Kowalczyk". The whole history is now masked with
  polanon's `MaskedTurn.mask_messages`, which masks an earlier message again once a value is
  recognised in a later one.
- **A client's NIP is masked however its digits are grouped.** The panel listed a NIP as stored
  and in one grouping, 123-456-78-90, so a NIP the rules do not read, such as one stored with a
  typo in its checksum, went out as "123 45 67 890". polanon 0.4.2 finds a listed number of nine
  digits or more with or without spaces, hyphens, dots or slashes.

### Changed
- polanon 0.4.3 or later is required (from 0.4.1). The masking runs on polanon's `MaskedTurn`,
  and the code it now covers is gone from the panel: its own stream restorer, its restore of tool
  arguments as the mapping holds them (now `restore_data(as_held=True)`), its defusing of a token
  in the input (now `plain_input=True`, for a history stored with real values), the copy of a
  client name without its legal form and of a NIP with dashes in the known values, and the
  allowlist trimmed for a client named like a brand. A one-word client name without its legal
  form ("Budex" for "Budex Sp. z o.o.") is still listed by the panel, which polanon leaves out on
  purpose.
- A value in a tool result that is not JSON, such as a Decimal or a date, is masked as the text
  the model gets, a token in that text defused too, not passed through and turned into text after
  the masking.

## [1.1.3] - 2026-11-20

### Fixed
- **An import error no longer shows the SQL and the row.** When the database rejected a row of a
  marketing CSV or a historical order import, the error list returned SQLAlchemy's full message:
  the SQL statement, its parameters and PostgreSQL's DETAIL with the row's values. It now gives
  the row number and the database's short reason, such as "numeric field overflow". Found by
  CodeQL (py/stack-trace-exposure).

## [1.1.2] - 2026-11-19

### Fixed
- **A person named again in another case is restored.** polanon 0.4 masks such a mention as
  `<OSOBA_1:celownik>`, and the model writes the token back as it got it. The panel's restore read
  only tokens without a case, so the answer showed `<OSOBA_1:celownik>` itself, a tool got it as
  an argument, and the count of unknown tokens missed it. In an answer the name now comes back
  declined ("Janowi Testowskiemu") through polanon's own restore; in tool arguments and parsed
  fields, which go to the database, it comes back as written. A stale cased token in the history
  is defused like any other, and a streamed one is held back until it is whole.

### Changed
- polanon 0.4.1 or later is required (from 0.2.2). 0.4 masks a person named again in another
  case with a token that carries the case, and 0.4.1 masks a PESEL however its digits are
  grouped, a name written with Cyrillic letters that look Latin and a KRS number as KRS.

## [1.1.1] - 2026-11-19

### Changed
- The frontend image is built on Node 26 LTS (from 24), and CI runs the frontend's tests,
  typecheck and build on Node 26 as well.
- The backend image runs Python 3.14 (from 3.12), and CI runs the backend tests on 3.14 next to
  3.12 and 3.13. Python 3.15 stays out for now: google-ads, which the `google` extra installs,
  does not support it yet.

## [1.1.0] - 2026-11-13

### Added
- `evals/`: an evaluation of the assistant on the demo data. 18 questions with the expected number
  computed by plain SQL and 4 traps (deleting data, a question outside the data, a command in a
  product name and in an e-mail subject), run through the real chat loop with masking on.
  Metrics: tool choice, number matches SQL, refusal in the traps, unknown polanon tokens, cost
  and time. CI runs it on a mock model (`tests/test_evals.py`); a paid run needs `--yes` and
  prints a cost estimate first.
- Optional `google` extra (`google-analytics-data`, `google-auth`, `google-ads`) for the GA4 and
  Google Ads integrations, and a `BACKEND_EXTRAS` build arg for the Docker images. Without the
  packages a configured integration reports how to install them instead of an `ImportError`,
  on the dashboard and in Settings.

### Fixed
- `EMAIL_PARSER_ESCALATION_MODEL` was read by the e-mail parser but missing from the settings,
  so it could not be set; it is now a documented setting (empty = the chat model).

### Changed
- `docs/08-plan-etapow.md` is marked as an archived build plan; the README test counts
  match the current suite (310 backend, 17 frontend).
- The Polish number format used by the weekly summary and the recommendations lives in one
  helper, `app/services/text_format.num_pl` (it was duplicated in both services).

### Security
- Prompt injection: the AI e-mail parser gets the sender, subject and body between
  `<dane_maila>` tags, and the assistant gets every tool result (also from history) between
  `<wynik_narzedzia>` tags. Both system prompts say the tagged content is data, not
  instructions, and the same tag inside the text is defused so it cannot close the block.
  The database still stores tool results as plain JSON.
- `deploy/run-local.ps1` checks the SHA256 of the PostgreSQL ZIP it downloads (`Get-FileHash`
  against a pinned value) and stops, deleting the file, before unpacking anything that does not
  match. A failed download now stops the script too.
- Assistant conversations belong to the account that started them (migration `0020`; existing
  conversations go to the first account) and the chat API lists and opens only the caller's own.
  Before, every account saw every conversation.
- Assistant tools fail closed: when the read-only `assistant_ro` session cannot be used, or
  runs as another role, every tool returns an error that points to the README and a warning is
  logged. Before, the tools silently fell back to the application's full-privilege session.

## [1.0.0] - 2026-11-09

First public release.

### Added
- PII masking with [polanon](https://pypi.org/project/polanon/) for every LLM call: assistant
  chat (question, history, tool results), weekly summaries, recommendations and the AI e-mail
  parser. Tokens are restored locally in tool arguments, structured output and the streamed answer.
- Values known from the database are always masked (polanon `DenylistGuard`): client company
  names (also without the legal form), NIPs with and without dashes, draft and contact names,
  also when a name looks like a well-known brand.
- Fail closed: with masking on and polanon unavailable, nothing is sent to the model.
- Settings -> AI privacy: masking switch, optional spaCy NER mode, polanon install status.
  Stored in the new `ops.app_settings` table (migration `0019`).
- Chat badge with the number of masked values and the question exactly as the model saw it.
- `AI_BASE_URL` alone enables a custom Anthropic-compatible endpoint without an API key, and
  `tools/mock_llm.py`, a local mock model for demos and end-to-end tests.
- Tests: masking contract with a fake anonymizer, the same scenarios with the real polanon,
  an end-to-end test through the Anthropic SDK over HTTP, fail-closed tests, e-mail parser tests.
- CI on Linux and Windows (PostgreSQL, ruff, migrations, backend tests with warnings as errors,
  frontend tests, typecheck and build), on Node 24 LTS with actions v7.
- `frontend/Dockerfile`: the Caddy image now contains the built frontend.

### Fixed
- GDPR e-mail retention never ran: it updated a column that does not exist and rolled back the
  whole nightly job (expired sessions, sync log). It now clears the body, HTML, headers and
  attachment metadata of handled e-mails, and each clean-up step has its own transaction.
- Behind Caddy every login came from the proxy's IP, so 5 wrong passwords from anyone locked the
  owner out for 15 minutes; uvicorn now reads `X-Forwarded-For` (`--proxy-headers`).
- Docker Compose served an empty frontend: the `frontend_dist` volume was never filled.
- `get_company_profile` and `get_orders` did not find a company when the NIP was given with
  dashes or a `PL` prefix.
- Chat showed raw tool names for 4 of the 13 tools; the "assistant unavailable" hint named the
  wrong environment variable.
- A test assumed the Anthropic SDK always sends `x-api-key`; SDK 0.120+ sends a Bearer header.
- Vitest printed deprecation warnings from the React plugin; the Vite config did not typecheck.

### Security
- Dependency audit: `pip-audit` clean; frontend upgraded to Vite 8, `@vitejs/plugin-react` 6,
  React Router 7 and Vitest 4.1.12, so `npm audit` reports 0 vulnerabilities (was 13, incl. a
  React Router open redirect and Vite dev-server path traversal).
- Ruff security rules (flake8-bandit, `S`) run in CI; every f-string SQL was checked to interpolate
  only constant fragments chosen in code, with values always passed as bind parameters.
- Row limits from tool arguments are clamped on the server (the JSON schema is only a hint);
  chat input and login fields have length limits.
- Independent security review, all findings fixed:
  - login limits per address (IPv6 per /64) and per existing account, constant-time handling
    of unknown usernames, sessions revoked on password change;
  - CSRF protection (Origin / Sec-Fetch-Site check) for state-changing API requests;
  - request body capped while streaming (chunked bodies had no limit) and in Caddy;
  - `CF_ACCESS_ONLY` mode and throttled JWKS refresh for Cloudflare Access;
  - the GA4 service account JSON was treated as a file path, so its private key could end up in
    error messages; it is now parsed as JSON and scrubbed from errors;
  - notification subjects are flattened to one line; the production guard rejects short or
    placeholder `SESSION_SECRET` values; the backend image runs as a non-root user.

### Changed
- Session cookie `polsales_session` and `POLSALES_USERNAME` / `POLSALES_PASSWORD` / `POLSALES_EMAIL`
  for `create_user` (names left over from the internal project name).
- Demo data is a fictional sports shop; all sample e-mails, people, companies and NIPs are invented.
- Removed the unused `pytest-asyncio` dependency; added `pymupdf` to dev extras so the PDF
  layout tests run instead of being skipped.
