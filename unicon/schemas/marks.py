"""What the marks routes answer with."""

from datetime import datetime

from pydantic import BaseModel


class Marks(BaseModel):
    """The marks the caller's row holds on a task, frozen after the row's close
    on the task.
    """

    numbers: list[int]
    most: int
    closes_at: datetime
    frozen: bool
