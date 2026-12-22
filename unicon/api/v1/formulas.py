"""A formula's line checked as it is written, for anyone signed in: a
task's value's or a leaderboard's column's, among the others of its place
as the page holds them. Nothing is read or written; the answer is what a
save of that line would meet, each problem at the span of the text it is
about.
"""

from fastapi import APIRouter
from forge.api import formulas

from unicon.api.deps import CurrentSession
from unicon.schemas.formulas import CheckedFormula, CheckFormula

router = APIRouter(tags=["formulas"])


@router.post("/formulas/check", operation_id="checkFormula", summary="Check a formula's line")
async def check_formula(session: CurrentSession, body: CheckFormula) -> CheckedFormula:
    """The line read into the tree a save would store and checked by the
    check a save runs, among the values or columns `body` carries."""
    if body.task is not None:
        task = body.task
        found = formulas.check_value_formula(
            body.text,
            name=task.value,
            values=task.values,
            groups=task.groups,
            columns=task.columns,
            keys=task.keys,
        )
    else:
        assert body.leaderboard is not None
        board = body.leaderboard
        found = formulas.check_column_formula(
            body.text,
            board=board.board,
            column=board.column,
            leaderboards=board.leaderboards,
            tasks=board.tasks,
            task_values=board.task_values,
        )
    return CheckedFormula.of(found)
