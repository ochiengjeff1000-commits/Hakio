import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.access.models import Role, RoleRequest, UserRole
from apps.access.services import has_platform_permission
from apps.accounts.models import AccountStatus
from apps.audit.models import AppendOnlyError, AuditLog

from .conftest import BASE, PASSWORD, give_role, login

pytestmark = pytest.mark.django_db
User = get_user_model()


def staff(user_factory, slug, email, username):
    user, _, c = user_factory(email=email, username=username)
    give_role(user, slug)
    return user, c


def test_normal_user_cannot_reach_staff_endpoints(user_factory):
    user, _, c = user_factory()
    fake_id = "00000000-0000-0000-0000-000000000001"
    assert c.get(f"{BASE}/admin/users/").status_code == 403
    assert c.post(f"{BASE}/admin/users/{fake_id}/status/", {"status": "SUSPENDED", "reason": "x"}, format="json").status_code == 403
    assert c.get(f"{BASE}/admin/organizations/").status_code == 403
    assert c.post(f"{BASE}/access/users/{user.id}/roles/", {"role": "platform_admin"}, format="json").status_code == 403
    assert c.get(f"{BASE}/access/role-requests/?scope=review").status_code == 403


def test_self_service_roles_and_instant_grant(user_factory):
    user, _, c = user_factory()
    r = c.post(f"{BASE}/access/role-requests/", {"role": "seller"}, format="json")
    assert r.status_code == 201 and r.json()["status"] == "APPROVED"
    assert UserRole.objects.filter(user=user, role__slug="seller", status="ACTIVE").exists()
    assert c.post(f"{BASE}/access/role-requests/", {"role": "seller"}, format="json").status_code == 409


@pytest.mark.parametrize("slug", ["platform_admin", "super_admin", "security_officer", "support_staff", "nope"])
def test_users_cannot_request_privileged_platform_roles(user_factory, slug):
    user, _, c = user_factory()
    assert c.post(f"{BASE}/access/role-requests/", {"role": slug}, format="json").status_code == 400
    assert not UserRole.objects.filter(user=user, role__slug=slug).exists()


def test_industry_roles_need_approval_and_are_never_auto_granted(user_factory):
    user, _, c = user_factory()
    r = c.post(f"{BASE}/access/role-requests/", {"role": "manufacturer", "reason": "We build laptops"}, format="json")
    assert r.status_code == 201 and r.json()["status"] == "PENDING"
    assert not UserRole.objects.filter(user=user, role__slug="manufacturer").exists()
    rq = c.post(f"{BASE}/access/role-requests/", {"role": "inspector"}, format="json").json()
    assert rq["status"] == "PENDING"  # privileged industry role


def test_role_request_review_flow_and_escalation_guards(user_factory):
    user, _, c = user_factory()
    officer, oc = staff(user_factory, "verification_officer", "vo@example.com", "vo_one")
    req = c.post(f"{BASE}/access/role-requests/", {"role": "manufacturer"}, format="json").json()
    url = f"{BASE}/access/role-requests/{req['id']}/review/"
    assert c.post(url, {"decision": "approve"}, format="json").status_code == 403  # can't approve your own
    assert oc.get(f"{BASE}/access/role-requests/?scope=review").json()[0]["id"] == req["id"]
    assert oc.post(url, {"decision": "maybe"}, format="json").status_code == 400
    assert oc.post(url, {"decision": "approve"}, format="json").status_code == 200
    assert UserRole.objects.filter(user=user, role__slug="manufacturer", status="ACTIVE").exists()
    assert oc.post(url, {"decision": "approve"}, format="json").status_code == 404  # already resolved
    assert AuditLog.objects.filter(action="role.request_approved").exists()


def test_reviewer_cannot_approve_own_request(user_factory):
    officer, oc = staff(user_factory, "verification_officer", "vo@example.com", "vo_one")
    req = oc.post(f"{BASE}/access/role-requests/", {"role": "retailer"}, format="json").json()
    assert oc.post(f"{BASE}/access/role-requests/{req['id']}/review/", {"decision": "approve"}, format="json").status_code == 403


def test_platform_admin_role_assignment_limits(user_factory):
    target, _, _ = user_factory()
    admin, ac = staff(user_factory, "platform_admin", "pa@example.com", "pa_one")
    url = f"{BASE}/access/users/{target.id}/roles/"
    assert ac.post(url, {"role": "inspector"}, format="json").status_code == 201
    assert ac.post(url, {"role": "super_admin"}, format="json").status_code == 403  # no escalation to super admin
    assert ac.post(url, {"role": "security_officer"}, format="json").status_code == 403  # platform roles need a super admin
    assert ac.post(f"{BASE}/access/users/{admin.id}/roles/", {"role": "buyer"}, format="json").status_code == 403  # not self
    assert not UserRole.objects.filter(user=target, role__slug="super_admin").exists()
    assert AuditLog.objects.filter(action="role.assign_denied").count() == 3
    assert ac.delete(f"{url}inspector/").status_code == 204
    assert not has_platform_permission(target, "accounts.manage_status")


def test_super_admin_can_assign_platform_roles(user_factory):
    target, _, _ = user_factory()
    sup, sc = staff(user_factory, "super_admin", "su@example.com", "su_one")
    assert sc.post(f"{BASE}/access/users/{target.id}/roles/", {"role": "support_staff"}, format="json").status_code == 201
    assert has_platform_permission(target, "accounts.view_users")
    assert not has_platform_permission(target, "accounts.manage_status")


def test_revoked_role_loses_permissions_immediately(user_factory):
    user, _, c = user_factory()
    give_role(user, "support_staff")
    assert c.get(f"{BASE}/admin/users/").status_code == 200
    UserRole.objects.filter(user=user).update(status="REVOKED")
    assert c.get(f"{BASE}/admin/users/").status_code == 403


def test_status_management_is_permissioned_and_audited(user_factory):
    target, _, tc = user_factory()
    officer, oc = staff(user_factory, "security_officer", "so@example.com", "so_one")
    url = f"{BASE}/admin/users/{target.id}/status/"
    assert oc.post(url, {"status": "SUSPENDED"}, format="json").status_code == 400  # reason required
    assert oc.post(url, {"status": "BANNED", "reason": "x"}, format="json").status_code == 400
    assert oc.post(f"{BASE}/admin/users/{officer.id}/status/", {"status": "SUSPENDED", "reason": "x"}, format="json").status_code == 403
    assert oc.post(url, {"status": "SUSPENDED", "reason": "Fraud report #12"}, format="json").status_code == 200
    target.refresh_from_db()
    assert target.status == AccountStatus.SUSPENDED and target.status_reason == "Fraud report #12"
    log = AuditLog.objects.get(action="account.status_changed", target_id=str(target.id))
    assert log.actor_id == officer.id and log.metadata["new"] == "SUSPENDED"
    assert tc.get(f"{BASE}/account/me/").status_code == 401
    assert oc.post(url, {"status": "ACTIVE", "reason": "Cleared"}, format="json").status_code == 200
    assert login(APIClient(), "amina_o").status_code == 200


def test_staff_accounts_are_protected_from_non_superusers(user_factory):
    sup, _, _ = user_factory(email="su@example.com", username="su_one")
    sup.is_staff = True
    sup.save()
    officer, oc = staff(user_factory, "security_officer", "so@example.com", "so_one")
    assert oc.post(f"{BASE}/admin/users/{sup.id}/status/", {"status": "SUSPENDED", "reason": "x"}, format="json").status_code == 403


def test_audit_log_is_append_only(user_factory):
    user_factory()
    entry = AuditLog.objects.first()
    entry.action = "tampered"
    with pytest.raises(AppendOnlyError):
        entry.save()
    with pytest.raises(AppendOnlyError):
        entry.delete()


def test_user_search_returns_no_sensitive_fields(user_factory):
    user_factory()
    _, sc = staff(user_factory, "support_staff", "ss@example.com", "ss_one")
    row = sc.get(f"{BASE}/admin/users/?q=amina").json()[0]
    assert set(row) == {"id", "email", "username", "status", "account_type", "email_verified"}


def test_staff_overview_needs_a_platform_role_and_shows_only_permitted_blocks(client, user_factory):
    from tests.conftest import staff
    _, _, normal = user_factory(email="n@example.com", username="norma_n")
    assert normal.get("/api/v1/staff/overview/").status_code == 403
    _, mod = staff(user_factory, "marketplace_moderator", "m@example.com", "mod_m")
    d = mod.get("/api/v1/staff/overview/").json()
    assert "marketplace" in d and "users" in d and "organizations" not in d


def test_make_admin_command_grants_role_and_django_admin_access(user_factory):
    from django.core.management import call_command
    u, _, _ = user_factory(email="boss@example.com", username="boss_b")
    call_command("make_admin", "boss@example.com")
    u.refresh_from_db()
    assert u.is_staff and u.is_superuser
