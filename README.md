# TriageOps

<!-- BADGES:START -->
![routing accuracy](https://img.shields.io/badge/routing%20accuracy-83.3%25-yellow)
![p95 latency](https://img.shields.io/badge/p95%20latency-10%20ms-brightgreen)
![cost per 1k tickets](https://img.shields.io/badge/cost%20per%201k%20tickets-Rs%200-blue)
![escalated to human](https://img.shields.io/badge/escalated%20to%20human-22%25-lightgrey)
<!-- BADGES:END -->

TriageOps reads an incoming IT service desk ticket and decides four things: what kind of problem it is, how urgent it is, which team should own it, and which knowledge-base article probably fixes it. When it is not sure, it says so and hands the ticket to a human instead of guessing.

Every change to the model has to get through an eval gate. A GitHub Action runs the tests and a 60-ticket golden set on each pull request, and the check goes red if routing accuracy drops below the number in `evals/gate.json`.

It runs fully offline by default (TF-IDF + logistic regression, no API key, no cost). Claude is an optional second backend.

## What it does

`POST /triage` with a ticket text returns:

```json
{
  "category": "network",
  "priority": "P1",
  "group": "Network Ops",
  "confidence": 0.7672,
  "suggested_fix": {"kb_id": "KB-201", "title": "VPN drops or client will not start", "text": "Update to the latest VPN client, ..."},
  "escalate": false,
  "escalate_reason": null,
  "backend": "offline",
  "latency_ms": 29.06
}
```

(That is a real response for "VPN keeps dropping every 10 minutes, whole team is affected".)

- **category**: access, network, hardware, software, email, security
- **priority**: P1 to P4
- **group**: IAM Team, Network Ops, End User Computing, Application Support, Messaging Team, Security Ops, Service Desk L1
- **confidence**: the lower of the category and group probabilities (both calibrated)
- **escalate**: true when confidence is below 0.55 (`TRIAGEOPS_ESCALATE_BELOW`)

Each call is saved to SQLite (`triageops.db`) and written as one JSON line to `logs/triage.jsonl`:

```json
{"ts": "2026-12-18T13:25:52.033+00:00", "event": "triage", "ticket_id": "INC1002", "category": "hardware", "priority": "P3", "group": "End User Computing", "confidence": 0.4278, "kb_id": "KB-301", "escalate": true, "backend": "offline", "latency_ms": 24.17, "text_chars": 38}
```

## Architecture

```mermaid
flowchart LR
    U[Ticket text] --> API[FastAPI /triage :8050]
    API --> SEL{ANTHROPIC_API_KEY set and\nTRIAGEOPS_BACKEND=claude?}
    SEL -- no, default --> OFF[Offline model\nTF-IDF word + char n-grams\ncalibrated logistic regression x3]
    SEL -- yes --> CL[Claude claude-opus-5-5\nPydantic structured output]
    OFF --> KB[KB matcher\nTF-IDF cosine within category]
    CL --> KB
    KB --> ESC{confidence < 0.55?}
    ESC -- yes --> H[escalate = true\nhuman queue]
    ESC -- no --> R[auto-route to group]
    API --> DB[(SQLite)]
    API --> LOG[logs/triage.jsonl]

    subgraph CI [GitHub Actions on every PR]
      T[pytest] --> E[evals/run.py on 60 golden tickets] --> G[evals/check_gate.py\nthresholds in evals/gate.json]
    end
```

Files that matter:

| Path | What it is |
|---|---|
| `data/generate.py` | Makes 300 synthetic tickets (240 train, 60 golden) and 29 KB articles. Seeded. |
| `triageops/offline.py` | The default classifier |
| `triageops/claude_backend.py` | Optional Claude backend |
| `triageops/service.py` | Classify, attach KB fix, decide escalation |
| `triageops/main.py` | FastAPI app |
| `evals/run.py` | Golden-set eval, writes `evals/results.json` |
| `evals/check_gate.py` + `evals/gate.json` | The gate CI enforces |
| `scripts/make_badges.py` | Turns `results.json` into the badges above |
| `shadow/` | Shadow mode: agent vs human routing, with a Streamlit page |

## How to run (Windows PowerShell)

```powershell
cd triageops
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

python data\generate.py          # optional, the data is already committed
python scripts\train.py          # optional, the app trains on first start if no model exists
uvicorn triageops.main:app --port 8050
```

Then open http://localhost:8050/docs, or:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8050/triage -ContentType 'application/json' `
  -Body '{"text": "outlook keeps asking for password again and again", "ticket_id": "INC1001"}'
```

Tests, eval, gate, badges:

```powershell
pytest -q
python evals\run.py
python evals\check_gate.py
python scripts\make_badges.py
```

Claude backend (optional, costs money):

```powershell
$env:ANTHROPIC_API_KEY = "<your key>"
$env:TRIAGEOPS_BACKEND = "claude"
uvicorn triageops.main:app --port 8050
```

Docker:

```powershell
docker compose up --build
```

Shadow mode page:

```powershell
pip install -r requirements-shadow.txt
python shadow\run_shadow.py
streamlit run shadow\app.py
```

## Metrics

All numbers come from `python evals/run.py` on the 60-ticket golden set, run on my laptop (Intel i3, CPU only, Windows 10, Python 3.13). The raw output is in `evals/results.json`.

| Metric | Offline backend | Claude backend |
|---|---|---|
| Routing (group) accuracy | 85.0% | not run |
| Category accuracy | 91.7% | not run |
| Priority accuracy | 58.3% | not run |
| Group macro F1 | 0.820 | not run |
| Escalated to a human | 20.0% (12 of 60) | not run |
| Routing accuracy on the 48 auto-routed tickets | 91.7% | not run |
| KB article matches the labelled one | 83.3% | not run |
| Latency p50 / p95 | 16.9 ms / 20.0 ms | not run |
| Cost per 1,000 tickets | Rs 0 | about Rs 470 (estimate) |

Per-class F1 for routing: Network Ops 0.92, IAM Team 0.92, Messaging Team 0.87, End User Computing 0.87, Security Ops 0.77, Application Support 0.73, Service Desk L1 0.67.

Per-class F1 for category: network 1.00, software 1.00, hardware 0.96, email 0.89, access 0.87, security 0.82.

**About the Claude column.** There is no API key on the machine this was built on, so the Claude backend has not been run and has no accuracy or latency numbers. The cost figure is an estimate only: about 469 input tokens and 150 output tokens per ticket (the output allowance includes some thinking, since Opus 5.5 cannot turn thinking off), at the published list price of $4 input / $20 output per million tokens for `claude-opus-5-5`, and Rs 96.5 per USD. That works out to $4.87, about Rs 470, per 1,000 tickets. The prices and the exchange rate are in `evals/pricing.json` with their sources; check them before quoting this number. When a key is set, `evals/run.py` runs Claude on the golden set and uses the measured token counts instead.

**About latency.** p95 moves a lot with machine load. While other things were running on the same laptop I saw 85 ms p95 on an earlier run; the 20 ms in the table is the final, quieter run.

## The eval gate, shown failing and passing

The gate reads `evals/gate.json`:

```json
{"min_routing_accuracy": 0.80, "min_category_accuracy": 0.85, "max_escalation_rate": 0.40, "max_p95_latency_ms": 250}
```

To check that it actually catches a regression, `TRIAGEOPS_DEGRADE=1` trains a broken model that has 70% of its routing labels shuffled. It still loads and answers requests. It just routes badly, which is the kind of regression nobody notices until tickets bounce between teams.

Normal model:

```text
> python evals/run.py
routing acc 0.850 | category acc 0.917 | escalation 0.200 | p95 20.02 ms | Rs 0.0/1k
> python evals/check_gate.py
EVAL GATE PASSED (routing accuracy 0.850 >= 0.8)
exit=0
```

Degraded model:

```text
> $env:TRIAGEOPS_DEGRADE=1; $env:TRIAGEOPS_RESULTS="evals/results_degraded.json"
> python evals/run.py
routing acc 0.350 | category acc 0.917 | escalation 1.000 | p95 45.67 ms | Rs 0.0/1k
> python evals/check_gate.py
EVAL GATE FAILED
  - routing accuracy 0.350 < 0.8
  - escalation rate 1.000 > 0.4
exit=1
```

Category accuracy stays at 91.7% in the broken model because only the routing labels were scrambled. A check on category alone would have passed it, which is why routing accuracy is the main gate. The broken model also escalates every ticket, because its group probabilities are spread thin.

In CI the same two commands run in `.github/workflows/eval.yml`, so a non-zero exit fails the pull request. The workflow file is written but has not run on GitHub yet, because the repo is not pushed.

## Scorecard badges

`scripts/make_badges.py` reads `evals/results.json` and does two things:

1. Rewrites the badge block at the top of this README with static shields.io URLs. These work right away because the numbers are in the URL.
2. Writes `badges/*.json` in the shields.io endpoint format. After the repo is public you can switch to `https://img.shields.io/endpoint?url=<raw URL of badges/routing_accuracy.json>`.

On pushes to `main`, the `badges` job in the workflow reruns the eval and the script and commits the result if anything changed.

## Shadow mode

Before letting an agent route tickets for real, you run it next to the human dispatcher and compare. `shadow/run_shadow.py` does that on the golden set and `shadow/app.py` shows it.

There is no real dispatcher data here, so the human routing is simulated: the correct group with about 12% of tickets misrouted (mostly pushed back to Service Desk L1 or a neighbouring team). Treat these as a demo of the method, not a finding.

| | Value |
|---|---|
| Agent and human agree | 80.0% |
| Agreement when the agent did not escalate | 85.4% |
| Simulated human routing accuracy | 93.3% |
| Agent routing accuracy | 85.0% |

## Screenshots

FastAPI docs page:

![API docs](docs/images/docs_overview.png)

A `/triage` call from the docs page:

![triage call](docs/images/triage_call.png)

Shadow mode page:

![shadow mode](docs/images/shadow_mode.png)

## Honest limits

- **The data is synthetic.** I wrote the templates, so the model is learning my phrasing. I added typos, synonyms, vague tickets, mixed-issue tickets and 4% wrong labels to make it harder, but 85% on this set does not mean 85% on a real ServiceNow export. Expect lower on real tickets until it is retrained on them.
- **The golden set is small.** 60 tickets means one ticket is 1.7 points of accuracy. Two runs that differ by 3 points are probably the same model.
- **Priority is weak** (58%). Priority in the data depends on impact words like "whole team" and some deliberate inconsistency, and the model only half picks it up. I left priority out of the confidence score so a wrong priority does not trigger escalation, but I would not trust the P1 flag on its own.
- **Claude backend not measured.** The code is written against the anthropic SDK docs, but it has never made a real call. Tests only check that the offline backend is used when no key is set. No key on this machine.
- **Docker not tested.** Docker is not installed on the machine this was built on. The Dockerfile and compose file are written to match how I ran the app with uvicorn, but `docker compose up` has not been run.
- **CI not run on GitHub.** Nothing is pushed yet. The same commands were run locally.
- **Shadow mode uses simulated human routing.**

## CASE_STUDY

### Problem

An L1 service desk spends a big share of its time reading tickets and deciding who should handle them. Misroutes are expensive: a ticket bounces between two teams for a day before anyone works on it, and the SLA clock keeps running.

### Who has it

Any IT services company or GCC running a service desk for a client: hundreds to thousands of tickets a day, most of them repetitive (password resets, VPN, Outlook), a few of them serious (phishing, a whole floor offline). The dispatcher role is usually the most junior one and has the highest turnover.

### Architecture

A FastAPI service with one main endpoint. The default model is a TF-IDF (word and character n-grams) + logistic regression classifier with three heads, each wrapped in sigmoid calibration. A second TF-IDF index matches the ticket against KB articles within the predicted category. Every decision goes to SQLite and a JSON-lines log. An optional Claude backend returns the same Pydantic schema, so the rest of the pipeline does not change. See the diagram above.

### Key decisions

- **Offline by default.** The client may not allow ticket text to leave their network, and a classifier like this costs nothing to run. Claude is there for when it is allowed and worth it.
- **Character n-grams.** Tickets are full of typos ("pasword", "outlok"). Word features alone miss those; character n-grams catch them.
- **Calibrated probabilities.** Escalation depends on the confidence number, so it has to mean something. Plain logistic regression scores are not real probabilities; `CalibratedClassifierCV` makes them closer.
- **Confidence = min(category, group).** Routing is the decision that hurts when wrong, so confidence is based on the two heads that decide routing. Priority is left out.
- **Gate on routing accuracy, not only overall accuracy.** The degraded-model demo shows why: category accuracy did not move while routing fell to 35%.
- **Escalation threshold 0.55.** At this value 20% of golden tickets go to a human, and the tickets the agent keeps are routed right 91.7% of the time. A lower threshold keeps more tickets but lets more mistakes through.

### Evals

`evals/run.py` runs the 60 held-out tickets through the same `triage()` function the API uses and reports accuracy, macro and per-class F1 for each head, escalation rate, accuracy on auto-routed tickets, KB match rate, p50/p95 latency and cost per 1,000 tickets. `evals/check_gate.py` compares the headline numbers with `evals/gate.json` and exits 1 on any breach. 18 pytest tests cover the data split, the classifier on clear and vague tickets, the API, the JSON log, the gate logic and the badge script.

### Cost and latency

Offline: Rs 0 per 1,000 tickets and about 20 ms p95 on a CPU-only i3. Claude (`claude-opus-5-5`): about Rs 470 per 1,000 tickets by estimate, latency not measured. For a desk doing 2,000 tickets a day that is roughly Rs 940 a day for Claude versus nothing for the offline model, so Claude has to earn its place on accuracy, probably only for the 20% of tickets the offline model escalates.

### What broke and how I fixed it

The first request after starting the server took 180 ms, while every later one took about 25 ms. I found it when I called the running API with curl: the first ticket came back with `latency_ms: 180.56` and the second with `24.17`. The model was loaded at startup, but the KB TF-IDF index was built lazily inside `kb.suggest()` on the first call. The eval did not show this because `evals/run.py` already did a warm-up call before timing.

The fix was to run one dummy prediction and one KB lookup in the FastAPI lifespan hook, before the server accepts traffic. After restarting, the first request took 29 ms. The lesson for me was that the eval measured warm latency only, so it could not catch a cold-start problem. A real user hitting a fresh container would have.

### Next

- Get real, anonymised tickets and retrain. The synthetic set is the biggest weakness.
- Run the Claude backend on the golden set and compare, especially on the tickets the offline model escalates.
- Try Claude only on escalated tickets: cheap model first, expensive model second.
- Use the shadow-mode log on real dispatcher decisions for a few weeks before turning on auto-routing.
- Move priority to a rules + model mix, since impact words are easy to write rules for.
