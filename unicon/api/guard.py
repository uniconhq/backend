"""The one check in front of every organiser route, and the URL of each kind
of scope beside it. The action a route calls takes the `Organiser` the guard
hands it and reads no roles of its own, so a request reads them once.

For an organiser route a part of the path that is not there is `forbidden`
like a scope the caller may not reach, so the routes tell nobody else what
exists. `ContestAtPath` and `TaskAtPath`, for the routes a contestant calls,
are `not_found` in fixed words instead, so hidden and missing read alike.
"""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends
from forge.api import access, identity, names
from forge.api.access import Organiser
from forge.api.errors import Forbidden, NotFound, Unavailable
from forge.api.types import Role, Scope, ScopeKind, Session

from unicon.api.deps import CurrentSession

PREFIX = {
    ScopeKind.ORG: "/orgs/{org}",
    ScopeKind.CONTEST: "/orgs/{org}/contests/{contest}",
    ScopeKind.TASK: "/orgs/{org}/contests/{contest}/tasks/{task}",
}


async def _contest(org: str, contest: str) -> Scope:
    return await names.scope_at(org, contest)


async def _task(org: str, contest: str, task: str) -> Scope:
    return await names.scope_at(org, contest, task)


ContestAtPath = Annotated[Scope, Depends(_contest)]
TaskAtPath = Annotated[Scope, Depends(_task)]


def require(role: Role, at: ScopeKind = ScopeKind.ORG) -> Callable[..., Awaitable[Organiser]]:
    """For a route under the `at` prefix that needs `role` there, counting
    roles held at broader scopes.
    """
    return GUARDS[at](role)


Guard = Callable[..., Awaitable[Organiser]]


def _at_org(role: Role) -> Guard:
    async def guard(session: CurrentSession, org: str) -> Organiser:
        return await access.organiser_at(session, role, org)

    return guard


def _at_contest(role: Role) -> Guard:
    async def guard(session: CurrentSession, org: str, contest: str) -> Organiser:
        return await access.organiser_at(session, role, org, contest)

    return guard


def _at_task(role: Role) -> Guard:
    async def guard(session: CurrentSession, org: str, contest: str, task: str) -> Organiser:
        return await access.organiser_at(session, role, org, contest, task)

    return guard


GUARDS: dict[ScopeKind, Callable[[Role], Guard]] = {
    ScopeKind.ORG: _at_org,
    ScopeKind.CONTEST: _at_contest,
    ScopeKind.TASK: _at_task,
}


def anywhere(at: ScopeKind = ScopeKind.ORG) -> Guard:
    """For a route under the `at` prefix, an org or a contest, open to anyone
    holding a role there or at anything in it; the action narrows what each
    reads to where they hold one.
    """
    return ANYWHERE[at]


async def _held_under(session: Session, org: str, contest: str | None = None) -> Organiser:
    """The caller as an observer of the scope, or, holding no role there, at
    a scope in it where they hold one. Asking at the scope first means an
    observer there costs one read.
    """
    try:
        return await access.organiser_at(session, Role.OBSERVER, org, contest)
    except Forbidden:
        address = "/".join(part for part in (org, contest) if part is not None)
        refused = Forbidden(
            f"This needs a role at {address} or at something in it. Ask an admin of "
            f"{address} if you need one."
        )
    try:
        scope = await names.scope_at(org, contest)
    except NotFound:
        raise refused from None
    held = await identity.whoami(session)
    if held.degraded:
        # No roles came back because the forge did not answer, not because
        # the person holds none.
        raise Unavailable("The server did not answer. Try again in a moment.")
    under = next((role.scope for role in held.roles if scope.covers(role.scope)), None)
    if under is None:
        raise refused
    return await access.organiser(session, under, Role.OBSERVER)


def _anywhere_in_org() -> Guard:
    async def guard(session: CurrentSession, org: str) -> Organiser:
        return await _held_under(session, org)

    return guard


def _anywhere_in_contest() -> Guard:
    async def guard(session: CurrentSession, org: str, contest: str) -> Organiser:
        return await _held_under(session, org, contest)

    return guard


ANYWHERE: dict[ScopeKind, Guard] = {
    ScopeKind.ORG: _anywhere_in_org(),
    ScopeKind.CONTEST: _anywhere_in_contest(),
}


Lister = Callable[..., Awaitable[Organiser | None]]


def listing(at: ScopeKind = ScopeKind.ORG) -> Lister:
    """For a list under the `at` prefix that answers with the ones the
    caller holds a role in: None when they hold no role there or in it.
    """
    return LISTING[at]


def _listing_in_org() -> Lister:
    async def guard(session: CurrentSession, org: str) -> Organiser | None:
        return await access.holder_at(session, org)

    return guard


def _listing_in_contest() -> Lister:
    async def guard(session: CurrentSession, org: str, contest: str) -> Organiser | None:
        return await access.holder_at(session, org, contest)

    return guard


LISTING: dict[ScopeKind, Lister] = {
    ScopeKind.ORG: _listing_in_org(),
    ScopeKind.CONTEST: _listing_in_contest(),
}
