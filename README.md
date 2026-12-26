# TechJam Conversational E-Commerce Search Challenge

This repository uses an unfinished hackathon project as a learning environment for building a conversational
shopping agent. The goal is to study how retrieval, candidate fusion, constraint handling, ranking, and dialogue
choices affect whether the customer's hidden target product appears in the top 10 recommendations within 10 turns.

It is a learning project rather than a finished shopping agent. I am rebuilding the solution in small,
measurable stages, manually running controlled experiments, and keeping or changing a strategy based on the
evidence.

## Current Status

The original hackathon submission was not completed. In the current rebuild, the learning and architecture
phases are complete, and implementation has progressed through catalog representation, conversational intent
state, retrieval baselines, candidate fusion, eligibility, ranking, and dialogue. The fixed integrated
Agent (TASK-034) and M7 tuning runner/handoff (TASK-035) are independently reviewed and verified;
M7 is complete. Both tuning repeats produced identical behavior and 47 hits in 160 sessions.
This is the accepted reference for future comparisons. The holdout remains untouched.

## Current setup and M7 experiment

The rebuild requires Python 3.12 and the dependencies in `pyproject.toml`/`uv.lock`:

```bash
uv sync --python 3.12
```

The user runs the fixed tuning experiment from the repository root:

```bash
env -u VIRTUAL_ENV UV_CACHE_DIR=/private/tmp/techjam-status-uv-cache uv run --python 3.12 python -m experiments.m7_evaluate_agent --catalog data/catalog.jsonl --output tmp/m7-end-to-end.json
```

The command uses the already prepared canonical tuning file and split manifest, defaults to two repeats,
and leaves protected holdout records untouched. Read the [M7 experiment guide](docs/experiments/M7-end-to-end-experiment.md)
for prerequisites, guardrails, report interpretation, measurement limits and the user-owned decision.
The historical starter setup/results below the separator describe the original release.

## AI Use Declaration

I define the learning goals, study the alternatives, design the architecture, and decide which experiments to
run. After I have documented a design and broken it into a small implementation task, I use Codex to
write the implementation code for that design. I review the implementation, run and inspect the experiments
myself, interpret failures, and decide whether to keep, change, or remove each strategy.

Through this project I am learning how to separate retrieval coverage from ranking quality; represent changing
user intent and hard constraints; compare lexical, facet, and dense retrieval fairly; prevent label leakage;
design tuning and holdout experiments; and trace where a target product is lost in a recommendation pipeline.



------------------------------------------------ Original README ------------------------------------------------

## What You Receive

- A frozen catalog of 50,000 products from the `Clothing_Shoes_and_Jewelry` category of Amazon Reviews 2023.
- 200 labeled public sessions for local development.
- A weak BM25 starter agent and deterministic local evaluator.
- The Agent API contract and scoring rules.

The organizer keeps 800 additional sessions private for final evaluation.

## Problem Being Studied

For each session, your agent receives an anonymized preference profile and a short customer message. Raw user IDs, review text, timestamps, and purchase history are never disclosed. On every turn the agent may:

- ask a natural clarification question in `message` and identify one requested field in `ask_attribute`;
- return a ranked list of up to 10 catalog `parent_asin` values;
- do both in the same response.

The session ends when the target product appears in the scored Top 10 or after turn 10. Sessions cover Buying, Browsing, Intent Override, and Boundary behavior.

## Download the Catalog

Download `catalog.jsonl.gz` from the GitHub Release attached to this repository, then run:

```bash
gzip -dk catalog.jsonl.gz
mv catalog.jsonl data/catalog.jsonl
```

Verify the downloaded file using the published `SHA256SUMS` file.

## Run the Starter

Python 3.10 or later is recommended. The starter uses only the Python standard library.

```bash
python3 -m evaluator.local_evaluator
```

Edit `starter/agent.py` to implement your system. Do not edit the evaluator or public labels when reporting your local score.
The command writes per-session results and aggregate metrics to `results.json`.

The included weak BM25 starter scores Hit Rate@10 `0.125`, MRR `0.068034`, and
MTTC `9.81` on the released public set. See `docs/baseline_results.json`.

## Agent Interface

```python
class Agent:
    def reset(self, session_id: str, user_profile: dict) -> None:
        ...

    def respond(self, session_id: str, user_message: str, turn: int, top_k: int) -> dict:
        return {
            "message": "Do you have a material preference?",
            "ask_attribute": "material",
            "recommendations": [
                {"parent_asin": "B000..."},
                {"parent_asin": "B001..."}
            ],
            "usage": {"prompt_tokens": 120, "completion_tokens": 30}
        }
```

`ask_attribute` is one of `category`, `material`, `color`, `size`, `style`, `brand`, `budget`, `feature`, `use_case`, `other`, or `null`. See `docs/agent_api_contract.json`.

## Technical Metrics

- **Hit Rate@10:** fraction of sessions that find the target within 10 turns.
- **MRR:** mean reciprocal rank of the target; a miss contributes zero.
- **MTTC:** mean first-hit turn; a miss is assigned turn 11.
- **Reported token usage:** prompt and completion tokens returned by the team's model client.

```text
TechnicalScore = 0.50 × HitRate@10 + 0.30 × MRR + 0.20 × Efficiency
Efficiency = clip((11 - MTTC) / 10, 0, 1)
```

`TechnicalScore` is an objective input to the `Technical Execution` assessment. It is not a separate judging criterion and does not represent the entire `Technical Execution` score.

Only exact `parent_asin` equality produces a hit. Core metrics are also reported by scenario.

## Model Choice and Cost

Teams may use any legally accessible LLM API or local model. Teams manage their own credentials and must never commit API keys. Model choice, estimated cost, token usage, and latency must be disclosed. Token usage is a feasibility metric, not part of the core technical score. The organizer does not provide or reimburse model API credits; teams are responsible for any costs incurred through optional external services.

## Files

```text
data/public_set.jsonl             200 labeled development sessions
docs/competition_specification.md participant rules and evaluation protocol
docs/agent_api_contract.json      machine-readable Agent contract
docs/evaluation_config.json       scoring configuration
docs/baseline_results.json        reproducible weak-starter reference score
starter/agent.py                  editable weak starter
evaluator/local_evaluator.py      public-set simulator and scorer
```

## Judging and Submission Policy

- Participant submission requirements: `docs/submission_rules.md`
- Organizer-only final judging controls: `organizer/JUDGING_RUNBOOK.md`
- Organizer private release checklist: `organizer/private_release_checklist.md`
- Judging day operations SOP: `organizer/JUDGING_DAY_SOP.md`

## Data Source

The catalog and sessions are derived from Amazon Reviews 2023 by McAuley Lab, UCSD. See `DATA_ATTRIBUTION.md` before using or redistributing the data.
Sessions are sampled deterministically from the official Clothing 5-core leave-last-out split and joined to the frozen catalog.
