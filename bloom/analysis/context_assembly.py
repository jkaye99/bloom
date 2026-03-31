from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from bloom.models import ChangedFile, SemanticChange
from bloom.policy import ReviewPolicy

from . import lorekeeper_adapter
from bloom.schema import StrictBloomModel

from .models import AnalysisIssue, ChangedFileContext
from .review_facts import derive_file_role
from .scoring import is_annotation_only_change
from .semantic_diff import semantic_changes
from .skeletons import (
    render_skeleton_compact,
    render_skeleton_prompt,
    status_notes_for_skeleton,
)


class RenderedContextRecord(StrictBloomModel):
    prompt_skeleton: str | None = None
    compact_skeleton: str | None = None
    analysis_mode: str
    notes: list[str]
    analysis_issues: list[AnalysisIssue]


def _dedupe_notes(notes: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []

    for note in notes:
        if not note or note in seen:
            continue
        seen.add(note)
        deduped.append(note)

    return deduped


def _prefix_notes(kind: str, notes: list[str]) -> list[str]:
    return [f"[{kind}] {note}" for note in notes]


def _all_changes_annotation_only(changes: list[SemanticChange]) -> bool:
    if not changes:
        return False
    return all(is_annotation_only_change(change) for change in changes)


def _analysis_issue(
    *,
    stage: str,
    path: str | None,
    code: str,
    message: str,
    severity: str = "warning",
    degraded_to: str | None = None,
    exception: Exception | None = None,
) -> AnalysisIssue:
    return AnalysisIssue(
        stage=stage,
        path=path,
        code=code,
        message=message,
        severity=severity,
        degraded_to=degraded_to,
        exception_type=type(exception).__name__ if exception is not None else None,
    )


def _notes_by_path(gathered: lorekeeper_adapter.GatherResult) -> dict[str, list[str]]:
    notes: dict[str, list[str]] = defaultdict(list)

    for diagnostic in gathered.diagnostics:
        if diagnostic.path and diagnostic.message:
            notes[diagnostic.path].append(diagnostic.message)

    for failure in gathered.failed:
        if failure.path and failure.reason:
            notes[failure.path].append(failure.reason)

    return notes


def _render_gathered_files(
    gathered: lorekeeper_adapter.GatherResult,
) -> dict[str, RenderedContextRecord]:
    rendered: dict[str, RenderedContextRecord] = {}
    notes_lookup = _notes_by_path(gathered)

    for gathered_file in gathered.files:
        path = gathered_file.path
        content = gathered_file.content
        skeleton = gathered_file.skeleton
        notes = list(notes_lookup.get(path, []))
        issues: list[AnalysisIssue] = []

        if skeleton is not None and getattr(skeleton, "is_skeletonized", False):
            prompt = render_skeleton_prompt(skeleton)
            compact = render_skeleton_compact(skeleton)
            analysis_mode = "skeleton"
        else:
            prompt = content
            compact = content
            notes.extend(status_notes_for_skeleton(skeleton))
            analysis_mode = "raw_fallback" if content is not None else "unavailable"
            if analysis_mode == "raw_fallback":
                issues.append(
                    _analysis_issue(
                        stage="gather",
                        path=path,
                        code="raw_fallback_used",
                        message="Structured skeleton context unavailable; using raw file content instead.",
                        severity="info",
                        degraded_to="raw_fallback",
                    )
                )
            else:
                issues.append(
                    _analysis_issue(
                        stage="gather",
                        path=path,
                        code="analysis_unavailable",
                        message="Structured file analysis was unavailable for this path.",
                        degraded_to="unavailable",
                    )
                )

        rendered[path] = RenderedContextRecord(
            prompt_skeleton=prompt,
            compact_skeleton=compact,
            analysis_mode=analysis_mode,
            notes=_dedupe_notes(notes),
            analysis_issues=issues,
        )

    for failure in gathered.failed:
        if failure.path in rendered:
            continue

        rendered[failure.path] = RenderedContextRecord(
            prompt_skeleton=None,
            compact_skeleton=None,
            analysis_mode="unavailable",
            notes=_dedupe_notes(list(notes_lookup.get(failure.path, []))),
            analysis_issues=[
                _analysis_issue(
                    stage="gather",
                    path=failure.path,
                    code="analysis_unavailable",
                    message=failure.reason,
                    degraded_to="unavailable",
                )
            ],
        )

    return rendered


def gather_rendered_context(
    repo_root: Path,
    paths: list[str],
) -> dict[str, RenderedContextRecord]:
    if not paths:
        return {}

    try:
        gathered = lorekeeper_adapter.gather_files(repo_root, paths)
    except Exception as exc:
        return {
            path: RenderedContextRecord(
                prompt_skeleton=None,
                compact_skeleton=None,
                analysis_mode="unavailable",
                notes=[f"Analysis gather failed: {exc}"],
                analysis_issues=[
                    _analysis_issue(
                        stage="gather",
                        path=path,
                        code="gather_failed",
                        message=f"Analysis gather failed: {exc}",
                        severity="error",
                        degraded_to="unavailable",
                        exception=exc,
                    )
                ],
            )
            for path in paths
        }

    rendered = _render_gathered_files(gathered)

    for path in paths:
        rendered.setdefault(
            path,
            RenderedContextRecord(
                prompt_skeleton=None,
                compact_skeleton=None,
                analysis_mode="unavailable",
                notes=["Analysis unavailable"],
                analysis_issues=[
                    _analysis_issue(
                        stage="gather",
                        path=path,
                        code="analysis_unavailable",
                        message="Analysis unavailable",
                        degraded_to="unavailable",
                    )
                ],
            ),
        )

    return rendered


def _component_lookup(
    graph: Any,
    changed_paths: set[str],
) -> tuple[dict[str, lorekeeper_adapter.RankedComponent], dict[str, list[AnalysisIssue]]]:
    components_by_member: dict[str, lorekeeper_adapter.RankedComponent] = {}
    issues_by_path: dict[str, list[AnalysisIssue]] = defaultdict(list)

    try:
        raw_components = list(graph.ranked_components(200))
    except Exception as exc:
        issue = _analysis_issue(
            stage="component_parse",
            path=None,
            code="component_parse_failed",
            message=f"Unable to load ranked components: {exc}",
            exception=exc,
        )
        for path in changed_paths:
            issues_by_path[path].append(issue.model_copy(update={"path": path}))
        return components_by_member, issues_by_path

    for raw_component in raw_components:
        try:
            component = lorekeeper_adapter.RankedComponent.from_raw(raw_component)
        except ValidationError as exc:
            candidate_members = getattr(raw_component, "members", None)
            if isinstance(candidate_members, list):
                target_paths = [member for member in candidate_members if isinstance(member, str)]
            else:
                target_paths = []
            if not target_paths:
                target_paths = list(changed_paths)
            for path in target_paths:
                issues_by_path[path].append(
                    _analysis_issue(
                        stage="component_parse",
                        path=path,
                        code="component_parse_failed",
                        message="Ranked component entry could not be normalized.",
                        exception=exc,
                    )
                )
            continue

        for member in component.members:
            components_by_member[member] = component

    return components_by_member, issues_by_path


def assemble_changed_file_contexts(
    repo_root: Path,
    merge_base: str,
    changed_files: list[ChangedFile],
    *,
    head_ref: str,
    graph: Any,
    policy: ReviewPolicy,
) -> list[ChangedFileContext]:
    changed_paths = [changed_file.path for changed_file in changed_files]
    changed_paths_set = set(changed_paths)
    rendered_by_path = gather_rendered_context(repo_root, changed_paths)
    components_by_member, component_issues_by_path = _component_lookup(graph, changed_paths_set)

    contexts: list[ChangedFileContext] = []

    for changed_file in changed_files:
        path = changed_file.path
        rendered = rendered_by_path.get(path)
        if rendered is None:
            rendered = RenderedContextRecord(
                prompt_skeleton=None,
                compact_skeleton=None,
                analysis_mode="unavailable",
                notes=["Analysis unavailable"],
                analysis_issues=[
                    _analysis_issue(
                        stage="gather",
                        path=path,
                        code="analysis_unavailable",
                        message="Analysis unavailable",
                        degraded_to="unavailable",
                    )
                ],
            )
        notes = _prefix_notes("analysis", rendered.notes)
        issues = list(rendered.analysis_issues)
        issues.extend(component_issues_by_path.get(path, []))

        try:
            dependencies = list(graph.dependencies_of(path))
        except Exception as exc:
            dependencies = []
            issues.append(
                _analysis_issue(
                    stage="graph_lookup",
                    path=path,
                    code="dependencies_lookup_failed",
                    message=f"Dependency lookup failed: {exc}",
                    exception=exc,
                )
            )
            notes.append(f"[analysis] Dependency lookup failed: {exc}")

        try:
            dependents = list(graph.dependents_of(path))
        except Exception as exc:
            dependents = []
            issues.append(
                _analysis_issue(
                    stage="graph_lookup",
                    path=path,
                    code="dependents_lookup_failed",
                    message=f"Dependent lookup failed: {exc}",
                    exception=exc,
                )
            )
            notes.append(f"[analysis] Dependent lookup failed: {exc}")

        component = components_by_member.get(path)
        component_score = component.score if component is not None else None
        component_size = component.size if component is not None else None
        component_members = list(component.members) if component is not None else [path]
        file_role = derive_file_role(path, policy)

        if changed_file.change_origin != "committed":
            notes.append(
                f"[context] Change origin is {changed_file.change_origin}; this may represent local work in progress."
            )

        updated_dependents = sorted(
            dependent for dependent in dependents if dependent in changed_paths_set
        )
        if updated_dependents:
            notes.append(
                f"[context] {len(updated_dependents)} dependent(s) also updated in this change set: "
                + ", ".join(updated_dependents)
                + "."
            )

        updated_dependencies = sorted(
            dependency for dependency in dependencies if dependency in changed_paths_set
        )
        if updated_dependencies:
            notes.append(
                f"[context] {len(updated_dependencies)} dependenc"
                + ("y" if len(updated_dependencies) == 1 else "ies")
                + " also updated in this change set: "
                + ", ".join(updated_dependencies)
                + "."
            )

        try:
            changes = semantic_changes(repo_root, merge_base, changed_file, head_ref=head_ref)
        except Exception as exc:
            changes = []
            issues.append(
                _analysis_issue(
                    stage="semantic_diff",
                    path=path,
                    code="semantic_diff_failed",
                    message=f"Semantic diff failed: {exc}",
                    exception=exc,
                )
            )
            notes.append(f"[analysis] Semantic diff failed: {exc}")

        if _all_changes_annotation_only(changes):
            notes.append(
                "[counter-evidence] All structural changes are type annotation additions only — no behavioral change."
            )

        contexts.append(
            ChangedFileContext(
                changed_file=changed_file,
                path=path,
                file_role=file_role,
                dependencies=dependencies,
                dependents=dependents,
                component_score=component_score,
                component_size=component_size,
                component_members=component_members,
                prompt_skeleton=rendered.prompt_skeleton,
                compact_skeleton=rendered.compact_skeleton,
                analysis_mode=rendered.analysis_mode,
                semantic_changes=changes,
                analysis_issues=issues,
                notes=_dedupe_notes(notes),
            )
        )

    return contexts
