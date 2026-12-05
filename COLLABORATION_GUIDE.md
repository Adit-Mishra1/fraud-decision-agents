# Fraud Decision Agents --- Collaboration Guide

> **Project status:** Foundation setup is underway; application
> implementation has not started.\
> **Repository:** `Adit-Mishra1/fraud-decision-agents`\
> **Primary contributors:** Adit (agentic AI/backend) and Tushar
> (ML/data science)\
> **Deployment target:** Vercel (frontend and FastAPI backend), with
> separate staging and production databases.

------------------------------------------------------------------------

## 1. Project aim

Fraud Decision Agents is a portfolio-grade, agentic AI platform for
investigating suspicious financial transactions and producing
explainable, auditable fraud decisions.

The project combines a conventional machine-learning fraud-risk model
with a coordinated multi-agent investigation workflow. The ML model
estimates transaction risk. The agents then gather supporting evidence,
interpret a fictional fraud policy, challenge the leading hypothesis,
and produce a structured recommendation. Deterministic guardrails
validate the result and can override unsafe or unsupported decisions. A
human reviewer can approve or override the recommendation, with the
reason recorded in an audit trail.

The finished system should demonstrate more than a working AI demo. It
is intended to demonstrate the engineering lifecycle of a
production-minded AI application: data engineering, model training, API
design, agent orchestration, secure tool use, testing, evaluation,
CI/CD, deployment, observability, incident response, rollback, and
documentation.

All data and policies used in the demo are synthetic or fictional. The
project must not be presented as a real bank system, as a real-world
fraud authority, or as an incident at an employer. The production
incident in Phase 5 will be a controlled incident deliberately conducted
in our own project environment.

## 2. Problem the finished project is intended to solve

Financial institutions may receive large numbers of transactions that
need to be screened for possible fraud. A risk score alone does not
explain why a transaction should be blocked, released, or escalated. A
human investigator may need to inspect transaction history,
destination-account behaviour, policy rules, and plausible legitimate
explanations before deciding what to do.

This project prototypes an investigation workflow that turns a
suspicious transaction into a traceable case:

1.  A transaction is selected for investigation.
2.  The system builds a compact context from permitted transaction and
    account data.
3.  A machine-learning model supplies a risk score and the most
    influential features.
4.  A group of specialist agents gathers evidence, checks the fictional
    policy, and considers counterarguments.
5.  A decision agent recommends an action and explains the evidence and
    expected cost.
6.  Deterministic guardrails validate the recommendation and force human
    review when required.
7.  A human reviewer can approve or override the result, and the system
    records the decision and its history.

The intended actions are `BLOCK`, `HOLD_FOR_REVIEW`, `RELEASE`, and
`ESCALATE_TO_HUMAN`.

The project is not intended to let an LLM independently move money or
take irreversible financial action. It is a decision-support and
investigation prototype. The final demo should make the evidence,
uncertainty, model contribution, policy reasoning, counterargument,
guardrail result, and human intervention visible.

## 3. Product behaviour and architecture

### 3.1 The investigation pipeline

1.  **Ingest alert (code):** load the selected alert and transaction.
2.  **Build case context (code):** calculate permitted context such as
    transaction amount relative to account history, transaction
    velocity, new-destination indicator, destination fan-in, balance
    consistency, and simulated time features.
3.  **ML score (code):** call the risk-model interface.
4.  **Triage (code):** calculate investigation priority using explicit
    rules. Triage should not be an LLM call; deterministic rules are
    cheaper, faster, and easier to test.
5.  **Investigate (agents):** run the four specialist agents.
6.  **Guardrails (code):** validate schemas, evidence, policy
    constraints, confidence and cost calculations; override when
    necessary.
7.  **Persist and emit (code):** store the decision and ordered agent
    events, then expose them to the UI.

### 3.2 The four agents

  --------------------------------------------------------------------------
  Agent             Responsibility    Tools / inputs    Expected output
  ----------------- ----------------- ----------------- --------------------
  Investigator      Gather evidence   Safe SQL tool;    `EvidenceReport`
                    about the         read-only         with findings and
                    transaction,      risk-model tool   evidence references
                    account and                         
                    destination                         

  Policy Analyst    Map the case to   Policy retrieval  `PolicyAssessment`
                    the fictional     tool              with clause IDs,
                    fraud policy                        short excerpts and
                                                        minimum implied
                                                        action

  Devil's Advocate  Challenge the     Same constrained  `CounterArgument`
                    leading           SQL tool          with evidence
                    hypothesis and                      references and
                    find legitimate                     strength from 0 to 1
                    explanations                        

  Decision Maker    Weigh upstream    Structured        Validated `Decision`
                    evidence and      outputs from the  
                    recommend an      other agents; no  
                    action            independent data  
                                      tools             
  --------------------------------------------------------------------------

Agent prompts must live in versioned files under `prompts/<version>/`;
agent roles and backstories should not be hard-coded into Python.

### 3.3 Decision output

The structured decision should contain, at minimum:

-   Case identifier.
-   Action from the four allowed actions.
-   Confidence between 0 and 1.
-   ML risk score copied from the model tool, not invented by the LLM.
-   Concise rationale (maximum 120 words).
-   Evidence list with type, reference ID and summary.
-   Expected-cost breakdown.
-   Whether human review is required.
-   Prompt version, model name and trace ID.

All agent outputs must be validated using Pydantic models. On validation
failure, allow one controlled retry; if it still fails, fall back to
`ESCALATE_TO_HUMAN` with a guardrail flag.

### 3.4 Guardrails and safety

The LLM is not trusted to enforce its own safety. Deterministic
application code must:

-   Validate structured outputs and allowed actions.
-   Confirm evidence references actually exist and summaries match
    retrieved evidence.
-   Enforce policy minimum actions.
-   Recompute expected costs rather than trusting LLM arithmetic.
-   Escalate low-confidence or ambiguous cases.
-   Apply token, tool-call, wall-clock and per-case cost limits.
-   Treat retrieved transaction text and policy content as untrusted
    data, not instructions.
-   Restrict SQL to one read-only `SELECT` over allowlisted views and
    columns.
-   Reject multi-statement SQL, writes, file access, dangerous DuckDB
    commands and attempts to access protected label columns.
-   Limit query rows and execution time.
-   Never expose API keys, secrets or sensitive runtime configuration in
    prompts, logs or events.

The agent-visible analytics views must never expose `isFraud` or
`isFlaggedFraud`. Those fields are labels/annotations reserved for model
training and offline evaluation.

### 3.5 User interface

The frontend should provide:

-   An alert/case queue with filters.
-   A case investigation page.
-   A progressive agent execution timeline.
-   Evidence, policy clauses and counterarguments.
-   A decision card with risk score, confidence and expected-cost
    comparison.
-   Human approval and override with a required reason.
-   An operations dashboard with decision, quality, latency, cost and
    drift metrics.
-   An incident view or incident timeline.

### 3.6 Technology stack

-   **Backend:** Python, FastAPI, Pydantic v2.
-   **Agent orchestration:** CrewAI Flows and Crews.
-   **LLM access:** provider-agnostic configuration using `LLM_MODEL`
    and `LLM_API_KEY`.
-   **Analytics:** DuckDB; Parquet for data preparation.
-   **Application state:** SQLAlchemy and PostgreSQL in hosted
    environments; SQLite for local/test use where appropriate.
-   **ML:** scikit-learn and LightGBM.
-   **Policy retrieval:** BM25 with `rank_bm25`.
-   **SQL safety:** `sqlglot` and DuckDB read-only mode.
-   **Backend quality:** Ruff, mypy strict, pytest and coverage.
-   **Frontend:** Next.js App Router, TypeScript, Tailwind, shadcn/ui
    and Recharts.
-   **Frontend testing:** Vitest, React Testing Library and Playwright.
-   **Observability:** Langfuse, structured JSON logs and application
    metrics.
-   **Local development:** Docker and Docker Compose.
-   **CI/CD:** GitHub Actions.
-   **Hosting:** Vercel for both the frontend and Python/FastAPI
    backend; Neon PostgreSQL for hosted application state.

The intended hosted setup has four Vercel projects: `fraud-api-staging`,
`fraud-api-prod`, `fraud-web-staging`, and `fraud-web-prod`. Staging and
production must use separate databases and environment variables. GitHub
Actions controls deployment; Vercel Git auto-deployment is disabled so
CI gates and production approval remain explicit.

------------------------------------------------------------------------

## 4. Dataset and ML requirements

### 4.1 Dataset

The project uses the PaySim synthetic mobile-money transaction dataset
downloaded from Kaggle (`ealaxi/paysim1`). The downloaded CSV contains
6,362,620 transaction rows and these columns:

`step`, `type`, `amount`, `nameOrig`, `oldbalanceOrg`, `newbalanceOrig`,
`nameDest`, `oldbalanceDest`, `newbalanceDest`, `isFraud`,
`isFlaggedFraud`.

Initial inspection found 8,213 fraud-labelled rows (about 0.1291% of all
rows). In this dataset, fraud labels appear in `TRANSFER` and
`CASH_OUT`. The dataset has 743 simulated steps. Initial time-bucket
inspection showed that fraud prevalence varies over time, so random
train/test splitting is not acceptable.

These are observations about this synthetic dataset, not claims about
real financial fraud. The dataset has simulator artefacts and
balance-field behaviour that must be investigated and documented. A
balance mismatch is not automatically evidence of fraud.

### 4.2 ML work

Tushar owns the ML/data work:

-   Build reproducible data preparation from raw CSV to Parquet and
    DuckDB.
-   Create safe agent-visible views and a separate protected
    label/training dataset.
-   Establish chronological train/validation/test partitions using step
    boundaries; keep all transactions from a step in one partition.
-   Engineer transaction, account-history and destination-profile
    features.
-   Compute historical aggregates using only information available up to
    the transaction being scored wherever feasible.
-   Explicitly investigate and document label leakage and simulator
    artefacts.
-   Train a LightGBM gradient-boosted classifier.
-   Tune thresholds using validation data.
-   Report PR-AUC, precision, recall at selected precision/thresholds,
    and confusion matrix. Do not headline accuracy because fraud is
    highly imbalanced.
-   Save the model artifact and `model_version.json` containing Git SHA,
    training date, data hash and measured metrics.
-   Provide feature contributions using LightGBM's built-in
    `pred_contrib`; do not add SHAP merely for this feature because of
    deployment bundle size.
-   Implement deterministic scoring tests and reject unknown transaction
    IDs.
-   Generate alerts from eligible transactions using the model threshold
    plus a controlled sample of hard negatives.
-   Record row counts, alert counts, fraud prevalence among alerts and
    artifact/database sizes.

### 4.3 ML-to-agent interface

The agent system must consume a small stable interface and must not
depend on Tushar's internal training implementation.

Proposed interface (final types and error behaviour to be agreed in
`docs/interfaces.md`):

``` python
def score(txn_id: int) -> dict:
    return {
        "score": 0.0,
        "top_features": [],
        "model_version": "..."
    }
```

The interface must document score range/meaning, feature-contribution
representation, unknown-ID behaviour, model loading errors and version
reporting. The scorer should be deterministic for a fixed model and
fixed input.

------------------------------------------------------------------------

## 5. What has been completed so far

This section records the state as of **5 December 2026**. It
distinguishes account/tool setup and exploratory work from application
implementation.

### 5.1 Repository and collaboration foundation

-   [x] Public GitHub repository created:
    `Adit-Mishra1/fraud-decision-agents`.
-   [x] Repository cloned locally to `~/fraud-decision-agents`.
-   [x] Initial README, Python `.gitignore` and MIT license created with
    the repository.
-   [x] Git identity configured and GitHub CLI authenticated.
-   [x] Main branch ruleset created and active.
-   [x] Main requires pull requests; deletion and force-push
    restrictions enabled.
-   [x] Required CI status checks intentionally not configured yet; add
    them after the first CI workflow has run and check names exist.
-   [ ] Tushar has not yet been added as a repository collaborator.
-   [ ] Shared issues, milestones and project board have not yet been
    created.

### 5.2 Local development environment

-   [x] Zorin OS 18.1 environment identified (Ubuntu 24.04 Noble base).
-   [x] Git installed.
-   [x] Python 3.12.3 available.
-   [x] `uv` 0.12.21 installed.
-   [x] Node.js 26.14.0 installed through NVM; npm 11.21.3.
-   [x] Docker Engine installed and running.
-   [x] Docker Compose plugin installed and verified.
-   [x] Docker works without `sudo` after adding the user to the Docker
    group.
-   [x] Vercel CLI 68.0.0 installed.
-   [x] GitHub CLI 2.45.0 installed and authenticated.

### 5.3 Accounts and services

-   [x] Kaggle account available.
-   [x] Google AI Studio / Gemini API key created. The key has not been
    committed or shared in this guide.
-   [x] Neon project created: `fraud-decision-agents`, AWS Asia Pacific
    (Singapore), free plan. Default branch is `production`.
-   [x] Langfuse Hobby account created and API credentials generated.
-   [x] Vercel account available.
-   [ ] Separate staging database/branch still needs to be provisioned
    when deployment work begins.
-   [ ] Four Vercel projects still need to be provisioned during Phase
    4.
-   [ ] Secrets must be entered into local `.env` or the appropriate
    GitHub/Vercel secret stores only when required. Never put real
    credentials in Markdown, Git commits, issues or chat.

### 5.4 Dataset

-   [x] PaySim archive downloaded to the local machine.
-   [x] CSV extracted to
    `data/raw/PS_20174392719_1491204439457_log.csv`.
-   [x] Raw data and generated data/model artefacts added to
    `.gitignore`.
-   [x] CSV header and row count verified: 6,362,620 data rows.
-   [x] Initial fraud count and transaction-type distribution inspected.
-   [x] DuckDB installed in the `uv` environment and used for
    exploratory queries.
-   [x] Time range inspected: steps 1--743, 743 distinct steps.
-   [x] Ten equal-row-count time buckets inspected; the final bucket
    showed a higher fraud rate than earlier buckets.
-   [x] Balance mismatch counts calculated using a one-cent tolerance.
-   [ ] Balance mismatch breakdown by transaction type remains to be
    inspected.
-   [ ] Reproducible production data-preparation scripts and analytics
    database have not yet been built.
-   [ ] No model has been trained yet.

### 5.5 Application implementation status

-   [ ] No application package structure has been created yet.
-   [ ] `uv init` has not yet been run in the repository.
-   [ ] No FastAPI application exists yet.
-   [ ] No safe SQL tool exists yet.
-   [ ] No ML training/scoring implementation exists yet.
-   [ ] No CrewAI agents or Flow exist yet.
-   [ ] No frontend exists yet.
-   [ ] No CI workflow exists yet.
-   [ ] No deployment has been performed.
-   [ ] No controlled incident has been conducted.

**Important:** Do not describe the project as already having a working
fraud model, agent system, dashboard or deployment. Those are future
deliverables.

------------------------------------------------------------------------

## 6. Work remaining --- Tushar's responsibilities (ML and data science)

Tushar is the primary owner of the ML and data-engineering workstream.
He should create feature branches with one focused task per pull
request, keep the data/model interfaces documented, and coordinate
shared schema changes with Adit before implementing them.

### Phase 1 --- Data foundation

-   [ ] Review the PaySim dataset and existing exploratory findings in
    this guide.
-   [ ] Finish balance-mismatch analysis grouped by transaction type.
-   [ ] Document the dataset's synthetic nature, temporal distribution,
    class imbalance and simulator artefacts.
-   [ ] Implement reproducible raw-data validation and preparation
    scripts.
-   [ ] Convert raw CSV to Parquet without requiring the entire dataset
    to be held in memory.
-   [ ] Build `data/analytics.duckdb` with a stable transaction
    identifier.
-   [ ] Create safe agent-visible views such as `v_transactions`,
    `v_account_history` and `v_destination_profile`.
-   [ ] Keep `isFraud` and `isFlaggedFraud` out of every agent-visible
    view.
-   [ ] Store training/evaluation labels separately from
    agent-accessible data.
-   [ ] Document the analytics schema in `backend/data/schema.md` or the
    agreed shared location.
-   [ ] Add tests for row counts, schema, label separation and
    deterministic preparation.

### Phase 2 --- ML model and alerts

-   [ ] Define chronological train/validation/test partitions using
    whole-step boundaries.
-   [ ] Implement feature engineering for transaction, origin-account
    and destination-account behaviour.
-   [ ] Prevent future-data leakage in historical aggregates.
-   [ ] Audit potentially leakage-prone balance features and document
    their limitations.
-   [ ] Train a LightGBM classifier.
-   [ ] Tune thresholds on validation data only.
-   [ ] Report PR-AUC, precision, recall and confusion matrix on the
    held-out chronological test set.
-   [ ] Compare false positives and false negatives and document
    threshold trade-offs.
-   [ ] Save the model artifact and `model_version.json`.
-   [ ] Implement the stable scoring interface used by Adit's agent
    system.
-   [ ] Return top five model feature contributions using LightGBM
    built-in contributions.
-   [ ] Add tests for repeatable scoring, unknown transaction IDs and
    model-loading failures.
-   [ ] Implement alert generation from eligible transactions and
    controlled hard-negative sampling.
-   [ ] Record the number of transactions, alerts, fraud prevalence
    among alerts, model metrics and artifact sizes.
-   [ ] Provide a concise model card describing intended use,
    limitations, leakage risks and dataset caveats.

### Phase 3 onward --- Integration and ongoing support

-   [ ] Coordinate the scorer contract with Adit before either side
    finalizes dependent code.
-   [ ] Help debug ML/agent integration and verify that the agent sees
    only the score and approved feature explanations.
-   [ ] Review golden evaluation cases for ML label correctness and hard
    examples.
-   [ ] Help compare ML-only and full-agent performance.
-   [ ] Verify the packaged model and analytics database work in Docker
    and the deployed backend.
-   [ ] Help interpret drift and quality metrics during the controlled
    incident.
-   [ ] Review the final ML documentation and measured results.

------------------------------------------------------------------------

## 7. Work remaining --- Adit's responsibilities (agents, backend and project integration)

Adit is the primary owner of the agentic AI system, backend
architecture, orchestration, guardrails, application integration,
frontend coordination, CI/CD, deployment and incident execution. Use an
AI coding assistant for implementation where useful, but review every
diff, run tests and understand the code before merging.

### Before implementation --- collaboration and repository setup

-   [ ] Add Tushar as a collaborator to
    `Adit-Mishra1/fraud-decision-agents`.
-   [ ] Create shared GitHub labels, milestones and a lightweight
    project board.
-   [ ] Add this guide to the repository as `COLLABORATION_GUIDE.md`.
-   [ ] Create `docs/interfaces.md` defining the ML scorer, data views,
    API schemas and event contracts.
-   [ ] Agree on shared file ownership and PR review rules.
-   [ ] Create separate feature branches for Adit's and Tushar's work.
-   [ ] Keep `main` protected and merge work through pull requests.

### Phase 1 --- Backend and safe investigation foundation

-   [ ] Initialize the Python project with `uv` and a supported Python
    version.
-   [ ] Create the agreed repository structure.
-   [ ] Configure `pyproject.toml`, lockfile, Makefile, `.env.example`,
    Ruff, mypy strict and pytest.
-   [ ] Create configuration management, structured logging and error
    handling.
-   [ ] Build the FastAPI application with `/health` and `/ready`.
-   [ ] Define `DataStore` interface and coordinate its DuckDB
    implementation with Tushar.
-   [ ] Implement the safe SQL tool using `sqlglot` and read-only DuckDB
    access.
-   [ ] Allow only one `SELECT` over explicitly allowlisted views and
    columns.
-   [ ] Reject writes, multiple statements, file access, dangerous
    DuckDB commands, comments/obfuscation bypasses and protected label
    columns.
-   [ ] Enforce row limits and query timeouts.
-   [ ] Add adversarial tests for SQL injection, data exfiltration and
    label access.
-   [ ] Build the first Investigator agent and CLI smoke test.
-   [ ] Verify that the Investigator cites actual SQL evidence and
    cannot access protected labels.
-   [ ] Write ADRs for DuckDB, SQL safety, deterministic triage and
    CrewAI Flows/Crews.
-   [ ] Create README stub and architecture sketch.
-   [ ] Add initial GitHub Actions CI for backend quality and Docker
    build.

### Phase 2 --- Agent system and evaluation

-   [ ] Define Pydantic schemas for `EvidenceReport`,
    `PolicyAssessment`, `CounterArgument`, `Decision`, `ExpectedCost`
    and agent events.
-   [ ] Implement `case_features.py` and integrate it with the data
    interface.
-   [ ] Implement the `risk_model_tool` adapter against Tushar's agreed
    scoring contract.
-   [ ] Implement BM25 policy retrieval over fictional policy documents
    with stable clause IDs.
-   [ ] Build the Policy Analyst agent.
-   [ ] Build the Devil's Advocate agent.
-   [ ] Build the Decision Maker agent.
-   [ ] Improve the Investigator agent.
-   [ ] Implement CrewAI agent factories, tasks, Crew and Flow.
-   [ ] Keep deterministic pipeline stages in ordinary Python code
    rather than LLM calls.
-   [ ] Store prompts in `prompts/v1/` and implement prompt-version
    configuration.
-   [ ] Implement deterministic post-agent guardrails and fallback to
    human escalation.
-   [ ] Implement expected-cost calculations and make guardrails
    recompute them.
-   [ ] Add per-case token, tool-call, time and cost budgets.
-   [ ] Implement decision persistence and API routes for cases,
    analysis, decisions and human review.
-   [ ] Build golden-set proposal and evaluation runner with replay and
    live modes.
-   [ ] Coordinate with Tushar on labelled case selection and ML-only
    baselines.
-   [ ] Record live evaluation baseline and replay cassettes.
-   [ ] Add replay evaluation to CI and a separate live-evaluation
    workflow.
-   [ ] Demonstrate that a deliberately faulty guardrail change is
    blocked by CI.

### Phase 3 --- Streaming and frontend

-   [ ] Persist ordered agent events with per-run sequence numbers
    before emitting them.
-   [ ] Implement progressive SSE streaming from the analysis API.
-   [ ] Provide a polling/reload fallback using persisted events.
-   [ ] Implement run terminal states: completed, failed, interrupted
    and timed out.
-   [ ] Build Next.js frontend and case queue.
-   [ ] Build case detail and investigation timeline.
-   [ ] Display agent outputs, evidence, policy clauses and
    counterarguments.
-   [ ] Display decision, confidence, risk score and expected-cost
    comparison.
-   [ ] Implement human approval/override with reason persistence.
-   [ ] Build operations dashboard charts and filters.
-   [ ] Add frontend lint, typecheck, unit tests and Playwright smoke
    tests.
-   [ ] Ensure `make dev` runs the local full stack through Docker
    Compose.
-   [ ] Capture a demo GIF for the README.

### Phase 4 --- CI/CD, deployment and observability

-   [ ] Complete GitHub Actions workflows for backend quality, frontend
    quality, replay eval, security, Docker build and bundle-size checks.
-   [ ] Configure required branch-protection status checks after the
    first CI run.
-   [ ] Configure GitHub staging and production environments.
-   [ ] Provision four Vercel projects for staging/production API and
    frontend.
-   [ ] Configure separate staging and production database connections.
-   [ ] Add secrets and variables to GitHub/Vercel securely; never
    commit secrets.
-   [ ] Disable Vercel Git auto-deploy and deploy through GitHub
    Actions.
-   [ ] Implement staging, production and rollback workflows.
-   [ ] Integrate Langfuse tracing and ensure traces are flushed before
    serverless responses end.
-   [ ] Add structured JSON logs and application-level operational
    metrics.
-   [ ] Implement operations summary API and complete dashboard.
-   [ ] Add drift indicators and decision-quality monitoring.
-   [ ] Implement traffic replay generator.
-   [ ] Add deployment smoke tests and bundle-size check.
-   [ ] Verify serverless event streaming and interrupted-run
    persistence in a deployed environment.
-   [ ] Rehearse rollback and measure its actual duration.
-   [ ] Document environments, deployment, rollback, limits and
    troubleshooting in `docs/runbook.md`.

### Phase 5 --- Controlled incident and final portfolio delivery

-   [ ] Implement incident records, API and incident timeline UI.
-   [ ] Prepare a deliberately faulty Devil's Advocate prompt version.
-   [ ] Record baseline metrics before the incident.
-   [ ] Execute the controlled prompt-regression incident in the
    project's own environment.
-   [ ] Record deployment, detection and recovery timestamps.
-   [ ] Inspect Langfuse traces and identify the cause.
-   [ ] Roll back to the known-good prompt/commit and verify recovery.
-   [ ] Calculate measured MTTD, MTTR, affected cases and expected-cost
    impact.
-   [ ] Write a blameless postmortem.
-   [ ] Add a live-evaluation gate for pull requests that change
    prompts.
-   [ ] Add adversarial Devil's Advocate golden cases.
-   [ ] Tune drift alerts and add a prompt-change checklist to PR
    templates.
-   [ ] Re-run the same faulty prompt change on a throwaway PR and prove
    the new CI gate blocks it.
-   [ ] Complete metrics documentation, README, architecture diagram and
    runbook.
-   [ ] Tag releases at the end of each phase, ending with `v1.0.0`.
-   [ ] Record a short project demo video and prepare 60-second and
    3-minute interview explanations.

------------------------------------------------------------------------

## 8. Shared engineering rules

### 8.1 Git and pull requests

-   `main` must remain deployable.
-   Use branches such as `feat/<short-name>`, `fix/<short-name>`,
    `test/<short-name>` and `docs/<short-name>`.
-   One focused task per branch and pull request.
-   Use Conventional Commit messages, for example:
    -   `feat(agent): add policy analyst`
    -   `feat(ml): add LightGBM scoring interface`
    -   `test(guardrails): cover low-confidence escalation`
    -   `ci: add replay evaluation job`
-   Use squash merges.
-   Link PRs to issues with `Closes #<issue-number>`.
-   Review each other's work. The author should explain the change; the
    reviewer should run relevant tests.
-   Do not merge code either contributor cannot explain.

### 8.2 AI coding assistants

AI tools may draft code, tests, Dockerfiles, workflow YAML and
documentation. They do not replace engineering review.

For each task, give the coding assistant the project plan and a narrowly
scoped request:

> Follow `COLLABORATION_GUIDE.md` and the relevant architecture plan.
> Implement only this issue on the current feature branch. Do not
> refactor unrelated modules. Add or update tests, run the relevant
> checks, explain the design choices and list every changed file. Do not
> invent test results or metrics.

Before merging:

-   Read the full diff.
-   Run relevant tests locally.
-   Run the feature manually at least once.
-   Check that no secrets or local dataset files are included.
-   Understand the implementation well enough to explain it.
-   Confirm CI is green.
-   Add an ADR when a meaningful architecture decision is made.

Keep a personal `MY_NOTES.md` with short explanations of concepts
learned during implementation.

### 8.3 Shared interfaces and file ownership

-   Adit owns agent orchestration, prompts, guardrails, API integration
    and frontend integration.
-   Tushar owns data preparation, analytics data construction, ML
    features, training, evaluation and model artifact generation.
-   Both must agree before changing shared Pydantic schemas, analytics
    view contracts, API response contracts or the ML scorer interface.
-   Avoid simultaneous edits to `pyproject.toml`, shared schema files,
    CI workflows and database migrations.
-   The ML scorer is a stable boundary: agent code must not import
    training internals.
-   Agent-visible data must not contain the ground-truth labels.
-   Keep raw CSVs, local databases, model binaries, API keys and `.env`
    out of Git.

### 8.4 Evaluation and metrics

-   Use chronological splits; do not randomly mix time periods.
-   Keep all records from a simulated step in one partition.
-   Do not headline accuracy on the highly imbalanced dataset.
-   Compare release-all, block-all, ML-only and full-agent decisions.
-   Evaluate fraud recall, false-positive rate, schema validity,
    evidence validity, expected cost, latency and LLM cost.
-   Replay evaluation tests recorded LLM outputs and
    application/guardrail behaviour; it does not test changed prompts.
-   Live evaluation is required to assess prompt changes.
-   Human-review the golden set (approximately 60 cases) and include
    hard negatives and hard positives.
-   Never claim an evaluation result unless it was measured and the
    dataset/sample size and method are recorded.

### 8.5 Security and cost controls

-   Never commit API keys, database credentials, Vercel tokens or
    Langfuse secrets.
-   Keep real secrets in local ignored `.env` files or provider secret
    stores.
-   If a secret is accidentally committed, revoke/rotate it immediately;
    deleting the file alone is insufficient.
-   Set provider spending limits and monitor usage.
-   Prefer replay mode and local tests during development; use live LLM
    calls deliberately.
-   Enforce application-level daily and per-case LLM budgets.
-   Do not send raw credentials or sensitive information to agents or
    logs.

------------------------------------------------------------------------

## 9. Milestones and definitions of done

  -----------------------------------------------------------------------
  Release                 Phase                   Definition of done
  ----------------------- ----------------------- -----------------------
  `v0.1.0`                Foundation              Clean-clone setup, data
                                                  tooling, safe SQL
                                                  tests, FastAPI health
                                                  checks, first
                                                  Investigator smoke test
                                                  and green initial CI

  `v0.2.0`                ML, agents and evals    Trained model with
                                                  measured PR-AUC,
                                                  end-to-end valid Crew
                                                  decision,
                                                  human-reviewed golden
                                                  set, live baseline,
                                                  replay gate and passing
                                                  tests

  `v0.3.0`                Frontend and streaming  `make dev` starts the
                                                  full stack; case
                                                  analysis streams
                                                  events; decision card
                                                  and human review work;
                                                  frontend CI is green

  `v0.4.0`                Deployment and          Staging and production
                          observability           deploy through
                                                  workflows; health/smoke
                                                  checks pass; Langfuse
                                                  traces and ops metrics
                                                  visible; rollback
                                                  rehearsed

  `v1.0.0`                Incident and portfolio  Controlled incident
                          release                 completed and
                                                  documented; remediation
                                                  gates proven; metrics,
                                                  README, runbook and
                                                  demo video complete
  -----------------------------------------------------------------------

### Phase 1 --- Foundation acceptance

-   `make setup`, `make data` and `make test` work from a clean clone.
-   CI is green on a pull request.
-   SQL tool rejects all adversarial test cases.
-   README has setup instructions and an architecture sketch.

### Phase 2 --- Agents and evaluation acceptance

-   An end-to-end sample case returns a valid structured `Decision`.
-   Evidence references are validated.
-   Guardrail tests cover overrides and failure paths.
-   Live evaluation produces a baseline report.
-   Replay evaluation passes in CI.

### Phase 3 --- Frontend acceptance

-   `make dev` starts the local stack.
-   Analysis displays a progressive timeline and decision card.
-   Human approval/override persists.
-   Frontend CI is green.

### Phase 4 --- Deployment acceptance

-   Staging and production deploy from GitHub workflows.
-   `/ready` and smoke tests pass.
-   Bundle size remains under the configured deployment budget.
-   Live timeline works on the deployed environment.
-   Rollback workflow works and reports measured duration.
-   Operations dashboard shows metrics after traffic replay.

### Phase 5 --- Incident acceptance

-   Incident timeline and impact are recorded.
-   Postmortem is written using actual timestamps and measured impact.
-   Remediation PRs are merged.
-   The same faulty prompt change is blocked by the new live-evaluation
    protection.

------------------------------------------------------------------------

## 10. Immediate next steps

Complete these in order before starting substantial application
implementation.

1.  **Adit:** Open the GitHub repository in a browser. Go to **Settings
    → Collaborators** (or **Collaborators and teams**) → **Add people**.
    Search for Tushar's exact GitHub username, select the correct
    account, and send the invitation. Tushar must accept it.

2.  **Tushar:** Accept the GitHub invitation and clone the repository:

    ``` bash
    git clone https://github.com/Adit-Mishra1/fraud-decision-agents.git
    cd fraud-decision-agents
    ```

3.  **Adit:** Add this file to the repository as
    `COLLABORATION_GUIDE.md` and commit it through a documentation
    branch and pull request.

4.  **Both:** Read this guide and confirm the ownership split and
    ML-to-agent interface.

5.  **Adit:** Create GitHub milestones: `Phase 1 - Foundation`,
    `Phase 2 - Agents and ML`, `Phase 3 - Frontend`,
    `Phase 4 - Deployment`, `Phase 5 - Incident`.

6.  **Adit:** Create a lightweight GitHub Project board with `Backlog`,
    `In Progress`, `Review` and `Done`.

7.  **Both:** Create issues from the task lists in Sections 6 and 7.
    Assign Tushar's data/ML issues to Tushar and agent/backend issues to
    Adit.

8.  **Both:** Create `docs/interfaces.md` and agree on the scorer,
    data-view and API contracts before parallel implementation.

9.  **Adit:** Start the Phase 1 repository/tooling and backend
    foundation branch.

10. **Tushar:** Start with the remaining dataset investigation and
    data-pipeline design. Avoid changing shared project configuration
    until coordinated.

### Adding Tushar using GitHub CLI (optional)

Adit can also send the collaborator invitation from an authenticated
terminal:

``` bash
gh repo add-collaborator Adit-Mishra1/fraud-decision-agents --user TUSHAR_GITHUB_USERNAME
```

Replace `TUSHAR_GITHUB_USERNAME` with Tushar's exact GitHub username.
The invitation still needs to be accepted.

------------------------------------------------------------------------

## 11. Project principles

1.  **Evidence over confident language:** every important claim in a
    decision must be traceable to data, a model output or a policy
    clause.
2.  **Deterministic safety:** LLMs reason; application code enforces
    rules.
3.  **Human oversight:** uncertain or policy-constrained decisions must
    be escalated.
4.  **No label leakage:** agents must never query the ground-truth fraud
    labels.
5.  **Reproducibility:** data preparation, training, evaluation and
    deployment must be repeatable.
6.  **Measured claims only:** never invent model metrics, cost savings,
    latency, reliability or incident impact.
7.  **Honest limitations:** PaySim is synthetic; simulator artefacts and
    leakage-prone features must be disclosed.
8.  **Understand what you merge:** AI-generated code is still our
    engineering responsibility.
9.  **Real SDLC evidence:** preserve issues, pull requests, CI runs,
    releases, rollback records and the controlled incident postmortem.
10. **No false production claims:** the incident is a deliberately
    controlled event in this portfolio project, not an incident at a
    real financial institution or employer.

------------------------------------------------------------------------

## 12. Interview outcomes this project should prepare us to explain

By the end, both contributors should be able to explain:

-   Why use multiple specialist agents instead of one large prompt?
-   Why is triage deterministic rather than LLM-based?
-   How are SQL tools constrained against prompt injection and data
    exfiltration?
-   How do we prevent the agents from seeing training labels?
-   How do we evaluate an imbalanced fraud model?
-   Why use chronological validation?
-   How do we test non-deterministic LLM behaviour?
-   What is the difference between replay and live evaluation?
-   How do we validate evidence and prevent hallucinated references?
-   How do we control LLM latency, token use and cost?
-   How do CI, staging, production approval and rollback work?
-   What caused the controlled prompt regression, how was it detected,
    and how was it fixed?
-   What are the limitations of the synthetic dataset and what would we
    improve next?

Prepare both a 60-second and a 3-minute explanation. Be explicit about
which components each contributor owned and which results were measured.

------------------------------------------------------------------------

**Document maintenance:** Update the completed-work section only when a
task is actually verified. Keep the remaining-task lists current as
issues are opened and closed. This guide is the shared project handoff
document; the detailed architecture plan and personal task checklist
remain supporting references.
