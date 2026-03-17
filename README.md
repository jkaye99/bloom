# Bloom

In coffee brewing, the "bloom" is the initial step that prepares the grounds for extraction ensuring a more balanced, flavorful cup. Similarly, Bloom is an AI-driven code review tool designed to prepare developers and reviewers for more effective, high-quality code reviews.

Bloom is a first-pass, context-driven code review system. It is designed to be used during the active development process to help users make informed decisions about how their changes fit into the project as a whole. By providing an informative look at code changes through structural and semantic analysis, Bloom helps developers identify potential issues and architectural impacts early, leading to more confident and informed decision-making before code is ever merged.

The system leverages Large Language Models (LLMs) to automate and enhance the review process. It integrates directly with Git repositories to detect code changes, performs structural and semantic analysis, and orchestrates multiple LLM-based "reviewers" to generate comprehensive insights and findings. The system is built as a modular pipeline, allowing for flexible integration with various LLM providers and extensible review workflows.

# Table of Contents

*   [Project Overview](#bloom)
*   [Design Philosophy](#design-philosophy)
*   [Architecture](#architecture)
*   [Technology Stack](#technology-stack)
*   [Code Structure](#code-structure)
*   [Usage](#usage)
*   [Deployment](#deployment)
*   [Development Workflow](#development-workflow)
*   [Contributing](#contributing)

# Design Philosophy

`bloom` stands apart from conventional automated code review tools by moving beyond superficial checks to offer a deeply contextual and architecturally aware analysis of proposed changes. While many tools focus on linting, static analysis, or applying LLMs directly to raw diffs, `bloom` is engineered to provide the LLM with a comprehensive understanding of the codebase's structure and semantics *before* generating feedback.

At its core, `bloom`'s unique approach is built on two pillars:

### Context-Rich Architectural Understanding
Unlike tools that treat code changes in isolation, `bloom`'s **Analysis Engine** (`analysis/`) meticulously constructs a robust architectural image of the codebase. This involves:
*   **Structural and Semantic Analysis**: Deconstructing code into its fundamental components and understanding the meaning behind modifications, not just the lines changed.
*   **Dependency Graph Construction**: Mapping out file relationships and interdependencies across the entire project, revealing potential ripple effects of a change.
*   **Risk and Focus Scoring**: Intelligently identifying areas of high impact or complexity, guiding the LLM's attention to critical sections.

This rich context, encapsulated in a `ReviewPacket`, is then presented to the LLMs. This pre-processing is crucial; it transforms the LLM from a mere pattern-matcher on text into a more informed "architect" capable of reasoning about how proposed changes integrate with, or deviate from, the existing system design. The `memory.py` component further enhances this by providing historical context, allowing `bloom` to evolve its understanding of the codebase over time and inform future analyses with past insights.

### Multi-Stage, Intelligent LLM Orchestration
`bloom` employs a sophisticated, multi-stage LLM pipeline, rather than a single, monolithic LLM call. This pipeline consists of specialized "reviewers"—Scout, Scholar, and Scribe—each with a distinct role:
1.  **Scout**: Prioritizes and identifies the most critical areas within the `ReviewPacket` that warrant deeper investigation.
2.  **Scholar**: Dives into these prioritized areas, generating detailed observations, potential issues, and suggestions.
3.  **Scribe**: Synthesizes all findings into a concise, actionable review summary, providing a holistic perspective.

This orchestrated approach ensures that the LLM's capabilities are leveraged efficiently and effectively, producing focused, detailed, and ultimately more valuable feedback.

### Unique Benefits
The combination of deep architectural understanding and intelligent LLM orchestration provides several distinct advantages:
*   **Higher Quality, More Relevant Feedback**: By grounding LLMs in the codebase's actual structure and dependencies, `bloom` generates reviews that are less prone to hallucination and more pertinent to the project's specific context.
*   **Proactive Architectural Guidance**: It helps developers understand the broader implications of their changes, identifying potential architectural regressions or improvements early in the development cycle.
*   **Enhanced Developer Productivity**: Developers receive actionable insights that help them self-correct and refine their code before it ever reaches a human reviewer, streamlining the PR process and reducing review cycles.
*   **Improved Codebase Health**: By consistently providing context-aware feedback, `bloom` encourages adherence to best practices and architectural principles, contributing to a healthier, more maintainable codebase over time.
# Architecture

Bloom operates as a sophisticated data pipeline that transforms raw Git diffs into high-level architectural insights. The system is divided into four primary phases:

1.  **Extraction & Enrichment**: The `git_tools` component extracts changes from the repository. The **Static Analysis Engine** then enriches this data by generating code skeletons (summarized versions of files) and building a dependency graph to understand how changed files affect the broader system.
2.  **Context Encapsulation**: All enriched data—including semantic diffs, neighbor context, and risk scores—is bundled into a `ReviewPacket`. This packet serves as the single source of truth for the LLM pipeline.
3.  **AI Orchestration Pipeline**: Bloom employs a three-tiered prompting strategy:
    *   **Scout**: Prioritizes which files require the most attention based on risk and impact.
    *   **Scholar**: Performs deep-dive technical analysis on high-priority changes.
    *   **Scribe**: Synthesizes findings into a cohesive, human-readable report.
4.  **Memory & Persistence**: The **Memory Management** system tracks architectural decisions and previous review outcomes, ensuring that the AI maintains context across multiple PRs or commits.

# Technology Stack

*   **Language**: Python 3.10+
*   **LLM Provider**: Google Gemini via the `GeminiReviewer` interface.
*   **Static Analysis**: Custom AST-based skeleton generation and dependency mapping.
*   **Version Control Integration**: Native Git CLI integration for robust diff and ref handling.
*   **Data Modeling**: Pydantic-style patterns for `ReviewPacket` and `ReviewResult` to ensure type safety across the pipeline.

### Design Tradeoffs
*   **Multi-Stage vs. Single-Shot**: Bloom uses a multi-stage pipeline. While this increases latency and API costs compared to a single prompt, it significantly reduces "hallucinations" and ensures the model focuses on high-risk architectural changes rather than trivial syntax.
*   **Skeletonization**: Instead of sending full source files (which exhausts context windows), Bloom sends "skeletons" (function signatures and class definitions), allowing the model to see the "shape" of the entire project.

# Code Structure

The codebase is organized into modular components reflecting the pipeline stages:

*   **`bloom/analysis/`**: The core engine for understanding code.
    *   `skeletons.py`: Generates structural summaries of source files.
    *   `graph_context.py`: Builds dependency graphs and identifies "neighbor" files.
    *   `scoring.py`: Calculates risk scores to guide the Scout's prioritization.
    *   `semantic_diff.py`: Analyzes the intent behind changes rather than just line additions/deletions.
*   **`bloom/git_tools/`**: Low-level utilities for interacting with Git, parsing refs, and hydrating file changes.
*   **`bloom/prompts/`**: Contains the specialized logic for the three-tier LLM strategy (`scout.py`, `scholar.py`, `scribe.py`).
*   **`bloom/models.py`**: Defines the data structures (e.g., `ReviewPacket`, `ReviewFinding`) that flow through the system.
*   **`bloom/review.py`**: The orchestrator that manages the execution flow between the LLM and the data packets.
*   **`bloom/app.py` & `bloom/cli.py`**: The entry points for the application.

# Usage

Bloom is primarily used as a CLI tool. It can analyze staged changes, specific branches, or the entire diff between the current state and a base branch.

### Basic Commands

```bash
# Review currently staged changes
python -m bloom.cli /path/to/repo --base main --mode staged

# Review committed changes in the current branch compared to 'main'
bloom -m bloom.cli /path/to/repo --mode branch --base main

# Review unstaged changes, rename output
python -m bloom.cli . --mode unstaged --base main --json-out output.json

```

### Programmatic Usage

```python
from bloom.app import run_review_job
from bloom.outputs import print_summary

run = run_review_job(
    repo=".",
    mode="branch",
    model="gemini-3.1-flash-lite-preview"
)

print_summary(run)
```

# Deployment

### CI/CD Integration
Bloom is designed to run within GitLab CI or GitHub Actions. In a production CI environment:
1.  The runner must have `git` installed and the `GEMINI_API_KEY` configured in environment variables.
2.  Bloom is executed during the `test` or `review` stage.
3.  The resulting `review.md` is posted back to the Merge Request as a comment.

### Environment Variables
*   `GEMINI_API_KEY`: Required for LLM access.
*   `BLOOM_MEM_PATH`: (Optional) Custom path for the architectural memory state.

# Development Workflow

1.  **Environment Setup**:
    ```bash
    python -m venv venv
    source venv/bin/activate
    pip install -e .
    pip install lorekeeper --extra-url-index gitlab
    ```
    For lorekeeper, build wheel manually or install from gitlab

2.  **Testing**: Run the suite to ensure static analysis and git parsing remain intact.
3.  **Prompt Engineering**: When modifying prompts in `bloom/prompts/`, use the `debug_llm_out` flag to inspect the raw exchange between Bloom and the LLM.

# Contributing

We welcome contributions to Bloom, particularly in the following areas:
*   **LLM Providers**: Adding support for OpenAI or Anthropic via new `Reviewer` classes in `llm.py`.
*   **Scoring Heuristics**: Refining the `scoring.py` logic to better identify security-sensitive changes.

Please ensure that any PRs include updates to the relevant `models.py` if data structures are modified, and maintain the separation of concerns between the `analysis` and `review` modules.