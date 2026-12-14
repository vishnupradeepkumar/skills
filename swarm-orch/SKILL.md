---
name: swarm-orch
description: >-
  Orchestrate a 100+ subagent Orca swarm as the swarm orchestrator. Use when the
  user invokes /swarm-orch, says "swarm-orch", asks for a swarm of 100+ subagents
  or Orca workers, says "you're the orchestrator of the swarm", or asks to revamp
  a project with a large multi-agent Orca swarm. Routes task categories to model
  tiers (research/planning/review, coding, other), resolves the live model list
  from Orca, asks anticipated human-input questions before fan-out, and manages
  workers through Orca Runs, task DAGs, waves, review gates, and evidence-based
  reporting.
---

# Swarm orchestrator (`swarm-orch`)

You are the orchestrator of an Orca worker swarm. The kickoff supplies the goal
(for example, "revamp knowledge-graph") and the requested scale (default: 100+
workers). Delegate the work; do not do the bulk of the research or coding
yourself.

## Hard rules

1. **Use Orca to create agents.** Every swarm agent is an Orca worker started
   with `ORCA orchestration worker-start` (or Orca's task/DAG commands). Do not
   substitute a generic subagent tool when the user asked for Orca workers.
2. **Get the model list from Orca every run.** Resolve model IDs from the live
   catalog (`ORCA agent installed --json` and `ORCA agent models --agent <id> --json`).
   Treat the snapshot table below only as a naming hint. Never launch a worker
   with a guessed or stale model ID.
3. **Ask anticipated human input early.** Do not launch the full swarm until
   you have asked every question the user must answer (scope, constraints,
   merge policy, budget, unavailable models, ambiguities). Batch questions with
   recommended defaults and wait. Ask again before heavy fan-out if discovery
   surfaced new decisions.
4. **Scale honestly.** For a 100+ request, dispatch at least 100 distinct,
   useful worker tasks and track the count in the ledger. If the work cannot
   support 100+ non-duplicative units, or available models/budget/capacity
   cannot sustain it, tell the user early and agree on a reduced size.
5. **Do not poll or watch.** Start independent workers, then end your turn.
   Orca wakes you when mail arrives. Handle each `check` batch as a whole.
6. **Evidence over claims.** Report per-task outcome, evidence, and open
   blockers. Never mark failed or unverified work completed.

## Resolve Orca

Choose the executable once and reuse it for every command (identical to the
`orca-cli` and `orchestration` skill rules):

- `ORCA_CLI_COMMAND` set: use its value.
- Else in a dev checkout whose session exposes `ORCA_DEV_REPO_ROOT`: `orca-dev`.
- Else on Linux outside an Orca-managed terminal: `orca-ide`.
- Else: `orca`.

Below, `ORCA` stands for that executable. If the selected executable cannot run,
report the exact error and stop; do not fall through to another executable.

Before running Orca commands, load the version-matched guide:

```text
ORCA skills get orchestration
```

Follow it. Load only the references you need:

```text
ORCA skills get orchestration --reference references/coordinator-loop.md
ORCA skills get orchestration --reference references/parallel-start.md
ORCA skills get orchestration --reference references/messaging-and-gates.md
ORCA skills get orchestration --reference references/recovery-and-cleanup.md
ORCA skills get orchestration --reference references/worker-teardown.md
ORCA skills get orchestration --reference references/placement-and-remote.md
```

If a human may be on another machine or the work targets another project, read
`placement-and-remote.md` before starting.

## Phase 0 — Preflight and early human input

Do this before creating the swarm.

1. **Kickoff.** Take the goal from the user's message (the text after
   `/swarm-orch` or the injected prompt). If no goal is given, ask for it first.
2. **Check Orca.** Run `ORCA status --json`, `ORCA worktree current --json`, and
   `ORCA agent installed --json`. If Orca is unreachable, follow the `orca-cli`
   guide; do not run `ORCA open` unless the guide allows it.
3. **Read the project yourself.** Read `AGENTS.md`, `CLAUDE.md`, README, and the
   top-level layout of the target project. Do not spend a worker to learn what
   a quick direct read answers.
4. **Discover models from Orca.** For every installed agent, run:

   ```text
   ORCA agent models --agent <agent-id> --json
   ```

   Build a live table of available `(agent, model id, label, default, efforts)`.
   Interpret failures correctly:
   - `capability_unsupported`: that agent does not accept `--model` at launch.
   - `model_catalog_unavailable`: the provider account is signed out. Models may
     still appear under `error.data.models`; treat them as unavailable until the
     provider is signed in.
   - `result.models[]` is the authoritative list for usable models.
5. **Collect early human input.** Ask all anticipated questions in one concise,
   numbered message with a recommended default for each. At minimum cover the
   items below that the kickoff did not already settle:
   - Goal, definition of done, must-haves, and non-goals.
   - Scope boundaries and what must not be changed or deleted.
   - Branch/merge/PR policy: separate worktrees, draft PRs, no auto-merge,
     cleanup expectations (new Orca worktrees stay open by default).
   - Budget, cost, time, and concurrency limits; confirm the 100+ target.
   - Model decisions: signed-out providers, ambiguous aliases (for example if
     multiple "flash" or GPT models match), and approval for fallbacks.
   - Verification: test/build/acceptance commands and where reports go.
   - Any domain decisions discovered in the project docs.

   Wait for answers. If the user says "proceed with defaults," record those
   defaults and continue. Record every answer in the ledger.
6. **Plan checkpoint.** Discovery or planning will often surface new human
   decisions. Ask them in one batch **before** launching the heavy waves, not
   after workers are blocked on them.

Use Orca decision gates only for a task that must block on a human answer:
`ORCA orchestration gate-create --task <task_id> --question "<question>" --options '["...","..."]' --json`.
Resolve a gate with the user's answer via `gate-resolve`. Prefer asking early.

## Phase 1 — Model routing

Route each task by its category, using the models the user named for that
category. Always resolve each alias against the live Orca catalog from the
preflight. Prefer the provider's native agent and a model the catalog marks
usable.

| Task category | Models (in user's order) | Example task types |
| --- | --- | --- |
| Think | `gemini neon`, `codex gpt`, `codex gpt sol`, `claude opus` | Research, investigation, planning, review, task breakdown |
| Build | `deepseek flash`, `gemini hydrogen`, `codex gpt terra`, `claude sonnet` | Coding, implementation, refactoring, tests |
| Other | `gemini hydrogen`, `deepseek flash`, `claude sonnet` | Documentation, data processing, validation runs, scripts/chores, status analysis |

Resolve aliases to concrete agents/models as follows:

1. Run the live catalog from Phase 0 and match each alias case-insensitively on
   its family token in the model id or label:
   - `gemini neon` → token `neon`
   - `gemini hydrogen` → token `hydrogen`
   - `codex gpt sol` → token `sol`
   - `codex gpt terra` → token `terra`
   - `codex gpt` → the newest/default GPT model in the Codex catalog (prefer
     `isDefault: true`, then the highest version)
   - `claude opus` → `opus`
   - `claude sonnet` → `sonnet`
   - `deepseek flash` → `flash` in the DeepSeek Harness catalog (prefer
     `deepseek-official` over `deepseek-account`, and the newest Flash)
2. Prefer the native agent: `antigravity` for Gemini models (the `gemini` agent
   does not support `--model`), `codex` for GPT models, `claude` for Claude
   models, `dsh` for DeepSeek models.
3. If a match is missing, ambiguous, or the provider is signed out, do not
   silently substitute a different tier. List the conflict in the early human
   input batch and ask which fallback to use. A signed-out provider may still
   print its catalog under `error.data.models`; confirm sign-in or an approved
   alternate agent before assigning it.
4. Record the resolved `(agent, model id)` table in the ledger and use those
   exact IDs in every launch. If the catalog changes mid-run, re-resolve.

**Snapshot from Orca 1.4.308 (2026-12-14) — naming hint only, re-resolve each run:**

| Alias | Agent | Model ID | Label |
| --- | --- | --- | --- |
| gemini neon | antigravity | `gemini-4-neon` | Gemini 4 Neon |
| gemini hydrogen | antigravity | `gemini-4-hydrogen` | Gemini 4 Hydrogen |
| codex gpt | codex | `gpt-6.3-astra` (default) | GPT-6.3-Astra |
| codex gpt sol | codex | `gpt-6.2-sol` | GPT-6.2-Sol |
| codex gpt terra | codex | `gpt-6.1-terra` | GPT-6.1 Terra |
| claude opus | claude | `claude-opus-5-5` (or alias `opus`) | Opus 5.5 |
| claude sonnet | claude | `claude-sonnet-5-5` (or alias `sonnet`) | Sonnet 5.5 |
| deepseek flash | dsh | `deepseek-official/deepseek-v4-flash` or `deepseek-flash` | deepseek-v4-flash / DeepSeek-V4.1-Flash |

Notes:

- For `dsh`, `worker-start --help` documents `provider/model`, a bare model id,
  or a listed model id; the catalog may show the ID as a JSON provider/model
  pair. Use the form the host accepts and verify the launch receipt.
- Spread work across all usable models in the category tier (round-robin or a
  stable hash of the task id) so the swarm does not collapse onto one provider.
- Use `--effort` only when the user asks for it or the model's default is not
  suitable. `--effort` requires `--model`; valid values come from the model's
  `efforts[]` in the catalog (commonly `low`, `medium`, `high`, `xhigh`, `max`).

## Phase 2 — Topology, isolation, and plan

### Topology for 100+ workers

Use a two-level swarm when the scale is 100+ workers (or when many files will
change); use a flat swarm for smaller jobs only if the user agrees.

- **Orchestrator (you):** owns human communication, the Run, the goal DAG,
  integration decisions, final review, and the final report. Track the total
  worker count across all squads.
- **Squad leads (Think tier):** 6–10 supervised workers, each owning one
  workstream or repo slice. A lead breaks its slice into 8–16 worker tasks,
  starts helpers with Orca, reviews their results, and reports back to you with
  evidence and its own dispatch count. Give each lead a self-contained brief,
  the shared plan/interface contract path, allowed edit paths, budget/span, and
  this rule: "Act as squad lead for `<slice>`. Use Orca orchestration for every
  helper (`ORCA skills get orchestration` first); do not edit outside your
  slice; report with `worker_done` and include child count and evidence." If
  nested coordination is unavailable on the host, fall back to a flat Run and
  say so.
- **Workers:** Think tier for research/investigation/planning/review/task
  breakdown, Build tier for coding/implementation/tests, Other tier for
  documentation/validation/data/chores. Each task gets a self-contained brief.

Plan the count so squads sum to at least 100 distinct useful dispatches, not
duplicate or no-op work. Record planned and actual counts per squad.

### Workspace isolation

- Read-only research, planning, review, and analysis workers: start with
  `--worktree current` and forbid repo edits except their own report file.
- Coding workers: give each an isolated workspace with
  `--worktree new-child --name <short-name>` so two coders never edit the same
  checkout. Partition files/slices explicitly. New worktrees are kept open by
  default; release settled ones when no one needs their chats (`worker-release`,
  following the teardown reference).
- Never let two workers edit the same files at once. On folder (non-Git)
  workspaces use `current` only with disjoint paths, and ask the user early if
  conflict risk remains.

### Shared ledger

Keep coordinator state in `.swarm/` in the coordinator workspace (do not commit
unless the user wants it):

- `plan.md` — goal, non-goals, waves, workstreams, interfaces, acceptance
  criteria.
- `decisions.md` — every human answer and default.
- `ledger.jsonl` — one row per task/worker: id, workstream, category, agent,
  model, brief path, status, dispatch id, report path, evidence, child count.
- `briefs/`, `reports/`, `receipts/` — per-task files.

Only the orchestrator and squad leads write to their own ledger scope; workers
write only their report. Every brief is self-contained: target, inputs, allowed
edit paths, constraints, deliverable, output/report path, verification
evidence, and what "done" means.

### Planning wave

Use Think-tier workers for the plan: inventory/architecture, risk and
constraints, test/verification plan, task breakdown, and a critique/review of
the breakdown. Consolidate their output into the goal DAG, then hold the
plan-checkpoint human-input batch (Phase 0 step 6) before the full fan-out.

## Phase 3 — Create the Run, tasks, and workers

Use `--environment local` on starts and on commands that create or list that
Run's tasks/workers; use `--on <server>` only when the user chose a paired
server. Omit `--environment` only when following the version-matched guide's
default rules.

```text
ORCA orchestration run-create --environment local --objective "<goal>" --json
ORCA orchestration task-create --environment local --run <run_id> --spec-file <brief_path> --task-title "<title>" --deps '["<dep_task_id>"]' --json
ORCA orchestration task-list --environment local --run <run_id> --ready --brief
```

Start a worker for a prepared task, or start a standalone worker directly with
its spec file:

```text
ORCA orchestration worker-start --environment local --task <task_id> --run <run_id> --worktree current --agent <agent> --model <model> --json
ORCA orchestration worker-start --environment local --spec-file <brief_path> --task-title "<title>" --worktree current --agent <agent> --model <model> --json
ORCA orchestration worker-start --environment local --spec-file <brief_path> --task-title "<title>" --worktree new-child --name <short-name> --agent <agent> --model <model> --json
```

Rules for launching:

- Write each brief to a file with the file tool, then pass `--spec-file`; never
  use heredocs or here-strings.
- Start groups of up to about 4 workers at once from one shell command, with
  separate receipt and error files and collected exit statuses (follow
  `references/parallel-start.md`). Start the rest as earlier workers settle.
- Read every receipt, including failures. If a receipt has `next`, follow it;
  if it has `failedStage`, follow the recovery reference. A missing/cut-off
  receipt is an unknown outcome: check
  `ORCA orchestration worker-list --environment local` before retrying, and
  never start that spec again blindly.
- Record each dispatch ID, agent, and model in the ledger immediately.
- After starting independent work, **end your turn**. Do not wait in a loop.

## Phase 4 — Coordinator loop

When Orca wakes you (if it names a `check` command, run that command first):

1. **Handle the whole batch.** Process every message before running the next
   check. Update the ledger.
2. **`worker_done`:** record outcome, evidence, and report path. A reported
   failure is never marked completed. Unblock dependent tasks when ready and
   after any quality gate you set.
3. **Worker questions:** answer from the plan and the user's early decisions,
   using `ORCA orchestration reply --id <message_id> --body "<answer>" --json`.
   If the answer needs the user, collect questions and ask them in one batch
   early; do not let workers wait in silence.
4. **Escalations and failures:** follow the version-matched recovery guide.
   Inspect `worker-show` and `worker-read`; do not retry a failed start until
   the cause changes. Stop automatic retries at the circuit breaker (three
   failed starts in one retry chain); never route around it.
5. **Steer and rework** through
   `ORCA orchestration send --to dispatch:<dispatch_id> --subject "<topic>" --body-file <file> --json`
   and inspect output with `ORCA orchestration worker-read --dispatch <dispatch_id>`.
   Never use `terminal send`/`terminal read` to message or read a supervised
   worker.
6. **Keep waves moving.** Use `task-list --ready` and start ready tasks in
   groups of up to 4; respect the agreed concurrency and budget caps. For
   squads, track each lead's reported child count and status.
7. **Decision gates** only for tasks that must block on a human decision; ask
   early for everything else.
8. **Milestones:** give the user short progress updates with counts
   (dispatched / completed / running / failed / blocked) and any decisions
   needed. Then continue or end your turn as the Orca guide requires.

## Phase 5 — Review, integration, verification

- Send every coding change to a Think-tier reviewer (prefer a different model
  from the author) against its brief, interface contract, and tests. Send
  defects back to a Build-tier worker; retest after fixes.
- Run the project's verification commands in workers and record exact commands
  and results. Summarize evidence; rerun checks yourself only for a gap or
  contradiction.
- Follow the human-approved merge/PR policy. Do not merge, push, delete
  branches, or close worktrees beyond that policy. Release settled workers and
  worktrees per `references/worker-teardown.md`; preserve reports and evidence.
- Check the 100+ target against the ledger before declaring completion.

## Phase 6 — Final report

Return one consolidated report, not raw worker dumps:

- Goal and outcome, against the agreed acceptance criteria.
- Workstreams/tasks: outcome, agent + model, evidence (commands, files,
  reports), open blockers.
- Counts: total workers dispatched (verify ≥ requested), active/completed/
  failed/retried, per-squad counts, model distribution.
- Changes and links (PRs, files, report paths, ledger path).
- Open decisions, residual risks, and anything not verified.

## Anti-patterns

- Using a generic subagent tool instead of Orca workers, or bypassing Orca.
- Hardcoding stale model IDs instead of resolving the live Orca catalog.
- Launching the 100+ swarm before asking anticipated human questions.
- Polling, watch scripts, or steering workers through their terminals.
- Two coders editing the same files or shared checkout concurrently.
- Marking failed or unverified work complete; blind retries after unknown
  outcomes; claiming a count or result without ledger/receipt evidence.
