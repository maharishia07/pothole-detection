"""Integration fixtures: real Supabase auth, database and storage; only the model's answer is scripted,
so each test decides what the camera "sees". The real model is tested in test_model.py."""

import io
import json
import random
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import numpy as np
import pytest
from PIL import Image

from app.ml.detector import Detection
from app.ml.second_look import Look

BOX = (0.3, 0.6, 0.6, 0.8)


class ScriptedDetector:
    version, provider = "scripted-for-tests", "none"

    def __init__(self):
        self.boxes = [BOX]
        self.confidence = 0.8
        self.faint_boxes = []  # what it only sees with a lower threshold

    def detect(self, image, threshold=None):
        return [Detection(b, self.confidence) for b in self.boxes] or [Detection(b, threshold) for b in self.faint_boxes if threshold]


class ScriptedSecondLook:
    def __init__(self):
        self.answer = Look(0.9, "a manhole cover on a road")
        self.whole = Look(0.1, "a wall")

    def look(self, image, found):
        return [self.answer] * len(found)

    def close_up(self, image):
        return self.whole, (0.2, 0.2, 0.8, 0.8)


def picture(seed=None) -> bytes:
    """A different blocky picture for each seed, so frames are not taken for repeats."""
    rng = np.random.default_rng(seed if seed is not None else random.randrange(2**32))
    small = Image.fromarray(rng.integers(0, 255, (24, 32, 3), dtype=np.uint8))
    buffer = io.BytesIO()
    small.resize((640, 480), Image.Resampling.NEAREST).save(buffer, "JPEG", quality=90)
    return buffer.getvalue()


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app()
    app.state.detector, app.state.second_look = ScriptedDetector(), ScriptedSecondLook()
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def detector(client):
    client.app.state.detector = ScriptedDetector()
    return client.app.state.detector


@pytest.fixture
def second_look(client):
    client.app.state.second_look = ScriptedSecondLook()
    yield client.app.state.second_look
    client.app.state.second_look = ScriptedSecondLook()


@pytest.fixture(scope="session")
def sql():
    from app.core import db

    def query(text, **params):
        with db.transaction() as conn:
            return db.rows(conn, text, **params)
    return query


class Person:
    def __init__(self, client, token, user_id):
        self.client, self.id, self.token = client, user_id, token
        self.headers = {"Authorization": f"Bearer {token}"}

    def get(self, url, **kw):
        return self.client.get(url, headers=self.headers, **kw)

    def post(self, url, **kw):
        return self.client.post(url, headers=self.headers, **kw)

    def patch(self, url, **kw):
        return self.client.patch(url, headers=self.headers, **kw)


@pytest.fixture(scope="session")
def department(sql):
    return sql("insert into departments (department_name) values (:n) returning id", n=f"Roads {uuid4()}")[0]["id"]


@pytest.fixture(scope="session")
def make_person(client, sql):
    def make(role="monitoring_user", department_id=None):
        answer = client.post("/api/auth/register", json={
            "email": f"{uuid4()}@example.com", "password": "correct-horse-battery", "name": "Test"})
        assert answer.status_code == 201, answer.text
        token = answer.json()["session"]["access_token"]
        user_id = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).json()["id"]
        if role != "monitoring_user":
            sql("update users set role = :r, department_id = :d where id = :i returning id", r=role, d=department_id, i=user_id)
        return Person(client, token, user_id)
    return make


@pytest.fixture(scope="session")
def driver(make_person):
    return make_person()


@pytest.fixture(scope="session")
def authority(make_person):
    return make_person("municipal_authority")


@pytest.fixture(scope="session")
def officer(make_person, department):
    return make_person("department_officer", department)


@pytest.fixture(scope="session")
def admin(make_person):
    return make_person("super_admin")


class Drive:
    """A phone on one stretch of road, far from every other test's road."""

    def __init__(self, person, place=None, started=None, source="vehicle"):
        self.person, self.at = person, started or datetime.now(UTC) - timedelta(minutes=30)
        self.lat, self.lng = place or (random.uniform(-60, 60), random.uniform(-170, 170))
        self.id = str(uuid4())
        answer = person.post("/api/sessions/start", json={
            "id": self.id, "source_type": source, "device_identifier": "test-phone", "started_at": self.at.isoformat()})
        assert answer.status_code == 201, answer.text

    def info(self, seconds=1, north_m=0, accuracy=5, gps_age=0, **kw):
        self.at += timedelta(seconds=seconds)
        return {"client_frame_id": str(uuid4()), "captured_at": self.at.isoformat(), "latitude": self.lat + north_m / 111_195,
                "longitude": self.lng, "gps_accuracy": accuracy, "gps_fixed_at": (self.at - timedelta(seconds=gps_age)).isoformat(), **kw}

    def send(self, info=None, image=None, **kw):
        return self.person.post("/api/detections/analyze", data={"session_id": self.id, "frame": json.dumps(info or self.info(**kw))},
                                files={"image": ("f.jpg", image or picture(), "image/jpeg")})

    def report(self, **kw):
        """Two frames confirm a pothole; returns its report."""
        self.send(**kw)
        answer = self.send(**kw).json()
        assert answer["status"] == "reported", answer
        return answer["reports"][0]


@pytest.fixture
def drive(detector, driver):
    return Drive(driver)
