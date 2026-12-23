"""The two questions the proxy asks before it lets a person's bytes through,
one for each direction.

Before nginx reads a byte of an upload's body, or serves a download under
`/-/downloads/`, it makes a side request here with the browser's headers
(`auth_request`). The answer names where at Forgejo the bytes go or come
from and what credential to present there; nginx swaps that in for whatever
the browser sent, so the browser never sees either, and a file of any size
passes through the proxy and never through this process.

The proxy never routes these from outside and they are left out of the
OpenAPI document. Everything the door refuses is 403 with no reason.
"""

import re
import uuid
from dataclasses import dataclass
from typing import Annotated
from urllib.parse import quote, unquote

from fastapi import APIRouter, Header, Request, Response, status
from forge.api import (
    access,
    contest_home,
    files,
    landing,
    names,
    release,
    submissions,
    tasks,
    uploads,
    workflows,
)
from forge.api.errors import Forbidden, InvalidName, InvalidPath, NotFound
from forge.api.leaderboards import EntrantOwner
from forge.api.types import Role, Session, VersionId
from forge.api.uploads import Door

from unicon.api.deps import CurrentSession, current_session, optional_session
from unicon.schemas.submissions import NUMBER_MAX

PATH = "/-/uploads/door"
DOWNLOAD_PATH = "/-/downloads/door"
DOWNLOADS = "/-/downloads/"
VERSIONS = "versions"
DRAFT = "draft"
WORKFLOWS = "workflows"
INPUTS = "inputs"
RUNS = "runs"
WORKFLOW_VERSION = re.compile(r"v[1-9][0-9]*")
PATH_HEADER = "X-Forgejo-Path"
AUTHORIZATION_HEADER = "X-Forgejo-Authorization"
DISPOSITION_HEADER = "X-Download-Disposition"
REFUSED = "That upload cannot be sent. Start the upload again."
DOWNLOAD_REFUSED = "That file cannot be downloaded. Reload the page and try again."

router = APIRouter(include_in_schema=False)


@router.get(PATH, status_code=status.HTTP_204_NO_CONTENT)
async def upload_door(
    session: CurrentSession,
    response: Response,
    original_uri: Annotated[str, Header(alias="X-Original-URI")] = "",
    upload_length: Annotated[str, Header(alias="X-Upload-Length")] = "",
) -> None:
    door = await uploads.door(session, _upload_of(original_uri), length=_length_of(upload_length))
    response.headers[PATH_HEADER] = door.path
    response.headers[AUTHORIZATION_HEADER] = door.authorization


@router.get(DOWNLOAD_PATH, operation_id="openDownloadDoor", status_code=status.HTTP_204_NO_CONTENT)
async def download_door(
    request: Request,
    response: Response,
    original_uri: Annotated[str, Header(alias="X-Original-URI")] = "",
) -> None:
    """Only a shown input of the task's page is read with no session."""
    shown = _input_download_of(original_uri)
    if shown is not None:
        reader = await (
            optional_session(request) if shown.number is None else current_session(request)
        )
        try:
            door, name = await _shown_input(reader, shown)
        except NotFound, InvalidPath:
            raise Forbidden(DOWNLOAD_REFUSED) from None
        response.headers[PATH_HEADER] = door.path
        response.headers[AUTHORIZATION_HEADER] = door.authorization
        response.headers[DISPOSITION_HEADER] = attachment(name)
        return
    session = await current_session(request)
    workflow = _workflow_download_of(original_uri)
    if workflow is not None:
        try:
            if workflow.version is None:
                door = await workflows.draft_download(
                    session, workflow.owner, workflow.name, workflow.path
                )
            else:
                door = await workflows.version_download(
                    session, f"{workflow.owner}/{workflow.name}@{workflow.version}", workflow.path
                )
        except NotFound, Forbidden, InvalidPath, InvalidName:
            raise Forbidden(DOWNLOAD_REFUSED) from None
        response.headers[PATH_HEADER] = door.path
        response.headers[AUTHORIZATION_HEADER] = door.authorization
        response.headers[DISPOSITION_HEADER] = attachment(workflow.path)
        return
    asked = _download_of(original_uri)
    try:
        if asked.version is not None:
            door = await _task_file(session, asked)
        elif asked.entrant is not None:
            door = await _organised(session, asked)
        else:
            door = await _submitted(session, asked)
    except NotFound, InvalidPath:
        raise Forbidden(DOWNLOAD_REFUSED) from None
    response.headers[PATH_HEADER] = door.path
    response.headers[AUTHORIZATION_HEADER] = door.authorization
    response.headers[DISPOSITION_HEADER] = attachment(asked.path)


async def _submitted(session: Session, asked: Download) -> Door:
    assert asked.number is not None
    scope = await names.scope_at(asked.org, asked.contest, asked.task)
    seen = await release.seen_task(session, tasks.task_id_of(scope), release.released)
    return await submissions.download(seen, asked.number, asked.path)


async def _shown_input(session: Session | None, asked: InputDownload) -> tuple[Door, str]:
    """With the file's own name to save it under. A folder asked for whole
    is no file.
    """
    scope = await names.scope_at(asked.org, asked.contest, asked.task)
    task = tasks.task_id_of(scope)
    if asked.number is not None:
        assert session is not None and asked.group is not None and asked.place is not None
        seen = await release.seen_task(session, task, release.released)
        found = await submissions.shown_input(
            seen, asked.number, asked.group, asked.place, asked.name, asked.path
        )
    elif session is not None:
        found = await contest_home.shown_input(
            session, task, asked.name, asked.group, asked.place, asked.path
        )
    else:
        found = await landing.shown_input(task, asked.name, asked.group, asked.place, asked.path)
    if found.door is None or found.name is None:
        raise NotFound(DOWNLOAD_REFUSED)
    return found.door, found.name


async def _task_file(session: Session, asked: Download) -> Door:
    """Not holding the role is refused in the door's own words, as
    everything else is, so the answer names no role.
    """
    assert asked.version is not None
    try:
        organiser = await access.organiser_at(
            session, Role.OBSERVER, asked.org, asked.contest, asked.task
        )
    except Forbidden:
        raise Forbidden(DOWNLOAD_REFUSED) from None
    task = tasks.task_id_of(organiser.scope)
    return await files.download(organiser, task, asked.path, VersionId(asked.version))


async def _organised(session: Session, asked: Download) -> Door:
    assert asked.number is not None and asked.entrant is not None
    try:
        organiser = await access.organiser_at(
            session, Role.OBSERVER, asked.org, asked.contest, asked.task
        )
    except Forbidden:
        raise Forbidden(DOWNLOAD_REFUSED) from None
    task = tasks.task_id_of(organiser.scope)
    return await submissions.organised_download(
        organiser, task, EntrantOwner(asked.entrant), asked.number, asked.path
    )


def attachment(path: str) -> str:
    name = path.rsplit("/", 1)[-1]
    quoted = quote(name, safe="")
    if quoted == name:
        return f'attachment; filename="{name}"'
    return f"attachment; filename*=UTF-8''{quoted}"


def _upload_of(original_uri: str) -> uuid.UUID:
    """The proxy matches the shape of the path before it asks, so anything
    else here is a request that did not come through it.
    """
    path = original_uri.split("?", 1)[0]
    try:
        return uuid.UUID(path.rsplit("/", 1)[-1])
    except ValueError:
        raise Forbidden(REFUSED) from None


def _length_of(upload_length: str) -> int:
    if not upload_length.isascii() or not upload_length.isdigit():
        raise Forbidden(REFUSED)
    return int(upload_length)


def _number(part: str) -> bool:
    """In the range the API's own routes take, so a number no submission
    can have is refused before forge is asked.
    """
    return (
        part.isascii()
        and part.isdigit()
        and len(part) <= len(str(NUMBER_MAX))
        and 1 <= int(part) <= NUMBER_MAX
    )


@dataclass(frozen=True, slots=True)
class Download:
    org: str
    contest: str
    task: str
    number: int | None
    version: str | None
    path: str
    entrant: uuid.UUID | None = None


def _download_of(original_uri: str) -> Download:
    """Each segment is decoded on its own. A segment that decodes to
    something holding a slash is refused, so one file has one address.
    Whether the file is the caller's to read is Forgejo's question.
    """
    raw = original_uri.split("?", 1)[0]
    if not raw.startswith(DOWNLOADS):
        raise Forbidden(DOWNLOAD_REFUSED)
    parts = raw.removeprefix(DOWNLOADS).split("/")
    if len(parts) >= 7 and parts[3] == "entrants":
        return _organiser_download(parts)
    task_file = len(parts) >= 6 and parts[3] == VERSIONS
    if not task_file and (len(parts) < 5 or not _number(parts[3])):
        raise Forbidden(DOWNLOAD_REFUSED)
    try:
        org, contest, task = (_segment(part) for part in parts[:3])
        version = _segment(parts[4]) if task_file else None
        path = "/".join(_segment(part) for part in parts[5 if task_file else 4 :])
    except UnicodeDecodeError:
        raise Forbidden(DOWNLOAD_REFUSED) from None
    number = None if task_file else int(parts[3])
    return Download(org, contest, task, number, version, path)


@dataclass(frozen=True, slots=True)
class WorkflowDownload:
    owner: str
    name: str
    version: str | None
    path: str


def _workflow_download_of(original_uri: str) -> WorkflowDownload | None:
    """None when the address is not a workflow's, which a task's never is:
    a task's version is a commit's id, and it has no draft.
    """
    raw = original_uri.split("?", 1)[0]
    if not raw.startswith(DOWNLOADS):
        return None
    parts = raw.removeprefix(DOWNLOADS).split("/")
    if len(parts) < 5 or parts[0] != WORKFLOWS:
        return None
    if parts[3] == DRAFT:
        version, rest = None, parts[4:]
    elif len(parts) >= 6 and parts[3] == VERSIONS and WORKFLOW_VERSION.fullmatch(parts[4]):
        version, rest = parts[4], parts[5:]
    else:
        return None
    try:
        owner, name = (_segment(part) for part in parts[1:3])
        path = "/".join(_segment(part) for part in rest)
    except UnicodeDecodeError:
        raise Forbidden(DOWNLOAD_REFUSED) from None
    return WorkflowDownload(owner, name, version, path)


@dataclass(frozen=True, slots=True)
class InputDownload:
    org: str
    contest: str
    task: str
    number: int | None
    group: str | None
    place: int | None
    name: str
    path: str | None


def _input_download_of(original_uri: str) -> InputDownload | None:
    """None when the address is not a shown input's, which no other
    download's is: a submission's file is under `files/`, and a task's own
    under `versions/`.
    """
    raw = original_uri.split("?", 1)[0]
    if not raw.startswith(DOWNLOADS):
        return None
    parts = raw.removeprefix(DOWNLOADS).split("/")
    number: int | None = None
    rest = parts[3:]
    if rest and _number(rest[0]) and rest[1:2] == [RUNS]:
        number, rest = int(rest[0]), rest[1:]
    if rest[:1] == [INPUTS] and len(rest) >= 2:
        group, place, named = None, None, rest[1:]
    elif rest[:1] == [RUNS] and len(rest) >= 5 and rest[3] == INPUTS:
        if not _number(rest[2]):
            raise Forbidden(DOWNLOAD_REFUSED)
        group, place, named = rest[1], int(rest[2]), rest[4:]
    elif number is None:
        return None
    else:
        raise Forbidden(DOWNLOAD_REFUSED)
    try:
        org, contest, task = (_segment(part) for part in parts[:3])
        decoded = [_segment(part) for part in named]
        group = None if group is None else _segment(group)
    except UnicodeDecodeError:
        raise Forbidden(DOWNLOAD_REFUSED) from None
    if not all(decoded):
        raise Forbidden(DOWNLOAD_REFUSED)
    path = "/".join(decoded[1:]) or None
    return InputDownload(org, contest, task, number, group, place, decoded[0], path)


def _organiser_download(parts: list[str]) -> Download:
    try:
        entrant = uuid.UUID(parts[4])
    except ValueError:
        raise Forbidden(DOWNLOAD_REFUSED) from None
    if not _number(parts[5]):
        raise Forbidden(DOWNLOAD_REFUSED)
    try:
        org, contest, task = (_segment(part) for part in parts[:3])
        path = "/".join(_segment(part) for part in parts[6:])
    except UnicodeDecodeError:
        raise Forbidden(DOWNLOAD_REFUSED) from None
    if not path.startswith("files/") or path == "files/":
        raise Forbidden(DOWNLOAD_REFUSED)
    return Download(org, contest, task, int(parts[5]), None, path, entrant)


def _segment(part: str) -> str:
    decoded = unquote(part, errors="strict")
    if "/" in decoded:
        raise Forbidden(DOWNLOAD_REFUSED)
    return decoded
