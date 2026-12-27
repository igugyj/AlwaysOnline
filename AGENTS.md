# AGENTS.md

**AlwaysOnline** — mail-based keep-alive bot + two independent web crawlers (JWC teaching notices and CMA meteorological talent notices): GitHub Actions periodically emails subscribers, matches replies via IMAP, rewrites a status callout in a remote repo file, and crawls notice pages. Config in Chinese; see `README.md` for full behavior docs.

## Commands

```bash
uv sync                              # install deps (Python 3.13 pinned via .python-version)
uv run pytest tests/ -v              # all tests (pytest configured with pythonpath = ["src"])
uv run pytest tests/test_flow_mock.py::test_hit_updates_silent_to_zero  # single test
uv run python scripts/run_local.py   # local keep-alive run (uses .env; supports DRY_RUN/MAIL_DRY)
uv run python scripts/probe_imap.py  # connectivity check before real runs
uv run python scripts/probe_smtp.py
PYTHONPATH=src uv run python -m keepalive       # keep-alive entry
PYTHONPATH=src uv run python -m web_crawler     # JWC crawler (uses CRAWLER_* / CRAWLER_DRY_RUN)
PYTHONPATH=src uv run python -m cma_crawler     # CMA crawler (uses CMA_* + shared CRAWLER_SUBSCRIPTIONS/DRY_RUN)
```

No linter, formatter, or typecheck is configured. The only dev dependency is pytest.

## Architecture gotchas

- `src/` is not itself a package, but contains importable packages added via `PYTHONPATH=src` (workflows/scripts) or `[tool.pytest.ini_options] pythonpath = ["src"]` (tests):
  - `common`: env parsing/validation, UTC/CST time, email helpers, SMTP connection factory.
  - `crawler_common`: generic `HttpFetcher` (GET + form POST), `Article` models, `CRAWLER_SUBSCRIPTIONS` parsing/filtering, JSON state, shared summary mail engine.
  - `keepalive`: keep-alive config/domain/state/IMAP/SMTP/remote/flow (`python -m keepalive` or `scripts/run_local.py`).
  - `web_crawler`: JWC notice crawler; source adapter under `web_crawler/sources/jwc/` (`parser.py`, `collector.py`).
  - `cma_crawler`: independent CMA notice crawler (`parser.py`, `source.py`, `state.py`, `mailer.py`, `runner.py`).
- Dependency direction: `keepalive`, `web_crawler`, `cma_crawler` → `common` / `crawler_common`; business packages must not import each other; shared layers must not import business packages. Keep it that way when editing.
- Config is loaded at runtime via `load_config(env)`; modules no longer read required env vars at import time. `common.env.load_env(env)` returns passed mapping or loads `.env` then `os.environ`; tests pass explicit env dicts. `tests/conftest.py` still sets harmless dummy env vars.
- SMTP/IMAP both log in with `CONTROL_EMAIL`/`CONTROL_PASS` — single Gmail account only; app password required (login password is rejected with 535). Gmail IMAP must be enabled in web settings (off by default). Other providers are out of scope by design — Outlook.com personal accounts are unusable here (basic auth permanently disabled, OAuth2 not implemented).
- `common.smtp.open_smtp(host, port)`: port 465 → `SMTP_SSL` (Gmail default), any other port → `SMTP` + `starttls()`. Both keepalive and crawler mail use it.
- Keep-alive flow in `keepalive.flow.run_once`: fetch inbox first, then send pings (so this cycle's pings never match this cycle's replies). Matching requires: sender in whitelist + Message-ID not in `sent_message_ids` + UID not in `processed_uids`. `run_once` supports injected `fetch_mails`, `ping_sender`, `remote_writer`, `now`.
- `state.json` is committed keep-alive state, not config. **It is tracked in git and `alive.yml` commits/pushes updates to it** — preserve its schema (`last_alive_at`, `last_ping_at`, `silent_weeks`, `sent_message_ids`, `processed_uids`, `enabled`). A missing file self-initializes on load.
- `keepalive.remote` only rewrites the region between `REMOTE_BLOCK_START`/`REMOTE_BLOCK_END` (default `<!-- alive_start -->` / `<!-- alive_end -->`); markers must appear exactly once each and in order, else it errors without writing.
- Crawlers share `CRAWLER_SUBSCRIPTIONS` JSON dict (email → module list; known keys `notice`, `teaching`, `competition`, `innovation`, `cma`), but each filters to its own modules: `web_crawler` keeps the four JWC keys, `cma_crawler` keeps only `cma`. Each crawler has its own state file (`crawler_state.json`, `cma_state.json`; state shape `seen[module][url] = first_seen_utc`), its own mailer subject, and only sends to matching subscribers. Both run sequentially in `.github/workflows/web-crawler.yml` with `if: ${{ !cancelled() }}` so a failure in one doesn't block the other or the unified state commit.
- Crawler first run for a module treats all collected notices as new and sends them to matching subscribers (no subscribers still marks them seen); detail-page enrichment is off by default and only enabled with `CRAWLER_FETCH_DETAIL=true` (detail failures don't block); crawlers only advance state after all recipients are sent; dry-run (crawler `CRAWLER_DRY_RUN`, keepalive `DRY_RUN`/`MAIL_DRY`) sends nothing and writes no state.
- JWC parser handles homepage panels where `学科竞赛`/`创新创业训练计划` have no `panel-body` wrapper (heading followed by sibling `p`/`table`); only accepts `*.cuit.edu.cn` `/info/<cat>/<id>.htm` links. CMA parser uses `GET .../paste.do?template=homeload.htm&ggmc=` count JSON, `POST .../paste.do?template=loadIndexArticle.htm` list (`start`/`limit`/`ggmc=`, page size 16, skip empty trailing `li.qw`), and detail `GET /cms/preview/article.do?id=<id>` (first h1 title, second h1 date, `div.zw_top_top_neirong` summary). Site is HTTP + UTF-8; canonical URL is `http://zp.cmatec.cn/cms/preview/article.do?id=<id>`.

## Discrepancies / cautions

- Keep-alive cron actual schedule in `.github/workflows/alive.yml` is `32 10 * * 3` (Wednesday 10:32 UTC / Beijing 18:32); crawler schedule is `0 0,12 * * *` (Beijing 08:00/20:00, UTC).
- `.env` (gitignored, may contain real credentials) is loaded automatically only when config is loaded with `env=None`. Never commit it or log unmasked emails — logs deliberately mask addresses via `common.email.mask_email`.
- CI runs with `DRY_RUN`/`MAIL_DRY` and `CRAWLER_DRY_RUN` hardcoded to `"false"`; use those flags for safe local runs. For local live dry-runs, override env vars and use temporary state paths; never mutate real state files.
- Workflows deploy nothing; `alive.yml` runs `python -m keepalive` and commits `state.json`; `web-crawler.yml` runs both crawler modules and commits `crawler_state.json`/`cma_state.json` (`permissions: contents: write`).
