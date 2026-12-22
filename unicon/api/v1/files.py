"""A contest's or a task's files, read as the organiser and written by the
platform with the organiser as each change's author: a folder's entries,
one file at a version, the history and a write, and a contest's rollback.
The reads are served under the contest and the task prefixes, made by
`router_at`, so each kind gets its own operation names; a write is a
contest's alone, since a task's files change only by the task's save.
Reading needs the observer role at the place and writing the manager role.
The history names each change's `author` by username beside `author_id`,
whether or not they still hold a role there, so a page names every author
without a route that names users.

A write carries the token the file was read with, and one that has moved
since is answered `conflict` with nothing written. A write to a contest's
file answers with the version it made and, for `contest.yaml`, the notes its
leaderboards report, as a task's save answers its own. A contest's rollback writes the file as it
was at an older version back as a new change, so it answers as a write
does. A folder's entries mark each file forge writes itself. A file
that is an upload is read and listed with `upload`, the size and digest of
what it holds. A contest's settings are also read as their form's plain
values and saved from them, through the same write as `contest.yaml`'s; a
task's are its request, read and saved with the task's routes.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from forge.api import contests, files, tasks
from forge.api.access import Organiser
from forge.api.types import ContestId, Role, ScopeKind, TaskId, VersionId

from unicon.api import downloads
from unicon.api.guard import PREFIX, require
from unicon.schemas.files import (
    FileContent,
    RollbackFile,
    Settings,
    TreeEntry,
    WriteFile,
    WriteSettings,
    Written,
    token_of,
)


def router_at(kind: ScopeKind) -> APIRouter:
    """The file routes under the prefix of `kind`, a contest or a task."""
    name = kind.value.capitalize()
    router = APIRouter(prefix=PREFIX[kind], tags=["files"])
    Observer = Annotated[Organiser, Depends(require(Role.OBSERVER, kind))]
    Manager = Annotated[Organiser, Depends(require(Role.MANAGER, kind))]

    @router.get("/tree", operation_id=f"list{name}Tree", summary="A folder's entries")
    async def list_tree(
        organiser: Observer,
        path: Annotated[str, Query(description="The folder; the top when empty")] = "",
    ) -> list[TreeEntry]:
        found = await files.tree(organiser, _place(organiser), path)
        return [TreeEntry.of(entry, _href(organiser, entry.version, entry.path)) for entry in found]

    @router.get(
        "/files/{path:path}", operation_id=f"read{name}File", summary="One file at a version"
    )
    async def read_file(
        organiser: Observer,
        path: str,
        at: Annotated[str | None, Query(description="A version; the latest when absent")] = None,
    ) -> FileContent:
        file = await files.read(
            organiser, _place(organiser), path, VersionId(at) if at is not None else None
        )
        return FileContent.of(file, _href(organiser, file.version, path))

    @router.get("/history", operation_id=f"list{name}History", summary="Every change, newest first")
    async def list_history(
        organiser: Observer,
        path: Annotated[str | None, Query(description="One file; every file when absent")] = None,
    ) -> tuple[files.Change, ...]:
        return await files.history(organiser, _place(organiser), path)

    if kind is ScopeKind.CONTEST:

        @router.put("/files/{path:path}", operation_id="writeContestFile", summary="Write one file")
        async def write_contest_file(organiser: Manager, path: str, body: WriteFile) -> Written:
            result = await files.write(
                organiser,
                contests.contest_id_of(organiser.scope),
                path,
                body.data(),
                token_of(body.token),
                message=body.message,
                confirm=body.confirm,
                asked=body.asked,
            )
            assert isinstance(result, files.Written)
            return Written(version=result.version, notes=list(result.notes))

        @router.get(
            "/settings", operation_id="readContestSettings", summary="The settings as values"
        )
        async def read_settings(organiser: Observer) -> Settings:
            return Settings.of(
                await files.read_values(organiser, contests.contest_id_of(organiser.scope))
            )

        @router.put(
            "/settings", operation_id="writeContestSettings", summary="Save the settings' values"
        )
        async def write_settings(organiser: Manager, body: WriteSettings) -> Written:
            """`contest.yaml` with the values written into it as it is, saved as
            a write of the file is."""
            result = await files.write_contest_values(
                organiser,
                contests.contest_id_of(organiser.scope),
                body.values,
                token_of(body.token),
                confirm=body.confirm,
                asked=body.asked,
            )
            return Written(version=result.version, notes=list(result.notes))

        @router.post(
            "/files/{path:path}/rollback",
            operation_id="rollBackContestFile",
            summary="Write a file back as it was at an older version",
        )
        async def roll_back_file(organiser: Manager, path: str, body: RollbackFile) -> Written:
            result = await files.rollback(
                organiser,
                contests.contest_id_of(organiser.scope),
                path,
                VersionId(body.version),
                token_of(body.token),
                message=body.message,
                confirm=body.confirm,
                asked=body.asked,
            )
            return Written(version=result.version, notes=list(result.notes))

    return router


def _href(organiser: Organiser, version: str | None, path: str) -> str | None:
    """Where a task's file at `version` downloads; a contest's does not."""
    if organiser.scope.kind is not ScopeKind.TASK:
        return None
    return downloads.task_file(organiser.scope, version, path)


def _place(organiser: Organiser) -> ContestId | TaskId:
    scope = organiser.scope
    if scope.kind is ScopeKind.TASK:
        return tasks.task_id_of(scope)
    return contests.contest_id_of(scope)
