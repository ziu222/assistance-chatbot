"""Integration tests: liên kết khách chéo kênh (Mục B, thiết kế 03 §6.3)."""

from uuid import UUID

from sqlalchemy import text

from .test_staff_api import CSRF, inbound, logged_in


async def _customer_id_for(session_factory, conversation_id: UUID) -> UUID:
    async with session_factory() as s:
        return (
            await s.execute(
                text("SELECT customer_id FROM conversations WHERE id = :c"),
                {"c": conversation_id},
            )
        ).scalar_one()


async def test_link_unlink_symmetric_and_audited(app_client, session_factory):
    client, ctx, _, conn = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="agent"
    )
    msg_a = await inbound(session_factory, ctx, conn, visitor="v_link_a")
    msg_b = await inbound(session_factory, ctx, conn, visitor="v_link_b")
    cust_a = await _customer_id_for(session_factory, msg_a.conversation_id)
    cust_b = await _customer_id_for(session_factory, msg_b.conversation_id)

    # Link A -> B (201)
    r1 = await client.post(
        f"/api/v1/customers/{cust_a}/links",
        json={"other_customer_id": str(cust_b), "note": "  Cùng SĐT 0909  "},
        headers=CSRF,
    )
    assert r1.status_code == 201
    body = r1.json()
    assert body["note"] == "Cùng SĐT 0909"
    assert {body["customer_a_id"], body["customer_b_id"]} == {str(cust_a), str(cust_b)}

    # Idempotent duplicate link (200)
    r_dup = await client.post(
        f"/api/v1/customers/{cust_b}/links",
        json={"other_customer_id": str(cust_a)},
        headers=CSRF,
    )
    assert r_dup.status_code == 200

    # Symmetric read: A sees B's conversation, B sees A's conversation
    from_a = await client.get(f"/api/v1/customers/{cust_a}/linked-conversations")
    assert from_a.status_code == 200
    assert [c["customer_id"] for c in from_a.json()["linked_customers"]] == [str(cust_b)]
    assert [c["id"] for c in from_a.json()["conversations"]] == [str(msg_b.conversation_id)]

    from_b = await client.get(f"/api/v1/customers/{cust_b}/linked-conversations")
    assert from_b.status_code == 200
    assert [c["customer_id"] for c in from_b.json()["linked_customers"]] == [str(cust_a)]
    assert [c["id"] for c in from_b.json()["conversations"]] == [str(msg_a.conversation_id)]

    # Unlink from reverse direction (B -> A)
    del_res = await client.delete(f"/api/v1/customers/{cust_b}/links/{cust_a}", headers=CSRF)
    assert del_res.status_code == 204

    # Unlinking again returns 404
    del_again = await client.delete(f"/api/v1/customers/{cust_a}/links/{cust_b}", headers=CSRF)
    assert del_again.status_code == 404

    # Cleanly separated immediately
    after_a = await client.get(f"/api/v1/customers/{cust_a}/linked-conversations")
    assert after_a.status_code == 200
    assert after_a.json() == {"linked_customers": [], "conversations": []}

    # Audit signals recorded in learning_signals
    async with session_factory() as s:
        kinds = list(
            (
                await s.execute(
                    text(
                        "SELECT kind FROM learning_signals "
                        "WHERE tenant_id = :t AND kind IN ('customer_linked', 'customer_unlinked') "
                        "ORDER BY id ASC"
                    ),
                    {"t": ctx.tenant_id},
                )
            ).scalars()
        )
    assert kinds == ["customer_linked", "customer_unlinked"]


async def test_links_are_one_hop_not_transitive(app_client, session_factory):
    client, ctx, _, conn = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )
    msg_a = await inbound(session_factory, ctx, conn, visitor="v_hop_a")
    msg_b = await inbound(session_factory, ctx, conn, visitor="v_hop_b")
    msg_c = await inbound(session_factory, ctx, conn, visitor="v_hop_c")
    cust_a = await _customer_id_for(session_factory, msg_a.conversation_id)
    cust_b = await _customer_id_for(session_factory, msg_b.conversation_id)
    cust_c = await _customer_id_for(session_factory, msg_c.conversation_id)

    assert (
        await client.post(
            f"/api/v1/customers/{cust_a}/links",
            json={"other_customer_id": str(cust_b)},
            headers=CSRF,
        )
    ).status_code == 201
    assert (
        await client.post(
            f"/api/v1/customers/{cust_b}/links",
            json={"other_customer_id": str(cust_c)},
            headers=CSRF,
        )
    ).status_code == 201

    res_a = await client.get(f"/api/v1/customers/{cust_a}/linked-conversations")
    assert res_a.status_code == 200
    assert [c["customer_id"] for c in res_a.json()["linked_customers"]] == [str(cust_b)]
    assert [c["id"] for c in res_a.json()["conversations"]] == [str(msg_b.conversation_id)]


async def test_self_link_and_cross_tenant_isolation(app_client, session_factory):
    client_1, ctx_1, _, conn_1 = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )
    msg_1 = await inbound(session_factory, ctx_1, conn_1, visitor="v_iso_1")
    cust_1 = await _customer_id_for(session_factory, msg_1.conversation_id)

    client_2, ctx_2, _, conn_2 = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )
    msg_2 = await inbound(session_factory, ctx_2, conn_2, visitor="v_iso_2")
    cust_2 = await _customer_id_for(session_factory, msg_2.conversation_id)

    # Self-link rejected with 422
    self_res = await client_1.post(
        f"/api/v1/customers/{cust_1}/links",
        json={"other_customer_id": str(cust_1)},
        headers=CSRF,
    )
    assert self_res.status_code == 422

    # Cross-tenant link rejected with 404
    cross_res = await client_1.post(
        f"/api/v1/customers/{cust_1}/links",
        json={"other_customer_id": str(cust_2)},
        headers=CSRF,
    )
    assert cross_res.status_code == 404

    # Other tenant cannot read linked conversations (404)
    other_read = await client_2.get(f"/api/v1/customers/{cust_1}/linked-conversations")
    assert other_read.status_code == 404


async def test_erase_customer_pii_removes_customer_links(app_client, session_factory):
    client, ctx, _, conn = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )
    msg_a = await inbound(session_factory, ctx, conn, visitor="v_erase_a")
    msg_b = await inbound(session_factory, ctx, conn, visitor="v_erase_b")
    cust_a = await _customer_id_for(session_factory, msg_a.conversation_id)
    cust_b = await _customer_id_for(session_factory, msg_b.conversation_id)

    assert (
        await client.post(
            f"/api/v1/customers/{cust_a}/links",
            json={"other_customer_id": str(cust_b)},
            headers=CSRF,
        )
    ).status_code == 201

    erase = await client.post(f"/api/v1/customers/{cust_a}/erase-pii", headers=CSRF)
    assert erase.status_code == 200
    assert erase.json()["links_removed"] == 1

    # Link is gone from B's perspective as well
    res_b = await client.get(f"/api/v1/customers/{cust_b}/linked-conversations")
    assert res_b.status_code == 200
    assert res_b.json() == {"linked_customers": [], "conversations": []}
