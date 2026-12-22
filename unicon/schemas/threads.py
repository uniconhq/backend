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
    when it is about one released to the asker.
    """

    title: str
    body: str
    task: str | None = None


class CommentRequest(BaseModel):
    """One message under a question: a contestant's follow-up or an
    organiser's reply.
    """

    body: str
