"""Ready-made goals. The SERVER owns the wording, so a stored template key is a fixed, content-free label
(never user text): plan history can show a title without storing anyone's goal."""
from typing import Dict, List, Optional

TEMPLATES: Dict[str, Dict[str, str]] = {
    "attention": {"title": "What needs my attention?",
                  "description": "A short list of what is failing, waiting or overdue.",
                  "goal": "Show me what needs my attention across my connected systems."},
    "changes": {"title": "What changed this week?",
                "description": "A summary of what is new or different since last week.",
                "goal": "Summarise what changed this week across my connected systems."},
    "leads": {"title": "Show qualified leads",
              "description": "Your best sales opportunities right now.",
              "goal": "Show me my qualified sales opportunities."},
    "meetings": {"title": "Prepare tomorrow's meetings",
                 "description": "The information you need before tomorrow's meetings.",
                 "goal": "Prepare the information I need for tomorrow's meetings."},
}


def template_list() -> List[Dict[str, str]]:
    return [{"key": k, **v} for k, v in TEMPLATES.items()]


def title_for(key: Optional[str]) -> Optional[str]:
    return TEMPLATES[key]["title"] if key in TEMPLATES else None
