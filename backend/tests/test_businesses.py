"""Business membership, RBAC, and multi-tenant isolation tests."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BusinessMember, MembershipStatus


def register(client, email, full_name="Test User"):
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


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def access_token(response) -> str:
    return response.json()["tokens"]["access_token"]


def user_id(response) -> int:
    return response.json()["user"]["id"]


def create_business(client, user_response, name="Test Business"):
    response = client.post(
        "/businesses",
        json={"name": name},
        headers=bearer(access_token(user_response)),
    )
    assert response.status_code == 201
    return response


def add_member(client, owner_response, business_id, email, role="STAFF"):
    return client.post(
        f"/businesses/{business_id}/members",
        json={"email": email, "role": role},
        headers=bearer(access_token(owner_response)),
    )


def test_create_business_requires_authentication(client):
    response = client.post("/businesses", json={"name": "No Auth"})

    assert response.status_code == 401


def test_create_business_creates_owner_membership(client, db_session: Session):
    owner = register(client, "owner@example.com", "Owner")

    response = create_business(client, owner, "Owner Gym")

    body = response.json()
    assert body["name"] == "Owner Gym"
    assert body["role"] == "BUSINESS_OWNER"
    assert body["status"] == "ACTIVE"

    membership = db_session.scalar(
        select(BusinessMember).where(
            BusinessMember.business_id == body["id"],
            BusinessMember.user_id == user_id(owner),
        )
    )
    assert membership is not None
    assert membership.role.value == "BUSINESS_OWNER"
    assert membership.status == MembershipStatus.ACTIVE


def test_list_my_businesses_only_returns_memberships(client):
    owner = register(client, "owner@example.com", "Owner")
    other = register(client, "other@example.com", "Other")
    create_business(client, owner, "First")
    create_business(client, owner, "Second")

    owner_response = client.get(
        "/businesses",
        headers=bearer(access_token(owner)),
    )
    other_response = client.get(
        "/businesses",
        headers=bearer(access_token(other)),
    )

    assert owner_response.status_code == 200
    assert [business["name"] for business in owner_response.json()] == [
        "First",
        "Second",
    ]
    assert other_response.status_code == 200
    assert other_response.json() == []


def test_user_can_belong_to_multiple_businesses(client):
    owner = register(client, "owner@example.com", "Owner")
    first = create_business(client, owner, "First").json()
    second = create_business(client, owner, "Second").json()

    for business in (first, second):
        response = client.get(
            f"/businesses/{business['id']}",
            headers=bearer(access_token(owner)),
        )
        assert response.status_code == 200
        assert response.json()["role"] == "BUSINESS_OWNER"


def test_non_member_cannot_read_business(client):
    owner = register(client, "owner@example.com", "Owner")
    outsider = register(client, "outsider@example.com", "Outsider")
    business = create_business(client, owner).json()

    response = client.get(
        f"/businesses/{business['id']}",
        headers=bearer(access_token(outsider)),
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Business not found."}


def test_owner_can_add_staff_member(client):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    business = create_business(client, owner).json()

    response = add_member(
        client,
        owner,
        business["id"],
        "staff@example.com",
        "STAFF",
    )

    assert response.status_code == 201
    assert response.json()["role"] == "STAFF"
    assert response.json()["user"]["email"] == "staff@example.com"

    read_response = client.get(
        f"/businesses/{business['id']}",
        headers=bearer(access_token(staff)),
    )
    assert read_response.status_code == 200

    members_response = client.get(
        f"/businesses/{business['id']}/members",
        headers=bearer(access_token(staff)),
    )
    assert members_response.status_code == 200
    assert len(members_response.json()) == 2


def test_customer_can_read_business_but_not_members(client):
    owner = register(client, "owner@example.com", "Owner")
    customer = register(client, "customer@example.com", "Customer")
    business = create_business(client, owner).json()
    add_member(client, owner, business["id"], "customer@example.com", "CUSTOMER")

    read_response = client.get(
        f"/businesses/{business['id']}",
        headers=bearer(access_token(customer)),
    )
    members_response = client.get(
        f"/businesses/{business['id']}/members",
        headers=bearer(access_token(customer)),
    )

    assert read_response.status_code == 200
    assert read_response.json()["role"] == "CUSTOMER"
    assert members_response.status_code == 403


def test_staff_cannot_add_members(client):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    business = create_business(client, owner).json()
    add_member(client, owner, business["id"], "staff@example.com", "STAFF")

    response = add_member(
        client,
        staff,
        business["id"],
        "owner@example.com",
        "CUSTOMER",
    )

    assert response.status_code == 403
    assert response.json() == {"detail": "Insufficient permissions."}


def test_customer_cannot_add_members(client):
    owner = register(client, "owner@example.com", "Owner")
    customer = register(client, "customer@example.com", "Customer")
    business = create_business(client, owner).json()
    add_member(client, owner, business["id"], "customer@example.com", "CUSTOMER")

    response = add_member(
        client,
        customer,
        business["id"],
        "owner@example.com",
        "STAFF",
    )

    assert response.status_code == 403


def test_duplicate_membership_is_rejected(client):
    owner = register(client, "owner@example.com", "Owner")
    register(client, "staff@example.com", "Staff")
    business = create_business(client, owner).json()

    first = add_member(client, owner, business["id"], "staff@example.com", "STAFF")
    second = add_member(client, owner, business["id"], "staff@example.com", "STAFF")

    assert first.status_code == 201
    assert second.status_code == 409


def test_unknown_member_email_is_rejected(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner).json()

    response = add_member(
        client,
        owner,
        business["id"],
        "missing@example.com",
        "STAFF",
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "User not found."}


def test_non_member_cannot_add_members(client):
    owner = register(client, "owner@example.com", "Owner")
    outsider = register(client, "outsider@example.com", "Outsider")
    business = create_business(client, owner).json()

    response = add_member(
        client,
        outsider,
        business["id"],
        "owner@example.com",
        "STAFF",
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Business not found."}


def test_owner_cannot_add_member_to_another_business(client):
    first_owner = register(client, "first@example.com", "First")
    second_owner = register(client, "second@example.com", "Second")
    first_business = create_business(client, first_owner, "First Biz").json()
    second_business = create_business(client, second_owner, "Second Biz").json()

    response = add_member(
        client,
        first_owner,
        second_business["id"],
        "second@example.com",
        "STAFF",
    )

    assert response.status_code == 404

    own_response = client.get(
        f"/businesses/{first_business['id']}",
        headers=bearer(access_token(first_owner)),
    )
    assert own_response.status_code == 200


def test_membership_payload_rejects_platform_fields(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner).json()

    response = client.post(
        f"/businesses/{business['id']}/members",
        json={
            "email": "owner@example.com",
            "role": "STAFF",
            "platform_role": "SUPER_ADMIN",
            "status": "ACTIVE",
        },
        headers=bearer(access_token(owner)),
    )

    assert response.status_code == 422


def test_membership_payload_rejects_platform_role_value(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner).json()

    response = client.post(
        f"/businesses/{business['id']}/members",
        json={"email": "owner@example.com", "role": "SUPER_ADMIN"},
        headers=bearer(access_token(owner)),
    )

    assert response.status_code == 422


def test_suspended_membership_cannot_access_business(
    client,
    db_session: Session,
):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    business = create_business(client, owner).json()
    add_member(client, owner, business["id"], "staff@example.com", "STAFF")

    membership = db_session.scalar(
        select(BusinessMember).where(
            BusinessMember.business_id == business["id"],
            BusinessMember.user_id == user_id(staff),
        )
    )
    membership.status = MembershipStatus.SUSPENDED
    db_session.commit()

    response = client.get(
        f"/businesses/{business['id']}",
        headers=bearer(access_token(staff)),
    )

    assert response.status_code == 404


def test_invited_membership_cannot_access_business(
    client,
    db_session: Session,
):
    owner = register(client, "owner@example.com", "Owner")
    invited = register(client, "invited@example.com", "Invited")
    business = create_business(client, owner).json()
    add_member(client, owner, business["id"], "invited@example.com", "STAFF")

    membership = db_session.scalar(
        select(BusinessMember).where(
            BusinessMember.business_id == business["id"],
            BusinessMember.user_id == user_id(invited),
        )
    )
    membership.status = MembershipStatus.INVITED
    db_session.commit()

    response = client.get(
        f"/businesses/{business['id']}",
        headers=bearer(access_token(invited)),
    )

    assert response.status_code == 404


def test_business_roles_are_scoped_per_business(client):
    alice = register(client, "alice@example.com", "Alice")
    bob = register(client, "bob@example.com", "Bob")

    alice_business = create_business(client, alice, "Alice Biz").json()
    bob_business = create_business(client, bob, "Bob Biz").json()

    add_member(client, bob, bob_business["id"], "alice@example.com", "CUSTOMER")

    alice_owner_view = client.get(
        f"/businesses/{alice_business['id']}",
        headers=bearer(access_token(alice)),
    )
    alice_customer_view = client.get(
        f"/businesses/{bob_business['id']}",
        headers=bearer(access_token(alice)),
    )
    alice_owner_members = client.get(
        f"/businesses/{alice_business['id']}/members",
        headers=bearer(access_token(alice)),
    )
    alice_customer_members = client.get(
        f"/businesses/{bob_business['id']}/members",
        headers=bearer(access_token(alice)),
    )

    assert alice_owner_view.json()["role"] == "BUSINESS_OWNER"
    assert alice_customer_view.json()["role"] == "CUSTOMER"
    assert alice_owner_members.status_code == 200
    assert alice_customer_members.status_code == 403


def test_business_name_validation(client):
    owner = register(client, "owner@example.com", "Owner")

    blank = client.post(
        "/businesses",
        json={"name": "   "},
        headers=bearer(access_token(owner)),
    )
    too_long = client.post(
        "/businesses",
        json={"name": "x" * 151},
        headers=bearer(access_token(owner)),
    )
    extra_field = client.post(
        "/businesses",
        json={"name": "Valid", "owner_id": 1},
        headers=bearer(access_token(owner)),
    )

    assert blank.status_code == 422
    assert too_long.status_code == 422
    assert extra_field.status_code == 422
