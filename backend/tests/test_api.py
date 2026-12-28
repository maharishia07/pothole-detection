import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.core.config import get_settings
from app.ml.second_look import Look
from tests.conftest import BOX, Drive, picture

pytestmark = pytest.mark.integration


def move(person, complaint_id, **change):
    seen = person.get(f"/api/complaints/{complaint_id}").json()
    return person.patch(f"/api/complaints/{complaint_id}", json={"expected_updated_at": seen["updated_at"], **change})


def resolve(authority, complaint_id, department):
    assert move(authority, complaint_id, status="assigned", assigned_department_id=str(department)).status_code == 200
    assert move(authority, complaint_id, status="in_progress").status_code == 200
    assert move(authority, complaint_id, status="resolved").status_code == 200


# --- From frame to complaint ---------------------------------------------------------------------

def test_two_frames_make_one_complaint_with_everything_saved(drive, authority):
    first_info = drive.info()
    first = drive.send(first_info).json()
    assert first["status"] == "candidate" and first["detections"][0]["box"] == pytest.approx(list(BOX))
    second = drive.send().json()
    assert second["status"] == "reported" and second["reports"][0]["is_new"]

    c = authority.get(f"/api/complaints/{second['reports'][0]['complaint_id']}").json()
    assert c["complaint_number"].startswith("PTH-") and c["status"] == "pending" and c["source_type"] == "vehicle"
    assert (c["latitude"], c["longitude"], c["gps_accuracy"]) == pytest.approx((drive.lat, drive.lng, 5))
    assert datetime.fromisoformat(c["first_detected_at"]) == datetime.fromisoformat(first_info["captured_at"])
    assert c["severity"] in ("low", "medium", "high") and len(c["severity_reasons"]) >= 3 and len(c["detections"]) == 2
    history = authority.get(f"/api/complaints/{c['id']}/history").json()["items"]
    assert [(h["new_status"], h["updated_by_name"]) for h in history] == [("pending", "System")]


def test_first_and_last_seen_come_from_all_pictures_not_the_best_one(drive, detector, authority):
    detector.confidence = 0.6
    first = drive.info()
    drive.send(first)
    detector.confidence = 0.9
    last = drive.info()
    c = authority.get(f"/api/complaints/{drive.send(last).json()['reports'][0]['complaint_id']}").json()
    assert c["confidence"] == pytest.approx(0.9)
    assert [datetime.fromisoformat(c[k]) for k in ("first_detected_at", "last_detected_at")] == [
        datetime.fromisoformat(i["captured_at"]) for i in (first, last)]


def test_one_sighting_or_poor_gps_makes_no_complaint(drive, sql):
    assert drive.send().json()["status"] == "candidate"
    for bad in ({"accuracy": 80}, {"gps_age": 60}):
        answer = drive.send(**bad).json()
        assert answer["status"] == "location_rejected" and answer["message"] and answer["detections"]
    assert sql("select count(*) as n from detections where session_id = :s and complaint_id is not null", s=drive.id)[0]["n"] == 0


def test_long_look_at_one_pothole_counts_once(drive, authority):
    report = drive.report()
    for _ in range(4):
        assert drive.send().json()["status"] == "candidate"
    assert authority.get(f"/api/complaints/{report['complaint_id']}").json()["detection_count"] == 1


def test_doubtful_spot_is_reported_but_marked(drive, second_look, make_person, authority, sql):
    second_look.answer = Look(0.02, "food")
    report = drive.report()
    path = f"/api/complaints/{report['complaint_id']}"
    c = authority.get(path).json()
    assert c["doubt"] == "food" and c["status"] == "pending"
    alerts = sql("select message from notifications where complaint_id = :c", c=c["id"])
    assert alerts and all("doubtful" in a["message"] for a in alerts)
    # A convincing sighting settles it, and a later doubtful one does not bring it back.
    for answer in (Look(0.9, "a wall"), Look(0.02, "food")):
        second_look.answer = answer
        Drive(make_person(), (drive.lat, drive.lng)).report()
        assert authority.get(path).json()["doubt"] is None


def test_close_up_on_foot_is_reported(make_person, detector, second_look, authority):
    detector.boxes, second_look.whole = [], Look(0.8, "a wall")
    person = make_person()
    assert Drive(person).send().json()["status"] == "no_pothole", "from a vehicle the detector decides alone"

    c = authority.get(f"/api/complaints/{Drive(person, source='smartphone').report()['complaint_id']}").json()
    assert c["severity"] == "medium" and "size is unknown" in c["severity_reasons"][0]
    assert c["confidence"] == pytest.approx(0.8) and c["doubt"] is None

    detector.faint_boxes = [(0.45, 0.45, 0.5, 0.5)]
    c = authority.get(f"/api/complaints/{Drive(person, source='smartphone').report()['complaint_id']}").json()
    assert c["severity"] == "low" and c["detections"][0]["bounding_box"] == pytest.approx([0.45, 0.45, 0.5, 0.5])

    second_look.whole = Look(0.4, "a wall")
    assert Drive(person, source="smartphone").send().json()["status"] == "no_pothole"


def send_report(person, place, count=1, **data):
    fields = {"report_id": str(uuid4()), "latitude": place[0], "longitude": place[1], "gps_accuracy": 8,
              "located_at": datetime.now(UTC).isoformat(), **data}
    return person.post("/api/reports", data=fields, files=[("images", ("f.jpg", picture(), "image/jpeg")) for _ in range(count)])


def test_uploaded_picture_is_reported_at_once_and_only_once(drive, make_person, authority):
    person, place, report_id = make_person(), (drive.lat, drive.lng), str(uuid4())
    first = send_report(person, place, 3, report_id=report_id).json()
    assert first["status"] == "reported" and first["reports"][0]["is_new"]
    assert send_report(person, place, 3, report_id=report_id).json() == first, "a repeated upload changes nothing"
    assert send_report(make_person(), place, report_id=report_id).status_code == 409
    c = authority.get(f"/api/complaints/{first['reports'][0]['complaint_id']}").json()
    assert c["detection_count"] == 1 and c["doubt"] is None and c["image_url"] and c["annotated_image_url"]
    # The same pothole seen from the phone app joins it.
    assert drive.report()["complaint_id"] == c["id"]


def test_upload_the_models_do_not_recognise(drive, detector, make_person, authority, sql):
    detector.boxes = []
    person, place, report_id = make_person(), (drive.lat, drive.lng), str(uuid4())
    assert send_report(person, place, report_id=report_id).json()["status"] == "no_pothole"
    assert sql("select count(*) as n from monitoring_sessions where id = :i", i=report_id)[0]["n"] == 0
    sent = send_report(person, place, report_id=report_id, send_anyway="true").json()
    c = authority.get(f"/api/complaints/{sent['reports'][0]['complaint_id']}").json()
    assert (c["doubt"], c["confidence"], c["severity"], c["status"]) == ("not recognised", 0, "medium", "pending")


def test_report_sent_later_keeps_its_own_time_and_place(drive, make_person, authority):
    taken = (datetime.now(UTC) - timedelta(days=3)).isoformat()
    sent = send_report(make_person(), (drive.lat, drive.lng), located_at=taken).json()
    c = authority.get(f"/api/complaints/{sent['reports'][0]['complaint_id']}").json()
    assert datetime.fromisoformat(c["first_detected_at"]) == datetime.fromisoformat(taken)
    assert (c["latitude"], c["longitude"]) == pytest.approx((drive.lat, drive.lng))


def test_bad_uploads_are_refused(drive, client, make_person):
    person, place = make_person(), (drive.lat, drive.lng)
    assert "30 m is needed" in send_report(person, place, gps_accuracy=80).json()["detail"]
    assert send_report(person, place, 7).status_code == 422
    assert send_report(person, (0, 0)).status_code == 422
    assert send_report(person, (95, 0)).status_code == 422
    for days in (-1, 15):
        assert send_report(person, place, located_at=(datetime.now(UTC) - timedelta(days=days)).isoformat()).status_code == 422
    assert client.post("/api/reports").status_code == 401


def test_without_a_second_look_nothing_is_doubted(drive, second_look, client, authority):
    client.app.state.second_look = None
    assert authority.get(f"/api/complaints/{drive.report()['complaint_id']}").json()["doubt"] is None


def test_another_user_updates_the_same_complaint(drive, make_person, authority):
    first = drive.report()
    second = Drive(make_person(), (drive.lat, drive.lng)).report(north_m=4)
    assert second["complaint_id"] == first["complaint_id"] and not second["is_new"]
    assert authority.get(f"/api/complaints/{first['complaint_id']}").json()["detection_count"] == 2


def test_two_potholes_in_one_picture_and_down_the_road(drive, detector):
    detector.boxes = [(0.05, 0.6, 0.2, 0.7), (0.75, 0.6, 0.95, 0.7)]
    drive.send()
    reports = drive.send().json()["reports"]
    assert len({r["complaint_id"] for r in reports}) == 2 and all(r["is_new"] for r in reports)
    detector.boxes = [BOX]
    assert Drive(drive.person, (drive.lat + 35 / 111_195, drive.lng)).report()["is_new"]


def test_phones_passing_together_create_one_complaint(drive, make_person):
    drives = [drive, *(Drive(make_person(), (drive.lat, drive.lng)) for _ in range(3))]
    for d in drives:
        d.send()
    with ThreadPoolExecutor(4) as pool:
        reports = [a.json()["reports"][0] for a in pool.map(lambda d: d.send(), drives)]
    assert len({r["complaint_id"] for r in reports}) == 1 and sum(r["is_new"] for r in reports) == 1


def test_retried_frame_is_not_counted_twice(drive):
    info, image = drive.info(), picture()
    assert drive.send(info, image).json() == drive.send(info, image).json()
    assert drive.send().json()["status"] == "reported"


def test_offline_batch_keeps_capture_time_and_place(drive, authority):
    infos = [drive.info(), drive.info()]
    assert drive.person.post("/api/sessions/stop", json={"id": drive.id, "ended_at": drive.at.isoformat()}).status_code == 200
    late = {**drive.info(), "captured_at": datetime.now(UTC).isoformat()}  # not part of this session
    answer = drive.person.post("/api/detections/batch", data={"session_id": drive.id, "frames": json.dumps([late, *reversed(infos)])},
                               files=[("images", ("f.jpg", picture(), "image/jpeg")) for _ in range(3)])
    results = {r["client_frame_id"]: r for r in answer.json()["results"]}
    assert not results[late["client_frame_id"]]["ok"]
    report = results[infos[1]["client_frame_id"]]["result"]["reports"][0]
    c = authority.get(f"/api/complaints/{report['complaint_id']}").json()
    assert datetime.fromisoformat(c["first_detected_at"]) == datetime.fromisoformat(infos[0]["captured_at"])
    assert c["latitude"] == pytest.approx(drive.lat)


def test_repeated_pothole_after_repair_reopens_but_old_frames_do_not(drive, authority, department, detector):
    waiting = Drive(drive.person, (drive.lat, drive.lng), datetime.now(UTC) - timedelta(minutes=20))
    report = drive.report()
    resolve(authority, report["complaint_id"], department)
    assert waiting.report()["complaint_id"] == report["complaint_id"]
    assert authority.get(f"/api/complaints/{report['complaint_id']}").json()["status"] == "resolved"
    Drive(drive.person, (drive.lat, drive.lng), datetime.now(UTC)).report()
    c = authority.get(f"/api/complaints/{report['complaint_id']}").json()
    assert (c["status"], c["reopen_count"], c["resolved_at"]) == ("reopened", 1, None)


def test_bad_frames_are_refused(drive):
    assert drive.send(image=b"not an image").status_code == 422
    assert drive.send(drive.info(latitude=91)).status_code == 422
    assert drive.send({**drive.info(), "captured_at": "2099-01-01T00:00:00Z"}).status_code == 422
    assert drive.send(image=b"x" * (get_settings().max_image_bytes + 1)).status_code == 413


# --- Who may do what -----------------------------------------------------------------------------

def test_everything_needs_a_sign_in(client):
    for route in client.app.routes:
        path = getattr(route, "path", "")
        if path.startswith("/api/") and path not in ("/api/auth/login", "/api/auth/register", "/api/files"):
            for method in route.methods - {"HEAD", "OPTIONS"}:
                url = path.replace("{complaint_id}", str(uuid4())).replace("{user_id}", str(uuid4()))
                url = url.replace("{notification_id}", str(uuid4())).replace("{verification_id}", str(uuid4()))
                assert client.request(method, url).status_code == 401, f"{method} {path}"
    assert client.get("/api/complaints", headers={"Authorization": "Bearer a.b.c"}).status_code == 401


def test_monitoring_user_cannot_reach_authority_data(drive, driver, make_person):
    report = drive.report()
    for url in ("/api/complaints", f"/api/complaints/{report['complaint_id']}", "/api/analytics/overview", "/api/users"):
        assert driver.get(url).status_code == 403
    assert driver.patch(f"/api/complaints/{report['complaint_id']}", json={}).status_code == 403
    stranger = make_person()
    assert stranger.post("/api/detections/analyze", data={"session_id": drive.id, "frame": json.dumps(drive.info())},
                         files={"image": ("f.jpg", picture(), "image/jpeg")}).status_code == 404
    assert stranger.get("/api/sessions").json()["total"] == 0


def test_officer_sees_only_their_department(drive, officer, authority, department):
    report = drive.report()
    url = f"/api/complaints/{report['complaint_id']}"
    assert officer.get(url).status_code == 404
    assert move(authority, report["complaint_id"], status="assigned", assigned_department_id=str(department)).status_code == 200
    assert officer.get(url).status_code == 200
    assert move(officer, report["complaint_id"], severity="high").status_code == 403
    assert move(officer, report["complaint_id"], status="rejected", remarks="no").status_code == 403
    assert move(officer, report["complaint_id"], status="in_progress").status_code == 200


def test_sign_up_cannot_choose_a_role(client):
    import httpx

    s = get_settings()
    data = httpx.post(f"{s.supabase_url}/auth/v1/signup", headers={"apikey": s.supabase_publishable_key}, json={
        "email": f"{uuid4()}@example.com", "password": "correct-horse-battery", "data": {"role": "super_admin", "name": "x"}}).json()
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"}).json()
    assert me["role"] == "monitoring_user"


def test_browser_key_cannot_write_and_reads_follow_the_role(drive, driver, authority):
    """Straight to the database's public REST API, going around ours."""
    import httpx

    s, report = get_settings(), drive.report()

    def rest(person, method, path, **kw):
        return httpx.request(method, f"{s.supabase_url}/rest/v1/{path}",
                             headers={"apikey": s.supabase_publishable_key, **(person.headers if person else {})}, **kw)
    row = f"complaints?id=eq.{report['complaint_id']}"
    assert len(rest(authority, "GET", row).json()) == 1
    assert rest(driver, "GET", row).json() == []
    assert rest(None, "GET", row).status_code in (401, 403)
    for person in (driver, authority):
        assert rest(person, "PATCH", row, json={"status": "resolved"}).status_code == 403
        assert rest(person, "DELETE", row).status_code == 403
        assert rest(person, "PATCH", f"users?id=eq.{person.id}", json={"role": "super_admin"}).status_code == 403
        assert rest(person, "GET", "audit_log").status_code == 403
    listing = httpx.post(f"{s.supabase_url}/storage/v1/object/list/evidence", json={"prefix": ""},
                         headers={"apikey": s.supabase_publishable_key, **driver.headers})
    assert listing.status_code >= 400 or listing.json() == []


def test_deactivated_account_stops_at_once(make_person, admin):
    person = make_person()
    assert admin.patch(f"/api/users/{person.id}", json={"role": "monitoring_user", "is_active": False}).status_code == 200
    assert person.get("/api/auth/me").status_code == 403
    assert admin.patch(f"/api/users/{admin.id}", json={"role": "monitoring_user"}).status_code == 409


def test_wrong_password_and_rate_limit(client, monkeypatch):
    body = {"email": f"{uuid4()}@example.com", "password": "wrong-password-1"}
    assert client.post("/api/auth/login", json=body).status_code == 401
    monkeypatch.setattr(get_settings(), "rate_auth_per_min", 0)
    answer = client.post("/api/auth/login", json=body)
    assert answer.status_code == 429 and answer.headers["retry-after"] == "60"


def test_sign_in_limit_uses_the_proxy_address_only_behind_vercel(client, monkeypatch, sql):
    address = f"test-{uuid4()}"

    def tries():
        client.post("/api/auth/login", json={"email": f"{uuid4()}@example.com", "password": "wrong-password-1"},
                    headers={"X-Vercel-Forwarded-For": address})
        return sql("select coalesce(sum(hits), 0) as n from rate_limits where bucket = :b", b=f"auth-ip:{address}")[0]["n"]
    assert tries() == 0  # without the proxy anyone could write this header
    monkeypatch.setattr(get_settings(), "behind_vercel", True)
    assert tries() == 1


def test_upkeep_needs_its_secret(client, monkeypatch):
    def call(secret):
        return client.get("/api/upkeep", headers={"Authorization": f"Bearer {secret}"}).status_code
    assert call("") == 401  # no secret is set, so nobody may
    monkeypatch.setattr(get_settings(), "cron_secret", "a-long-random-text")
    assert (call("wrong"), call("a-long-random-text")) == (401, 200)


def test_every_transaction_has_its_settings(sql):
    found = sql("select current_setting('statement_timeout') as t, current_setting('timezone') as z, current_setting('search_path') as p")[0]
    assert (found["t"], found["z"].lower(), found["p"]) == ("15s", "utc", "public, extensions")


# --- Authority work ------------------------------------------------------------------------------

def test_status_changes_persist_with_history(drive, authority, department):
    report = drive.report()
    assert move(authority, report["complaint_id"], status="resolved").status_code == 409
    resolve(authority, report["complaint_id"], department)
    c = authority.get(f"/api/complaints/{report['complaint_id']}").json()
    assert c["status"] == "resolved" and c["resolved_at"]
    steps = [h for h in authority.get(f"/api/complaints/{c['id']}/history").json()["items"] if h["event_type"] == "status"]
    assert [h["new_status"] for h in steps] == ["pending", "assigned", "in_progress", "resolved"]
    assert steps[-1]["updated_by_name"] == "Test"


def test_two_people_editing_at_once(drive, authority):
    url = f"/api/complaints/{drive.report()['complaint_id']}"
    seen = authority.get(url).json()["updated_at"]
    assert authority.patch(url, json={"expected_updated_at": seen, "status": "verified"}).status_code == 200
    assert authority.patch(url, json={"expected_updated_at": seen, "status": "rejected", "remarks": "x"}).status_code == 409


def test_manual_severity_is_kept(drive, authority, detector):
    report = drive.report()
    assert move(authority, report["complaint_id"], severity="low").json()["severity_source"] == "manual"
    detector.boxes = [(0.0, 0.3, 1.0, 1.0)]
    Drive(drive.person, (drive.lat, drive.lng)).report()
    assert authority.get(f"/api/complaints/{report['complaint_id']}").json()["severity"] == "low"


def test_filters_and_search(drive, authority):
    report = drive.report()
    found = authority.get("/api/complaints", params={"search": report["complaint_number"].lower()}).json()
    assert found["total"] == 1 and found["items"][0]["image_url"].startswith("http")
    assert authority.get("/api/complaints", params={"search": "%"}).json()["total"] == 0
    assert authority.get("/api/complaints", params={"search": report["complaint_number"], "status": "resolved"}).json()["total"] == 0
    assert authority.get("/api/complaints", params={"status": ["pending", "verified"], "limit": 1}).json()["total"] >= 1
    assert authority.get("/api/complaints", params={"sort": "id; drop table complaints"}).status_code == 422
    assert any(p["id"] == report["complaint_id"] for p in authority.get("/api/complaints/map").json()["items"])


def test_evidence_link_opens_and_original_is_private(drive, authority):
    import httpx

    c = authority.get(f"/api/complaints/{drive.report()['complaint_id']}").json()
    for link in (c["image_url"], c["annotated_image_url"]):
        assert httpx.get(link).headers["content-type"] == "image/jpeg"
    assert httpx.get(c["image_url"].split("?")[0]).status_code >= 400


def test_repair_verification(drive, authority, department, detector):
    report = drive.report()

    def upload():
        return authority.post("/api/verification/upload", data={"complaint_id": report["complaint_id"]},
                              files={"image": ("after.jpg", picture(), "image/jpeg")})
    assert upload().status_code == 409
    resolve(authority, report["complaint_id"], department)
    detector.boxes = []
    unclear = upload().json()
    assert unclear["verification_result"] == "inconclusive", "another scene without a pothole proves nothing"
    detector.boxes = [BOX]
    visible = upload().json()
    assert visible["verification_result"] == "pothole_visible"
    assert authority.get(f"/api/complaints/{report['complaint_id']}").json()["status"] == "resolved", "a person decides"
    url = f"/api/verification/{visible['id']}/review"
    assert authority.post(url, json={"decision": "not_repaired"}).json()["complaint_reopened"]
    assert authority.post(url, json={"decision": "confirmed_repaired"}).status_code == 409
    assert authority.get(f"/api/complaints/{report['complaint_id']}").json()["status"] == "reopened"


def test_analytics_come_from_the_data(drive, authority, officer, driver):
    before = authority.get("/api/analytics/overview").json()
    for metres in (0, 60, 120):
        Drive(driver, (drive.lat + metres / 111_195, drive.lng)).report()
    after = authority.get("/api/analytics/overview").json()
    assert after["total"] == before["total"] + 3 and after["new_today"] >= 3
    clusters = authority.get("/api/analytics/hotspots", params={"radius_m": 80}).json()["clusters"]
    assert any(abs(c["latitude"] - drive.lat) < 0.01 and c["complaints"] == 3 for c in clusters)
    trend = authority.get("/api/analytics/trends", params={"periods": 7}).json()["items"]
    assert len(trend) == 7 and trend[-1]["reported"] == after["new_today"]
    assert sum(i["total"] for i in authority.get("/api/analytics/severity").json()["items"]) == after["total"]
    assert sum(i["total"] for i in authority.get("/api/analytics/areas").json()["areas"]) == after["total"]
    assert officer.get("/api/analytics/overview").json()["total"] < after["total"]


def test_notifications(drive, authority):
    report = drive.report()
    box = authority.get("/api/notifications", params={"unread_only": True}).json()
    mine = next(n for n in box["items"] if n["complaint_id"] == report["complaint_id"])
    assert authority.patch(f"/api/notifications/{mine['id']}/read").status_code == 204
    assert authority.get("/api/notifications").json()["unread"] == box["unread"] - 1
    assert drive.person.patch(f"/api/notifications/{mine['id']}/read").status_code == 404


# --- Running it ----------------------------------------------------------------------------------

def test_audit_log_is_append_only(drive, authority, sql):
    move(authority, drive.report()["complaint_id"], status="verified")
    assert sql("select count(*) as n from audit_log where action = 'complaint.update'")[0]["n"] >= 1
    for statement in ("delete from audit_log returning id", "update audit_log set action = 'x' returning id"):
        with pytest.raises(Exception, match="append-only"):
            sql(statement)


def test_clean_up_keeps_evidence(drive, sql):
    from app.maintenance import clean_up

    report = drive.report()
    loose = Drive(drive.person)
    loose.send()
    sql("update detections set created_at = now() - interval '30 days' where session_id in (:a, :b) returning id", a=drive.id, b=loose.id)
    clean_up()
    assert sql("select count(*) as n from detections where complaint_id = :c", c=report["complaint_id"])[0]["n"] == 2
    assert sql("select count(*) as n from detections where session_id = :s", s=loose.id)[0]["n"] == 0


def test_missing_address_is_looked_up_again(drive, sql, monkeypatch):
    from app import maintenance
    from app.gps import geocode

    report = drive.report()
    sql("update complaints set geocode_status = 'failed', created_at = now() - interval '1 hour' where id = :id returning id",
        id=report["complaint_id"])
    monkeypatch.setattr(geocode, "reverse_geocode", lambda **_: ("done", {"address": "Sardar Patel Road, Adyar", "area": "Adyar"}))
    maintenance.retry_addresses()
    found = sql("select geocode_status, address, area, city from complaints where id = :id", id=report["complaint_id"])[0]
    assert dict(found) == {"geocode_status": "done", "address": "Sardar Patel Road, Adyar", "area": "Adyar", "city": None}


def test_health_and_request_id(client):
    assert client.get("/ready").json()["ready"]
    answer = client.get("/health", headers={"X-Request-ID": "abcdef-123456"})
    assert answer.headers["x-request-id"] == "abcdef-123456"
    assert client.get("/health", headers={"X-Request-ID": "bad id\t{}"}).headers["x-request-id"] != "bad id\t{}"
