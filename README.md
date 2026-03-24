# Bloom

In coffee brewing, the "bloom" is the initial step that saturates the grounds, releasing trapped gases and preparing the bed for a balanced, flavorful extraction. Similarly, **Bloom** is a first-pass, context-driven code review system designed to prepare developers and reviewers for more effective, high-quality code reviews.

Bloom is a modular, AI-driven code review pipeline designed to be used during active development. It provides developers with an informative look at their code, helping them make informed decisions about how their changes fit into the project as a whole. By integrating directly with Git, Bloom analyzes structural changes, dependency impacts, and semantic diffs to generate actionable insights. It employs a multi-stage AI orchestration strategy to ensure that reviews are not only accurate but also contextually grounded in the project's architectural history.

# Table of Contents

- [Design Philosophy](#design-philosophy)
- [Architecture](#architecture)
- [Technology Stack](#technology-stack)
- [Code Structure](#code-structure)
- [Usage](#usage)
- [Deployment](#deployment)
- [Development Workflow](#development-workflow)
- [Contributing](#contributing)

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

Bloom follows a pipeline-based architecture designed to transform raw Git diffs into structured, AI-generated review insights:

1.  **Git Integration Layer**: Handles repository discovery, branch detection, and the extraction of semantic changes from the working tree or commit history.
2.  **Analysis Engine**: Builds a dependency graph and generates "skeletons" of the code. It calculates structural risk scores and identifies semantic diffs (e.g., signature changes, decorator modifications) to prioritize review focus.
3.  **Review Packet**: A centralized data structure that encapsulates the state of the changes, dependency context, and structural analysis, serving as the input for the AI orchestration layer.
4.  **AI Orchestration Layer**: Implements a three-stage prompt strategy:
    *   **Scout**: Identifies high-impact areas and risks.
    *   **Scholar**: Performs deep analysis of prioritized files.
    *   **Scribe**: Synthesizes findings into a final, human-readable review.
5.  **Provider Abstraction Layer**: Decouples the pipeline from specific LLM backends (Gemini, Ollama, OpenAI), allowing for flexible model swapping.
6.  **Architectural Memory**: A persistent storage layer that tracks review history, enabling the system to learn from past architectural decisions and recurring patterns.

# Technology Stack

*   **Language**: Python 3.10+
*   **LLM Integration**: Abstracted provider layer supporting OpenAI-compatible APIs, Google Gemini, and local Ollama instances.
*   **Analysis**: Custom skeletonization and dependency graph generation for Python source code.
*   **Data Structures**: Pydantic-style models for consistent data serialization across the pipeline.
*   **Design Tradeoffs**: 
    *   *Skeletonization over full AST*: Prioritizes speed and token efficiency for LLM context windows while retaining sufficient semantic information.
    *   *Multi-stage Prompting*: Increases latency compared to a single-pass review but significantly improves reasoning depth and reduces hallucinations.

# Code Structure

*   `bloom/analysis/`: Core logic for dependency graphing, semantic diffing, and file skeletonization.
*   `bloom/git_tools/`: Git-specific utilities for change collection and ref management.
*   `bloom/prompts/`: Prompt templates and serialization logic for the Scout, Scholar, and Scribe stages.
*   `bloom/providers/`: Implementation of LLM provider interfaces and error handling.
*   `bloom/models.py`: Centralized definitions for `ReviewPacket`, `ReviewResult`, and related data structures.
*   `bloom/memory.py`: Logic for managing persistent architectural state.
*   `bloom/app.py`: Entry point for the review pipeline execution.

# Usage

Bloom is invoked via the CLI. To run a review on the current branch against `main`:

```bash
# Basic usage
bloom --base main --mode branch

# Using a specific model configuration
bloom --base main --mode unstaged --scout-model gpt-4o --scribe-model gemini-1.5-flash
```

# Deployment

Bloom is designed as a CLI tool. In production environments (e.g., CI/CD pipelines), it is typically installed via `pip` and executed within the runner environment. Ensure the following environment variables are configured:

*   `OPENAI_API_KEY` / `GEMINI_API_KEY`: Required for respective cloud providers.
*   `OLLAMA_BASE_URL`: Required if using local models.

# Development Workflow

1.  **Environment Setup**: Use `venv` or `poetry` to manage dependencies.
2.  **Testing**: The project uses `pytest`. Run the full suite with:
    ```bash
    pytest tests/
    ```
3.  **Adding Providers**: Implement the `ReviewerProvider` abstract base class in `bloom/providers/base.py` and register the new provider in `bloom/providers/factory.py`.
4.  **Prompt Engineering**: Modify templates in `bloom/prompts/` and verify changes using the corresponding tests in `tests/test_prompt_*.py`.

# Contributing

Contributions are welcome! Please focus on the following areas:
*   **Language Support**: Extending the `skeletonize` logic to support languages beyond Python.
*   **Provider Integration**: Adding support for new LLM backends.
*   **Analysis Accuracy**: Improving the dependency graph heuristics or risk scoring algorithms.

Please ensure all new features include unit tests and that existing tests pass before submitting a Pull Request.