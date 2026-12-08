import pytest
from django.core import mail

from apps.products.models import Product, SecurityStatusEvent
from apps.trust.models import IdentityConflict

from .conftest import BASE, laptop_payload, reg_product, staff

pytestmark = pytest.mark.django_db
REPORT = dict(kind="STOLEN", description="Taken from my bag on a matatu along Waiyaki Way.", incident_date="2026-11-01", location="Nairobi", police_reference="OB/123/26")


def sec(c, pid):
    return c.get(f"{BASE}/products/{pid}/").json()["statuses"]["security"]


def test_only_current_owner_can_report_and_status_is_allegation_until_confirmed(two_users):
    (_, _, ca), (_, _, cb) = two_users
    p = reg_product(ca)
    assert cb.post(f"{BASE}/products/{p['id']}/reports/", REPORT, format="json").status_code == 404
    r = ca.post(f"{BASE}/products/{p['id']}/reports/", REPORT, format="json")
    assert r.status_code == 201 and r.json()["status"] == "SUBMITTED"
    assert sec(ca, p["id"]) == "REPORTED_STOLEN"  # reported, not THEFT_CONFIRMED
    assert ca.post(f"{BASE}/products/{p['id']}/reports/", REPORT, format="json").status_code == 409
    assert SecurityStatusEvent.objects.filter(to_status="REPORTED_STOLEN").exists()


@pytest.mark.parametrize("over", [dict(description="short"), dict(incident_date="2999-01-01"), dict(kind="BROKEN"), dict(incident_date="nope")])
def test_report_validation(user_factory, over):
    _, _, c = user_factory()
    p = reg_product(c)
    assert c.post(f"{BASE}/products/{p['id']}/reports/", {**REPORT, **over}, format="json").status_code == 400


def test_public_passport_never_labels_unconfirmed_report_as_theft_or_names_reporter(user_factory, client):
    _, _, c = user_factory()
    p = reg_product(c)
    c.post(f"{BASE}/products/{p['id']}/reports/", REPORT, format="json")
    body = client.get(f"{BASE}/passport/{p['hakio_id']}/").json()
    assert body["statuses"]["security"] == "NOTICE" and "stolen" not in body["statuses"]["security_message"].lower()
    assert "amina" not in str(body) and "Waiyaki" not in str(body) and "OB/123" not in str(body)


def test_report_review_confirm_reject_and_rules(user_factory):
    owner, _, oc = user_factory()
    p = reg_product(oc)
    rep = oc.post(f"{BASE}/products/{p['id']}/reports/", REPORT, format="json").json()
    so, sc = staff(user_factory, "security_officer", "so@example.com", "so_one")
    url = f"{BASE}/staff/reports/{rep['id']}/review/"
    assert oc.post(url, {"decision": "confirm", "note": "ok"}, format="json").status_code == 403
    assert sc.post(url, {"decision": "confirm"}, format="json").status_code == 400  # reason required
    assert sc.post(url, {"decision": "bogus", "note": "x"}, format="json").status_code == 400
    assert sc.post(url, {"decision": "start"}, format="json").status_code == 200
    assert sc.get(f"{BASE}/staff/reports/").json()[0]["reporter"] == "amina_o"
    assert sc.post(url, {"decision": "confirm", "note": "Police OB verified"}, format="json").status_code == 200
    assert sec(oc, p["id"]) == "THEFT_CONFIRMED"
    assert sc.post(url, {"decision": "reject", "note": "x"}, format="json").status_code == 409  # already decided
    from apps.audit.models import AuditLog
    assert AuditLog.objects.filter(action="report.confirm", actor=so).exists()


def test_staff_cannot_review_own_report(user_factory):
    so, sc = staff(user_factory, "security_officer", "so@example.com", "so_one")
    p = reg_product(sc)
    rep = sc.post(f"{BASE}/products/{p['id']}/reports/", REPORT, format="json").json()
    assert sc.post(f"{BASE}/staff/reports/{rep['id']}/review/", {"decision": "confirm", "note": "me"}, format="json").status_code == 403


def test_rejected_report_clears_status_and_can_be_appealed_with_four_eyes(user_factory):
    _, _, oc = user_factory()
    p = reg_product(oc)
    rep = oc.post(f"{BASE}/products/{p['id']}/reports/", REPORT, format="json").json()
    s1, c1 = staff(user_factory, "security_officer", "s1@example.com", "sec_one")
    s2, c2 = staff(user_factory, "security_officer", "s2@example.com", "sec_two")
    c1.post(f"{BASE}/staff/reports/{rep['id']}/review/", {"decision": "reject", "note": "No evidence"}, format="json")
    assert sec(oc, p["id"]) == "CLEAR"
    assert oc.post(f"{BASE}/reports/{rep['id']}/appeal/", {"reason": "x"}, format="json").status_code == 400
    assert oc.post(f"{BASE}/reports/{rep['id']}/appeal/", {"reason": "I have the police abstract now"}, format="json").status_code == 200
    appeal = c1.get(f"{BASE}/staff/appeals/").json()[0]
    assert c1.post(f"{BASE}/staff/appeals/{appeal['id']}/review/", {"decision": "overturn", "note": "same reviewer"}, format="json").status_code == 403  # original reviewer can't decide
    assert c2.post(f"{BASE}/staff/appeals/{appeal['id']}/review/", {"decision": "overturn", "note": "Abstract provided"}, format="json").status_code == 200
    assert sec(oc, p["id"]) == "REPORTED_STOLEN"  # reopened


def test_withdraw_and_recovery_paths(user_factory):
    _, _, oc = user_factory()
    p = reg_product(oc)
    rep = oc.post(f"{BASE}/products/{p['id']}/reports/", {**REPORT, "kind": "LOST"}, format="json").json()
    assert sec(oc, p["id"]) == "REPORTED_LOST"
    assert oc.post(f"{BASE}/reports/{rep['id']}/withdraw/").status_code == 200
    assert sec(oc, p["id"]) == "CLEAR"
    rep2 = oc.post(f"{BASE}/products/{p['id']}/reports/", REPORT, format="json").json()
    assert oc.post(f"{BASE}/reports/{rep2['id']}/recover/", {"note": "Found it"}, format="json").status_code == 200  # unconfirmed: reporter closes it
    assert sec(oc, p["id"]) == "RECOVERED"
    rep3 = oc.post(f"{BASE}/products/{p['id']}/reports/", REPORT, format="json").json()
    sc = staff(user_factory, "security_officer", "so@example.com", "so_one")[1]
    sc.post(f"{BASE}/staff/reports/{rep3['id']}/review/", {"decision": "confirm", "note": "verified"}, format="json")
    assert oc.post(f"{BASE}/reports/{rep3['id']}/withdraw/").status_code == 409  # confirmed reports can't be withdrawn
    oc.post(f"{BASE}/reports/{rep3['id']}/recover/", {"note": "Police returned it"}, format="json")
    assert sec(oc, p["id"]) == "THEFT_CONFIRMED"  # still confirmed until staff approve
    assert sc.get(f"{BASE}/staff/reports/").json()[0]["recovery_requested"] is True
    assert sc.post(f"{BASE}/staff/reports/{rep3['id']}/review/", {"decision": "approve_recovery", "note": "Collected from station"}, format="json").status_code == 200
    assert sec(oc, p["id"]) == "RECOVERED"


def test_flags_never_change_status_but_staff_can_open_cases(two_users, user_factory):
    (_, _, ca), (_, _, cb) = two_users
    p = reg_product(ca)
    r = cb.post(f"{BASE}/passport/{p['hakio_id']}/flag/", {"reason": "The seller offered this at half price, no box."}, format="json")
    assert r.status_code == 201 and sec(ca, p["id"]) == "CLEAR"
    assert cb.post(f"{BASE}/passport/{p['hakio_id']}/flag/", {"reason": "The seller offered this at half price, no box."}, format="json").status_code == 409
    assert cb.post(f"{BASE}/passport/{p['hakio_id']}/flag/", {"reason": "short"}, format="json").status_code == 400
    so, sc = staff(user_factory, "security_officer", "so@example.com", "so_one")
    assert len(sc.get(f"{BASE}/staff/cases/").json()["flags"]) == 1
    case = sc.post(f"{BASE}/staff/products/{p['hakio_id']}/cases/", {"reason": "Multiple concerns"}, format="json").json()
    assert sec(ca, p["id"]) == "UNDER_REVIEW"
    assert sc.post(f"{BASE}/staff/cases/{case['id']}/close/", {"outcome": ""}, format="json").status_code == 400
    assert sc.post(f"{BASE}/staff/cases/{case['id']}/close/", {"outcome": "No issue found"}, format="json").status_code == 200
    assert sec(ca, p["id"]) == "CLEAR"


def test_conflict_resolution_dismiss_or_reassign(two_users, user_factory):
    (_, _, ca), (ub_tuple) = two_users
    ub, _, cb = ub_tuple
    p = reg_product(ca)
    cb.post(f"{BASE}/products/", laptop_payload(), format="json")
    c = IdentityConflict.objects.get()
    assert cb.post(f"{BASE}/conflicts/{c.id}/evidence/", {}, format="multipart").status_code == 400
    vo, vc = staff(user_factory, "verification_officer", "vo@example.com", "vo_one")
    assert cb.post(f"{BASE}/staff/conflicts/{c.id}/resolve/", {"resolution": "DISMISSED", "note": "x"}, format="json").status_code == 403
    assert vc.get(f"{BASE}/staff/conflicts/").json()[0]["current_owner"] == "@amina_o"
    assert vc.post(f"{BASE}/staff/conflicts/{c.id}/resolve/", {"resolution": "DISMISSED"}, format="json").status_code == 400
    assert vc.post(f"{BASE}/staff/conflicts/{c.id}/resolve/", {"resolution": "OWNERSHIP_TRANSFERRED", "note": "Receipt and photos match claimant; original registration was fraudulent"}, format="json").status_code == 200
    assert sec(cb, p["id"]) == "CLEAR"
    assert cb.get(f"{BASE}/products/{p['id']}/").json()["ownership"]["label"] == "@bola_k"
    assert ca.get(f"{BASE}/products/{p['id']}/").status_code == 404  # previous holder loses access
    assert cb.get(f"{BASE}/conflicts/").json()[0]["resolution"] == "OWNERSHIP_TRANSFERRED"


def test_open_conflict_blocks_listing_and_transfer(two_users):
    (_, _, ca), (_, _, cb) = two_users
    p = reg_product(ca)
    cb.post(f"{BASE}/products/", laptop_payload(), format="json")
    assert ca.post(f"{BASE}/products/{p['id']}/transfers/", {"to_username": "bola_k"}, format="json").status_code == 409
    el = ca.get(f"{BASE}/marketplace/products/{p['id']}/eligibility/").json()
    assert el["eligible"] is False and "open_identity_conflict" in el["reasons"]


def test_reports_are_private_to_owner_and_staff(two_users, user_factory):
    (_, _, ca), (_, _, cb) = two_users
    p = reg_product(ca)
    rep = ca.post(f"{BASE}/products/{p['id']}/reports/", REPORT, format="json").json()
    assert cb.post(f"{BASE}/reports/{rep['id']}/withdraw/").status_code == 404
    assert cb.get(f"{BASE}/reports/").json() == []
    assert cb.get(f"{BASE}/staff/reports/").status_code == 403


def test_owner_is_notified_of_conflict_without_claimant_identity(two_users):
    (_, _, ca), (_, _, cb) = two_users
    reg_product(ca)
    mail.outbox.clear()
    cb.post(f"{BASE}/products/", laptop_payload(), format="json")
    note = [n for n in ca.get(f"{BASE}/notifications/").json() if "identifier" in n["title"]][0]
    assert "bola" not in note["body"] and any("amina@example.com" in m.to for m in mail.outbox)
