# Contributing to Bloom

Thanks for contributing to Bloom.

Bloom is an architecture-aware code review system. It combines deterministic repository analysis, Git-aware change collection, and a staged LLM pipeline to produce grounded review output.

This guide reflects the current Bloom architecture.

## What Bloom does

Bloom:

- collects Git changes from a repository
- enriches them with structural and architectural context
- builds a `ReviewPacket`
- runs a three-stage LLM pipeline:
  - **Scout**: triage
  - **Scholar**: deep reasoning
  - **Scribe**: final review synthesis
- writes review artifacts
- updates lightweight architectural memory

Bloom relies on **Lorekeeper** for structural repository analysis. Bloom owns orchestration, scoring, prompt construction, and review reporting.

## Project principles

Optimize for these goals:

- **Grounding over cleverness** — deterministic analysis should do as much work as possible before any model call.
- **Clear boundaries** — Bloom owns orchestration and review logic; Lorekeeper owns repository analysis.
- **Stable packet shapes** — prompt quality depends on packet structure.
- **Small, reviewable changes** — prefer focused PRs over broad rewrites.
- **Explicit confidence signals** — degraded context should be surfaced, not hidden.

## Current architecture

```text
bloom/cli.py
  -> bloom/app.py
    -> bloom/git_tools/*
    -> bloom/analysis/*
      -> bloom/analysis/packet_builder.py
        -> bloom/review.py
          -> bloom/prompts/*
          -> bloom/providers/*
          -> bloom/outputs.py
          -> bloom/memory.py
```

### Key modules

#### `bloom/app.py`
Top-level orchestration for a review run.

Responsibilities:
- discover repo and branch
- determine base ref / merge base
- collect changed files
- build repo-aware Lorekeeper analysis config
- build the review packet
- run the Scout / Scholar / Scribe pipeline
- update memory

#### `bloom/cli.py`
Command-line entry point.

#### `bloom/analysis/lorekeeper_adapter.py`
Bloom’s boundary with Lorekeeper.

Responsibilities:
- build optional repo-aware `PyAnalysisConfig`
- call Lorekeeper file listing / graph APIs
- normalize gather results into Bloom-owned typed objects

This is the preferred place to absorb Lorekeeper integration changes.

#### `bloom/analysis/packet_builder.py`
Builds the `ReviewPacket` and is the center of Bloom’s non-LLM reasoning.

#### `bloom/analysis/semantic_diff.py`
Computes before/after structural diffs using Lorekeeper metadata.

#### `bloom/prompts/*`
Prompt builders, schemas, and serializer helpers for Scout, Scholar, and Scribe.

#### `bloom/providers/*`
LLM provider abstraction layer.

#### `bloom/memory.py`
Maintains lightweight architectural memory across runs.

## Development setup

Bloom requires Python 3.11+.

### 1. Create and activate a virtual environment

```bash
python -m venv .venv
source .venv/bin/activate
```

### 2. Install Bloom in editable mode

```bash
pip install -e "[.dev]"
```

### 3. Install Lorekeeper

Bloom expects the `lorekeeper` Python package to be available in the same environment.

### 4. Configure provider credentials as needed

Examples:
- `GEMINI_API_KEY`
- `OPENAI_API_KEY`
- `OLLAMA_BASE_URL`

## Common commands

### Run the full test suite

```bash
pytest
```

### Run a focused test file

```bash
pytest tests/test_analysis_packet_builder.py
```

### Smoke test Bloom against itself

```bash
bloom --repo . --base main --mode all
```

### Use one model for all stages

```bash
bloom --repo . --base main --mode all --llm gemini:gemini-3.1-flash-lite-preview
```

### Disable repo-aware analysis config

```bash
bloom --repo . --base main --mode all --no-repo-aware-analysis-config
```

## Output artifacts

A normal run produces:

- `review.json` — structured final review output
- `review.md` — human-readable markdown review
- `review_packet.json` — enriched analysis packet
- `review_llm_debug.json` — Scout and Scholar intermediate outputs

When debugging behavior, inspect files in this order:

1. `review_packet.json`
2. `review_llm_debug.json`
3. `review.json`

If the packet is wrong, fix analysis or serialization before changing prompts.

## Where changes usually belong

Use this rule of thumb:

- **Lorekeeper** answers: “What is in this repository structurally?”
- **Bloom analysis** answers: “What changed, what matters, and what context should the model see?”
- **Bloom prompts** answer: “How should the model reason over that context?”
- **Providers** answer: “How do we talk to a specific model backend reliably?”

If your change crosses multiple layers, split it if possible.

## What to test when you change something

### If you change `bloom/analysis/*`

```bash
pytest tests/test_analysis_*.py
```

If `packet_builder.py`, `semantic_diff.py`, or `lorekeeper_adapter.py` changed, also run a smoke test.

### If you change `bloom/prompts/*`

```bash
pytest tests/test_prompt_*.py
```

Prompt changes should preserve or intentionally evolve the schema contract.

### If you change `bloom/providers/*`
Run the relevant provider tests.

### If you change `bloom/app.py` or `bloom/cli.py`

```bash
pytest tests/test_app.py tests/test_cli_*.py
```

## Guidance for common change types

### Packet-building changes

Be careful. `ReviewPacket` is the core contract between deterministic analysis and the LLM pipeline.

Good changes:
- improving normalization
- surfacing clearer analysis notes
- reducing noisy context
- making fallback behavior more explicit
- improving architectural neighbor selection

Risky changes:
- changing field names or semantics without prompt/test updates
- expanding “compact” context too much
- hiding degraded analysis instead of surfacing it

### Lorekeeper integration changes

Keep Bloom’s dependency on Lorekeeper behind `bloom/analysis/lorekeeper_adapter.py` whenever possible.

Preferred pattern:
- adapter calls Lorekeeper
- adapter normalizes results into Bloom-owned shapes
- packet builder consumes Bloom-owned shapes

### Semantic diff changes

Prefer specific, grounded structural signals over broad guesses.

If you add a new semantic change category:
- add focused unit tests
- confirm it appears sensibly in packet output
- consider whether scoring or prompt wording should change too

### Prompt changes

Prompts are contracts, not just text.

When editing prompt builders or prompt specs:
- keep schemas explicit
- keep instructions aligned with available packet evidence
- avoid telling the model to infer things the packet cannot support
- use `analysis_mode` and notes rather than hiding degraded context

## Repo-aware analysis config

Bloom now builds a conservative repo-aware Lorekeeper config by default.

Today that config excludes common noisy roots such as:
- `node_modules`
- `dist`
- `build`
- `target`
- `.venv`
- vendor-like directories

This is meant to improve practical analysis quality without changing changed-file gathering itself.

## Coding style expectations

- Prefer explicit, readable Python over clever one-liners.
- Keep module responsibilities clear.
- Add type hints for new public or cross-module helpers.
- Favor deterministic helpers over hidden behavior.
- When a boundary is important, make it explicit in code structure.

## Suggested PR sizes

Preferred:
- one focused behavioral change
- plus its tests
- plus any necessary prompt/serializer updates

Avoid changing analysis, prompts, providers, and CLI all at once unless the change truly requires it.

## Before opening a PR

- [ ] Tests added or updated
- [ ] Relevant focused tests run
- [ ] Full test suite passes
- [ ] Smoke test run if behavior changed materially
- [ ] `review_packet.json` inspected for packet-shape changes
- [ ] Prompt tests updated if payload contract changed
- [ ] Provider tests updated if backend behavior changed

Thanks for helping improve Bloom.
