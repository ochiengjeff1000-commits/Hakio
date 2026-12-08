import pytest
from rest_framework.test import APIClient

from apps.organizations.models import Organization, OrganizationMember

from .conftest import BASE, PASSWORD, business_payload, give_role, last_code, login

pytestmark = pytest.mark.django_db


def make_business(owner_email="ops@nairobidevices.example", username="nairobi_devices", **over):
    c = APIClient()
    r = c.post(f"{BASE}/auth/register/business/", business_payload(email=owner_email, username=username, **over), format="json")
    assert r.status_code == 202, r.content
    v = c.post(f"{BASE}/auth/verify-email/", {"email": owner_email, "code": last_code(owner_email)}, format="json").json()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {v['access']}")
    return c, v["user"]["organizations"][0]["id"]


def add_member(owner_client, org_id, member_client, ident, role="employee"):
    assert owner_client.post(f"{BASE}/organizations/{org_id}/members/", {"identifier": ident, "role": role}, format="json").status_code == 202
    inv = member_client.get(f"{BASE}/organizations/invitations/").json()
    assert inv, "invitation missing"
    assert member_client.post(f"{BASE}/organizations/invitations/{inv[0]['id']}/respond/", {"accept": True}, format="json").status_code == 200


def test_business_user_lands_with_owner_membership(user_factory):
    c, org_id = make_business()
    org = c.get(f"{BASE}/organizations/{org_id}/").json()
    assert org["my_role"] == "owner" and org["verification_status"] == "NOT_STARTED"
    assert "org.members.manage" in org["my_permissions"]


def test_multi_member_organization_with_separate_logins(user_factory):
    owner, org_id = make_business()
    _, _, emp = user_factory(email="emp@example.com", username="emp_one")
    add_member(owner, org_id, emp, "emp_one")
    members = owner.get(f"{BASE}/organizations/{org_id}/members/").json()
    assert {m["username"] for m in members} == {"nairobi_devices", "emp_one"}
    assert OrganizationMember.objects.filter(organization_id=org_id, status="ACTIVE").count() == 2
    assert emp.get(f"{BASE}/organizations/{org_id}/").json()["my_role"] == "employee"


def test_invite_answer_is_identical_for_unknown_accounts(user_factory):
    owner, org_id = make_business()
    _, _, _ = user_factory(email="emp@example.com", username="emp_one")
    url = f"{BASE}/organizations/{org_id}/members/"
    a = owner.post(url, {"identifier": "emp_one", "role": "employee"}, format="json")
    b = owner.post(url, {"identifier": "ghost_user", "role": "employee"}, format="json")
    assert a.status_code == b.status_code == 202 and a.json() == b.json()


def test_employee_has_read_only_access(user_factory):
    owner, org_id = make_business()
    _, _, emp = user_factory(email="emp@example.com", username="emp_one")
    _, _, other = user_factory(email="oth@example.com", username="oth_two")
    add_member(owner, org_id, emp, "emp_one")
    assert emp.get(f"{BASE}/organizations/{org_id}/members/").status_code == 403
    assert emp.post(f"{BASE}/organizations/{org_id}/members/", {"identifier": "oth_two", "role": "employee"}, format="json").status_code == 403
    assert emp.patch(f"{BASE}/organizations/{org_id}/", {"phone": "+254 700 999 888"}, format="json").status_code == 403
    assert emp.post(f"{BASE}/organizations/{org_id}/verification/", {}, format="json").status_code == 403


def test_non_members_cannot_see_organization(user_factory):
    owner, org_id = make_business()
    _, _, stranger = user_factory(email="x@example.com", username="stranger1")
    assert stranger.get(f"{BASE}/organizations/{org_id}/").status_code == 404
    assert stranger.get(f"{BASE}/organizations/{org_id}/members/").status_code == 404
    assert stranger.patch(f"{BASE}/organizations/{org_id}/", {"phone": "+254 700 999 888"}, format="json").status_code == 404
    assert stranger.get(f"{BASE}/organizations/").json() == []


def test_member_of_one_org_cannot_touch_another(user_factory):
    owner_a, org_a = make_business()
    owner_b, org_b = make_business("b@example.com", "biz_b", legal_name="B Ltd", registration_number="B-1")
    assert owner_a.get(f"{BASE}/organizations/{org_b}/").status_code == 404
    assert owner_a.patch(f"{BASE}/organizations/{org_b}/", {"phone": "+254 700 999 888"}, format="json").status_code == 404


def test_role_rank_prevents_escalation_inside_org(user_factory):
    owner, org_id = make_business()
    _, _, admin = user_factory(email="adm@example.com", username="adm_one")
    _, _, emp = user_factory(email="emp@example.com", username="emp_one")
    add_member(owner, org_id, admin, "adm_one", "admin")
    add_member(owner, org_id, emp, "emp_one", "employee")
    url = f"{BASE}/organizations/{org_id}/members/"
    members = {m["username"]: m["id"] for m in owner.get(url).json()}
    assert admin.post(url, {"identifier": "emp_one", "role": "admin"}, format="json").status_code == 403  # equal rank
    assert admin.post(url, {"identifier": "emp_one", "role": "owner"}, format="json").status_code == 403
    assert admin.patch(f"{url}{members['emp_one']}/", {"role": "admin"}, format="json").status_code == 403
    assert admin.patch(f"{url}{members['nairobi_devices']}/", {"role": "employee"}, format="json").status_code == 403  # can't demote owner
    assert admin.delete(f"{url}{members['nairobi_devices']}/").status_code == 403
    assert admin.delete(f"{url}{members['adm_one']}/").status_code == 403  # nor remove self
    assert admin.patch(f"{url}{members['emp_one']}/", {"role": "manager"}, format="json").status_code == 200
    assert owner.delete(f"{url}{members['emp_one']}/").status_code == 204
    assert emp.get(f"{BASE}/organizations/{org_id}/").status_code == 404  # removed members lose access at once


def test_declined_invitation_grants_nothing(user_factory):
    owner, org_id = make_business()
    _, _, emp = user_factory(email="emp@example.com", username="emp_one")
    owner.post(f"{BASE}/organizations/{org_id}/members/", {"identifier": "emp_one", "role": "employee"}, format="json")
    inv = emp.get(f"{BASE}/organizations/invitations/").json()[0]
    assert emp.get(f"{BASE}/organizations/{org_id}/").status_code == 404  # an invite isn't membership
    emp.post(f"{BASE}/organizations/invitations/{inv['id']}/respond/", {"accept": False}, format="json")
    assert emp.get(f"{BASE}/organizations/{org_id}/").status_code == 404


def test_legal_identity_fields_are_not_editable(user_factory):
    owner, org_id = make_business()
    r = owner.patch(f"{BASE}/organizations/{org_id}/", {"legal_name": "Evil Corp", "registration_number": "X", "phone": "+254 700 999 888"}, format="json")
    assert r.status_code == 200
    org = Organization.objects.get(pk=org_id)
    assert org.legal_name == "Nairobi Devices Ltd" and org.registration_number == "PVT-2020-1234" and org.phone == "+254 700 999 888"


def test_organization_verification_is_a_separate_reviewed_workflow(user_factory):
    owner, org_id = make_business()
    reviewer, _, rc = user_factory(email="vo@example.com", username="vo_one")
    give_role(reviewer, "verification_officer")
    url = f"{BASE}/organizations/{org_id}/verification/"
    assert owner.post(url, {"note": "Cert attached offline"}, format="json").status_code == 201
    assert owner.post(url, {}, format="json").status_code == 409
    assert Organization.objects.get(pk=org_id).verification_status == "PENDING"
    review = f"{BASE}/admin/organizations/{org_id}/verification/"
    assert owner.post(review, {"decision": "approve"}, format="json").status_code == 403  # owners can't self-approve
    assert rc.post(review, {"decision": "reject"}, format="json").status_code == 400  # reason required
    assert rc.post(review, {"decision": "reject", "note": "Number mismatch"}, format="json").status_code == 200
    assert Organization.objects.get(pk=org_id).verification_status == "REJECTED"
    assert owner.post(url, {}, format="json").status_code == 201  # may resubmit after rejection
    assert rc.post(review, {"decision": "approve"}, format="json").status_code == 200
    assert Organization.objects.get(pk=org_id).verification_status == "VERIFIED"
    assert owner.get(f"{BASE}/verification/status/").json()["organizations"][0]["status"] == "VERIFIED"


def test_reviewer_who_belongs_to_org_cannot_review_it(user_factory):
    owner, org_id = make_business()
    reviewer, _, rc = user_factory(email="vo@example.com", username="vo_one")
    give_role(reviewer, "verification_officer")
    add_member(owner, org_id, rc, "vo_one", "manager")
    owner.post(f"{BASE}/organizations/{org_id}/verification/", {}, format="json")
    assert rc.post(f"{BASE}/admin/organizations/{org_id}/verification/", {"decision": "approve"}, format="json").status_code == 403
