# ARCHITECTURE

## Overview

Bloom is a context‑enriched automated code review system.

It analyzes Git changes, enriches them with structural and architectural information, and then runs a staged LLM review pipeline to produce a structured review report.

Bloom is intentionally **not** a simple “send diff to model” tool. Its strength comes from deterministic analysis performed before any model reasoning.

The system is composed of two major layers:

- **Lorekeeper** — a Rust code‑intelligence engine exposed to Python via PyO3
- **Bloom** — a Python orchestration and review pipeline built on top of Lorekeeper

A useful mental model:

> Lorekeeper understands the codebase.  
> Git defines what changed.  
> Bloom combines those signals.  
> The LLM turns enriched context into review output.

---

## System Goals

Bloom is designed to:

- Provide architecture‑aware automated review
- Prioritize risky or high‑impact changes
- Reduce LLM token usage through structured context compression
- Preserve review memory across runs
- Remain modular and extensible

Lorekeeper is designed to:

- Provide fast, reusable structural analysis of codebases
- Support multiple tools beyond Bloom
- Remain independent from AI or review‑specific logic

---

## High‑Level Flow

A typical review run proceeds as follows:

1. CLI parses user inputs
2. Repository and review mode are resolved
3. Changed files and patches are collected from Git
4. Lorekeeper analyzes file structure and architecture
5. Bloom computes risk and review‑focus heuristics
6. A `ReviewPacket` is constructed
7. LLM pipeline runs in three passes:
   - Scout (triage)
   - Scholar (deep reasoning)
   - Scribe (final synthesis)
8. Outputs are written
9. Persistent review memory is updated

Execution path:

```
cli.py
  → app.py
    → git_tools/*
    → analysis/*
      → packet_builder.py
        → review.py
          → outputs.py
          → memory.py
```

---

## Architecture Layers

### Lorekeeper (Code Intelligence Engine)

Lorekeeper provides structural understanding of the repository.

Key capabilities:

- Skeletonization of source files
- Project file discovery
- Import extraction and dependency resolution
- Directed dependency graph construction
- Strongly connected component detection and ranking
- Context gathering (compact and full)
- Incremental hashing support

Lorekeeper answers questions such as:

- What structural constructs exist in this file?
- Which files depend on which other files?
- Which files or components are architecturally central?
- What minimal context should be passed to an LLM?

Lorekeeper intentionally **does not**:

- Perform Git diff analysis
- Run LLMs
- Compute review risk
- Generate review reports

It is a reusable analysis substrate.

### Bloom (Review Orchestrator)

Bloom builds on Lorekeeper to perform review‑specific reasoning.

Key capabilities:

- Git change extraction
- Semantic before/after comparison
- Risk and triage scoring
- Architectural neighbor selection
- Multi‑stage LLM orchestration
- Persistent review memory
- Report generation

Bloom answers questions such as:

- What changed?
- Which changes matter most?
- What surrounding context is relevant?
- What should a human reviewer pay attention to?

---

## Core Data Models

Bloom uses structured intermediate models to stabilize pipeline stages.

### ChangedFile
Represents a raw change entry collected from Git.

Includes:

- path
- change origin (committed / staged / unstaged)
- patch text
- rename information

### SemanticChange
Represents meaningful structural events:

- item added
- item removed
- signature changed
- file deleted
- path changed

### FileImpact
An enriched view of a changed file.

Includes:

- dependencies and dependents
- architectural component info
- skeleton summaries
- semantic change signals
- risk score and flags
- review‑focus score
- notes

### NeighborContext
Represents unchanged files included for architectural context.

Neighbors typically come from:

- dependency relationships
- reverse dependencies
- same strongly connected component

### ReviewPacket
The central context bundle handed to the LLM pipeline.

Everything before packet construction builds context. Everything after consumes context.

### ScoutResult / ScholarResult / ReviewResult
Represent outputs of the three LLM stages.

---

## Lorekeeper Integration Points

Bloom relies on Lorekeeper in three primary ways.

### 1. Skeletonization

Used to understand structural shape of files.

Enables:

- semantic diffing
- compact context generation
- architecture‑aware summaries

### 2. Dependency Graph

Used to determine architectural relationships.

Enables:

- blast‑radius reasoning
- centrality heuristics
- neighbor selection

### 3. Component Ranking

Used to identify cyclic subsystems and architecturally significant clusters.

Enables:

- risk estimation
- review prioritization

---

## Analysis Pipeline

### Skeleton Analysis

Bloom wraps Lorekeeper skeletonization to safely handle unsupported or malformed files.

### Semantic Diff

Before/after skeletons are compared to detect structural change events.

This enables architecture‑level reasoning rather than line‑level reasoning.

### Graph Context

Dependency graph information is used to:

- find related files
- score architectural centrality
- identify cyclic subsystems

### Risk and Focus Scoring

Heuristics consider:

- dependency relationships
- component size and score
- cyclic membership
- semantic change signals
- patch size
- naming hints (config, runtime, entrypoint)

These deterministic signals guide LLM attention.

### Packet Construction

The packet builder:

- constructs `FileImpact` objects
- selects high‑value neighbors
- compresses context into bounded form
- generates a packet summary

This is the primary convergence point of analysis.

---

## LLM Review Pipeline

Bloom uses a staged pipeline instead of a single prompt.

### Scout

Token‑efficient triage stage.

Uses compact structural context to select priority files.

### Scholar

Performs deeper reasoning on prioritized files.

Consumes full structural context and neighbor information.

### Scribe

Synthesizes final human‑readable review.

Outputs structured findings and summary.

Pipeline safeguards include:

- JSON output enforcement
- priority validation against packet contents
- fallback prioritization logic

---

## Persistent Memory

Bloom stores run history in `.bloom/state.json`.

Tracks:

- run count
- recurring risky files
- recurring finding titles
- recent architectural notes

Memory is summarized before being passed into prompts to control token usage.

---

## Output Artifacts

Typical outputs include:

- `review_packet.json`
- `review.json`
- `review.md`
- `review_llm_debug.json`

CLI also prints a concise execution summary.

---

## Contributor Guidance

Recommended reading order:

1. `bloom/models.py`
2. `bloom/app.py`
3. `bloom/git_tools/*`
4. `bloom/analysis/packet_builder.py`
5. `bloom/analysis/*`
6. `bloom/review.py`
7. `bloom/prompts/*`
8. `bloom/memory.py`
9. `bloom/outputs.py`
10. Lorekeeper bindings and `lorekeeper_core`

If learning the system quickly:

- Start with `app.py` for execution flow
- Then study `packet_builder.py` for core context construction

---

## Architectural Boundary

A key maintenance principle:

- Changes related to **code understanding** belong in Lorekeeper
- Changes related to **review orchestration or reporting** belong in Bloom

Maintaining this separation keeps the system modular and extensible.

---

## Summary

Bloom is a staged, architecture‑aware automated review system built on a reusable Rust analysis engine.

The layered design allows:

- deterministic context building
- efficient token usage
- scalable reasoning
- long‑term review learning

Understanding this pipeline is the key to contributing effectively.


---

# CONTRIBUTING

## Philosophy

Bloom is designed as a layered system.

- **Lorekeeper = code intelligence**
- **Bloom = review intelligence**

When contributing, always ask:

> Am I improving how the system understands code?
> → This likely belongs in Lorekeeper.

> Am I improving how the system reviews or reports on changes?
> → This likely belongs in Bloom.

Maintaining this boundary is critical for long‑term maintainability.

---

## Safe Contribution Workflow

1. Understand the execution flow (`app.py` → `packet_builder.py` → `review.py`).
2. Identify the stage your change affects.
3. Add or update tests before making behavioral changes.
4. Prefer small, incremental refactors over large rewrites.
5. Preserve public data model shapes unless intentionally versioning them.
6. Run the full review pipeline locally before submitting changes.

---

## Coding Guidelines

### Python (Bloom)

- Prefer explicit data models (`dataclass`) over nested dicts
- Keep CLI concerns separate from application logic
- Keep deterministic analysis separate from LLM interaction
- Avoid adding new LLM calls unless justified by architecture
- Prefer readability over cleverness

### Rust (Lorekeeper)

- Keep APIs language‑agnostic and AI‑agnostic
- Preserve performance characteristics (parallel parsing, low allocations)
- Avoid leaking review‑specific logic into core analysis

---

## Adding New Features

### Adding a new heuristic

Typical location:

- `analysis/scoring.py`
- `analysis/packet_builder.py`

Checklist:

- Does it use deterministic signals?
- Does it improve prioritization quality?
- Does it keep packet size bounded?

### Adding new context to prompts

Typical location:

- `prompts/*`

Checklist:

- Is this context already derivable earlier?
- Does it increase token usage significantly?
- Can it be expressed in compact form?

### Adding new structural analysis

Typical location:

- Lorekeeper core

Checklist:

- Is this reusable beyond Bloom?
- Does it improve architecture awareness?
- Can it be computed efficiently?

---

## Running the Project Locally

Typical workflow:

```
python -m bloom.cli --repo /path/to/repo --mode branch
```

Artifacts will be written to `.bloom/` unless overridden.

---

# PIPELINE DIAGRAM

## High‑Level Architecture

```
        ┌──────────────┐
        │     Git      │
        └──────┬───────┘
               │ changed files + patches
               ▼
        ┌──────────────┐
        │    Bloom     │
        │  Git Tools   │
        └──────┬───────┘
               │ ChangedFile
               ▼
        ┌──────────────┐
        │  Lorekeeper  │
        │  Skeleton +  │
        │  Dependency  │
        │    Graph     │
        └──────┬───────┘
               │ structural + architectural facts
               ▼
        ┌──────────────┐
        │   Scoring    │
        │  + Semantic  │
        │     Diff     │
        └──────┬───────┘
               │ FileImpact
               ▼
        ┌──────────────┐
        │ ReviewPacket │
        └──────┬───────┘
               │
      ┌────────┴────────┐
      ▼                 ▼
  ┌─────────┐     ┌─────────┐
  │  Scout  │ →   │ Scholar │
  └────┬────┘     └────┬────┘
       │ priorities        │ notes
       └──────────┬────────┘
                  ▼
              ┌─────────┐
              │ Scribe  │
              └────┬────┘
                   │
                   ▼
             Review Report
                   │
                   ▼
                Memory
```

---

# FIRST CONTRIBUTION GUIDE

## Good First Issues

### 1. Improve type safety

Examples:

- Replace stringly‑typed domains with `Literal` or `Enum`
- Add missing type hints
- Convert tuple returns into dataclasses

Why this is good:

- Low risk
- Improves maintainability
- Helps new contributors learn the codebase

### 2. Improve scoring heuristics

Examples:

- Better patch size normalization
- Language‑aware risk signals
- Component weighting refinements

Why this is good:

- Self‑contained
- Easy to test
- High impact on review quality

### 3. Improve packet summarization

Examples:

- Better summary phrasing
- Highlighting architectural hotspots
- More useful neighbor explanations

### 4. Lorekeeper enhancements

Examples:

- Support additional languages in skeletonizer
- Improve import resolution edge cases
- Improve component ranking metrics

Why this is good:

- Improves the entire ecosystem
- Deepens architecture understanding

### 5. CLI usability improvements

Examples:

- Better error messages
- Progress indicators
- Output formatting options

---

## First PR Checklist

- Can you explain which pipeline stage your change affects?
- Did you run Bloom on a real repository?
- Did packet size increase significantly?
- Did prioritization behavior change intentionally?
- Does the change belong in Bloom or Lorekeeper?

If you can answer these clearly, you are ready to contribute.

---

## Final Advice

The most important thing to understand when contributing:

Bloom is a **context‑engineering system**.

Most improvements come not from changing the LLM prompts, but from:

- improving structural understanding
- improving architectural reasoning
- improving prioritization signals
- improving context compression

If you focus contributions there, you will have the largest impact.
