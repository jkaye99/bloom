# PR Review

**Overall risk:** medium

## Summary

The codebase is undergoing a significant architectural shift from a hardcoded Gemini provider to a decoupled, factory-based provider pattern. This includes the introduction of structured error handling, new JSON parsing utilities, and updated orchestration signatures.

## Findings

### Medium

#### `bloom/app.py` — API signature change in run_review_job

**Category:** architecture

**Evidence:** Signature changed from run_review_job(..., model: str = 'gemini-3.1-pro-preview', ...) to run_review_job(..., provider: str = 'gemini', model: str = 'gemini-3.1-flash-lite-preview', ...).

**Why it matters:** Changing the function signature risks breaking existing CLI entry points and external callers that rely on the previous argument structure.

**Suggestion:** Verify that all callers, specifically in bloom/cli.py, have been updated to support the new provider/model parameter split.

**Confidence:** high

#### `bloom/providers/json_utils.py` — Manual JSON parsing complexity

**Category:** correctness

**Evidence:** New module introduces manual extraction logic (extract_balanced_json_object) rather than using a standardized parser.

**Why it matters:** Manual string/brace scanning is prone to edge-case failures (e.g., nested structures, escaped quotes, malformed fragments) that standard library parsers handle robustly.

**Suggestion:** Ensure the implementation includes exhaustive test cases for malformed or nested JSON fragments to prevent runtime crashes during LLM response processing.

**Confidence:** medium

### Low

#### `bloom/review.py` — Dependency inversion risk

**Category:** architecture

**Evidence:** Refactored to use the abstract ReviewerProvider instead of the concrete GeminiReviewer.

**Why it matters:** If the ReviewerProvider interface is not strictly adhered to by all future providers, it will cause runtime AttributeErrors in the review pipeline.

**Suggestion:** Verify that all future implementations of ReviewerProvider are validated against the pipeline's expected interface (e.g., generate_json).

**Confidence:** medium

#### `bloom/providers/errors.py` — Incomplete error hierarchy adoption

**Category:** maintainability

**Evidence:** New exception classes (ProviderError, etc.) have been added but may not yet be integrated into existing provider logic.

**Why it matters:** Without consistent adoption across all providers, exception handling will remain fragmented, leading to 'leaky' abstractions where raw exceptions propagate through the pipeline.

**Suggestion:** Audit existing provider implementations to ensure they catch and translate internal exceptions into the new defined hierarchy.

**Confidence:** medium

## Missing Tests

- `bloom/providers/json_utils.py` — Missing tests for edge cases in balanced JSON extraction, specifically nested braces and escaped characters.
- `bloom/app.py` — End-to-end integration tests are needed to ensure the new factory pattern correctly initializes providers based on user-provided CLI arguments.

## Architectural Notes

- The system is moving to a provider-agnostic factory pattern. Ensure that the factory enforces a strict contract for all providers to avoid regression in downstream processing.
- The transition from specific model strings to a provider-model split requires a coordinated update across both the app orchestration layer and the CLI entry points.
