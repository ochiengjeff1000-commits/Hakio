from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import AccountStatus, LoginAttempt
from apps.authentication.models import UserSession

from .conftest import BASE, PASSWORD, give_role, last_code, login

pytestmark = pytest.mark.django_db
CLIENT_HDR = {"HTTP_X_HAKIO_CLIENT": "web"}
NEW_PW = "Another-Strong-Pass-42"


def me(client):
    return client.get(f"{BASE}/account/me/")


def test_login_with_email_and_username_case_insensitive(user_factory):
    user_factory()
    for ident in ["amina@example.com", "AMINA@EXAMPLE.COM", "amina_o", "Amina_O"]:
        r = login(APIClient(), ident)
        assert r.status_code == 200, ident
        assert r.json()["user"]["username"] == "amina_o"
        assert "hakio_refresh" in r.cookies


def test_invalid_credentials_are_indistinguishable(user_factory):
    user_factory()
    wrong_pw = login(APIClient(), "amina_o", "Wrong-password-123")
    unknown = login(APIClient(), "nobody_here", "Wrong-password-123")
    assert wrong_pw.status_code == unknown.status_code == 401
    assert wrong_pw.json()["error"]["message"] == unknown.json()["error"]["message"]
    assert LoginAttempt.objects.filter(success=False).count() == 2


def test_unverified_account_cannot_login_and_gets_new_code(client):
    from .conftest import individual_payload

    client.post(f"{BASE}/auth/register/individual/", individual_payload(), format="json")
    from apps.authentication.models import EmailOTP

    mail.outbox.clear()
    r = login(client, "amina@example.com")
    assert r.status_code == 403 and r.json()["error"]["code"] == "email_not_verified"
    assert len(mail.outbox) == 0  # the code from registration is still fresh (60s cooldown)
    EmailOTP.objects.update(created_at=timezone.now() - timedelta(seconds=61))
    login(client, "amina@example.com")
    assert len(mail.outbox) == 1


def test_login_lockout_after_repeated_failures(user_factory):
    user_factory()
    c = APIClient()
    for _ in range(5):
        assert login(c, "amina_o", "bad-password-0000").status_code == 401
    r = login(c, "amina_o", PASSWORD)  # even the right password is refused during lockout
    assert r.status_code == 429 and r.json()["error"]["code"] == "login_locked"


def test_logout_revokes_session_immediately(user_factory):
    user, access, c = user_factory()
    assert me(c).status_code == 200
    assert c.post(f"{BASE}/auth/logout/", **CLIENT_HDR).status_code == 200
    assert me(c).status_code == 401  # access token dies with its session, not at expiry
    assert UserSession.objects.get().revoked_reason == "logout"
    assert c.post(f"{BASE}/auth/refresh/", **CLIENT_HDR).status_code == 401


def test_unauthenticated_requests_are_rejected(client):
    for path in ["account/me/", "account/profile/", "auth/sessions/", "organizations/", "notifications/",
                 "verification/status/", "access/my-roles/"]:
        assert client.get(f"{BASE}/{path}").status_code == 401, path


def test_garbage_and_expired_access_tokens_rejected(user_factory):
    _, access, _ = user_factory()
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION="Bearer not.a.token")
    assert me(c).status_code == 401
    t = AccessToken(access)
    t.payload["exp"] = int((timezone.now() - timedelta(seconds=5)).timestamp())
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {t}")
    assert me(c).status_code == 401


def test_access_token_without_session_claim_rejected(user_factory):
    user, _, _ = user_factory()
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")
    assert me(c).status_code == 401


def test_refresh_rotates_token(user_factory):
    _, _, c = user_factory()
    old_cookie = c.cookies["hakio_refresh"].value
    r = c.post(f"{BASE}/auth/refresh/", **CLIENT_HDR)
    assert r.status_code == 200 and r.json()["access"]
    assert c.cookies["hakio_refresh"].value != old_cookie
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")
    assert me(c).status_code == 200


def test_refresh_needs_client_header(user_factory):
    _, _, c = user_factory()
    assert c.post(f"{BASE}/auth/refresh/").status_code == 403


def test_refresh_token_reuse_revokes_the_session(user_factory):
    _, _, c = user_factory()
    stolen = c.cookies["hakio_refresh"].value
    assert c.post(f"{BASE}/auth/refresh/", **CLIENT_HDR).status_code == 200
    UserSession.objects.update(rotated_at=timezone.now() - timedelta(seconds=30))  # past the race window
    attacker = APIClient()
    attacker.cookies["hakio_refresh"] = stolen
    assert attacker.post(f"{BASE}/auth/refresh/", **CLIENT_HDR).status_code == 401
    s = UserSession.objects.get()
    assert s.revoked_at and s.revoked_reason == "refresh_reuse"
    assert c.post(f"{BASE}/auth/refresh/", **CLIENT_HDR).status_code == 401  # legitimate holder is cut off too


def test_simultaneous_refresh_race_keeps_session(user_factory):
    _, _, c = user_factory()
    first = c.cookies["hakio_refresh"].value
    assert c.post(f"{BASE}/auth/refresh/", **CLIENT_HDR).status_code == 200
    other_tab = APIClient()
    other_tab.cookies["hakio_refresh"] = first
    r = other_tab.post(f"{BASE}/auth/refresh/", **CLIENT_HDR)
    assert r.status_code == 401 and r.json()["error"]["code"] == "refresh_race"
    assert UserSession.objects.get().revoked_at is None


def test_refresh_after_expiry_fails(user_factory):
    _, _, c = user_factory()
    UserSession.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert c.post(f"{BASE}/auth/refresh/", **CLIENT_HDR).status_code == 401


def test_password_reset_full_flow(user_factory):
    user, _, c = user_factory()
    anon = APIClient()
    mail.outbox.clear()
    assert anon.post(f"{BASE}/auth/password-reset/request/", {"email": "amina@example.com"}, format="json").status_code == 202
    code = last_code("amina@example.com")
    r = anon.post(f"{BASE}/auth/password-reset/verify/", {"email": "amina@example.com", "code": code}, format="json")
    assert r.status_code == 200
    token = r.json()["reset_token"]
    weak = anon.post(f"{BASE}/auth/password-reset/confirm/", {"reset_token": token, "password": "password1234",
                                                              "password_confirm": "password1234"}, format="json")
    assert weak.status_code == 400  # weak password doesn't burn the token
    ok = anon.post(f"{BASE}/auth/password-reset/confirm/", {"reset_token": token, "password": NEW_PW,
                                                            "password_confirm": NEW_PW}, format="json")
    assert ok.status_code == 200
    assert anon.post(f"{BASE}/auth/password-reset/confirm/", {"reset_token": token, "password": NEW_PW,
                                                              "password_confirm": NEW_PW}, format="json").status_code == 400
    assert login(APIClient(), "amina_o", PASSWORD).status_code == 401
    assert login(APIClient(), "amina_o", NEW_PW).status_code == 200
    assert me(c).status_code == 401  # reset signs out every existing device
    assert any("password was reset" in m.subject.lower() for m in mail.outbox)


def test_password_reset_does_not_reveal_accounts(user_factory):
    user_factory()
    mail.outbox.clear()
    a = APIClient().post(f"{BASE}/auth/password-reset/request/", {"email": "amina@example.com"}, format="json")
    n = len(mail.outbox)
    b = APIClient().post(f"{BASE}/auth/password-reset/request/", {"email": "ghost@example.com"}, format="json")
    assert a.status_code == b.status_code == 202 and a.json() == b.json()
    assert n == 1 and len(mail.outbox) == 1
    wrong = APIClient().post(f"{BASE}/auth/password-reset/verify/", {"email": "ghost@example.com", "code": "123456"}, format="json")
    assert wrong.status_code == 400


def test_password_reset_with_wrong_code(user_factory):
    user_factory()
    anon = APIClient()
    anon.post(f"{BASE}/auth/password-reset/request/", {"email": "amina@example.com"}, format="json")
    real = last_code("amina@example.com")
    bad = "000000" if real != "000000" else "111111"
    assert anon.post(f"{BASE}/auth/password-reset/verify/", {"email": "amina@example.com", "code": bad}, format="json").status_code == 400


def test_password_change(user_factory):
    user, _, c1 = user_factory()
    c2 = APIClient()
    c2_data = login(c2, "amina_o").json()
    c2.credentials(HTTP_AUTHORIZATION=f"Bearer {c2_data['access']}")
    url = f"{BASE}/account/password/change/"
    assert c1.post(url, {"current_password": "nope", "password": NEW_PW, "password_confirm": NEW_PW}, format="json").status_code == 400
    assert c1.post(url, {"current_password": PASSWORD, "password": NEW_PW, "password_confirm": "x"}, format="json").status_code == 400
    assert c1.post(url, {"current_password": PASSWORD, "password": "password1234", "password_confirm": "password1234"}, format="json").status_code == 400
    mail.outbox.clear()
    assert c1.post(url, {"current_password": PASSWORD, "password": NEW_PW, "password_confirm": NEW_PW}, format="json").status_code == 200
    assert me(c1).status_code == 200  # current device stays signed in
    assert me(c2).status_code == 401  # other devices are signed out
    assert login(APIClient(), "amina_o", NEW_PW).status_code == 200
    assert any("password was changed" in m.subject.lower() for m in mail.outbox)


def test_suspended_account_is_cut_off_everywhere(user_factory):
    user, _, c = user_factory()
    from apps.accounts.services import change_status

    change_status(user, AccountStatus.SUSPENDED, None, "test")
    assert me(c).status_code == 401
    assert c.post(f"{BASE}/auth/refresh/", **CLIENT_HDR).status_code == 401
    r = login(APIClient(), "amina_o")
    assert r.status_code == 403 and r.json()["error"]["code"] == "account_suspended"


def test_under_review_can_read_but_not_change_shared_state(user_factory):
    user, _, c = user_factory()
    user.status = AccountStatus.UNDER_REVIEW
    user.save()
    assert me(c).status_code == 200
    assert c.post(f"{BASE}/access/role-requests/", {"role": "buyer"}, format="json").status_code == 403


def test_deactivate_and_recover(user_factory):
    user, _, c = user_factory()
    assert c.post(f"{BASE}/account/deactivate/", {"password": "wrong"}, format="json").status_code == 400
    assert c.post(f"{BASE}/account/deactivate/", {"password": PASSWORD}, format="json").status_code == 200
    assert me(c).status_code == 401
    r = login(APIClient(), "amina_o")
    assert r.status_code == 403 and r.json()["error"]["details"]["can_recover"] is True
    anon = APIClient()
    mail.outbox.clear()
    anon.post(f"{BASE}/auth/recover/request/", {"email": "amina@example.com"}, format="json")
    rec = anon.post(f"{BASE}/auth/recover/confirm/", {"email": "amina@example.com", "code": last_code("amina@example.com")}, format="json")
    assert rec.status_code == 200
    assert login(APIClient(), "amina_o").status_code == 200


def test_admin_deactivated_account_cannot_self_recover(user_factory):
    from apps.accounts.services import change_status

    user, _, _ = user_factory()
    change_status(user, AccountStatus.DEACTIVATED, None, "policy")
    mail.outbox.clear()
    APIClient().post(f"{BASE}/auth/recover/request/", {"email": "amina@example.com"}, format="json")
    assert not mail.outbox


def test_email_change_flow(user_factory):
    user, _, c = user_factory()
    mail.outbox.clear()
    url = f"{BASE}/account/email-change/"
    assert c.post(url, {"new_email": "new@example.com", "password": "bad"}, format="json").status_code == 400
    assert c.post(url, {"new_email": "new@example.com", "password": PASSWORD}, format="json").status_code == 202
    code = last_code("new@example.com")
    assert c.post(url + "confirm/", {"new_email": "new@example.com", "code": "000000" if code != "000000" else "111111"}, format="json").status_code == 400
    assert c.post(url + "confirm/", {"new_email": "new@example.com", "code": code}, format="json").status_code == 200
    user.refresh_from_db()
    assert user.email == "new@example.com" and user.email_verified_at
    assert any(m.to == ["amina@example.com"] for m in mail.outbox)  # old address is alerted
    assert login(APIClient(), "new@example.com").status_code == 200
    assert login(APIClient(), "amina@example.com").status_code == 401


def test_email_change_to_taken_address_looks_identical(user_factory):
    user_factory()
    other_user, _, other_c = user_factory(email="bola@example.com", username="bola_k")
    free = other_c.post(f"{BASE}/account/email-change/", {"new_email": "free@example.com", "password": PASSWORD}, format="json")
    taken = other_c.post(f"{BASE}/account/email-change/", {"new_email": "amina@example.com", "password": PASSWORD}, format="json")
    assert free.status_code == taken.status_code == 202 and free.json().keys() == taken.json().keys()
    other_user.refresh_from_db()
    assert other_user.email == "bola@example.com"


def test_session_management(user_factory):
    user, _, c1 = user_factory()
    c2 = APIClient()
    d2 = login(c2, "amina_o", PASSWORD).json()
    c2.credentials(HTTP_AUTHORIZATION=f"Bearer {d2['access']}")
    rows = c1.get(f"{BASE}/auth/sessions/").json()
    assert len(rows) == 2 and sum(r["current"] for r in rows) == 1
    other = next(r for r in rows if not r["current"])
    assert c1.delete(f"{BASE}/auth/sessions/{other['id']}/").status_code == 204
    assert me(c2).status_code == 401 and me(c1).status_code == 200
    assert c1.post(f"{BASE}/auth/sessions/revoke-others/").json()["revoked"] == 0


def test_cannot_revoke_someone_elses_session(user_factory):
    user_factory()
    _, _, other = user_factory(email="bola@example.com", username="bola_k")
    sid = UserSession.objects.filter(user__username="amina_o").first().id
    assert other.delete(f"{BASE}/auth/sessions/{sid}/").status_code == 404
