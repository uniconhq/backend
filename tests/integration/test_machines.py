"""An org's admin adds a machine and gets its command and token, lists the
org's machines, and removes one, through the routes."""

import httpx
from forge.api.types import Role
from forge.testing import FakeForge, OrgId, Setup, name_places

from tests.integration.conftest import ACME, ORG, ORIGIN, sign_in

MACHINES = f"{ORG}/machines"


async def test_an_admin_adds_lists_and_removes_a_machine(
    client: httpx.AsyncClient, forge: FakeForge, held_setup: Setup
) -> None:
    await forge.orgs.create_org(OrgId("acme"), description="Acme")
    await name_places(held_setup, "acme")
    await forge.orgs.grant_role(7, ACME, Role.ADMIN)
    await sign_in(client, forge)

    added = await client.post(MACHINES, headers=ORIGIN)
    assert added.status_code == 201, added.text
    body = added.json()
    assert body["command"].endswith("--owner org-acme") and body["token"]

    listed = await client.get(MACHINES)
    assert listed.json() == [
        {"id": body["id"], "name": body["name"], "online": False, "spec": None}
    ]

    removed = await client.delete(f"{MACHINES}/{body['id']}", headers=ORIGIN)
    assert removed.status_code == 204
    assert (await client.get(MACHINES)).json() == []
    gone = await client.delete(f"{MACHINES}/{body['id']}", headers=ORIGIN)
    assert gone.status_code == 404
