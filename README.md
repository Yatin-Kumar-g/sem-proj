# NeuralForge

NeuralForge is a source-code review workbench for Python and JavaScript. It takes a snapshot of the files you select, locates patterns worth reviewing, and shows the line, detector evidence, model score, and remediation guidance together. Applying a proposed change creates a new snapshot and reruns the analyzers. The original remains available for comparison.

## Live deployment

[Open NeuralForge](https://neuralforge-92h9.onrender.com/)

The React frontend and FastAPI backend run together on Render as a Docker web service. The deployed app uses Supabase PostgreSQL through the `DATABASE_URL` environment variable configured in Render. The deployment configuration is in [`render.yaml`](render.yaml).

## Run locally

Install **Python 3.11 or 3.12** and **Node.js 22 or 24**. Clone the repository, open a terminal in its root, then create and activate a Python environment.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS or Linux**

```sh
python3 -m venv .venv
source .venv/bin/activate
```

**All platforms**

```sh
python -m pip install -r requirements.txt
npm ci
npm run build
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. Choose **Open demo workspace** for a private sample with a Python service and JavaScript preview, or register to keep returning to your own projects. Demo sessions last seven days and have no password recovery. API documentation is available at **/docs**. Rebuild the frontend after changing JSX.

**Optional Semgrep engine.** Install Semgrep CE separately, for example with `pipx install semgrep`, and ensure `semgrep --version` works in the terminal used to start NeuralForge. The engine runs a bundled local JavaScript rule. Each scan records which engines actually ran. Bandit is included in the Python requirements.

## Five-minute demonstration

1. Open the demo and select **TLS verification disabled**. The inspector highlights the request, shows the Python AST and Bandit evidence, and previews the exact edit.
2. Select **Apply fix & rescan**. Open the comparison below the summary cards to see which finding cleared and which persisted.
3. From **History**, reopen the baseline. Its source still contains the original setting. Open the JavaScript finding to review the proposed plain-text rendering change.
4. Use **Edit & rescan** for changes that need engineering judgment. Download the reviewed source ZIP or export a PDF with coverage, decisions, model evaluation and findings.
5. Create a project for your own source. Upload individual files, a ZIP retaining directories, or a public GitHub branch. Each submission supplies the full next snapshot.

## What the workbench measures

| Layer | Implementation and output |
| --- | --- |
| Parsing | Python's standard AST and Acorn for modern JavaScript modules and scripts. Syntax failures appear in coverage. |
| Deterministic checks | Rules for selected dynamic query, shell, evaluation, deserialization, credential, TLS and DOM patterns. Bandit adds selected Python checks. Semgrep adds a local HTML insertion check when installed. |
| Evidence correlation | Findings with the same normalized rule, file and line share one record and retain each detector's name. |
| Classifier | Multinomial Naive Bayes trained on the versioned corpus in `ml/`. Each localized finding gets a review score. A score of at least 0.95 on eligible unmatched lines creates a separate **Review** candidate. |
| Reviewed changes | Narrow token replacements for supported literal TLS and DOM text cases. Context-dependent findings include manual guidance. Dismiss/reopen decisions are stored per snapshot. |
| Comparison | File path, rule and stripped evidence line form a fingerprint. Multiset matching accounts for repeated lines and tolerates line-number shifts. A renamed file or edited evidence line can appear as a removal and an addition. |

**Model evaluation.** The checked-in corpus contains 40 original training lines and 16 separate synthetic holdout lines, including closely related patterns. At a threshold of 0.5, the holdout produces 8 true positives, 5 true negatives, 3 false positives and 0 false negatives (precision 0.727, recall 1.000, F1 0.842). The score is a lexical model estimate. Severity comes from the rule. The holdout is too small and too similar to training data to estimate real-project accuracy. Retrain with `python -m ml.train` and restart the server to load the new model.

## Architecture and storage

The React frontend is bundled by esbuild and served by FastAPI from the same origin. SQLAlchemy stores accounts, hashed sessions, project ownership, immutable source snapshots, scanner output and review decisions. Local runs use SQLite at `data/workspace.db` by default. To use PostgreSQL locally, create a database and export `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST/DATABASE` before launch. Tables are created at startup. The application needs read and write access to uploaded source in its private database.

| Path | Responsibility |
| --- | --- |
| `web/`, `app/static/` | Workspace, queue, inspector, scan comparison, upload and export |
| `app/main.py`, `app/storage.py` | Account sessions, authorization, snapshot lifecycle and persistence |
| `app/sources.py` | Bounded UTF-8 source ingestion, ZIP handling and fixed-host public GitHub import |
| `app/scanner.py`, `app/jsparse.mjs`, `rules/` | AST checks, external scanner execution, evidence correlation and comparison |
| `ml/` | Labeled corpus, reproducible training, model parameters and evaluation |
| `app/report.py` | Downloadable PDF report |
| `tests/` | Authentication, ownership isolation, analysis, patching, imports and report regression tests |

## Input and deployment boundaries

- Upload `.py`, `.js`, `.mjs` or `.cjs` source. Per-scan limits are 80 files, 512 KB combined, 128 KB and 5,000 lines per file, and a 2 MB compressed archive. GitHub import uses a public repository branch. Private repositories can be reviewed through a local source upload.
- Analysis never imports or runs the submitted program. Bandit and Semgrep receive temporary copies with generated names and trusted scanner configuration. AST limitations, missing tools and incomplete results are visible in coverage. Code from one upload is accessible only to its account in the application.
- The local server binds to loopback. The Render service runs behind HTTPS with `NF_HTTPS=1` to enable Secure session cookies. Snapshots contain uploaded source, which may include secrets. A larger shared deployment should add storage quotas, account lifecycle controls, request throttling and isolated scanner workers.
- The SQL and shell checks identify selected syntax patterns. They do not trace data across files. A cleared finding confirms the selected check no longer matched, not that a program is secure or behaviorally equivalent. Review changes and run the source project's own tests.

## Verify

```sh
npm ci
npm run build
python -m unittest discover -s tests -v
python -m ml.train
```

The integration suite creates a temporary SQLite database. GitHub archive transport is mocked in tests so the suite can run offline after dependency installation. The repository workflow builds the frontend, runs the tests, and checks that retraining reproduces the committed model.
