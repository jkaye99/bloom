# Bloom

Bloom is an advanced, automated code review system designed to provide context-aware analysis of Git changes. Unlike traditional linters or basic LLM wrappers, Bloom utilizes a multi-stage "Scout-Scholar-Scribe" pipeline to understand the architectural impact of changes. By combining static analysis (dependency graphs and code skeletons) with large language models, Bloom identifies deep logic errors, architectural regressions, and security vulnerabilities that standard tools often miss.

# Table of Contents

- [Project Overview](#project-overview)
- [Architecture](#architecture)
- [Technology Stack](#technology-stack)
- [Code Structure](#code-structure)
- [Usage](#usage)
- [Deployment](#deployment)
- [Development Workflow](#development-workflow)
- [Contributing](#contributing)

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

# Review changes in the current branch compared to 'main'
bloom -m bloom.cli /path/to/repo --mode branch --base main

```

### Programmatic Usage

```python
from bloom.app import run_review_job
from bloom.outputs import print_summary

run = run_review_job(
    repo=".",
    mode="branch",
    model="gemini-3.1-pro-preview"
)

print_summary(run)
```

# Deployment

### CI/CD Integration
Bloom is designed to run within GitLab CI or GitHub Actions. In a production CI environment:
1.  The runner must have `git` installed and the `GOOGLE_API_KEY` configured in environment variables.
2.  Bloom is executed during the `test` or `review` stage.
3.  The resulting `review.md` is posted back to the Merge Request as a comment.

### Environment Variables
*   `GOOGLE_API_KEY`: Required for LLM access.
*   `BLOOM_MEM_PATH`: (Optional) Custom path for the architectural memory state.

# Development Workflow

1.  **Environment Setup**:
    ```bash
    python -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    ```
2.  **Testing**: Run the suite to ensure static analysis and git parsing remain intact.
3.  **Prompt Engineering**: When modifying prompts in `bloom/prompts/`, use the `debug_llm_out` flag to inspect the raw exchange between Bloom and the LLM.

# Contributing

We welcome contributions to Bloom, particularly in the following areas:
*   **LLM Providers**: Adding support for OpenAI or Anthropic via new `Reviewer` classes in `llm.py`.
*   **Scoring Heuristics**: Refining the `scoring.py` logic to better identify security-sensitive changes.

Please ensure that any PRs include updates to the relevant `models.py` if data structures are modified, and maintain the separation of concerns between the `analysis` and `review` modules.