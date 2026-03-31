from __future__ import annotations

from dataclasses import dataclass

from bloom.models import AnalysisHealth, LargeRefactorTriage, ReviewPacket, TriageMode

from .models import ChangedFileContext, ImpactAssessment, NeighborAssessment
from .review_facts import ChangedTestContext


@dataclass(slots=True)
class AnalysisRun:
    changed_file_contexts: list[ChangedFileContext]
    changed_test_contexts: dict[tuple[str, str], ChangedTestContext]
    impact_assessments: list[ImpactAssessment]
    neighbor_assessments: list[NeighborAssessment]
    analysis_health: AnalysisHealth
    summary: str
    triage_mode: TriageMode
    large_refactor: LargeRefactorTriage
    packet: ReviewPacket
