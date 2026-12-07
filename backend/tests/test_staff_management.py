"""Staff-membership management, role, and privilege tests (Phase 3)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BusinessMember, MembershipStatus, User, UserRole


def register(client, email, full_name="User"):
    response = client.post(
        "/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": "securepass123",
        },
    )
    assert response.status_code == 201
    return response


def bearer(response) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {response.json()['tokens']['access_token']}"
    }


def user_id(response) -> int:
    return response.json()["user"]["id"]


def create_business(client, owner, name="Staff Biz"):
    response = client.post(
        "/businesses",
        json={"name": name},
        headers=bearer(owner),
    )
    assert response.status_code == 201
    return response.json()


def add_member(client, owner, business_id, email, role="STAFF", status="ACTIVE"):
    return client.post(
        f"/businesses/{business_id}/members",
        json={"email": email, "role": role, "status": status},
        headers=bearer(owner),
    )


def get_membership(db_session: Session, business_id: int, target_user_id: int):
    return db_session.scalar(
        select(BusinessMember).where(
            BusinessMember.business_id == business_id,
            BusinessMember.user_id == target_user_id,
        )
    )


def test_owner_adds_staff_and_lists_staff(client):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    customer = register(client, "customer@example.com", "Customer")
    business = create_business(client, owner)

    assert add_member(client, owner, business["id"], "staff@example.com").status_code == 201
    assert (
        add_member(client, owner, business["id"], "customer@example.com", "CUSTOMER").status_code
        == 201
    )

    staff_response = client.get(
        f"/businesses/{business['id']}/staff",
        headers=bearer(staff),
    )
    assert staff_response.status_code == 200
    roles = {row["role"] for row in staff_response.json()}
    emails = {row["user"]["email"] for row in staff_response.json()}

    assert roles <= {"BUSINESS_OWNER", "STAFF"}
    assert "customer@example.com" not in emails
    assert {"owner@example.com", "staff@example.com"} <= emails


def test_invited_member_is_activated_later(client):
    owner = register(client, "owner@example.com", "Owner")
    invited = register(client, "invited@example.com", "Invited")
    business = create_business(client, owner)

    invite = add_member(
        client,
        owner,
        business["id"],
        "invited@example.com",
        "STAFF",
        status="INVITED",
    )
    assert invite.status_code == 201
    assert invite.json()["status"] == "INVITED"

    before = client.get(
        f"/businesses/{business['id']}",
        headers=bearer(invited),
    )
    assert before.status_code == 404

    activate = client.patch(
        f"/businesses/{business['id']}/members/{user_id(invited)}",
        json={"status": "ACTIVE"},
        headers=bearer(owner),
    )
    assert activate.status_code == 200
    assert activate.json()["status"] == "ACTIVE"

    after = client.get(
        f"/businesses/{business['id']}",
        headers=bearer(invited),
    )
    assert after.status_code == 200


def test_staff_and_customer_cannot_manage_members(client):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    customer = register(client, "customer@example.com", "Customer")
    business = create_business(client, owner)
    add_member(client, owner, business["id"], "staff@example.com")
    add_member(client, owner, business["id"], "customer@example.com", "CUSTOMER")

    patch_by_staff = client.patch(
        f"/businesses/{business['id']}/members/{user_id(customer)}",
        json={"role": "STAFF"},
        headers=bearer(staff),
    )
    delete_by_customer = client.delete(
        f"/businesses/{business['id']}/members/{user_id(staff)}",
        headers=bearer(customer),
    )

    assert patch_by_staff.status_code == 403
    assert delete_by_customer.status_code == 403


def test_owner_cannot_modify_own_membership(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)

    response = client.patch(
        f"/businesses/{business['id']}/members/{user_id(owner)}",
        json={"status": "SUSPENDED"},
        headers=bearer(owner),
    )
    delete = client.delete(
        f"/businesses/{business['id']}/members/{user_id(owner)}",
        headers=bearer(owner),
    )

    assert response.status_code == 403
    assert delete.status_code == 403


def test_change_role_and_deactivate_membership(client):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    business = create_business(client, owner)
    add_member(client, owner, business["id"], "staff@example.com")

    demote = client.patch(
        f"/businesses/{business['id']}/members/{user_id(staff)}",
        json={"role": "CUSTOMER"},
        headers=bearer(owner),
    )
    assert demote.status_code == 200
    assert demote.json()["role"] == "CUSTOMER"

    customer_members = client.get(
        f"/businesses/{business['id']}/members",
        headers=bearer(staff),
    )
    assert customer_members.status_code == 403

    suspend = client.patch(
        f"/businesses/{business['id']}/members/{user_id(staff)}",
        json={"status": "SUSPENDED"},
        headers=bearer(owner),
    )
    assert suspend.status_code == 200
    assert suspend.json()["status"] == "SUSPENDED"

    blocked = client.get(
        f"/businesses/{business['id']}",
        headers=bearer(staff),
    )
    assert blocked.status_code == 404


def test_remove_membership_keeps_user_account(client, db_session: Session):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    business = create_business(client, owner)
    add_member(client, owner, business["id"], "staff@example.com")

    response = client.delete(
        f"/businesses/{business['id']}/members/{user_id(staff)}",
        headers=bearer(owner),
    )

    assert response.status_code == 204
    assert get_membership(db_session, business["id"], user_id(staff)) is None

    db_session.expire_all()
    user = db_session.get(User, user_id(staff))
    assert user is not None
    assert user.is_active is True

    me = client.get("/auth/me", headers=bearer(staff))
    assert me.status_code == 200


def test_remove_unknown_member_returns_404(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)

    response = client.delete(
        f"/businesses/{business['id']}/members/999999",
        headers=bearer(owner),
    )

    assert response.status_code == 404


def test_cross_tenant_member_management_is_blocked(client):
    owner_a = register(client, "a@example.com", "A")
    owner_b = register(client, "b@example.com", "B")
    staff_b = register(client, "staff-b@example.com", "Staff B")
    business_a = create_business(client, owner_a, "A Biz")
    business_b = create_business(client, owner_b, "B Biz")
    add_member(client, owner_b, business_b["id"], "staff-b@example.com")

    response = client.patch(
        f"/businesses/{business_a['id']}/members/{user_id(staff_b)}",
        json={"role": "STAFF"},
        headers=bearer(owner_a),
    )

    assert response.status_code == 404


def test_membership_cannot_assign_platform_role(client):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    business = create_business(client, owner)
    add_member(client, owner, business["id"], "staff@example.com")

    response = client.patch(
        f"/businesses/{business['id']}/members/{user_id(staff)}",
        json={"role": "SUPER_ADMIN"},
        headers=bearer(owner),
    )

    assert response.status_code == 422


def test_membership_changes_do_not_alter_platform_identity(
    client,
    db_session: Session,
):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    business = create_business(client, owner)
    add_member(client, owner, business["id"], "staff@example.com")

    client.patch(
        f"/businesses/{business['id']}/members/{user_id(staff)}",
        json={"role": "BUSINESS_OWNER"},
        headers=bearer(owner),
    )

    db_session.expire_all()
    user = db_session.get(User, user_id(staff))
    assert user.role == UserRole.CUSTOMER
    membership = get_membership(db_session, business["id"], user_id(staff))
    assert membership.role.value == "BUSINESS_OWNER"


def test_add_member_rejects_invalid_initial_status(client):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    business = create_business(client, owner)

    response = add_member(
        client,
        owner,
        business["id"],
        "staff@example.com",
        "STAFF",
        status="SUSPENDED",
    )

    assert response.status_code == 422


def test_duplicate_staff_membership_rejected(client):
    owner = register(client, "owner@example.com", "Owner")
    register(client, "staff@example.com", "Staff")
    business = create_business(client, owner)

    first = add_member(client, owner, business["id"], "staff@example.com")
    second = add_member(client, owner, business["id"], "staff@example.com")

    assert first.status_code == 201
    assert second.status_code == 409

    db_session_rows = client.get(
        f"/businesses/{business['id']}/members",
        headers=bearer(owner),
    ).json()
    assert len(db_session_rows) == 2


def test_suspended_membership_status_constant_is_used(db_session: Session):
    assert MembershipStatus.SUSPENDED.value == "SUSPENDED"
