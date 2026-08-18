# Pre-push checklist

Copy this into each repo's `docs/` as `PUBLISH-CHECKLIST.md` and tick it off.
Nothing here is optional; the ordering matters (audit before `git init`).

## Before you start

- [ ] Written permission for this specific project saved outside company systems
- [ ] `tools/denylist.yml` updated with every internal name this project touches
- [ ] Decided the generic framing and the new repo name

## Copy forward

- [ ] Copied the **working tree only** — no `.git`, no venv, no `node_modules`
- [ ] Excluded data dirs, output dirs, logs, caches, vector stores
- [ ] Confirmed the destination is **not** inside the original repo

## Rename and rewrite

- [ ] Company, product, and trademark names gone from code, comments, docstrings
- [ ] Package/module/namespace names renamed (not just the display strings)
- [ ] Every prompt read end to end and **rewritten**, not edited
- [ ] Few-shot examples and eval fixtures replaced with invented ones
- [ ] Internal system names gone: servers, databases, ERP, SharePoint, Dataverse
- [ ] Service accounts, distribution lists, group names gone
- [ ] Real part numbers / location codes / job numbers replaced with a synthetic scheme
- [ ] Coworker names and emails gone from code, comments, and test data
- [ ] Data access replaced with an interface + fixture implementation

## Data

- [ ] Zero real records anywhere, including "just the test rows"
- [ ] Synthetic data **generator** committed so fixtures are reproducible
- [ ] No `.csv` / `.xlsx` / `.db` / `.sqlite` / `.bak` / `.parquet` in the tree
- [ ] No vector store, embeddings, or chunk cache
- [ ] No conversation logs, traces, or telemetry exports

## Images and docs

- [ ] Every screenshot re-shot against synthetic data in a clean profile
- [ ] Checked each image for: title bars, tabs, sidebars, file paths, real names, logos
- [ ] No `docx` / `xlsx` / `pptx` / `vsdx` / `pbix` committed (metadata + hidden content)
- [ ] Diagrams are Mermaid or SVG, source reviewed as text

## Config and CI

- [ ] `.env` absent; `.env.example` present with placeholder values only
- [ ] No internal package feeds in `.npmrc` / `pip.conf` / `nuget.config` / lockfiles
- [ ] No internal Git URLs in dependency manifests
- [ ] CI config free of internal environment names and secret names
- [ ] `.gitignore` in place before the first `git add`

## Audit

- [ ] `python tools/scrub_audit.py <dst> --report audit.md` → **0 CRITICAL**
- [ ] Every REVIEW finding read and consciously judged
- [ ] Ran the scanner on the **original** repo with `--history` to see what was in there
- [ ] `audit.md` / `audit.json` are outside the repo or gitignored

## Repo hygiene

- [ ] `git config user.name` / `user.email` set repo-locally to personal identity **before** first commit
- [ ] Single initial commit, no imported history
- [ ] LICENSE present
- [ ] README describes the problem generically; no "based on an internal tool at…"
- [ ] Repo description and topics free of employer name and fingerprinting tags
- [ ] Pre-push hook installed (`tools/install-hook.ps1`)

## Publish

- [ ] Created **private**, pushed, reviewed the rendered result in the GitHub UI
- [ ] Secret scanning + push protection enabled
- [ ] `git log --format='%an <%ae>'` shows only your personal identity
- [ ] Clicked through every README image at full size
- [ ] Flipped to public

> Once it has been public for one minute, assume it is permanently public.
> Review before the flip, not after.
