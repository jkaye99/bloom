from .scout import build_scout_prompt
from .scout_spec import SCOUT_OUTPUT_SCHEMA, SCOUT_SYSTEM_PROMPT
from .scholar import build_scholar_prompt
from .scholar_spec import SCHOLAR_OUTPUT_SCHEMA, SCHOLAR_SYSTEM_PROMPT
from .scribe import build_scribe_prompt
from .scribe_spec import SCRIBE_OUTPUT_SCHEMA, SCRIBE_SYSTEM_PROMPT

__all__ = [
    "SCOUT_SYSTEM_PROMPT",
    "SCOUT_OUTPUT_SCHEMA",
    "build_scout_prompt",
    "SCHOLAR_SYSTEM_PROMPT",
    "SCHOLAR_OUTPUT_SCHEMA",
    "build_scholar_prompt",
    "SCRIBE_SYSTEM_PROMPT",
    "SCRIBE_OUTPUT_SCHEMA",
    "build_scribe_prompt",
]
