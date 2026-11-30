# Repair loop C / D1 / D2 on the full refactoring matrix (plan, 2026-11-28)

Goal: run the repair loop in the same mode as the refactoring matrix `refactoring-matrix-20261121`
(same 100 tasks, same model and settings, same final evaluator), so the loop's results can be put
next to the matrix arms. The first attempt is the matrix's `onto_project` prompt, so S@1 must
reproduce the `onto_project` arm task by task; S@2 and S@3 show what feedback adds.

D2 is not tuned further to compensate for a small model. Only changes already known to help
all variants (or to remove known defects) go in before the run; then everything is frozen.

## What the pilots showed

- R1 v1 was misleading when the requested method is not in the input (fixed: R1 v2).
- The model ignores feedback: attempt 2 repeated attempt 1 in 6–8 of 10 tasks, attempt 3
  repeated attempt 2 in 9–10 of 10 (`repair-pv-pilot-r1v2-20261127`). The repair prompt shows the
  whole previous answer and says "Keep everything else unchanged".
- With R1 v2, the handwritten rules reported the main error in all 29 failed Parameterize
  Variable answers (pilot + development set), so D2 had nothing to add there.
- The fact extractor and R2 handle only Parameterize Variable; for every other operation D1 and
  D2 would get no rule reports.

## Changes before the run

P0 – repair prompt, identical for C, D1 and D2 (`repair-feedback-v2`)
- Say first that the previous answer was rejected and why; show the previous answer after the
  feedback, as a reference, not as a template; drop "keep everything else unchanged" in favour
  of "perform exactly the requested operation; do not change unrelated members".
- A repeated answer (identical to an earlier attempt after whitespace normalisation) is marked
  in the next feedback ("attempt k is identical to attempt j and was rejected again").
- Quick check: attempt 2 for the 10 pilot tasks, C and D1 (20 calls), repetition rate before/after.

P1 – rules and facts for every operation
- Request parsing for all RefactoringMiner descriptions in the matrix (Extract/Inline Method,
  Rename Method/Variable/Parameter/Class, Remove Parameter, Extract/Inline Variable, Replace
  Variable With Attribute, Parameterize Variable).
- R1 (scope, modifiers, requested method present) for every operation; members named in the
  request are outside the scope check. R2 stays Parameterize Variable only. No new
  operation-specific D1 rules (D1 stays the handwritten base we already have).
- D2 catalogue: unchanged (c2); for other operations the model can still answer none or revise
  R1. D2 is measured as is.
- Fix `analysis_prompt_version` in the config (it still says v2).

P2 – loop over the whole matrix
- `RefactoringTask` over all structural tasks of the matrix (95 ml4refactoring + MaRV tasks);
  the 5 SWE project tasks need the project build of the matrix and are reported separately
  (first: excluded and listed, as their evaluator is the project test run).
- Verification pool from the stored matrix outputs of all 8 arms (labels: final evaluator,
  development use, stated in the methodology), excluding the trigger task as before.
- Sanity check before the run: S@1 per task equals the matrix `onto_project` result.

P3 – run and comparison
- One run, fixed order, max 3 attempts, one analysis per variant and task, D2 frozen at the
  end. Report: S@1..3 per variant and per operation, McNemar D1 vs C and D2 vs D1, costs, D2
  proposals; next to the matrix arms (qwen_base, onto_project, skills, rag, fine-tuned).
- Cost estimate: ~45 failed first answers x 3 variants x (2 repairs + 1 analysis) + 100 first
  answers, roughly 500 calls, 4–6 h.

## Known limits (stated, not fixed)

- The 10 pilot and 20 development Parameterize Variable tasks shaped R1 v2 and the prompts;
  10 of them are in the matrix, so for Parameterize Variable the run is not independent.
- 10 tasks per operation: per-operation differences are descriptive; McNemar on all tasks.
- One seed, temperature 0; no variance estimate.
- Diagnoses are checked for form, not meaning; a manual sample is reviewed afterwards.
- The testing matrix (test generation) has no loop adapter yet; out of scope for this run.

## Decisions after the small tests (2026-11-28)

- **First attempt reused from the matrix** (`--reuse-first-attempt`): the loop's first-attempt prompt is
  identical to the matrix `onto_project` prompt for all 95 tasks, but regenerating it reproduced the
  stored answer in only 8 of 10 pilot tasks (Ollama is not bit-exact at temperature 0). Reusing the stored
  answer makes S@1 equal to the matrix arm by construction and saves 95 calls; the report checks it.
- **Repair prompt stays v1** (plus one line when an answer repeats an earlier attempt). Attempt 2 on the
  10 pilot tasks: v2 text changed repetitions from C 8 → 6 and D1 6 → 6 of 10 and lost D1's one success;
  v1 with repair temperature 0.7 gave C 8 → 6, D1 6 → 6, success 1 → 1. Neither is a clear gain, so the
  run keeps temperature 0 (`--repair-temperature` and `--feedback repair-feedback-v2` remain available).
- **Public checker fix**: the checker compared detected events with the whole request, but Extract
  Variable requests carry a second line ("Extract exactly this original expression: ..."), so 34 correct
  Extract Variable outputs were rejected. It now compares with the first line.
- **SWE project tasks** (5) are not in the run: their evaluator is the project build and tests.

## Command (WSL, repository root; Ollama with qwen2.5-coder:7b running)

```bash
P=.venv_wsl/bin/python; R=scripts/benchmarks/run_repair_loop.py; ID=repair-full-c-d1-d2-20261128
A="--operation all-structural --reuse-first-attempt --catalogue c2"
$P $R --run-id $ID $A --build-pool            # already done for this ID (dev_pool.json)
$P $R --run-id $ID $A --check-public-checker  # already done for this ID (public_checker.json)
$P $R --run-id $ID $A --dry-run               # plan: 95 tasks, hashes
nohup $P $R --run-id $ID $A > artifacts/evaluation/runs/$ID/run.log 2>&1 &   # the run; same command resumes
$P $R --run-id $ID $A --freeze-d2             # after the run
$P $R --run-id $ID $A --report-only           # loop_report.md, loop_summary.json
```

Trial on 4 tasks (`repair-full-trial-20261128`): runs end to end over four operations, S@1 equals the
matrix in 4 of 4.

## D3 and D3o: rules written entirely by the model (2026-11-28)

D2 keeps the catalogue (c2). **D3** has no catalogue: the model writes the rule itself as one SPARQL SELECT over
the facts (`src/llm_ontology/repair/free_rule.py`, prompt `d2-model-rule-v5`); **D3o** is the same, but the
analysis and the rule come from `gpt-oss:20b` (repairs stay with qwen2.5-coder:7b). People supply only the
facts (`java_facts` v3: role facts for every operation – the request's old/new name, the requested and the
source method before/after, their parameters, locals, uses, member names/kinds/modifiers). The validator
accepts only a read-only SELECT over existing `lo:` facts with no PREFIX/IRIs/updates, no concrete name of the
task as a constant (`specific_name`), a message that uses only selected variables, and a run on the trigger
within 20 s; then the same independent check as for D2 (flags the trigger, catches a held-out error, no
correct example). The report gives, per rule variant, the proposals, rejections by reason and precision /
recall of each checked rule on held-out examples. D1 is unchanged.

Replay on 20 failed first answers of 40 matrix tasks (8 operations; pool: 732 matrix outputs + 40 references;
development data):

| | D3 (qwen2.5-coder:7b) | D3o (gpt-oss:20b) |
|---|---:|---:|
| proposals add/revise | 4 | 17 |
| formally valid rules | 3 | 9 |
| rejected: concrete name / unknown fact / message | 1 / 0 / 0 | 4 / 3 / 1 |
| accepted after the held-out check | 0 | 1 |
| valid `none` (cited report verified) | 5 | 0 |
| analyses cut at the 1024-token limit | 1 | 3 |

Most valid rules were precise on held-out examples (precision 1.0 for 7 of 9 D3o rules) but did not flag the
answer they were written for (`does_not_flag_trigger`), so they were not accepted.

Command for the full run (new run ID; pool and public-checker results copied from `repair-full-c-d1-d2-20261128`):

```bash
P=.venv_wsl/bin/python; R=scripts/benchmarks/run_repair_loop.py; ID=repair-full-c-d1-d2-d3-20261128
A="--operation all-structural --reuse-first-attempt --catalogue c2 --variants C,D1,D2,D3,D3o --rule-author gpt-oss:20b"
$P $R --run-id $ID $A --dry-run
nohup $P $R --run-id $ID $A > artifacts/evaluation/runs/$ID/run.log 2>&1 &
$P $R --run-id $ID $A --freeze-d2 && $P $R --run-id $ID $A --report-only   # after the run
```

**Acceptance in D3 and D3o (2026-11-28):** every formally valid rule is accepted (read-only SELECT over existing
facts, no concrete names, valid message, runs within the time limit). The held-out check still runs and is
stored as `verification` with precision and recall, but it decides nothing, so the model is not limited by
it. The same now holds for D2 (`--d2-acceptance formal`, the default; `verified` restores the held-out check as
acceptance criterion): D2 accepts every formally valid catalogue rule.

**Rule author through OpenRouter (2026-11-28):** `--rule-author-backend openrouter --rule-author <model>` (or `--rule-author openrouter:<model>`; default backend `local` = Ollama), e.g.
`openrouter:openai/gpt-oss-20b`) sends the D3o analysis prompt to OpenRouter instead of the local Ollama;
the key comes from `OPENROUTER_API_KEY`. The answer must follow the same JSON schema (`response_format`,
`provider.require_parameters`), with the same seed, temperature and token limit; `--rule-author-think` sets the
reasoning effort. Each call stores the model, the serving provider, the cost and the reasoning tokens in
`generation.json`. The prompt contains the task (open-source code) and the model's answer.

## D1 v3: rules R3–R9 derived from the matrix errors (2026-11-28)

`configs/repair/rules_d1/refactoring.ttl` now holds R1–R9 (facts `repair-facts-v3`, plus `lo:callsMethod`). R3–R9
cover the operations that had only R1 so far. They were derived from the errors of the stored matrix outputs (all
8 arms of `refactoring-matrix-20261121`) and from the definitions of the refactorings, drafted with an AI
assistant (Claude) and reviewed by the author. Because the rules come from the errors of the same tasks, the run
measures how much targeted feedback on known error types helps repair; it is not evidence that the rules
generalise to new projects. Suggested sentence for the methodology: "The handwritten rule base D1 was drafted by
the author with the help of a language model (Claude) from the errors observed in the matrix outputs and from the
definitions of the refactorings, reviewed, and frozen before the experiment."

Flags on the 732 stored matrix outputs (bad = final evaluator rejects, ok = accepts) and on the 95 references:

| Rule | Operation | bad flagged | ok flagged | references flagged |
|---|---|---:|---:|---:|
| R3 | Extract Variable | 30 / 46 | 0 | 0 |
| R4 | Inline Variable | 23 / 44 | 0 | 0 |
| R5 | Rename Variable / Rename Parameter | 2 / 10, 1 / 7 | 0 | 0 |
| R6 | Remove Parameter | 6 / 17 | 0 | 0 |
| R7 | Replace Variable With Attribute | 27 / 48 | 0 | 0 |
| R8 | Extract Method | 27 / 46 | 3 | 1 |
| R9 | Rename Method | 5 / 14 | 0 | 0 |

Most remaining unflagged failures are invalid Java (no facts can be extracted). New run ID:
`repair-full-v3-20261128` (the D1 hash changed).

## D2 as rule sentences (2026-11-28)

D2 no longer uses a catalogue. Qwen fills in one or two sentences "In <where> there must / must not be a <what>
with <old|new name> [<extra>]" (`template_rule.py`, prompt `d2-rule-sentence-v7`, with made-up example operations); the code translates them into
SPARQL/SHACL and the same checks as for D3 apply. Accepted rules of D2, D3 and D3o are used at once
(`--rule-activation immediate`, default): the new rule checks the current answer and the next attempts of the same
task ("Your own rule ..." in the feedback) and stays active for later tasks. Replay on the 20 failures: 10 rule
proposals, 8 formally valid; on held-out examples 3 precise (precision ≥ 0.8), 4 too broad (precision < 0.1 – the
model copied the Extract Variable example to Rename Variable tasks).

Command for the full run (variants C, D1, D2, D3, D3o; new run ID):

```bash
P=.venv_wsl/bin/python; R=scripts/benchmarks/run_repair_loop.py; ID=repair-full-v3-20261128
A="--operation all-structural --reuse-first-attempt --variants C,D1,D2,D3,D3o --rule-author openai/gpt-6.2-sol --rule-author-backend openrouter --rule-author-think low"
$P $R --run-id $ID $A --dry-run
nohup $P $R --run-id $ID $A > artifacts/evaluation/runs/$ID/run.log 2>&1 &
$P $R --run-id $ID $A --freeze-d2 && $P $R --run-id $ID $A --report-only
```

**Rule authors in the full run (2026-11-28):** D2 = qwen2.5-coder:7b (rule sentences), D3 = gpt-oss:20b locally
(`--d3-author gpt-oss:20b`, its own SPARQL query), D3o = openai/gpt-6.2-sol via OpenRouter. Repairs stay with
qwen2.5-coder:7b in every variant.

**Newer repair model (2026-11-30):** the full run with Qwen2.5-Coder-7B showed that the repair model mostly
resends the same answer whatever the feedback. A second run keeps everything (first attempts from the matrix,
variants, D1, rule authors of D3/D3o, settings) and changes only the repair model: `--repair-model qwen3.5:9b`
(local Ollama via `/api/chat`; it also writes the C/D1/D2 analyses and the D2 rules). Because the first model did
not react to feedback, this run also lets the new model think (`--repair-think`, 8192 extra tokens per call for the
thinking, added to the context) and samples at the temperature Qwen recommends for coding with thinking
(`--repair-model-temperature 0.6`, top_p 0.95, top_k 20) for every call of the repair model. The run is therefore
not exactly reproducible. New run ID:

```bash
ID=repair-full-q35-20261130
A="--operation all-structural --reuse-first-attempt --variants C,D1,D2,D3,D3o --repair-model qwen3.5:9b --repair-think --repair-model-temperature 0.6 --d3-author gpt-oss:20b --rule-author openai/gpt-6.2-sol --rule-author-backend openrouter --rule-author-think low"
```
