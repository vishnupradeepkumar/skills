# skills

Personal agent skills by [@vishnupradeepkumar](https://github.com/vishnupradeepkumar).

| Skill | What it does |
| --- | --- |
| [disk-cleanup](disk-cleanup/SKILL.md) | Audit macOS disk usage with `dust` and `kondo`, group reclaimable space into risk tiers, persist browser caches and active runtimes, and require explicit confirmation before deleting anything. |
| [swarm-orch](swarm-orch/SKILL.md) | Orchestrate a 100+ worker Orca swarm: role-based model routing, live model discovery from Orca, early human-input gates, supervised task DAGs, review gates, and evidence-based reporting. |
| [video-explainer](video-explainer/SKILL.md) | Create broadcast-grade explainer and product launch videos (1080p/4K MP4 with natural English VO, captions, isometric 2.5D/3D & Emil Kowalski UI motion, composable capture primitives, multi-model parallel execution, and 3-reviewer release gates). |

## Install

Install with the `skills` CLI:

```sh
npx skills@latest add vishnupradeepkumar/skills
```

Pick `swarm-orch` and the agents to install it to when prompted.

To install non-interactively into `~/.agents/skills`, the shared folder Orca
discovers:

```sh
npx skills@latest add vishnupradeepkumar/skills --skill swarm-orch --agent universal --global --yes
```

To install into the current project (`./.agents/skills`):

```sh
npx skills@latest add vishnupradeepkumar/skills --skill swarm-orch --agent universal --yes
```

To install to specific agents instead of the shared folder:

```sh
npx skills@latest add vishnupradeepkumar/skills --skill swarm-orch --agent claude-code,codex,antigravity --global --yes
```

Omit `--agent universal` to use the CLI's detected agents. Add `--copy` to copy
files instead of symlinking, or `--no-lockfile` to skip writing a skills lockfile.

### Windows (PowerShell or Command Prompt)

1. Install Node.js LTS from <https://nodejs.org> if `node` and `npx` are not
   already available (`node -v`, `npx -v`).
2. Install the skill in PowerShell or Command Prompt:

   ```powershell
   npx skills@latest add vishnupradeepkumar/skills --skill swarm-orch --agent universal --global --yes
   ```

   This installs to `%USERPROFILE%\.agents\skills\swarm-orch`, the shared skills
   folder Orca reads. For an interactive install (choose the skill and agents),
   run:

   ```powershell
   npx skills@latest add vishnupradeepkumar/skills
   ```

3. Confirm Orca discovers it in PowerShell:

   ```powershell
   orca skills installed | Select-String swarm-orch
   ```

   In Command Prompt, use:

   ```cmd
   orca skills installed | findstr swarm-orch
   ```

Notes for Windows:

- If PowerShell blocks `npx` with a script execution error (`npx.ps1` is not
  allowed by the execution policy), run `npx.cmd skills@latest add ...` instead,
  or run the command from Command Prompt.
- In WSL, run the normal command inside the WSL shell where Orca's CLI and
  skills folder live.

### Verify installation

Confirm Orca discovers it:

```sh
orca skills installed | grep swarm-orch
```

If it does not appear, restart or refresh Orca's skill discovery.

## Use

Invoke the skill with a goal:

```text
/swarm-orch revamp knowledge-graph with a swarm of 100+ subagents
```

Or generate an injectable prompt without installing:

```sh
npx skills@latest use vishnupradeepkumar/skills --skill swarm-orch
```

Or inject the kickoff prompt with the skill loaded:

```text
Use the swarm-orch skill.

We need to revamp knowledge-graph using swarm of 100+ subagents and you're the orchestrator of the swarm

- Research, investigation, planning, review, task breakdown: gemini neon, codex gpt, codex gpt sol and claude opus
- Coding: deepseek flash, gemini hydrogen, codex gpt terra, claude sonnet
- other task: gemini hydrogen, deepseek flash, sonnet

(get the model list from orca)

if any human input anticipated ask it early. For creating agents we can use orca.
```

The skill tells the orchestrator to:

- Resolve the model list from the local Orca runtime with `orca agent installed`
  and `orca agent models --agent <id>` before assigning any models.
- Map the names above to the live catalog (for example, `gemini neon` →
  `antigravity` / `gemini-4-neon`, `codex gpt sol` → `codex` / latest Sol model,
  `claude opus` → `claude` / latest Opus model, `deepseek flash` → `dsh` /
  latest Flash model).
- Ask all anticipated human questions in one batch, with recommended defaults,
  before launching the swarm.
- Create every agent with Orca (`orca orchestration ...`) and run the 100+ tasks
  as supervised waves or squads with isolated workspaces where needed.

## Requirements

- Orca desktop app running and reachable (`orca status --json`).
- Orca CLI (`orca`; `orca skills get orchestration` must be available).
- The Orca agents and provider accounts used by the routing tiers must be
  installed and signed in on the host. The skill reports signed-out or missing
  providers during preflight instead of silently substituting them.

Model IDs change with Orca releases. The skill resolves them at runtime, and its
snapshot table (Orca 1.4.308, 2026-12-14) is only a naming hint.

## Layout

```text
.
├── README.md
├── disk-cleanup/
│   ├── SKILL.md
│   └── scripts/
│       └── audit.sh
├── swarm-orch/
│   └── SKILL.md
└── video-explainer/
    ├── SKILL.md
    ├── primitives/
    ├── references/
    └── scripts/
```
