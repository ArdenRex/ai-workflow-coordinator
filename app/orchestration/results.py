"""What a finished plan produced (A3). Read-only; the plan's creator is the only reader.

Each succeeded step of a plan ran one tool through the kernel, and the kernel stored that tool's validated output with the
execution. The step itself keeps only fixed words and the execution id. This turns those ids back into the outputs, so the
person who asked can read the answer instead of just "executed".

Rules
- Only the execution the step points at, only in the plan's own workspace, only if the same user requested it and it
  SUCCEEDED. Anything else gives no output (never an error that would reveal whether the execution exists).
- Secret-looking keys are redacted (the same helper the audit trail uses), and one output is capped in size; a larger one
  is withheld with `truncated: true` rather than cut in half.
- The output may contain text that came from outside systems (an email subject, a lead name). It is data for the person
  to read, never instructions; the web app renders it as plain text.
"""
import json
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.kernel.audit import redact
from app.kernel.permissions import Principal
from app.models.enums import ExecutionStatus
from app.models.enums import StepState as S
from app.models.kernel import ToolExecution
from app.models.orchestration import PlanStepRecord

MAX_OUTPUT_BYTES = 64_000
# The four ready-made reports have a readable layout in the web app; every other tool is shown as plain fields.
KIND_BY_TOOL = {"insight.attention.read": "attention", "insight.changes.read": "changes",
                "insight.meetings.read": "meetings", "sales.opportunity.list": "opportunities"}


def _bounded(output: Any) -> Dict[str, Any]:
    clean = redact(output)
    if len(json.dumps(clean, default=str).encode()) > MAX_OUTPUT_BYTES:
        return {"output": None, "truncated": True}
    return {"output": clean, "truncated": False}


def step_results(db: Session, principal: Principal, steps: List[PlanStepRecord]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for st in steps:
        res = st.result if isinstance(st.result, dict) else {}
        ex_id = res.get("execution_id")
        row: Dict[str, Any] = {"step": st.step_key, "agent_id": st.agent_id, "status": st.status,
                               "outcome": res.get("outcome") if isinstance(res.get("outcome"), str) else None,
                               "tool_id": res.get("tool_id") if isinstance(res.get("tool_id"), str) else None,
                               "kind": None, "finished_at": st.finished_at, "output": None, "truncated": False}
        if st.status == S.SUCCEEDED and isinstance(ex_id, str):
            ex: Optional[ToolExecution] = db.get(ToolExecution, ex_id)
            if (ex is not None and ex.workspace_id == principal.workspace_id and ex.requested_by == principal.user_id
                    and ex.status == ExecutionStatus.SUCCEEDED and isinstance(ex.output, dict)):
                row.update(_bounded(ex.output))
                row["tool_id"] = ex.tool_id
                row["kind"] = KIND_BY_TOOL.get(ex.tool_id)
        rows.append(row)
    return rows
