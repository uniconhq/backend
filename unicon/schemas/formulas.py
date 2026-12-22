"""A formula's line to check, at a task's value or a leaderboard's column,
with the others of its place as the page holds them, and the answer: the
tree a save would store, each problem at the span of the text it is
about, what the line gives, the line in words, the names it reads and
what each value or column of its place gives. Trees go in and out as a
request holds them: a number that is not whole as a JSON number.
"""

from typing import Literal, Self

from forge.api.formulas import ColumnKind, FormulaCheck, Kind, StoredFormula
from pydantic import BaseModel, Field, model_validator

from unicon.schemas.exact import Tree


class TaskPlace(BaseModel):
    """A task's value's place: its name; the task's other values' trees, by
    name; its groups besides `all`; each column of a run a formula may
    read and what it gives; and each input set for each run with the
    values its runs take, which `weights` name."""

    value: str
    values: dict[str, Tree] = Field(default_factory=dict)
    groups: list[str] = Field(default_factory=list)
    columns: dict[str, ColumnKind] = Field(default_factory=dict)
    keys: dict[str, list[Tree]] = Field(default_factory=dict)


class LeaderboardPlace(BaseModel):
    """A leaderboard's column's place: the leaderboard's key and the
    column's name; every leaderboard's columns' trees, by key and name; the
    contest's tasks, by id; and, when known, each task's values' trees in
    the publication the contest resolves it against, by name."""

    board: str
    column: str
    leaderboards: dict[str, dict[str, Tree]] = Field(default_factory=dict)
    tasks: list[str] = Field(default_factory=list)
    task_values: dict[str, dict[str, Tree]] | None = None


class CheckFormula(BaseModel):
    """A line to check, `where` saying whose it is: `task` with its place
    in `task`, or `leaderboard` with its place in `leaderboard`."""

    text: str = Field(max_length=10_000)
    where: Literal["task", "leaderboard"]
    task: TaskPlace | None = None
    leaderboard: LeaderboardPlace | None = None

    @model_validator(mode="after")
    def _one_place(self) -> Self:
        given = {"task": self.task is not None, "leaderboard": self.leaderboard is not None}
        if not given[self.where] or sum(given.values()) != 1:
            raise ValueError(f"A line at a {self.where} carries its place in `{self.where}` only.")
        return self


class FormulaProblem(BaseModel):
    """One problem with a line, at the text from `at[0]` up to `at[1]`."""

    at: tuple[int, int]
    text: str


class CheckedFormula(BaseModel):
    """A line checked: the tree it is read as, none when it cannot be read;
    its problems, in the order of the text; what it gives, none when it
    cannot be read; the line in words; the names it reads, as written; and
    what each value or column of its place gives, this one's among them."""

    tree: Tree | None
    problems: list[FormulaProblem]
    kind: Kind | None
    words: str | None
    names: list[str]
    kinds: dict[str, Kind]

    @classmethod
    def of(cls, found: FormulaCheck) -> Self:
        return cls(
            tree=found.tree,
            problems=[
                FormulaProblem(at=(problem.start, problem.end), text=problem.message)
                for problem in found.problems
            ],
            kind=found.kind,
            words=found.words,
            names=list(found.names),
            kinds=dict(found.kinds),
        )


class Formula(BaseModel):
    """A task's stored value as a page shows it: its line, and what it gives."""

    text: str
    kind: Kind

    @classmethod
    def of(cls, found: StoredFormula) -> Self:
        return cls(text=found.text, kind=found.kind)
