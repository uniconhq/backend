"""A person's files on their way into a repository at the forge: a
contestant's, through a slot, and an organiser's, sent in parts. The bytes
themselves go through the upload door and never through here
(`unicon.api.door`).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from forge.api import part_uploads, tasks, uploads
from forge.api.access import Organiser
from forge.api.types import Role, ScopeKind

from unicon.api.deps import Arrived, CurrentSession
from unicon.api.guard import PREFIX, TaskAtPath, require
from unicon.schemas.uploads import (
    FinishParts,
    PartUploadRequest,
    SignParts,
    Upload,
    UploadRequest,
    UploadSlot,
)

CREATED = status.HTTP_201_CREATED
TASK = PREFIX[ScopeKind.TASK]

router = APIRouter(prefix=TASK, tags=["submissions"])

TaskManager = Annotated[Organiser, Depends(require(Role.MANAGER, ScopeKind.TASK))]


@router.post(
    "/uploads",
    operation_id="requestUploadSlot",
    summary="Ask for a slot to upload one file for the task",
    status_code=CREATED,
    response_model=UploadSlot,
)
async def request_upload_slot(
    arrived: Arrived, session: CurrentSession, scope: TaskAtPath, body: UploadRequest
) -> uploads.Slot:
    """`ready` for a file the forge already holds, which needs no upload at
    all. A path the input does not take is `invalid_inputs` and a file over
    the input's `max_size` `too_large`.
    """
    return await uploads.slot(
        session,
        tasks.task_id_of(scope),
        input=body.input,
        filename=body.filename,
        size=body.size,
        sha256=body.sha256,
        content_type=body.content_type,
        part=body.part,
        arrived=arrived,
    )


@router.post(
    "/uploads/{upload}/complete",
    operation_id="completeUpload",
    summary="Say an upload's bytes are there",
    response_model=Upload,
)
async def complete_upload(
    session: CurrentSession, scope: TaskAtPath, upload: uuid.UUID
) -> uploads.Upload:
    """`upload_not_ready` when the forge does not hold the object yet. The
    forge keeps nothing that is not what its address named, so an upload
    either arrived as declared or did not arrive.
    """
    return await uploads.complete(session, tasks.task_id_of(scope), upload)


@router.post(
    "/organise/part-uploads",
    operation_id="startTaskPartUpload",
    tags=["files"],
    status_code=201,
    response_model=part_uploads.Transfer,
)
async def start_task_part_upload(
    organiser: TaskManager, body: PartUploadRequest
) -> part_uploads.Transfer:
    return await part_uploads.start_task(
        organiser,
        tasks.task_id_of(organiser.scope),
        path=body.path,
        digest=body.sha256,
        size=body.size,
    )


@router.get(
    "/organise/part-uploads",
    operation_id="listTaskPartUploads",
    tags=["files"],
    response_model=list[part_uploads.Transfer],
)
async def list_task_part_uploads(
    session: CurrentSession, scope: TaskAtPath
) -> tuple[part_uploads.Transfer, ...]:
    return await part_uploads.opened(session, part_uploads.TaskPlace(tasks.task_id_of(scope)))


@router.get(
    "/organise/part-uploads/{upload}",
    operation_id="readTaskPartUpload",
    tags=["files"],
    response_model=part_uploads.Transfer,
)
async def read_task_part_upload(
    session: CurrentSession, scope: TaskAtPath, upload: uuid.UUID
) -> part_uploads.Transfer:
    return await part_uploads.read(
        session, upload, place=part_uploads.TaskPlace(tasks.task_id_of(scope))
    )


@router.post(
    "/organise/part-uploads/{upload}/sign", operation_id="signTaskUploadParts", tags=["files"]
)
async def sign_task_upload_parts(
    session: CurrentSession, scope: TaskAtPath, upload: uuid.UUID, body: SignParts
) -> dict[int, str]:
    return await part_uploads.sign(
        session, upload, body.numbers, place=part_uploads.TaskPlace(tasks.task_id_of(scope))
    )


@router.post(
    "/organise/part-uploads/{upload}/finish",
    operation_id="finishTaskPartUpload",
    tags=["files"],
    response_model=part_uploads.Transfer,
)
async def finish_task_part_upload(
    session: CurrentSession, scope: TaskAtPath, upload: uuid.UUID, body: FinishParts
) -> part_uploads.Transfer:
    return await part_uploads.finish(
        session,
        upload,
        [(part.number, part.etag) for part in body.parts],
        place=part_uploads.TaskPlace(tasks.task_id_of(scope)),
    )


@router.delete(
    "/organise/part-uploads/{upload}",
    operation_id="abortTaskPartUpload",
    tags=["files"],
    response_model=part_uploads.Transfer,
)
async def abort_task_part_upload(
    session: CurrentSession, scope: TaskAtPath, upload: uuid.UUID
) -> part_uploads.Transfer:
    return await part_uploads.abort(
        session, upload, place=part_uploads.TaskPlace(tasks.task_id_of(scope))
    )
