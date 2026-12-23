"""What the announcement and clarification routes take. They answer with the
forge's own `Announcement`, `Clarification` and `PublicAnswer`.
"""

from pydantic import BaseModel


class AnnouncementRequest(BaseModel):
    """An announcement's title and text, as posted or as edited."""

    title: str
    body: str


class PublicAnswerRequest(AnnouncementRequest):
    """An answer made public, and whether to mark the question answered, as a
    reply's "Mark it answered" does.
    """

    mark: bool = True


class QuestionRequest(BaseModel):
    """A question's title and text, and the name of the task it is about,
    when it is about one released to the asker. `idempotency_key` is made
    once for each question, as a submit's is, so one sent again is asked once.
    """

    idempotency_key: str
    title: str
    body: str
    task: str | None = None


class CommentRequest(BaseModel):
    """One message under a question: a contestant's follow-up or an
    organiser's reply. `idempotency_key` is made once for each message, as a
    submit's is, so one sent again is posted once.
    """

    idempotency_key: str
    body: str


class ReplyRequest(CommentRequest):
    """An organiser's reply, and whether it marks the question answered."""

    mark: bool = False
