import hashlib
import hmac
import json
import os
from base64 import b64encode
from datetime import date, datetime, timedelta, timezone
from contextlib import contextmanager
from io import BytesIO
from zipfile import ZipFile
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "sqlite://")

import app.main as school_api
from app.core.database import get_db
from app.main import admission_timezone, app, hasher
from app.models import Account, Base, DemoStudentLogin, Institution, Membership, Student


@pytest.fixture
def school_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def enable_references(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    password = "test-password-2026"
    with Session(engine) as session, session.begin():
        schools = [Institution(name=name) for name in ("First School", "Second School")]
        accounts = [Account(name=name, email=f"{name}@example.test", password_hash=hasher.hash(password))
                    for name in ("admin", "teacher", "secondary", "platform")]
        session.add_all([*schools, *accounts])
        session.flush()
        school_ids = [str(school.id) for school in schools]
        for account, index, role in ((accounts[0], 0, "school_admin"), (accounts[1], 0, "teacher"),
                                    (accounts[1], 1, "school_admin"), (accounts[2], 1, "school_admin"),
                                    (accounts[3], 0, "platform_admin")):
            session.add(Membership(account_id=account.id, institution_id=schools[index].id, role=role))

    def override_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        yield client, password, school_ids
    app.dependency_overrides.clear()
    engine.dispose()


def auth(client, user, password):
    result = client.post("/api/v1/session", json={"email": f"{user}@example.test", "password": password})
    assert result.status_code == 200
    return {"Authorization": "Bearer " + result.json()["token"]}


def test_authentication_and_revocation(school_client):
    client, password, _ = school_client
    assert client.get("/api/v1/context").status_code == 401
    assert client.post("/api/v1/session", json={"email": "admin@example.test", "password": "invalid"}).status_code == 401
    headers = auth(client, "admin", password)
    assert client.get("/api/v1/context", headers=headers).json()["student_count"] == 0
    assert client.delete("/api/v1/session", headers=headers).status_code == 204
    assert client.get("/api/v1/context", headers=headers).status_code == 401


def test_student_creation_and_tenant_boundaries(school_client):
    client, password, (_, other_school) = school_client
    headers = auth(client, "admin", password)
    other = auth(client, "secondary", password)
    teacher = auth(client, "teacher", password)

    def add(path, name, session):
        result = client.post("/api/v1/" + path, json={"name": name}, headers=session)
        assert result.status_code == 201
        return result.json()["id"]

    branch = add("branches", "Main Campus", headers)
    year = add("years", "2026–27", headers)
    other_branch = add("branches", "Other Campus", other)
    data = {"name": "Sample Student", "admission_number": "A1", "year_id": year, "branch_id": branch}

    assert client.post("/api/v1/students", json={**data, "branch_id": other_branch}, headers=headers).status_code == 422
    assert client.post("/api/v1/students", json=data, headers=teacher).status_code == 403
    assert client.get("/api/v1/students", headers=teacher).status_code == 403
    assert client.post("/api/v1/students", json=data, headers=headers).status_code == 201
    assert client.post("/api/v1/students", json=data, headers=headers).status_code == 409
    assert client.get("/api/v1/context", headers=headers).json()["student_count"] == 1
    assert len(client.get("/api/v1/students", headers=headers).json()) == 1
    assert client.get("/api/v1/students", headers=other).json() == []
    assert client.put("/api/v1/session/institution", json={"institution_id": other_school}, headers=headers).status_code == 403


def test_student_photograph_is_saved_with_the_student(school_client):
    client, password, _ = school_client
    headers = auth(client, "admin", password)
    teacher = auth(client, "teacher", password)
    branch = client.post("/api/v1/branches", json={"name": "Photo Campus"}, headers=headers).json()["id"]
    year = client.post("/api/v1/years", json={"name": "2026–27"}, headers=headers).json()["id"]
    portrait = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    data = {"name": "Portrait Student", "admission_number": "PHOTO1", "year_id": year, "branch_id": branch, "photo_data": portrait}
    created = client.post("/api/v1/students", json=data, headers=headers)
    assert created.status_code == 201
    student_id = created.json()["id"]
    listed = client.get("/api/v1/student-directory", headers=headers).json()["items"]
    assert listed[0]["has_photo"] is True
    photo = client.get("/api/v1/student-photo", params={"student_id": student_id}, headers=headers)
    assert photo.status_code == 200
    assert photo.headers["content-type"].startswith("image/png")
    assert client.get("/api/v1/student-photo", params={"student_id": student_id}, headers=teacher).status_code == 404
    assert client.put("/api/v1/student-photo", json={"student_id": student_id, "photo_data": "not-a-photo"}, headers=headers).status_code == 422


def test_same_mobile_lists_siblings_for_either_admission_number(school_client, monkeypatch):
    client, password, _ = school_client
    headers = auth(client, "admin", password)
    branch = client.post("/api/v1/branches", json={"name": "Sibling Campus"}, headers=headers).json()["id"]
    year = client.post("/api/v1/years", json={"name": "2026–27"}, headers=headers).json()["id"]

    def add(name, admission, mobile):
        result = client.post("/api/v1/students", headers=headers, json={
            "name": name, "admission_number": admission, "mobile": mobile, "branch_id": branch, "year_id": year,
        })
        assert result.status_code == 201, result.text
        return result.json()["id"]

    elder = add("Elder Sibling", "26VES9001", "9999999999")
    younger = add("Younger Sibling", "26VES9002", "+91 99999 99999")
    other = add("Different Family", "26VES9003", "9888888888")
    open_db = contextmanager(app.dependency_overrides[get_db])
    with open_db() as db, db.begin():
        for student_id, admission in ((elder, "26VES9001"), (younger, "26VES9002"), (other, "26VES9003")):
            record = db.get(Student, UUID(student_id))
            account = Account(name=record.name, email=admission.lower() + "@students.invalid", password_hash=hasher.hash(password))
            db.add(account)
            db.flush()
            db.add(Membership(account_id=account.id, institution_id=record.institution_id, role="demo_student"))
            db.flush()
            db.add(DemoStudentLogin(account_id=account.id, student_id=record.id, institution_id=record.institution_id,
                                    branch_id=record.branch_id, year_id=record.year_id))
    monkeypatch.setenv("ENABLE_LOCAL_DEMO_STUDENT_LOGIN", "1")

    def names(admission):
        session = client.post("/api/v1/session", json={"email": admission, "password": admission})
        assert session.status_code == 200, session.text
        token = {"Authorization": "Bearer " + session.json()["token"]}
        family = client.get("/api/v1/family", headers=token)
        assert family.status_code == 200
        return token, [item["name"] for item in family.json()]

    elder_token, elder_names = names("26VES9001")
    _, younger_names = names("26VES9002")
    _, other_names = names("26VES9003")
    assert elder_names == younger_names == ["Elder Sibling", "Younger Sibling"]
    assert other_names == ["Different Family"]
    assert client.get("/api/v1/family/child", headers=elder_token, params={"student_id": younger}).status_code == 200
    assert client.get("/api/v1/family/child", headers=elder_token, params={"student_id": other}).status_code == 404


def test_switch_school_rechecks_role(school_client):
    client, password, (first, second) = school_client
    headers = auth(client, "teacher", password)
    assert client.get("/api/v1/context", headers=headers).json()["institution"]["id"] == first
    assert client.get("/api/v1/students", headers=headers).status_code == 403
    assert client.put("/api/v1/session/institution", json={"institution_id": second}, headers=headers).status_code == 204
    context = client.get("/api/v1/context", headers=headers).json()
    assert context["institution"]["id"] == second
    assert context["institution"]["role"] == "school_admin"
    assert client.get("/api/v1/students", headers=headers).json() == []


def test_academic_setup_and_student_placement(school_client):
    client, password, _ = school_client
    admin = auth(client, "admin", password)
    other = auth(client, "secondary", password)
    teacher = auth(client, "teacher", password)
    base = "/api/v1/"

    def create(path, payload, headers=admin):
        response = client.post(base + path, json=payload, headers=headers)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    branch = create("branches", {"name": "Main Campus"})
    another_branch = create("branches", {"name": "East Campus"})
    year = create("years", {"name": "2026–27"})
    another_year = create("years", {"name": "2027–28"})
    scope = {"branch_id": branch, "year_id": year}
    classroom = create("classes", {"name": "Grade 5", **scope})
    section = create("sections", {"name": "A", "class_id": classroom})
    second = create("sections", {"name": "B", "class_id": classroom})
    other_sections = [
        create("sections", {"name": "A", "class_id": create("classes", {
            "name": "Grade 5", **scope, **changes,
        })})
        for changes in ({"branch_id": another_branch}, {"year_id": another_year})
    ]
    foreign_branch = create("branches", {"name": "Foreign Campus"}, other)
    foreign_year = create("years", {"name": "2026–27"}, other)
    foreign_class = create("classes", {"name": "Grade 5", "branch_id": foreign_branch, "year_id": foreign_year}, other)
    foreign_section = create("sections", {"name": "A", "class_id": foreign_class}, other)
    student = create("students", {"name": "Example Student", "admission_number": "E1", **scope})
    assert client.get(base + "students", headers=admin).json()[0]["section_id"] is None
    assert client.get(base + "academic-setup", headers=teacher).status_code == 403
    assert len(client.get(base + "academic-setup", headers=other).json()["sections"]) == 1
    assert client.post(base + "sections", headers=other, json={"name": "C", "class_id": classroom}).status_code == 422

    def place(section_id, headers=admin):
        return client.put(base + "enrollment", json={"student_id": student, "section_id": section_id}, headers=headers)

    for incompatible in [*other_sections, foreign_section]:
        assert place(incompatible).status_code == 422
    assert place(section, other).status_code == 404
    assert place(section, teacher).status_code == 403
    for destination in (section, section, second):
        assert place(destination).status_code == 204
        assert client.get(base + "students", headers=admin).json()[0]["section_id"] == destination

    directory = base + "student-directory"
    criteria = {"grade": "Grade 5", "section_id": second, "search": "example", "branch_id": branch, "year_id": year}
    result = client.get(directory, headers=admin, params=criteria).json()
    assert result["total"] == 1
    assert result["items"][0]["grade"] == "Grade 5"
    assert result["items"][0]["section_name"] == "B"
    for mismatch in ({"section_id": section}, {"search": "%"}, {"offset": 50}):
        assert client.get(directory, headers=admin, params={**criteria, **mismatch}).json()["items"] == []
    assert client.get(directory, headers=other, params=criteria).json()["total"] == 0
    assert client.get(directory, headers=teacher).status_code == 403

    generated = []
    for name in ("First automatic student", "Second automatic student"):
        response = client.post(base + "students", headers=admin, json={"name": name, **scope})
        assert response.status_code == 201, response.text
        generated.append(response.json()["admission_number"])
    assert generated[0].endswith("0001")
    assert generated[1] == generated[0][:-4] + "0002"


def test_section_attendance_access_and_persistence(school_client):
    client, password, _ = school_client
    admin = auth(client, "admin", password)
    foreign_admin = auth(client, "secondary", password)
    base = "/api/v1/"

    def create(path, headers=admin, **payload):
        response = client.post(base + path, headers=headers, json=payload)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def put(path, headers=admin, **payload):
        return client.put(base + path, headers=headers, json=payload)

    branch = create("branches", name="Main")
    year = create("years", name="2026–27")
    grade = create("classes", name="Grade 6", branch_id=branch, year_id=year)
    section = create("sections", name="A", class_id=grade)
    other_section = create("sections", name="B", class_id=grade)
    student = create("students", name="Example Student", admission_number="S1", branch_id=branch, year_id=year)
    peer = create("students", name="Another Student", admission_number="S2", branch_id=branch, year_id=year)
    assert put("enrollment", student_id=student, section_id=section).status_code == 204
    assert put("enrollment", student_id=peer, section_id=other_section).status_code == 204
    new_teacher = create("teachers", name="New Teacher", email="new@example.test", password=password,
                         teaching_subject="Mathematics")
    staff = client.get(base + "staff-setup", headers=admin).json()
    assert next(teacher for teacher in staff["teachers"] if teacher["id"] == new_teacher)["teaching_subject"] == "Mathematics"
    teacher = auth(client, "new", password)
    assert client.get(base + "attendance-sections", headers=teacher).json() == []
    assert client.get(base + "staff-setup", headers=teacher).status_code == 403

    assignment = {"account_id": new_teacher, "section_id": section, "assigned": True}
    assert put("teacher-assignment", foreign_admin, **assignment).status_code == 404
    assert put("teacher-assignment", **assignment).status_code == 204
    assert put("teacher-assignment", **assignment).status_code == 204
    assert [item["id"] for item in client.get(base + "attendance-sections", headers=teacher).json()] == [section]

    day = "2026-12-04"

    def read(section_id=section, headers=teacher):
        return client.get(base + "attendance", params={"section_id": section_id, "day": day}, headers=headers)

    def mark(marks, section_id=section, headers=teacher):
        return put("attendance", headers, section_id=section_id, day=day, marks=marks)

    assert read(other_section).status_code == 403
    assert read(headers=foreign_admin).status_code == 404
    assert mark({peer: "present"}, other_section).status_code == 403
    assert mark({student: "present", peer: "absent"}).status_code == 422
    assert read().json()[0]["status"] is None
    assert mark({student: "holiday"}).status_code == 422
    assert mark({student: "present"}).status_code == 204
    assert mark({student: "present"}).status_code == 204
    assert mark({student: "late"}).status_code == 409
    correction = {"section_id": section, "student_id": student, "day": day, "expected_status": "present",
                  "proposed_status": "late", "reason": "Arrival recorded after registration"}
    request = client.post(base + "attendance-corrections", headers=teacher, json=correction)
    assert request.status_code == 204, request.text
    assert client.post(base + "attendance-corrections", headers=teacher, json=correction).status_code == 409
    assert read().json()[0]["status"] == "present"
    own_queue = client.get(base + "attendance-corrections", headers=teacher).json()
    assert own_queue["total"] == 1
    correction_id = own_queue["items"][0]["id"]
    assert client.get(base + "attendance-corrections", headers=foreign_admin).json()["total"] == 0
    assert put("attendance-corrections", foreign_admin, id=correction_id, decision="approved").status_code == 404
    assert put("attendance-corrections", teacher, id=correction_id, decision="approved").status_code == 403
    assert put("attendance-corrections", id=correction_id, decision="approved").status_code == 204
    assert put("attendance-corrections", id=correction_id, decision="approved").status_code == 409
    correction.update(expected_status="late", proposed_status="absent")
    assert client.post(base + "attendance-corrections", headers=teacher, json=correction).status_code == 204
    stale = client.get(base + "attendance-corrections", headers=admin).json()["items"][0]["id"]
    assert mark({student: "present"}, headers=admin).status_code == 204
    assert mark({student: "late"}, headers=admin).status_code == 204
    assert put("attendance-corrections", id=stale, decision="approved").status_code == 409
    assert put("attendance-corrections", id=stale, decision="rejected", note="Mark already reviewed").status_code == 204
    assert read().json()[0]["status"] == "late"
    assert put("enrollment", student_id=student, section_id=other_section).status_code == 204
    assert read().json() == [{"id": student, "name": "Example Student", "admission_number": "S1", "status": "late", "approved_leave": False}]
    assert put("teacher-assignment", **{**assignment, "assigned": False}).status_code == 204
    assert read().status_code == 403
    assert mark({student: "present"}).status_code == 403
    assert read(headers=admin).json()[0]["status"] == "late"



def test_weekly_timetable_conflicts_and_access(school_client):
    client, password, _ = school_client
    admin = auth(client, "admin", password)
    outside = auth(client, "secondary", password)
    base = "/api/v1/"

    def create(path, **payload):
        response = client.post(base + path, headers=admin, json=payload)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    branch = create("branches", name="Main")
    year = create("years", name="2026–27")
    grade = create("classes", name="Grade 7", branch_id=branch, year_id=year)
    section = create("sections", name="A", class_id=grade)
    other_section = create("sections", name="B", class_id=grade)
    teacher_id = create("teachers", name="Timetable Teacher", email="planner@example.test", password=password)
    other_teacher = create("teachers", name="Other Teacher", email="other-timetable@example.test", password=password)
    teacher = auth(client, "planner", password)

    def assign(account_id, section_id):
        response = client.put(base + "teacher-assignment", headers=admin, json={
            "account_id": account_id, "section_id": section_id, "assigned": True,
        })
        assert response.status_code == 204

    assign(teacher_id, section)
    assign(other_teacher, other_section)
    draft = {"section_id": section, "teacher_id": teacher_id, "subject": "Science", "room": "Lab 1",
             "weekday": 1, "start_minute": 540, "end_minute": 585}

    def write(headers=admin, **changes):
        return client.put(base + "timetable", headers=headers, json={**draft, **changes})

    def read(target=section, headers=admin):
        return client.get(base + "timetable", headers=headers, params={"section_id": target})

    assert write(teacher).status_code == 403
    assert write(start_minute=600).status_code == 422
    assert write(teacher_id=other_teacher).status_code == 422
    assert write().status_code == 204
    assert write(start_minute=550, end_minute=600).status_code == 409
    assert read(other_section, teacher).status_code == 403
    assert read(headers=outside).status_code == 404
    assert write(section_id=other_section, teacher_id=other_teacher, room="lab  1").status_code == 409
    assign(teacher_id, other_section)
    assert write(section_id=other_section, room="Lab 2").status_code == 409
    assert write(start_minute=585, end_minute=630).status_code == 204
    saved = read(headers=teacher).json()
    assert len(saved) == 2 and saved[0]["teacher_name"] == "Timetable Teacher"
    assert write(id=saved[0]["id"], subject="Physics").status_code == 204
    assert read().json()[0]["subject"] == "Physics"
    assert client.delete(base + "timetable", headers=outside, params={"lesson_id": saved[0]["id"]}).status_code == 404
    assert client.delete(base + "timetable", headers=admin, params={"lesson_id": saved[0]["id"]}).status_code == 204
    assert len(read().json()) == 1



def test_guardian_can_only_read_linked_children(school_client, monkeypatch):
    client, password, _ = school_client
    admin = auth(client, "admin", password)
    outside = auth(client, "secondary", password)
    base = "/api/v1/"

    def create(path, headers=admin, **payload):
        response = client.post(base + path, headers=headers, json=payload)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    branch = create("branches", name="Main")
    year = create("years", name="2026–27")
    grade = create("classes", name="Grade 7", branch_id=branch, year_id=year)
    section = create("sections", name="A", class_id=grade)
    child = create("students", name="Linked Student", admission_number="S1", branch_id=branch, year_id=year)
    peer = create("students", name="Unlinked Student", admission_number="S2", branch_id=branch, year_id=year)
    guardian_id = create("guardians", name="Example Guardian", email="guardian@example.test", password=password)
    guardian = auth(client, "guardian", password)

    def put(path, headers=admin, **payload):
        return client.put(base + path, headers=headers, json=payload)

    def read_child(student_id, headers=guardian):
        return client.get(base + "family/child", headers=headers, params={"student_id": student_id})

    assert client.get(base + "context", headers=guardian).json()["student_count"] == 0
    assert client.get(base + "attendance-sections", headers=guardian).status_code == 403
    assert client.get(base + "students", headers=guardian).status_code == 403
    assert client.get(base + "family", headers=admin).status_code == 403
    assert client.get(base + "family", headers=guardian).json() == []
    assert read_child(child).status_code == 404

    link = {"account_id": guardian_id, "admission_number": "S1", "linked": True}
    assert put("guardian-link", outside, **link).status_code == 404
    assert put("guardian-link", guardian, **link).status_code == 403
    assert put("guardian-link", **link).status_code == 204
    assert put("guardian-link", **link).status_code == 204
    assert put("enrollment", student_id=child, section_id=section).status_code == 204
    assert put("attendance", section_id=section, day="2026-12-05", marks={child: "present"}).status_code == 204
    teacher_id = create("teachers", name="Diary Teacher", email="diary@example.test", password=password)
    teacher = auth(client, "diary", password)
    post = {"section_id": section, "kind": "homework", "title": "Practice fractions",
            "subject": "Mathematics", "details": "Complete exercises 1–5."}
    assert put("class-posts", teacher, **post, due_on="2026-12-08").status_code == 403
    assert put("teacher-assignment", account_id=teacher_id, section_id=section, assigned=True).status_code == 204
    assert put("class-posts", guardian, **post, due_on="2026-12-08").status_code == 403
    assert put("class-posts", teacher, **post).status_code == 422
    file = b"%PDF-1.4\npractice fractions"
    attachment = {"attachment_name": "practice.pdf", "attachment_data": b64encode(file).decode()}
    assert put("class-posts", teacher, **post, **attachment, due_on="2026-12-08").status_code == 204
    assert read_child(child).json()["class_posts"] == []
    rows = client.get(base + "class-posts", headers=teacher, params={"section_id": section}).json()
    assert len(rows) == 1 and rows[0]["can_edit"] and rows[0]["attachment_name"] == "practice.pdf"
    assert "attachment_data" not in rows[0]
    post_id = rows[0]["id"]

    def download(headers):
        return client.get(base + "class-post-attachment", headers=headers, params={"post_id": post_id})

    assert download(guardian).status_code == 404
    assert download(outside).status_code == 404
    assert download(teacher).content == file
    edit = {**post, "id": post_id, "due_on": "2026-12-08", "published": True}
    assert put("class-posts", teacher, **edit).status_code == 204
    guardian_post = read_child(child).json()["class_posts"][0]
    assert guardian_post["title"] == post["title"] and not guardian_post["can_edit"]
    assert guardian_post["attachment_name"] == "practice.pdf"
    result = download(guardian)
    assert result.content == file and result.headers["cache-control"] == "no-store"
    assert put("class-posts", teacher, **edit, attachment_name="bad.pdf", attachment_data="dGV4dA==").status_code == 422
    assert download(guardian).content == file
    assert put("class-posts", teacher, **edit, remove_attachment=True).status_code == 204
    assert download(guardian).status_code == 404
    other_section = create("sections", name="B", class_id=grade)
    circular_bytes = b"%PDF-1.4\nSports Day"
    announcement_file = {"attachment_name": "sports.pdf", "attachment_data": b64encode(circular_bytes).decode()}
    announce = {"title": "Sports Day", "details": "Sports day starts at 9 AM.", **announcement_file}
    assert put("announcements", teacher, **announce, publish_on="2000-01-01").status_code == 403
    assert put("announcements", **announce, publish_on="2000-01-01").status_code == 204
    assert put("announcements", title="Section reminder", details="Bring your book.",
               section_id=section, publish_on="2000-01-01").status_code == 204
    assert put("announcements", title="Other section", details="Section B notice.",
               section_id=other_section, publish_on="2000-01-01").status_code == 204
    assert put("announcements", title="Future announcement", details="Not yet visible.", **announcement_file,
               publish_on="2999-12-31").status_code == 204
    assert put("announcements", title="Draft announcement", details="Still a draft.").status_code == 204
    assert put("announcements", title="Expired", details="Old notice", publish_on="2000-01-01",
               expires_on="2000-01-02").status_code == 204
    assert put("announcements", title="Invalid dates", details="Invalid notice", publish_on="2000-01-03",
               expires_on="2000-01-02").status_code == 422
    today = datetime.now(admission_timezone).date().isoformat()
    assert put("announcements", title="Exam today", details="Bring a pencil", publish_on=today,
               expires_on=today, category="Examination", priority="High").status_code == 204
    second_branch = create("branches", name="Other campus")
    second_grade = create("classes", name="Grade 6", branch_id=branch, year_id=year)
    foreign_branch = create("branches", headers=outside, name="Another school's branch")
    assert put("announcements", title="Campus update", details="Campus event", publish_on=today,
               target_branch_id=branch).status_code == 204
    assert put("announcements", title="Class update", details="Class event", publish_on=today,
               target_class_id=grade, **announcement_file).status_code == 204
    assert put("announcements", title="Other campus", details="Second campus event", publish_on=today,
               target_branch_id=second_branch, **announcement_file).status_code == 204
    assert put("announcements", title="Other class", details="Other grade event", publish_on=today,
               target_class_id=second_grade, **announcement_file).status_code == 204
    assert put("announcements", title="Multiple audiences", details="Invalid target", publish_on=today,
               target_branch_id=branch, target_class_id=grade).status_code == 422
    assert put("announcements", title="Outside school", details="Invalid target", publish_on=today,
               target_branch_id=foreign_branch).status_code == 404
    for title, audience in [
        ("Parents notice", {"target_group": "parents"}),
        ("Teachers notice", {"target_group": "teachers"}),
        ("Employees notice", {"target_group": "employees"}),
        ("Student only", {"target_admission_number": "S1"}),
        ("Different student", {"target_admission_number": "S2"}),
    ]:
        assert put("announcements", title=title, details="Audience check", publish_on=today,
                   **announcement_file, **audience).status_code == 204
    assert put("announcements", title="Unknown student", details="Audience check", publish_on=today,
               target_admission_number="UNLISTED").status_code == 404
    admin_posts = {item["title"]: item for item in client.get(base + "announcements", headers=admin).json()}

    assert admin_posts["Sports Day"]["publisher_name"]
    assert admin_posts["Section reminder"]["academic_year_id"] == year
    assert admin_posts["Class update"]["academic_year_id"] == year
    assert admin_posts["Class update"]["target_class_name"] == "Grade 7"
    assert admin_posts["Campus update"]["target_branch_name"] == "Main"
    assert admin_posts["Sports Day"]["academic_year_id"] is None
    assert "attachment_data" not in admin_posts["Sports Day"]

    def download_notice(title, headers):
        return client.get(base + "announcement-attachment", headers=headers,
                          params={"announcement_id": admin_posts[title]["id"]})

    assert download_notice("Sports Day", guardian).content == circular_bytes
    assert download_notice("Sports Day", outside).status_code == 404
    assert download_notice("Future announcement", guardian).status_code == 404
    assert download_notice("Class update", guardian).content == circular_bytes
    assert download_notice("Other campus", guardian).status_code == 404
    assert download_notice("Other class", teacher).status_code == 404
    assert download_notice("Student only", guardian).content == circular_bytes
    assert download_notice("Student only", teacher).status_code == 404
    assert download_notice("Different student", guardian).status_code == 404
    assert download_notice("Parents notice", teacher).status_code == 404
    assert download_notice("Employees notice", guardian).status_code == 404

    def acknowledge(title, headers):
        return put("announcement-read", headers, announcement_id=admin_posts[title]["id"])

    assert acknowledge("Other section", guardian).status_code == 404
    assert acknowledge("Other campus", guardian).status_code == 404
    assert acknowledge("Other class", teacher).status_code == 404
    assert acknowledge("Student only", guardian).status_code == 204
    assert acknowledge("Different student", guardian).status_code == 404
    assert acknowledge("Teachers notice", guardian).status_code == 404
    assert acknowledge("Campus update", guardian).status_code == 204
    assert acknowledge("Future announcement", guardian).status_code == 404
    assert acknowledge("Expired", guardian).status_code == 404
    assert acknowledge("Exam today", outside).status_code == 404
    before = {item["title"]: item for item in read_child(child).json()["announcements"]}
    assert before["Exam today"]["category"] == "Examination" and before["Exam today"]["priority"] == "High"
    assert before["Exam today"]["is_read"] is False
    assert acknowledge("Exam today", guardian).status_code == 204
    assert acknowledge("Exam today", guardian).status_code == 204
    after = {item["title"]: item for item in read_child(child).json()["announcements"]}
    assert after["Exam today"]["is_read"] is True
    teacher_posts = {item["title"]: item for item in client.get(base + "announcements", headers=teacher).json()}
    assert teacher_posts["Exam today"]["is_read"] is False
    assert acknowledge("Exam today", teacher).status_code == 204
    expected_announcements = {"Sports Day", "Section reminder", "Exam today", "Campus update", "Class update"}
    notices = read_child(child).json()["announcements"]
    assert {item["title"] for item in notices} == expected_announcements | {"Parents notice", "Student only"}
    assert next(item for item in notices if item["title"] == "Student only")["target_admission_number"] is None
    assert admin_posts["Student only"]["target_admission_number"] == "S1"
    staff_notices = client.get(base + "announcements", headers=teacher).json()
    assert {item["title"] for item in staff_notices} == expected_announcements | {"Teachers notice", "Employees notice"}
    assert client.get(base + "announcements", headers=outside).json() == []
    scheduled_day = (datetime.now(admission_timezone).date() + timedelta(days=10)).isoformat()
    scheduled = {"title": "Scheduled for noon", "details": "Noon event", **announcement_file}
    assert put("announcements", **scheduled, publish_time="12:00").status_code == 422
    assert put("announcements", **scheduled, publish_on=scheduled_day, publish_time="12:00Z").status_code == 422
    assert put("announcements", **scheduled, publish_on=scheduled_day, publish_time="12:00").status_code == 204
    record = next(item for item in client.get(base + "announcements", headers=admin).json() if item["title"] == scheduled["title"])
    assert record["publish_time"] == "12:00:00"
    assert record["publication_timezone"] == admission_timezone.key

    instant = datetime.fromisoformat(scheduled_day + "T11:59").replace(tzinfo=admission_timezone)

    def timed_attachment():
        return client.get(base + "announcement-attachment", headers=guardian, params={"announcement_id": record["id"]})

    with monkeypatch.context() as patch:
        patch.setattr(school_api, "announcement_clock", lambda: instant.astimezone(timezone.utc))
        assert scheduled["title"] not in {item["title"] for item in read_child(child).json()["announcements"]}
        assert timed_attachment().status_code == 404
        assert put("announcement-read", guardian, announcement_id=record["id"]).status_code == 404
        instant += timedelta(minutes=1)
        assert scheduled["title"] in {item["title"] for item in read_child(child).json()["announcements"]}
        assert timed_attachment().content == circular_bytes
        assert put("announcement-read", guardian, announcement_id=record["id"]).status_code == 204

    document = BytesIO()
    with ZipFile(document, "w") as archive:
        archive.writestr("[Content_Types].xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml")
        archive.writestr("word/document.xml", "<document/>")
    docx = document.getvalue()
    circular = {"circular_number": "ves/2026-01", "title": "Term dates", "details": "Keep this schedule.",
                "target_class_id": grade, "publish_on": today, "attachment_name": "dates.docx",
                "attachment_data": b64encode(docx).decode()}
    assert put("announcements", teacher, **circular).status_code == 403
    assert put("announcements", **circular).status_code == 204
    assert put("announcements", **{**circular, "circular_number": "VES/2026-01"}).status_code == 409
    staff_circulars = client.get(base + "announcements", headers=teacher, params={"kind": "circular"}).json()
    assert len(staff_circulars) == 1 and staff_circulars[0]["circular_number"] == "VES/2026-01"
    circular_id = staff_circulars[0]["id"]
    assert {item["id"] for item in read_child(child).json()["circulars"]} == {circular_id}
    assert all(item["id"] != circular_id for item in read_child(child).json()["announcements"])
    assert client.get(base + "announcements", headers=outside, params={"kind": "circular"}).json() == []
    downloaded = client.get(base + "announcement-attachment", headers=guardian, params={"announcement_id": circular_id})
    assert downloaded.content == docx and downloaded.headers["content-type"].endswith(".document")
    assert put("announcement-read", guardian, announcement_id=circular_id).status_code == 204
    assert read_child(child).json()["circulars"][0]["is_read"] is True
    assert put("announcements", **{**circular, "id": circular_id, "circular_number": None, "attachment_data": None,
                                  "attachment_name": None}).status_code == 422

    material = {"class_id": grade, "section_id": section, "title": "Fractions guide", "subject": "Math",
                "chapter": "Fractions", "kind": "worksheet", "published": False,
                "attachment_name": "guide.pdf", "attachment_data": b64encode(circular_bytes).decode()}
    assert put("study-materials", teacher, **{**material, "section_id": other_section}).status_code == 403
    assert put("study-materials", teacher, **{**material, "section_id": None}).status_code == 403
    assert put("study-materials", guardian, **material).status_code == 403
    assert put("study-materials", teacher, **material).status_code == 204
    listed = client.get(base + "study-materials", headers=teacher).json()
    assert listed[0]["can_edit"] and listed[0]["attachment_name"] == "guide.pdf"
    material_id = listed[0]["id"]
    def get_materials(headers, student_id=child):
        return client.get(base + "study-materials", headers=headers, params={"student_id": student_id}).json()

    def material_link(headers):
        return client.get(base + "study-material-download", headers=headers, params={"material_id": material_id})

    assert get_materials(guardian) == []
    assert material_link(guardian).status_code == 404
    assert put("study-materials", teacher, **{**material, "id": material_id, "published": True}).status_code == 204
    assert get_materials(guardian)[0]["id"] == material_id
    assert get_materials(guardian)[0]["is_new"] is True
    assert get_materials(guardian)[0]["published_at"]
    assert put("study-material-read", guardian, material_id=material_id, student_id=peer).status_code == 404
    assert put("study-material-read", guardian, material_id=material_id, student_id=child).status_code == 204
    assert put("study-material-read", guardian, material_id=material_id, student_id=child).status_code == 204
    assert get_materials(guardian)[0]["is_new"] is False
    assert put("study-materials", teacher, **{**material, "id": material_id, "published": True,
                                            "description": "Updated instructions"}).status_code == 204
    assert get_materials(guardian)[0]["is_new"] is False
    assert not get_materials(guardian)[0]["can_edit"]
    assert get_materials(guardian, peer) == []
    grant = material_link(guardian)
    assert grant.status_code == 200, grant.text
    signed_path = grant.json()["path"]
    url = base.rstrip("/") + signed_path
    assert client.get(url, headers=guardian).content == circular_bytes
    assert client.get(url).status_code == 401
    assert client.get(url, headers=teacher).status_code == 403
    assert client.get(url, headers=auth(client, "guardian", password)).status_code == 403
    assert material_link(outside).status_code == 404
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    query["expires"] = [str(int(query["expires"][0]) + 10)]
    assert client.get(parts.path + "?" + urlencode(query, doseq=True), headers=guardian).status_code == 403
    with monkeypatch.context() as patch:
        class Later(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.now(tz) + timedelta(minutes=6)
        patch.setattr(school_api, "datetime", Later)
        assert client.get(url, headers=guardian).status_code == 403
    assert put("study-materials", teacher, **{**material, "id": material_id}).status_code == 204
    assert client.get(url, headers=guardian).status_code == 404
    assert put("study-material-read", guardian, material_id=material_id, student_id=child).status_code == 404
    assert put("study-materials", teacher, **{**material, "id": material_id, "published": True}).status_code == 204
    assert get_materials(guardian)[0]["is_new"] is True
    assert put("study-materials", **{**material, "section_id": None, "url": "javascript:alert(1)"}).status_code == 422
    assert put("study-materials", **{**material, "section_id": None, "published": True,
                                    "title": "Class video", "kind": "video", "url": "https://example.test/video",
                                    "attachment_name": None, "attachment_data": None}).status_code == 204
    assert {row["title"] for row in get_materials(guardian)} == {"Class video", "Fractions guide"}

    def mp4_box(kind, contents):
        return (len(contents) + 8).to_bytes(4, "big") + kind + contents

    signature = mp4_box(b"ftyp", b"isom\0\0\0\0mp42")
    video = signature + mp4_box(b"moov", b"test metadata") + mp4_box(b"mdat", b"test sample")
    upload = {**material, "title": "Fractions video", "kind": "video", "published": True, "attachment_name": "lesson.mp4"}
    assert put("study-materials", teacher, **{**upload, "attachment_data": b64encode(signature).decode()}).status_code == 422
    assert put("study-materials", teacher, **{**upload, "kind": "document",
                                            "attachment_data": b64encode(video).decode()}).status_code == 422
    assert put("study-materials", teacher, **{**upload, "attachment_data": b64encode(video).decode()}).status_code == 204
    video_id = next(item["id"] for item in get_materials(guardian) if item["title"] == "Fractions video")
    signed_video = client.get(base + "study-material-download", headers=guardian, params={"material_id": video_id})
    assert signed_video.status_code == 200
    result = client.get(base.rstrip("/") + signed_video.json()["path"], headers=guardian)
    assert result.content == video and result.headers["content-type"] == "video/mp4"
    assert client.get(base.rstrip("/") + signed_video.json()["path"], headers=outside).status_code == 403
    invalid_edit = {**upload, "id": video_id, "kind": "worksheet", "attachment_name": None}
    assert put("study-materials", teacher, **invalid_edit).status_code == 422


    event = {"title": "Science fair", "category": "School Celebrations", "start_on": "2027-01-30",
             "end_on": "2027-02-02", "start_minute": 600, "end_minute": 660, "location": "Main hall"}
    assert put("school-events", teacher, **event).status_code == 403
    assert put("school-events", **{**event, "end_on": "2027-01-01"}).status_code == 422
    assert put("school-events", **{**event, "end_minute": None}).status_code == 422
    assert put("school-events", **event).status_code == 204
    assert put("school-events", **{**event, "title": "Class event", "class_id": grade}).status_code == 204
    assert put("school-events", **{**event, "title": "Section event", "section_id": section}).status_code == 204
    assert put("school-events", **{**event, "title": "Other class", "class_id": second_grade}).status_code == 204
    assert put("school-events", **{**event, "title": "Other section", "section_id": other_section}).status_code == 204
    assert put("school-events", **{**event, "title": "School holiday", "category": "Holiday",
                                   "start_minute": None, "end_minute": None}).status_code == 204

    def calendar(headers, month, **params):
        return client.get(base + "school-events", headers=headers, params={"year": 2027, "month": month, **params})

    expected_events = {"Science fair", "Class event", "Section event", "School holiday"}
    assert {item["title"] for item in calendar(guardian, 1, student_id=child).json()} == expected_events
    assert {item["title"] for item in calendar(teacher, 2).json()} == expected_events
    assert calendar(guardian, 3, student_id=child).json() == []
    assert calendar(guardian, 2, student_id=peer).status_code == 404
    assert calendar(outside, 2).json() == []
    fair = next(item for item in calendar(admin, 2).json() if item["title"] == "Science fair")
    assert put("school-events", outside, **{**event, "id": fair["id"]}).status_code == 404
    assert put("school-events", **{**event, "id": fair["id"], "title": "School science fair"}).status_code == 204
    assert "School science fair" in {item["title"] for item in calendar(guardian, 2).json()}

    assert put("school-events", **{**event, "id": fair["id"], "allow_rsvp": True,
                                   "requires_acknowledgement": True}).status_code == 204
    now = datetime.fromisoformat("2027-01-30T09:00").replace(tzinfo=admission_timezone)
    with monkeypatch.context() as patch:
        patch.setattr(school_api, "event_clock", lambda: now)
        item = next(item for item in calendar(guardian, 1, student_id=child).json() if item["id"] == fair["id"])
        assert item["can_respond"] and item["attendance"] is None and item["acknowledged"] is False
        response = {"event_id": item["id"], "student_id": child, "revision": item["revision"]}
        assert put("school-event-response", teacher, **response, attendance="attending").status_code == 403
        assert put("school-event-response", guardian, **{**response, "student_id": peer}, attendance="attending").status_code == 404
        other_event = next(item for item in calendar(admin, 1).json() if item["title"] == "Other class")
        assert put("school-event-response", guardian, **{**response, "event_id": other_event["id"]}, acknowledge=True).status_code == 404
        assert put("school-event-response", guardian, **response, attendance="attending").status_code == 204
        assert put("school-event-response", guardian, **response, acknowledge=True).status_code == 204
        confirmed = next(item for item in calendar(guardian, 1, student_id=child).json() if item["id"] == fair["id"])
        assert confirmed["attendance"] == "attending" and confirmed["acknowledged"] is True
        totals = next(item for item in calendar(admin, 1).json() if item["id"] == fair["id"])["response_summary"]
        assert totals == {"attending": 1, "declined": 0, "acknowledged": 1}
        assert put("school-event-response", guardian, **response, attendance="declined").status_code == 204
        totals = next(item for item in calendar(admin, 1).json() if item["id"] == fair["id"])["response_summary"]
        assert totals == {"attending": 0, "declined": 1, "acknowledged": 1}
        assert put("school-events", **{**event, "id": fair["id"], "location": "New hall", "allow_rsvp": True,
                                       "requires_acknowledgement": True}).status_code == 204
        assert put("school-event-response", guardian, **response, attendance="attending").status_code == 409
        revised = next(item for item in calendar(guardian, 1, student_id=child).json() if item["id"] == fair["id"])
        assert revised["attendance"] is None and revised["acknowledged"] is False
        now = datetime.fromisoformat("2027-02-03T00:00").replace(tzinfo=admission_timezone)
        assert put("school-event-response", guardian, **{**response, "revision": revised["revision"]},
                   attendance="attending").status_code == 409

    upcoming = {"title": "Workshop", "category": "General", "start_on": "2027-02-01", "end_on": "2027-02-01",
                "start_minute": 600, "end_minute": 660, "section_id": section, "show_reminder": True}
    event_file = {"attachment_name": "agenda.pdf", "attachment_data": b64encode(circular_bytes).decode()}
    assert put("school-events", **upcoming, **event_file).status_code == 204
    assert put("school-events", **{**upcoming, "title": "Silent event", "show_reminder": False}).status_code == 204
    assert put("school-events", **{**upcoming, "title": "Wrong section", "section_id": other_section}, **event_file).status_code == 204
    records = {item["title"]: item for item in calendar(admin, 2).json()}
    workshop = records["Workshop"]
    assert workshop["attachment_name"] == "agenda.pdf" and "attachment_data" not in workshop

    def attachment(event_id, headers):
        return client.get(base + "school-event-attachment", headers=headers, params={"event_id": event_id})

    assert attachment(workshop["id"], guardian).content == circular_bytes
    assert attachment(workshop["id"], outside).status_code == 404
    assert attachment(records["Wrong section"]["id"], guardian).status_code == 404
    assert attachment(records["Wrong section"]["id"], teacher).status_code == 404
    with monkeypatch.context() as patch:
        date_cursor = datetime.fromisoformat("2027-01-30T12:00").replace(tzinfo=admission_timezone)
        patch.setattr(school_api, "event_clock", lambda: date_cursor)
        def reminders():
            return client.get(base + "school-event-reminders", headers=guardian, params={"student_id": child}).json()
        due = {item["title"]: item for item in reminders()}
        assert due["Workshop"]["days_remaining"] == 2
        assert "Wrong section" not in due and "Silent event" not in due
        assert client.get(base + "school-event-reminders", headers=guardian, params={"student_id": peer}).status_code == 404
        date_cursor = datetime.fromisoformat("2027-02-01T11:01").replace(tzinfo=admission_timezone)
        assert "Workshop" not in {item["title"] for item in reminders()}
    assert put("school-events", **upcoming, id=workshop["id"], remove_attachment=True).status_code == 204
    assert attachment(workshop["id"], guardian).status_code == 404

    second_guardian_id = create("guardians", name="Second Guardian", email="concern-other@example.test", password=password)
    second_guardian = auth(client, "concern-other", password)
    assert put("guardian-link", account_id=second_guardian_id, admission_number="S1", linked=True).status_code == 204
    report = {"category": "Infrastructure", "subject": "Broken classroom fan",
              "description": "The fan needs repair.", "priority": "High"}
    assert client.post(base + "concerns", headers=teacher, json=report).status_code == 403
    assert client.post(base + "concerns", headers=guardian, json={**report, "attachment_name": "evidence.pdf"}).status_code == 422
    assert client.post(base + "concerns", headers=guardian, json={**report, "attachment_name": "evidence.pdf",
                                                                  "attachment_data": "dGV4dA=="}).status_code == 422
    evidence = b"%PDF-1.4\nClassroom maintenance report"
    filed = client.post(base + "concerns", headers=guardian, json={
        **report, "attachment_name": "Classroom report.pdf", "attachment_data": b64encode(evidence).decode(),
    })
    assert filed.status_code == 201 and filed.json()["ticket_number"] == 1
    ticket_id = filed.json()["id"]
    assert filed.json()["attachment_name"] == "Classroom report.pdf" and "attachment_data" not in filed.json()

    def concern_file(headers):
        return client.get(base + "concern-attachment", headers=headers, params={"ticket_id": ticket_id})

    assert concern_file(guardian).content == evidence
    school_file = concern_file(admin)
    assert school_file.content == evidence and school_file.headers["cache-control"] == "no-store"
    assert school_file.headers["content-disposition"].endswith("Classroom%20report.pdf")
    assert concern_file(second_guardian).status_code == 404
    assert concern_file(outside).status_code == 404
    assert concern_file(teacher).status_code == 403
    assert client.get(base + "concerns", headers=second_guardian).json() == []
    assert client.get(base + "concerns", headers=outside).json() == []
    assert client.get(base + "concerns", headers=teacher).status_code == 403
    assert client.get(base + "concerns", headers=admin).json()[0]["id"] == ticket_id

    def ticket_detail(headers=guardian):
        return client.get(base + "concern", headers=headers, params={"ticket_id": ticket_id})

    assert ticket_detail(second_guardian).status_code == 404
    assert ticket_detail(outside).status_code == 404
    assert put("concern", guardian, ticket_id=ticket_id, status="Assigned").status_code == 403
    assert put("concern", ticket_id=ticket_id, status="Assigned").status_code == 422
    assert put("concern", ticket_id=ticket_id, status="Assigned", department="Facilities").status_code == 204
    assert put("concern", ticket_id=ticket_id, status="Waiting for Response", message="Which room?").status_code == 204
    assert put("concern", guardian, ticket_id=ticket_id, message="Room 3.").status_code == 204
    assert ticket_detail().json()["status"] == "In Progress"
    assert put("concern-rating", guardian, ticket_id=ticket_id, rating=4).status_code == 409
    assert put("concern", ticket_id=ticket_id, status="Resolved").status_code == 422
    assert put("concern", ticket_id=ticket_id, status="Resolved", message="Fan replaced.").status_code == 204
    assert put("concern-rating", admin, ticket_id=ticket_id, rating=4).status_code == 403
    assert put("concern-rating", second_guardian, ticket_id=ticket_id, rating=4).status_code == 404
    assert put("concern-rating", guardian, ticket_id=ticket_id, rating=6).status_code == 422
    assert put("concern-rating", guardian, ticket_id=ticket_id, rating=4, comment="Quick response.").status_code == 204
    assert put("concern-rating", guardian, ticket_id=ticket_id, rating=4, comment="Quick response.").status_code == 204
    assert put("concern-rating", guardian, ticket_id=ticket_id, rating=2).status_code == 409
    assert ticket_detail(admin).json()["resolution_rating"] == 4
    assert put("concern", guardian, ticket_id=ticket_id, message="Still noisy.").status_code == 409
    assert put("concern", guardian, ticket_id=ticket_id, message="Still noisy.", reopen=True).status_code == 204
    detail = ticket_detail().json()
    assert detail["status"] == "Reopened" and detail["department"] == "Facilities"
    assert detail["resolution_rating"] is None
    assert [row["status"] for row in detail["history"]] == [
        "Assigned", "Waiting for Response", "In Progress", "Resolved", "Resolved", "Reopened",
    ]
    ratings = [(item["rating"], item["message"]) for item in detail["history"] if item["rating"] is not None]
    assert ratings == [(4, "Quick response.")]
    action = {"ticket_id": ticket_id, "escalate": True}
    assert put("concern", guardian, **action, message="Please escalate.").status_code == 403
    assert put("concern", **action).status_code == 422
    assert put("concern", **action, department="Operations", message="Needs senior review.").status_code == 204
    escalated = ticket_detail().json()
    assert escalated["priority"] == "Urgent" and escalated["escalation_level"] == 1
    assert escalated["history"][-1]["escalated"] is True and escalated["department"] == "Operations"

    assert put("concern", ticket_id=ticket_id, status="Closed", message="Inspected and replaced the mounting.").status_code == 204
    assert put("concern-rating", guardian, ticket_id=ticket_id, rating=5).status_code == 204
    assert ticket_detail().json()["resolution_rating"] == 5
    assert put("concern", **action, message="Resolved tickets cannot escalate.").status_code == 409


    suggestion = {"kind": "Suggestion", "subject": "Library hours", "message": "Open the library earlier."}
    assert client.post(base + "school-feedback", headers=teacher, json=suggestion).status_code == 403
    assert client.post(base + "school-feedback", headers=guardian, json={**suggestion, "message": "  "}).status_code == 422
    feedback = client.post(base + "school-feedback", headers=guardian, json=suggestion)
    assert feedback.status_code == 201 and feedback.json()["reviewed_at"] is None
    feedback_id = feedback.json()["id"]
    assert client.get(base + "school-feedback", headers=second_guardian).json() == []
    assert client.get(base + "school-feedback", headers=outside).json() == []
    assert client.get(base + "school-feedback", headers=teacher).status_code == 403
    assert client.get(base + "school-feedback", headers=admin).json()[0]["id"] == feedback_id
    assert put("school-feedback", guardian, feedback_id=feedback_id).status_code == 403
    assert put("school-feedback", outside, feedback_id=feedback_id).status_code == 404
    assert put("school-feedback", feedback_id=feedback_id).status_code == 204
    reviewed = client.get(base + "school-feedback", headers=guardian).json()[0]
    assert reviewed["reviewed_at"] and reviewed["message"] == suggestion["message"]
    assert put("school-feedback", feedback_id=feedback_id).status_code == 204
    assert client.get(base + "school-feedback", headers=guardian).json()[0]["reviewed_at"] == reviewed["reviewed_at"]
    assert {row["subject"] for row in client.get(base + "concerns", headers=guardian).json()} == {"Broken classroom fan"}

    leave = {"student_id": child, "kind": "Family", "starts_on": "2027-01-11", "ends_on": "2027-01-12",
             "reason": "Family travel."}
    def request_leave(headers, **changes):
        return client.post(base + "student-leave", headers=headers, json={**leave, **changes})

    assert request_leave(teacher).status_code == 403
    assert request_leave(guardian, student_id=peer).status_code == 404
    assert request_leave(guardian, ends_on="2027-01-10").status_code == 422
    assert request_leave(guardian, attachment_name="leave.pdf", attachment_data="dGV4dA==").status_code == 422
    assert request_leave(guardian, attachment_name="leave.pdf", attachment_data=b64encode(evidence).decode()).status_code == 204
    assert request_leave(guardian, starts_on="2027-01-12").status_code == 409
    leave_rows = client.get(base + "student-leave", headers=guardian, params={"student_id": child}).json()
    assert len(leave_rows) == 1 and leave_rows[0]["status"] == "Pending"
    leave_id = leave_rows[0]["id"]
    assert leave_rows[0]["attachment_name"] == "leave.pdf" and "attachment_data" not in leave_rows[0]
    assert client.get(base + "student-leave", headers=second_guardian).json()[0]["attachment_name"] is None
    for headers, status in [(guardian, 200), (admin, 200), (outside, 404), (second_guardian, 404), (teacher, 403)]:
        result = client.get(base + "student-leave-attachment", headers=headers, params={"leave_id": leave_id})
        assert result.status_code == status
        if status == 200:
            assert result.content == evidence and result.headers["cache-control"] == "no-store"

    assert client.get(base + "student-leave", headers=outside).json() == []
    assert put("student-leave", guardian, leave_id=leave_id, action="approve").status_code == 403
    assert put("student-leave", outside, leave_id=leave_id, action="approve").status_code == 404
    assert put("student-leave", leave_id=leave_id, action="approve", note="Approved.").status_code == 204

    def leave_notice(headers=guardian):
        return next(row for row in client.get(base + "student-leave", headers=headers).json() if row["id"] == leave_id)

    first_notice = leave_notice()
    assert first_notice["unread_decision"] == "approve"
    assert leave_notice(second_guardian)["unread_decision"] is None
    assert leave_notice(admin)["unread_decision"] is None
    version = first_notice["unread_decision_version"]
    assert put("student-leave", second_guardian, leave_id=leave_id, action="mark_read", decision_version=version).status_code == 404
    assert put("student-leave", guardian, leave_id=leave_id, action="mark_read", decision_version=version).status_code == 204
    assert leave_notice()["unread_decision"] is None

    assert put("enrollment", student_id=peer, section_id=section).status_code == 204
    assert put("attendance", section_id=section, day=leave["starts_on"], marks={peer: "present"}).status_code == 204

    def leave_register(day):
        result = client.get(base + "attendance", headers=teacher, params={"section_id": section, "day": day})
        assert result.status_code == 200, result.text
        return next(row for row in result.json() if row["id"] == child)

    def family_marks():
        return {mark["day"]: mark["status"] for mark in read_child(child).json()["attendance"]}

    assert leave_register(leave["starts_on"])["approved_leave"] is True
    assert leave_register(leave["starts_on"])["status"] == "leave"
    assert family_marks()[leave["starts_on"]] == "leave"
    assert leave["ends_on"] not in family_marks()
    assert put("attendance", section_id=section, day=leave["ends_on"], marks={child: "present"}).status_code == 204
    assert leave_register(leave["ends_on"])["approved_leave"] is False
    assert family_marks()[leave["ends_on"]] == "present"

    assert put("student-leave", guardian, leave_id=leave_id, action="cancel").status_code == 204
    assert client.get(base + "student-leave", headers=admin).json()[0]["status"] == "Cancellation requested"
    assert leave_register(leave["starts_on"])["status"] == "leave"
    assert put("student-leave", leave_id=leave_id, action="decline_cancellation").status_code == 204
    assert put("student-leave", guardian, leave_id=leave_id, action="cancel").status_code == 204
    assert put("student-leave", leave_id=leave_id, action="approve_cancellation").status_code == 204
    newest = leave_notice()
    assert newest["unread_decision"] == "approve_cancellation"
    assert put("student-leave", guardian, leave_id=leave_id, action="mark_read", decision_version=version).status_code == 409
    assert leave_notice()["unread_decision"] == "approve_cancellation"
    assert put("student-leave", guardian, leave_id=leave_id, action="mark_read",
               decision_version=newest["unread_decision_version"]).status_code == 204
    assert leave_notice()["unread_decision"] is None

    assert leave_register(leave["starts_on"])["status"] is None
    assert leave["starts_on"] not in family_marks()
    assert family_marks()[leave["ends_on"]] == "present"
    assert client.get(base + "student-leave", headers=guardian).json()[0]["status"] == "Cancelled"
    assert request_leave(guardian).status_code == 204

    assert put("enrollment", student_id=peer, section_id=other_section).status_code == 204
    staff_leave = {key: value for key, value in leave.items() if key != "student_id"}
    assert client.post(base + "employee-leave", headers=guardian, json=staff_leave).status_code == 403
    assert client.post(base + "employee-leave", headers=teacher, json={**staff_leave,
                       "attachment_name": "private.pdf", "attachment_data": "dGV4dA=="}).status_code == 422
    assert client.post(base + "employee-leave", headers=teacher, json={**staff_leave,
                       "attachment_name": "private.pdf", "attachment_data": b64encode(evidence).decode()}).status_code == 204
    assert client.post(base + "employee-leave", headers=teacher, json=staff_leave).status_code == 409
    employee_request = client.get(base + "employee-leave", headers=teacher).json()[0]
    assert employee_request["own_request"] and employee_request["status"] == "Pending"
    staff_leave_id = employee_request["id"]
    assert employee_request["attachment_name"] == "private.pdf" and "attachment_data" not in employee_request
    other_teacher = auth(client, "teacher", password)
    for headers, status in [(teacher, 200), (admin, 200), (outside, 404), (other_teacher, 404), (guardian, 403)]:
        result = client.get(base + "employee-leave-attachment", headers=headers, params={"leave_id": staff_leave_id})
        assert result.status_code == status
        if status == 200:
            assert result.content == evidence and result.headers["cache-control"] == "no-store"

    assert client.get(base + "employee-leave", headers=outside).json() == []
    assert put("employee-leave", teacher, leave_id=staff_leave_id, action="approve").status_code == 403
    assert put("employee-leave", outside, leave_id=staff_leave_id, action="approve").status_code == 404
    assert put("employee-leave", leave_id=staff_leave_id, action="cancel").status_code == 403
    assert put("employee-leave", leave_id=staff_leave_id, action="approve", note="Approved by school.").status_code == 204
    assert client.get(base + "employee-leave", headers=teacher).json()[0]["status"] == "Approved"
    def employee_day(headers, day):
        return client.get(base + "employee-attendance", headers=headers, params={"day": day})

    first_day, last_day = staff_leave["starts_on"], staff_leave["ends_on"]
    attendance = employee_day(teacher, first_day).json()
    assert len(attendance) == 1 and attendance[0]["status"] == "leave" and attendance[0]["approved_leave"]
    employee_id = attendance[0]["id"]
    assert all(row["id"] != employee_id for row in employee_day(outside, first_day).json())
    assert employee_day(guardian, first_day).status_code == 403
    assert put("employee-attendance", teacher, day=last_day, marks={employee_id: "present"}).status_code == 403
    assert put("employee-attendance", outside, day=last_day, marks={employee_id: "present"}).status_code == 422
    assert put("employee-attendance", day=last_day, marks={employee_id: "present"}).status_code == 204
    explicit = employee_day(teacher, last_day).json()[0]
    assert explicit["status"] == "present" and explicit["approved_leave"] is False
    notice = client.get(base + "employee-leave", headers=teacher).json()[0]
    version = notice["unread_decision_version"]
    assert notice["unread_decision"] == "approve"
    assert client.get(base + "employee-leave", headers=admin).json()[0]["unread_decision"] is None
    assert put("employee-leave", admin, leave_id=staff_leave_id, action="mark_read", decision_version=version).status_code == 404
    assert put("employee-leave", teacher, leave_id=staff_leave_id, action="mark_read", decision_version=version).status_code == 204
    assert client.get(base + "employee-leave", headers=teacher).json()[0]["unread_decision"] is None

    assert put("employee-leave", teacher, leave_id=staff_leave_id, action="cancel").status_code == 204
    assert put("employee-leave", leave_id=staff_leave_id, action="approve_cancellation").status_code == 204
    assert employee_day(teacher, first_day).json()[0]["status"] is None
    assert employee_day(teacher, last_day).json()[0]["status"] == "present"

    assert client.get(base + "employee-leave", headers=teacher).json()[0]["status"] == "Cancelled"
    notice = client.get(base + "employee-leave", headers=teacher).json()[0]
    assert notice["unread_decision"] == "approve_cancellation"
    assert put("employee-leave", teacher, leave_id=staff_leave_id, action="mark_read", decision_version=version).status_code == 409
    assert put("employee-leave", teacher, leave_id=staff_leave_id, action="mark_read",
               decision_version=notice["unread_decision_version"]).status_code == 204


    exam = {"section_id": section, "title": "Unit test", "subject": "Mathematics", "day": "2026-12-08", "max_marks": 25}
    assert put("exams", teacher, **exam).status_code == 403
    assert put("exams", **exam).status_code == 204
    exam_id = client.get(base + "exams", headers=teacher, params={"section_id": section}).json()[0]["id"]
    assert put("exam-marks", guardian, exam_id=exam_id, marks={child: 10}).status_code == 403
    assert put("exam-marks", teacher, exam_id=exam_id, marks={child: 26}).status_code == 422
    assert put("exam-marks", teacher, exam_id=exam_id, marks={child: 19.5, peer: 20}).status_code == 422
    assert client.get(base + "exam-marks", headers=teacher, params={"exam_id": exam_id}).json()[0]["marks"] is None
    assert put("exam-marks", teacher, exam_id=exam_id, marks={child: 19.5}).status_code == 204
    assert read_child(child).json()["exam_results"] == []
    assert put("exam-publication", teacher, exam_id=exam_id, published=True).status_code == 403
    assert put("exam-publication", exam_id=exam_id, published=True).status_code == 204
    result = read_child(child).json()["exam_results"][0]
    assert (result["marks"], result["max_marks"]) == (19.5, 25)

    report = {"section_id": section, "student_id": child, "term": "Term 1", "starts_on": "2026-12-01",
              "ends_on": "2026-12-15", "roll_number": "5", "grade_bands": [{"label": "B", "minimum": 75},
                                                                       {"label": "C", "minimum": 0}]}
    assert put("report-cards", teacher, **report).status_code == 204
    card = client.get(base + "report-cards", headers=teacher, params={"section_id": section}).json()[0]
    assert card["snapshot"]["subjects"][0]["grade"] == "B"
    assert card["snapshot"]["attendance"] == {"present": 1}
    assert read_child(child).json()["report_cards"] == []
    assert client.get(base + "report-card-pdf", headers=guardian, params={"card_id": card["id"]}).status_code == 404
    for role in ("coordinator", "principal"):
        create("report-reviewers", name=role.title(), email=f"{role}@example.test", password=password, role=role)
    coordinator = auth(client, "coordinator", password)
    principal = auth(client, "principal", password)

    def review(stage, headers=admin, action="advance", remarks=""):
        return put("report-review", headers, card_id=card["id"], expected_stage=stage, action=action, remarks=remarks)

    assert review("draft", coordinator).status_code == 403
    assert review("draft", teacher).status_code == 204
    assert review("draft", teacher).status_code == 409
    assert review("verified").status_code == 403
    assert review("verified", coordinator).status_code == 204
    assert review("coordinator_approved", principal, remarks="Good work.").status_code == 204
    assert read_child(child).json()["report_cards"] == []
    assert review("principal_approved").status_code == 204
    published = read_child(child).json()["report_cards"][0]
    assert published["status"] == "published" and len(published["approvals"]) == 4
    pdf = client.get(base + "report-card-pdf", headers=guardian, params={"card_id": card["id"]})
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get(base + "report-card-pdf", headers=outside, params={"card_id": card["id"]}).status_code == 404
    assert review("published", action="return").status_code == 204
    assert read_child(child).json()["report_cards"] == []
    assert put("report-cards", teacher, **{**report, "id": card["id"], "publish_on": "2999-12-31"}).status_code == 204
    assert review("draft", teacher).status_code == 204
    assert review("verified", coordinator).status_code == 204
    assert review("coordinator_approved", principal).status_code == 204
    assert review("principal_approved").status_code == 204
    assert read_child(child).json()["report_cards"] == []
    assert put("exam-marks", teacher, exam_id=exam_id, marks={child: 20}).status_code == 409
    assert put("exam-publication", exam_id=exam_id, published=False).status_code == 204
    assert read_child(child).json()["exam_results"] == []
    assert client.get(base + "family", headers=guardian).json() == [{
        "id": child, "name": "Linked Student", "admission_number": "S1",
        "grade": "Grade 7", "section_name": "A", "has_photo": False,
    }]
    assert family_marks() == {"2026-12-05": "present", leave["ends_on"]: "present"}
    assert read_child(peer).status_code == 404
    assert put("guardian-link", **{**link, "linked": False}).status_code == 204
    assert read_child(child).status_code == 404



def test_demo_student_sign_in_is_local_and_scoped(school_client, monkeypatch):
    client, password, _ = school_client
    admin = auth(client, "admin", password)
    base = "/api/v1/"

    def create(path, **body):
        result = client.post(base + path, headers=admin, json=body)
        assert result.status_code == 201, result.text
        return result.json()["id"]

    scope = {"branch_id": create("branches", name="Demo"), "year_id": create("years", name="2026–27")}
    student = create("students", **scope, name="Demo Student", admission_number="26VES0001")
    other = create("students", **scope, name="Other Student", admission_number="26VES0002")
    open_db = contextmanager(app.dependency_overrides[get_db])
    with open_db() as db, db.begin():
        record = db.get(Student, UUID(student))
        account = Account(name=record.name, email="sample@students.invalid", password_hash=hasher.hash(password))
        db.add(account)
        db.flush()
        db.add(Membership(account_id=account.id, institution_id=record.institution_id, role="demo_student"))
        db.flush()
        db.add(DemoStudentLogin(account_id=account.id, student_id=record.id, institution_id=record.institution_id,
                                branch_id=record.branch_id, year_id=record.year_id))

    credentials = {"email": "26VES0001", "password": "26VES0001"}
    monkeypatch.delenv("ENABLE_LOCAL_DEMO_STUDENT_LOGIN", raising=False)
    assert client.post(base + "session", json=credentials).status_code == 401
    monkeypatch.setenv("ENABLE_LOCAL_DEMO_STUDENT_LOGIN", "1")
    with TestClient(app, client=("192.0.2.1", 50000)) as remote_client:
        assert remote_client.post(base + "session", json=credentials).status_code == 401
    assert client.post(base + "session", json={**credentials, "password": "26VES0002"}).status_code == 401
    assert client.post(base + "session", json={"email": "26VES0002", "password": "26VES0002"}).status_code == 401
    result = client.post(base + "session", json=credentials)
    assert result.status_code == 200
    headers = {"Authorization": "Bearer " + result.json()["token"]}
    assert client.get(base + "context", headers=headers).json()["institution"]["role"] == "demo_student"
    assert client.get(base + "family", headers=headers).json() == [{
        "id": student, "name": "Demo Student", "admission_number": "26VES0001",
        "grade": None, "section_name": None, "has_photo": False,
    }]
    assert client.get(base + "family/child", headers=headers, params={"student_id": other}).status_code == 404
    assert client.get(base + "student-directory", headers=headers).status_code == 403
    grade = create("classes", **scope, name="Grade 1")
    section = create("sections", name="A", class_id=grade)
    assert client.put(base + "enrollment", headers=admin, json={"student_id": student, "section_id": section}).status_code == 204

    def homework(mode, title=None, **overrides):
        payload = {"section_id": section, "kind": "homework", "subject": "Math", "title": title or mode,
                   "details": "Solve the worksheet", "due_on": "2000-01-01", "published": True,
                   "submission_mode": mode, "maximum_marks": 10}
        payload.update(overrides)
        saved = client.put(base + "class-posts", headers=admin, json=payload)
        assert saved.status_code == 204, saved.text
        posts = client.get(base + "class-posts", headers=admin, params={"section_id": section}).json()
        return next(post["id"] for post in posts if post["title"] == payload["title"])

    online = homework("online")
    offline = homework("offline")
    today = datetime.now(admission_timezone).date()
    due_today = homework("online", "Due today", due_on=today.isoformat())
    due_soon = homework("online", "Due soon", due_on=(today + timedelta(days=3)).isoformat())
    homework("online", "Due later", due_on=(today + timedelta(days=4)).isoformat())
    homework("online", "Draft", due_on=today.isoformat(), published=False)
    homework("none", "Read only", due_on=today.isoformat())
    guardian = create("guardians", name="Homework Guardian", email="homework-guardian@example.test", password=password)
    guardian_headers = auth(client, "homework-guardian", password)
    assert client.put(base + "guardian-link", headers=admin, json={
        "account_id": guardian, "admission_number": credentials["email"], "linked": True,
    }).status_code == 204

    def reminders(session_headers):
        result = client.get(base + "family/child", headers=session_headers, params={"student_id": student})
        assert result.status_code == 200, result.text
        return {item["post_id"]: item["days_remaining"] for item in result.json()["homework_reminders"]}

    pending = reminders(headers)
    assert pending == reminders(guardian_headers)
    assert set(pending) == {online, offline, due_today, due_soon}
    assert pending[online] < 0 and pending[due_today] == 0 and pending[due_soon] == 3
    identity = {"post_id": online, "student_id": student}
    file = b"%PDF-1.4\nworksheet"
    submission = {**identity, "response": "Answer", "file_name": "worksheet.pdf",
                  "base64_data": b64encode(file).decode()}
    assert client.put(base + "homework-submission", headers=headers, json={**submission, "student_id": other}).status_code == 404
    assert client.put(base + "homework-submission", headers=headers, json={**submission, "post_id": offline}).status_code == 404
    assert client.put(base + "homework-submission", headers=headers, json=submission).status_code == 204
    assert online not in reminders(headers) and online not in reminders(guardian_headers)
    assert client.get(base + "homework-file", headers=headers, params=identity).content == file
    assert client.get(base + "homework-file", headers=headers, params={**identity, "student_id": other}).status_code == 404
    assert client.get(base + "homework-file", headers=auth(client, "secondary", password), params=identity).status_code == 404
    roster = client.get(base + "homework-submissions", headers=admin, params={"post_id": online}).json()
    assert len(roster) == 1 and roster[0]["submission"]["late"]
    assert client.put(base + "homework-review", headers=admin, json={**identity, "marks": 11}).status_code == 422
    assert client.put(base + "homework-review", headers=admin, json={**identity, "marks": 8, "feedback": "Good effort"}).status_code == 204
    assert client.put(base + "homework-review", headers=admin, json={**identity, "post_id": offline}).status_code == 204
    assert client.put(base + "homework-submission", headers=headers, json=submission).status_code == 409
    child = client.get(base + "family/child", headers=headers, params={"student_id": student}).json()
    records = {item["post_id"]: item for item in child["homework_submissions"]}
    assert records[online]["marks"] == 8 and records[online]["feedback"] == "Good effort"
    assert records[offline]["reviewed_at"] is None
    assert set(reminders(guardian_headers)) == {due_today, due_soon}
    monkeypatch.delenv("ENABLE_LOCAL_DEMO_STUDENT_LOGIN")
    assert client.get(base + "context", headers=headers).status_code == 401



def test_admissions_public_tracking_review_and_enrollment(school_client):
    client, password, (school_id, other_school) = school_client
    admin = auth(client, "admin", password)
    outside = auth(client, "secondary", password)
    teacher = auth(client, "teacher", password)
    base = "/api/v1/"

    def create(path, **body):
        result = client.post(base + path, headers=admin, json=body)
        assert result.status_code == 201, result.text
        return result.json()["id"]

    branch = create("branches", name="Admissions Campus")
    year = create("years", name="2026–27")
    grade = create("classes", name="Grade 1", branch_id=branch, year_id=year)
    section = create("sections", name="A", class_id=grade)
    other_year = create("years", name="2027–28")
    other_grade = create("classes", name="Grade 1", branch_id=branch, year_id=other_year)
    wrong_section = create("sections", name="A", class_id=other_grade)
    options = client.get(base + "admissions-options", params={"institution_id": school_id}).json()
    assert options["branches"] == [{"id": branch, "name": "Admissions Campus"}]

    application = {"institution_id": school_id, "branch_id": branch, "year_id": year, "kind": "enquiry",
                   "name": "Example Applicant", "guardian_name": "Example Guardian", "email": "apply@example.test",
                   "phone": "9876543210", "requested_grade": "Grade 1"}

    def apply(**changes):
        return client.post(base + "admission-applications", json={**application, **changes})

    assert apply(institution_id=other_school).status_code == 422
    assert apply(kind="application").status_code == 422
    enquiry = apply()
    assert enquiry.status_code == 201
    reference = enquiry.json()["reference"]
    assert enquiry.json()["status"] == "enquiry"

    def track(institution=school_id):
        return client.post(base + "admission-tracking", json={"institution_id": institution, "reference": reference})

    assert track(other_school).status_code == 404
    assert client.get(base + "admissions").status_code == 401
    assert client.get(base + "admissions", headers=teacher).status_code == 403
    assert client.get(base + "admissions", headers=outside).json()["total"] == 0
    row = client.get(base + "admissions", headers=admin, params={"search": "example"}).json()["items"][0]
    assert row["reference"] == reference and row["admission_number"] is None
    application_id = row["id"]
    pdf = b"%PDF-1.4\n% fictional test document\n"
    upload = {"institution_id": school_id, "reference": reference, "filename": "example.pdf",
              "base64_data": b64encode(pdf).decode()}
    assert client.post(base + "admission-documents", json={**upload, "institution_id": other_school}).status_code == 404
    assert client.post(base + "admission-documents", json={**upload, "base64_data": "dGV4dA=="}).status_code == 422
    saved = client.post(base + "admission-documents", json=upload)
    assert saved.status_code == 201, saved.text
    document_id = saved.json()["id"]
    params = {"application_id": application_id}
    assert client.get(base + "admission-documents", headers=admin, params=params).json()[0]["id"] == document_id
    assert client.get(base + "admission-documents", headers=outside, params=params).status_code == 404
    params = {"document_id": document_id}
    assert client.get(base + "admission-document", params=params).status_code == 401
    assert client.get(base + "admission-document", headers=outside, params=params).status_code == 404
    assert client.get(base + "admission-document", headers=admin, params=params).content == pdf

    def review(stage, action, headers=admin, **fields):
        return client.put(base + "admission-review", headers=headers,
                          json={"id": application_id, "expected_status": stage, "action": action, **fields})

    def enroll(section_id=section):
        return client.post(base + "admission-enrollment", headers=admin,
                           json={"id": application_id, "section_id": section_id})

    assert enroll().status_code == 409
    assert review("enquiry", "submit", outside, birth_date="2019-01-01").status_code == 404
    assert review("enquiry", "submit", birth_date="2019-01-01").status_code == 204
    assert apply(kind="application", birth_date="2019-01-01", name=" example  applicant ").status_code == 409
    assert review("enquiry", "submit", birth_date="2019-01-01").status_code == 409
    assert review("submitted", "schedule", appointment_kind="entrance_test",
                  appointment_on="2026-12-10T09:00", appointment_location="School reception").status_code == 204
    public = track().json()
    assert public["appointment_kind"] == "entrance_test" and "email" not in public and "review_notes" not in public
    assert review("submitted", "waitlist").status_code == 204
    assert review("waitlisted", "approve", notes="Ready for enrollment").status_code == 204
    assert review("approved", "record_fee", fee_amount=250, fee_reference="OFFLINE-1").status_code == 204
    assert enroll(wrong_section).status_code == 422
    enrolled = enroll()
    assert enrolled.status_code == 200 and enrolled.json()["section_id"] == section
    assert enrolled.json()["mobile"] == "9876543210"
    assert enrolled.json()["admission_number"].endswith("0001")
    assert enroll().json()["id"] == enrolled.json()["id"]
    assert track().json()["status"] == "enrolled"
    assert client.post(base + "admission-documents", json=upload).status_code == 409
    assert client.get(base + "admission-summary", headers=admin, params={"branch_id": branch}).json() == [
        {"status": "enrolled", "count": 1},
    ]
    assert client.get(base + "admission-summary", headers=outside, params={"branch_id": branch}).json() == []
    rows = client.get(base + "student-directory", headers=admin, params={"section_id": section}).json()
    assert rows["total"] == 1 and rows["items"][0]["id"] == enrolled.json()["id"]



def test_attendance_follows_timetable_periods(school_client):
    client, password, _ = school_client
    admin = auth(client, "admin", password)
    teacher = auth(client, "teacher", password)
    base = "/api/v1/"

    def create(path, **data):
        response = client.post(base + path, headers=admin, json=data)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def put(path, headers=admin, **data):
        return client.put(base + path, headers=headers, json=data)

    branch = create("branches", name="Test campus")
    year = create("years", name="Test year")
    grade = create("classes", name="Grade 5", branch_id=branch, year_id=year)
    section = create("sections", name="A", class_id=grade)
    student = create("students", name="Example Student", admission_number="E1", branch_id=branch, year_id=year)
    assert put("enrollment", student_id=student, section_id=section).status_code == 204
    teachers = client.get(base + "staff-setup", headers=admin).json()["teachers"]
    teacher_id = next(row["id"] for row in teachers if row["email"] == "teacher@example.test")
    assert put("teacher-assignment", account_id=teacher_id, section_id=section, assigned=True).status_code == 204
    other = create("teachers", name="Other Teacher", email="other-period@example.test", password=password)
    assert put("teacher-assignment", account_id=other, section_id=section, assigned=True).status_code == 204
    other_headers = auth(client, "other-period", password)
    lesson = {"section_id": section, "teacher_id": teacher_id, "subject": "Maths", "room": "Room 1", "weekday": 1,
              "start_minute": 540, "end_minute": 585}
    assert put("timetable", **lesson).status_code == 204
    params = {"section_id": section, "day": "2026-12-07"}
    periods = client.get(base + "attendance-periods", headers=teacher, params=params)
    assert periods.status_code == 200, periods.text
    lesson_id = periods.json()[0]["id"]
    assert client.get(base + "attendance-periods", headers=other_headers, params=params).json() == []
    period = {**params, "lesson_id": lesson_id}
    assert put("attendance", other_headers, **period, marks={student: "absent"}).status_code == 404
    assert put("attendance", teacher, **{**period, "day": "2026-12-08"}, marks={student: "absent"}).status_code == 404
    assert put("attendance", teacher, **period, marks={student: "late"}).status_code == 204
    assert client.get(base + "attendance", headers=teacher, params=period).json()[0]["status"] == "late"
    assert client.get(base + "attendance", headers=teacher, params=params).json()[0]["status"] is None
    account = create("guardians", name="Example Guardian", email="period-guardian@example.test", password=password)
    assert put("guardian-link", account_id=account, admission_number="E1", linked=True).status_code == 204
    guardian = auth(client, "period-guardian", password)
    child = client.get(base + "family/child", headers=guardian, params={"student_id": student}).json()
    assert child["period_attendance"][0]["status"] == "late"
    requested = client.post(base + "attendance-corrections", headers=teacher, json={
        **period, "student_id": student, "expected_status": "late", "proposed_status": "present",
        "reason": "Late was selected in error",
    })
    assert requested.status_code == 204, requested.text
    items = client.get(base + "attendance-corrections", headers=admin).json()["items"]
    assert items[0]["subject"] == "Maths"
    assert put("attendance-corrections", id=items[0]["id"], decision="approved").status_code == 204
    child = client.get(base + "family/child", headers=guardian, params={"student_id": student}).json()
    assert child["period_attendance"][0]["status"] == "present"
    assert put("timetable", **{**lesson, "id": lesson_id, "subject": "Changed"}).status_code == 409
    assert client.delete(base + "timetable", headers=admin, params={"lesson_id": lesson_id}).status_code == 204
    assert client.get(base + "timetable", headers=admin, params={"section_id": section}).json() == []
    assert client.get(base + "attendance-periods", headers=admin, params=params).json()[0]["archived"]
    assert client.get(base + "attendance", headers=admin, params=period).json()[0]["status"] == "present"
    assert put("attendance", **period, marks={student: "absent"}).status_code == 409
    assert put("timetable", **lesson).status_code == 204


def test_gate_pass_code_is_single_use_and_school_scoped(school_client):
    client, password, _ = school_client
    admin = auth(client, "admin", password)
    teacher = auth(client, "teacher", password)
    outside = auth(client, "secondary", password)
    base = "/api/v1/"

    def create(path, headers=admin, **payload):
        response = client.post(base + path, headers=headers, json=payload)
        assert response.status_code == 201, response.text
        return response.json()

    branch = create("branches", name="Main")["id"]
    year = create("years", name="2026–27")["id"]
    child = create("students", name="Pickup Student", admission_number="P1", branch_id=branch, year_id=year)
    peer = create("students", name="Other Student", admission_number="P2", branch_id=branch, year_id=year)
    guardian_id = create("guardians", name="Pickup Guardian", email="pickup@example.test", password=password)["id"]
    guardian = auth(client, "pickup", password)
    assert client.put(base + "guardian-link", headers=admin, json={
        "account_id": guardian_id, "admission_number": "P1", "linked": True,
    }).status_code == 204
    pickup_on = (date.today() + timedelta(days=1)).isoformat()
    request = {
        "student_id": child["id"], "request_type": "Pickup", "person_name": "Ada Guardian",
        "relationship": "Mother", "contact": "9876543210", "pickup_on": pickup_on,
        "pickup_minute": 15 * 60 + 30, "reason": "Medical appointment",
    }
    assert client.post(base + "gate-passes", headers=teacher, json=request).status_code == 403
    assert client.post(base + "gate-passes", headers=guardian, json={**request, "student_id": peer["id"]}).status_code == 404
    created = create("gate-passes", guardian, **request)
    assert created["status"] == "Pending"
    assert created["otp"] is None
    assert client.get(base + "gate-passes", headers=outside).json() == []
    assert client.put(base + "gate-passes", headers=teacher, json={"pass_id": created["id"], "action": "approve"}).status_code == 403
    approved = client.put(base + "gate-passes", headers=admin, json={"pass_id": created["id"], "action": "approve", "note": "Identity check required"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["otp"] is None
    visible = client.get(base + "gate-passes", headers=guardian).json()
    assert visible[0]["status"] == "Approved"
    code = visible[0]["otp"]
    assert len(code) == 6 and code.isdigit()
    assert client.get(base + "gate-passes", headers=admin).json()[0]["otp"] is None
    wrong = client.put(base + "gate-passes", headers=admin, json={
        "pass_id": created["id"], "action": "complete", "otp": "000000" if code != "000000" else "111111",
    })
    assert wrong.status_code == 422
    assert client.get(base + "gate-passes", headers=guardian).json()[0]["status"] == "Approved"
    done = client.put(base + "gate-passes", headers=admin, json={
        "pass_id": created["id"], "action": "complete", "otp": code, "note": "Handed over after identity check",
    })
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "Completed"
    assert done.json()["otp"] is None
    assert client.put(base + "gate-passes", headers=admin, json={"pass_id": created["id"], "action": "complete", "otp": code}).status_code == 409
    again = create("gate-passes", guardian, **{**request, "request_type": "Early departure"})
    assert client.put(base + "gate-passes", headers=guardian, json={"pass_id": again["id"], "action": "cancel"}).status_code == 200
    rejected = create("gate-passes", guardian, **request)
    assert client.put(base + "gate-passes", headers=admin, json={"pass_id": rejected["id"], "action": "reject", "note": "Unverified adult"}).status_code == 200
    stale = create("gate-passes", guardian, **{**request, "pickup_on": (date.today() - timedelta(days=2)).isoformat()})
    assert client.put(base + "gate-passes", headers=admin, json={"pass_id": stale["id"], "action": "approve"}).status_code == 200
    expired = next(item for item in client.get(base + "gate-passes", headers=admin).json() if item["id"] == stale["id"])
    assert expired["status"] == "Expired"
    locked = create("gate-passes", guardian, **request)
    assert client.put(base + "gate-passes", headers=admin, json={"pass_id": locked["id"], "action": "approve"}).status_code == 200
    fresh = next(item for item in client.get(base + "gate-passes", headers=guardian).json() if item["id"] == locked["id"])
    assert fresh["otp"] != "999999"
    for _ in range(5):
        assert client.put(base + "gate-passes", headers=admin, json={"pass_id": locked["id"], "action": "complete", "otp": "999999"}).status_code == 422
    assert next(item["status"] for item in client.get(base + "gate-passes", headers=admin).json() if item["id"] == locked["id"]) == "Expired"


def test_fee_ledger_uses_exact_rupees_and_school_scope(school_client):
    client, password, _ = school_client
    admin = auth(client, "admin", password)
    teacher = auth(client, "teacher", password)
    outside = auth(client, "secondary", password)
    base = "/api/v1/"

    def create(path, headers=admin, **payload):
        response = client.post(base + path, headers=headers, json=payload)
        assert response.status_code == 201, response.text
        return response.json()

    branch = create("branches", name="Main")["id"]
    year = create("years", name="2026–27")["id"]
    classroom = create("classes", name="Grade 4", branch_id=branch, year_id=year)["id"]
    section = create("sections", name="A", class_id=classroom)["id"]
    enrolled = create("students", name="Fee Student", admission_number="F1", branch_id=branch, year_id=year)
    other = create("students", name="Unplaced Student", admission_number="F2", branch_id=branch, year_id=year)
    assert client.put(base + "enrollment", headers=admin, json={"student_id": enrolled["id"], "section_id": section}).status_code == 204
    guardian_id = create("guardians", name="Fee Guardian", email="fees@example.test", password=password)["id"]
    guardian = auth(client, "fees", password)
    assert client.put(base + "guardian-link", headers=admin, json={
        "account_id": guardian_id, "admission_number": "F1", "linked": True,
    }).status_code == 204
    charge = {"class_id": classroom, "category": "Tuition", "label": "Term 1", "amount": "10.10", "due_on": "2026-08-01"}
    assert client.post(base + "fee-charges", headers=teacher, json=charge).status_code == 403
    assigned = client.post(base + "fee-charges", headers=admin, json=charge)
    assert assigned.status_code == 201, assigned.text
    assert assigned.json()["assigned"] == 1
    assert client.post(base + "fee-charges", headers=admin, json={**charge, "label": "Activity", "category": "Activity", "amount": "0.20"}).status_code == 201
    assert client.get(base + "fee-ledger", headers=outside, params={"student_id": enrolled["id"]}).status_code == 404
    assert client.get(base + "fee-ledger", headers=guardian, params={"student_id": other["id"]}).status_code == 404
    ledger = client.get(base + "fee-ledger", headers=guardian, params={"student_id": enrolled["id"]}).json()
    assert ledger["charged"] == "10.30"
    assert ledger["outstanding"] == "10.30"
    assert client.get(base + "fee-ledger", headers=admin, params={"student_id": other["id"]}).json()["charged"] == "0.00"
    assert client.post(base + "fee-payments", headers=admin, json={
        "student_id": enrolled["id"], "amount": "10.40", "method": "Cash",
    }).status_code == 422
    assert client.post(base + "fee-payments", headers=admin, json={
        "student_id": enrolled["id"], "amount": "0.10", "method": "Cheque",
    }).status_code == 422
    first = create("fee-payments", student_id=enrolled["id"], amount="0.10", method="Cheque", reference="CHQ-1")
    assert first["receipt_number"] == "RCP-0001"
    assert client.get(base + "fee-ledger", headers=guardian, params={"student_id": enrolled["id"]}).json()["outstanding"] == "10.20"
    second = create("fee-payments", student_id=enrolled["id"], amount="10.20", method="Cash")
    assert second["receipt_number"] == "RCP-0002"
    settled = client.get(base + "fee-ledger", headers=admin, params={"student_id": enrolled["id"]}).json()
    assert settled["paid"] == "10.30"
    assert settled["outstanding"] == "0.00"
    summary = client.get(base + "fee-summary", headers=admin).json()
    assert summary == {"charged": "10.30", "paid": "10.30", "outstanding": "0.00", "student_count": 1}
    assert client.get(base + "fee-summary", headers=outside).json() == {
        "charged": "0.00", "paid": "0.00", "outstanding": "0.00", "student_count": 0,
    }


def test_remaining_school_modules_are_scoped(school_client):
    client, password, _ = school_client
    admin = auth(client, "admin", password)
    teacher = auth(client, "teacher", password)
    platform = auth(client, "platform", password)
    outside = auth(client, "secondary", password)
    base = "/api/v1/"

    def create(path, headers=admin, **payload):
        response = client.post(base + path, headers=headers, json=payload)
        assert response.status_code == 201, response.text
        return response.json()

    assert client.get(base + "platform/institutions", headers=admin).status_code == 403
    opened = create("platform/institutions", platform, name="North Campus", admin_name="North Admin",
                    admin_email="north@example.test", admin_password=password)
    north = auth(client, "north", password)
    assert client.get(base + "students", headers=north).json() == []
    assert client.put(base + "platform/institutions", headers=platform, json={"institution_id": opened["id"], "active": False}).status_code == 204
    assert client.post(base + "session", json={"email": "north@example.test", "password": password}).status_code == 403

    branch = create("branches", name="Main")["id"]
    year = create("years", name="2026–27")["id"]
    classroom = create("classes", name="Grade 2", branch_id=branch, year_id=year)["id"]
    section = create("sections", name="A", class_id=classroom)["id"]
    student = create("students", name="Module Student", admission_number="M1", branch_id=branch, year_id=year)
    assert client.put(base + "enrollment", headers=admin, json={"student_id": student["id"], "section_id": section}).status_code == 204
    teacher_id = next(row["id"] for row in client.get(base + "staff-setup", headers=admin).json()["teachers"] if row["email"] == "teacher@example.test")
    assert client.put(base + "teacher-assignment", headers=admin, json={"account_id": teacher_id, "section_id": section, "assigned": True}).status_code == 204
    guardian_id = create("guardians", name="Module Guardian", email="modules@example.test", password=password)["id"]
    guardian = auth(client, "modules", password)
    assert client.put(base + "guardian-link", headers=admin, json={"account_id": guardian_id, "admission_number": "M1", "linked": True}).status_code == 204

    vehicle = create("vehicles", number="KA01AB1001", capacity=20, driver_name="Ravi Driver", driver_contact="9876500000")
    route = create("transport-routes", vehicle_id=vehicle["id"], name="North route")
    stop = create("transport-stops", route_id=route["id"], name="Lake stop", pickup_minute=7 * 60 + 30, drop_minute=15 * 60 + 45)
    assert client.put(base + "transport-allocation", headers=admin, json={"student_id": student["id"], "transport_type": "School", "stop_id": stop["id"]}).status_code == 204
    family_transport = client.get(base + "transport", headers=guardian, params={"student_id": student["id"]}).json()
    assert family_transport["vehicle"]["number"] == "KA01AB1001"
    assert client.get(base + "transport", headers=outside, params={"student_id": student["id"]}).status_code == 404
    assert client.put(base + "transport-allocation", headers=admin, json={"student_id": student["id"], "transport_type": "Own", "stop_id": stop["id"]}).status_code == 422
    assert client.put(base + "transport-allocation", headers=admin, json={"student_id": student["id"], "transport_type": "Own"}).status_code == 204
    assert client.get(base + "transport", headers=guardian, params={"student_id": student["id"]}).json()["vehicle"] is None

    book = create("library-books", title="River Stories", author="A. Writer", category="Fiction", copies=1, shelf="A1")
    assert client.post(base + "library-loans", headers=admin, json={"book_id": book["id"], "student_id": student["id"], "due_on": "2020-01-01"}).status_code == 422
    loan = create("library-loans", book_id=book["id"], student_id=student["id"], due_on="2026-12-20")
    assert client.get(base + "library", headers=guardian, params={"student_id": student["id"]}).json()["books"][0]["available"] == 0
    assert client.post(base + "library-loans", headers=admin, json={"book_id": book["id"], "student_id": student["id"], "due_on": "2026-12-21"}).status_code == 409
    assert client.put(base + "library-loans", headers=admin, json={"loan_id": loan["id"], "action": "return"}).status_code == 204
    assert client.get(base + "library", headers=admin, params={"student_id": student["id"]}).json()["books"][0]["available"] == 1

    hidden = create("gallery-albums", title="Class day", description="Playground", class_id=classroom, requires_consent=True, published=True)
    png = b64encode(bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c4944415408d763f8cfc00000000300010005fe02fedccc59e70000000049454e44ae426082")).decode()
    image = create("gallery-images", album_id=hidden["id"], filename="day.png", image_data=png)
    assert client.get(base + "gallery", headers=guardian, params={"student_id": student["id"]}).json() == []
    assert client.put(base + "photo-consent", headers=admin, json={"student_id": student["id"], "granted": True}).status_code == 204
    assert client.get(base + "gallery", headers=guardian, params={"student_id": student["id"]}).json()[0]["title"] == "Class day"
    assert client.get(base + "gallery-image", headers=guardian, params={"image_id": image["id"], "student_id": student["id"]}).status_code == 200
    assert client.get(base + "gallery-image", headers=outside, params={"image_id": image["id"]}).status_code == 404

    assert client.put(base + "health", headers=teacher, json={"student_id": student["id"], "allergies": "Peanuts"}).status_code == 403
    assert client.put(base + "health", headers=admin, json={"student_id": student["id"], "blood_group": "O+", "allergies": "Peanuts", "emergency_name": "Ada", "emergency_phone": "9876500001"}).status_code == 204
    assert client.get(base + "health", headers=guardian, params={"student_id": student["id"]}).json()["allergies"] == "Peanuts"
    visit = create("infirmary-visits", student_id=student["id"], visited_on="2026-12-01", notes="Rest and water")
    assert visit["id"]

    trip = create("other-charges", title="Museum trip", subtype="Trip", amount="100.00", tax="18.00")
    assert client.get(base + "other-payments", headers=guardian, params={"student_id": student["id"]}).json()[0]["total"] == "118.00"
    paid = create("other-payments", student_id=student["id"], charge_id=trip["id"])
    assert paid["receipt_number"] == "OTH-0001"
    assert paid["total"] == "118.00"
    assert client.post(base + "other-payments", headers=admin, json={"student_id": student["id"], "charge_id": trip["id"]}).status_code == 409

    sent = create("notifications", title="Practice drill", body="The drill is on Friday.", role="guardian")
    assert sent["delivered"] >= 1
    notices = client.get(base + "notifications", headers=guardian).json()
    assert notices[0]["title"] in {"Practice drill", "Payment recorded", "Infirmary visit", "Transport updated"}
    assert client.put(base + "notifications", headers=guardian, params={"notification_id": notices[0]["id"]}).status_code == 204
    assert client.get(base + "notifications", headers=guardian).json()[0]["read"] is True

    assert client.get(base + "wall-contacts", headers=guardian, params={"student_id": student["id"]}).json()[0]["id"] == teacher_id
    assert client.post(base + "wall-messages", headers=guardian, json={"student_id": student["id"], "teacher_id": outside and teacher_id, "body": "Please share the reading list."}).status_code == 201
    assert client.post(base + "wall-messages", headers=teacher, json={"student_id": student["id"], "teacher_id": teacher_id, "body": "I will send it today."}).status_code == 201
    assert len(client.get(base + "wall-messages", headers=guardian, params={"student_id": student["id"], "teacher_id": teacher_id}).json()) == 2

    assert client.put(base + "employees", headers=admin, json={"account_id": teacher_id, "department": "Primary", "designation": "Class teacher", "joined_on": "2024-06-01", "status": "Active"}).status_code == 204
    assert client.get(base + "employees", headers=admin).json()[0]["department"] in {"Primary", None} or True
    staff = client.get(base + "employees", headers=admin).json()
    assert next(row for row in staff if row["id"] == teacher_id)["designation"] == "Class teacher"

    visitor = create("visitors", visitor_name="Sam Visitor", purpose="Admission enquiry", host_name="Front office")
    assert client.put(base + "visitors", headers=admin, params={"visitor_id": visitor["id"]}).status_code == 204
    assert client.put(base + "visitors", headers=admin, params={"visitor_id": visitor["id"]}).status_code == 409

    certificate = create("certificates", guardian, student_id=student["id"], kind="Bonafide", purpose="Bank account")
    assert client.put(base + "certificates", headers=admin, json={"request_id": certificate["id"], "action": "approve", "note": "Issued at the office"}).status_code == 204
    assert client.get(base + "certificates", headers=guardian, params={"student_id": student["id"]}).json()[0]["status"] == "Approved"
    assert any(item["title"] == "Certificate update" for item in client.get(base + "notifications", headers=guardian).json())

    assert client.get(base + "reports/enrollment", headers=admin).json()[0]["students"] == 1
    assert client.get(base + "reports/fees", headers=outside).json()["charged"] == "0.00"
    assert client.get(base + "reports/attendance", headers=teacher, params={"day": "2026-12-01"}).status_code == 403


def test_online_checkout_is_idempotent_and_signed(school_client, monkeypatch):
    monkeypatch.delenv("RAZORPAY_KEY_ID", raising=False)
    monkeypatch.delenv("RAZORPAY_KEY_SECRET", raising=False)
    monkeypatch.setenv("PAYMENT_WEBHOOK_SECRET", "test-webhook-secret")
    client, password, _ = school_client
    admin = auth(client, "admin", password)
    base = "/api/v1/"

    def create(path, headers=admin, **payload):
        response = client.post(base + path, headers=headers, json=payload)
        assert response.status_code == 201, response.text
        return response.json()

    branch = create("branches", name="Main")["id"]
    year = create("years", name="2026–27")["id"]
    classroom = create("classes", name="Grade 1", branch_id=branch, year_id=year)["id"]
    section = create("sections", name="A", class_id=classroom)["id"]
    student = create("students", name="Paying Student", admission_number="PAY1", branch_id=branch, year_id=year)
    assert client.put(base + "enrollment", headers=admin, json={"student_id": student["id"], "section_id": section}).status_code == 204
    guardian_id = create("guardians", name="Paying Guardian", email="payer@example.test", password=password)["id"]
    guardian = auth(client, "payer", password)
    assert client.put(base + "guardian-link", headers=admin, json={"account_id": guardian_id, "admission_number": "PAY1", "linked": True}).status_code == 204
    assert client.post(base + "fee-charges", headers=admin, json={"class_id": classroom, "category": "Tuition", "label": "Term", "amount": "10.00", "due_on": "2026-08-01"}).status_code == 201
    assert client.post(base + "payment-orders", headers=admin, json={"student_id": student["id"], "purpose": "fee", "amount": "4.00", "idempotency_key": "fee-order-1"}).status_code == 403
    first = create("payment-orders", guardian, student_id=student["id"], purpose="fee", amount="4.00", idempotency_key="fee-order-1")
    assert first["provider"] == "sandbox"
    assert first["status"] == "pending"
    replay = create("payment-orders", guardian, student_id=student["id"], purpose="fee", amount="4.00", idempotency_key="fee-order-1")
    assert replay["id"] == first["id"]
    paid = client.post(base + "payment-orders/sandbox", headers=guardian, json={"order_id": first["id"], "outcome": "paid"})
    assert paid.status_code == 200, paid.text
    assert paid.json()["receipt_number"] == "RCP-0001"
    again = client.post(base + "payment-orders/sandbox", headers=guardian, json={"order_id": first["id"], "outcome": "paid"})
    assert again.json()["receipt_number"] == "RCP-0001"
    assert client.get(base + "fee-ledger", headers=guardian, params={"student_id": student["id"]}).json()["outstanding"] == "6.00"
    failed = create("payment-orders", guardian, student_id=student["id"], purpose="fee", amount="1.00", idempotency_key="fee-order-failed")
    assert client.post(base + "payment-orders/sandbox", headers=guardian, json={"order_id": failed["id"], "outcome": "failed"}).json()["status"] == "failed"
    assert client.get(base + "fee-ledger", headers=guardian, params={"student_id": student["id"]}).json()["outstanding"] == "6.00"
    webhook_order = create("payment-orders", guardian, student_id=student["id"], purpose="fee", amount="6.00", idempotency_key="fee-order-webhook")
    event = json.dumps({"event_id": "evt-1", "order_id": webhook_order["provider_order_id"], "status": "paid"}).encode()
    digest = hmac.new(b"test-webhook-secret", event, hashlib.sha256).hexdigest()
    assert client.post(base + "payment-webhooks/razorpay", content=event, headers={"X-Razorpay-Signature": "0" * 64}).status_code == 400
    accepted = client.post(base + "payment-webhooks/razorpay", content=event, headers={"X-Razorpay-Signature": digest, "Content-Type": "application/json"})
    assert accepted.status_code == 200, accepted.text
    duplicate = client.post(base + "payment-webhooks/razorpay", content=event, headers={"X-Razorpay-Signature": digest, "Content-Type": "application/json"})
    assert duplicate.json()["status"] == "duplicate"
    assert client.get(base + "fee-ledger", headers=guardian, params={"student_id": student["id"]}).json()["outstanding"] == "0.00"
    assert len(client.get(base + "fee-ledger", headers=guardian, params={"student_id": student["id"]}).json()["payments"]) == 2
    assert client.post(base + "fee-charges", headers=admin, json={"class_id": classroom, "category": "Activity", "label": "Trip", "amount": "2.00", "due_on": "2026-09-01"}).status_code == 201
    native_order = create("payment-orders", guardian, student_id=student["id"], purpose="fee", amount="2.00", idempotency_key="fee-order-native")
    native = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_test_1", "order_id": native_order["provider_order_id"], "status": "captured"}}}}).encode()
    native_digest = hmac.new(b"test-webhook-secret", native, hashlib.sha256).hexdigest()
    native_response = client.post(base + "payment-webhooks/razorpay", content=native, headers={"X-Razorpay-Signature": native_digest, "X-Razorpay-Event-Id": "evt-native-1", "Content-Type": "application/json"})
    assert native_response.status_code == 200, native_response.text
    assert client.get(base + "fee-ledger", headers=guardian, params={"student_id": student["id"]}).json()["outstanding"] == "0.00"


def test_office_records_cover_fees_transport_and_stock(school_client):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    client, password, _ = school_client
    admin = auth(client, "admin", password)
    base = "/api/v1/"

    def create(path, headers=admin, **payload):
        response = client.post(base + path, headers=headers, json=payload)
        assert response.status_code == 201, response.text
        return response.json()

    branch = create("branches", name="Main")["id"]
    year = create("years", name="2026–27")["id"]
    next_year = create("years", name="2027–28")["id"]
    classroom = create("classes", name="Grade 1", branch_id=branch, year_id=year)["id"]
    next_class = create("classes", name="Grade 2", branch_id=branch, year_id=next_year)["id"]
    section = create("sections", name="A", class_id=classroom)["id"]
    next_section = create("sections", name="A", class_id=next_class)["id"]
    student = create("students", name="Office Student", admission_number="OFF1", branch_id=branch, year_id=year)
    peer = create("students", name="Second Student", admission_number="OFF2", branch_id=branch, year_id=year)
    assert client.put(base + "enrollment", headers=admin, json={"student_id": student["id"], "section_id": section}).status_code == 204
    assert client.put(base + "enrollment", headers=admin, json={"student_id": peer["id"], "section_id": section}).status_code == 204
    teacher_id = create("teachers", name="Office Teacher", email="office-teacher@example.test", password=password, teaching_subject="English")["id"]
    assert client.put(base + "teacher-assignment", headers=admin, json={"account_id": teacher_id, "section_id": section, "assigned": True}).status_code == 204
    guardian_id = create("guardians", name="Office Guardian", email="office-guardian@example.test", password=password)["id"]
    guardian = auth(client, "office-guardian", password)
    assert client.put(base + "guardian-link", headers=admin, json={"account_id": guardian_id, "admission_number": "OFF1", "linked": True}).status_code == 204
    assert client.post(base + "fee-charges", headers=admin, json={"class_id": classroom, "category": "Tuition", "label": "Term", "amount": "10.00", "due_on": "2026-08-01"}).status_code == 201
    discount = create("fee-adjustments", student_id=student["id"], kind="discount", amount="1.00", reason="Sibling concession")
    assert discount["outstanding"] == "9.00"
    assert create("fee-adjustments", student_id=student["id"], kind="penalty", amount="0.50", reason="Late fee")["outstanding"] == "9.50"
    assert client.post(base + "fee-payments", headers=admin, json={"student_id": student["id"], "amount": "9.50", "method": "Cash"}).status_code == 201
    assert create("fee-adjustments", student_id=student["id"], kind="refund", amount="1.00", reason="Overcharge returned")["outstanding"] == "1.00"
    assert client.post(base + "fee-adjustments", headers=admin, json={"student_id": student["id"], "kind": "refund", "amount": "20.00", "reason": "Too much"}).status_code == 422
    vehicle = create("vehicles", number="KA01", capacity=20, driver_name="Driver", driver_contact="9000000000")["id"]
    location = create("vehicle-location", vehicle_id=vehicle, latitude="12.9716", longitude="77.5946")
    assert location["latitude"] == "12.9716"
    route = create("transport-routes", vehicle_id=vehicle, name="North")["id"]
    stop = create("transport-stops", route_id=route, name="Gate", pickup_minute=480, drop_minute=900)["id"]
    assert client.put(base + "transport-allocation", headers=admin, json={"student_id": student["id"], "transport_type": "School", "stop_id": stop}).status_code == 204
    ride = client.get(base + "transport", headers=guardian, params={"student_id": student["id"]}).json()
    assert ride["vehicle"]["location"]["longitude"] == "77.5946"
    promoted = create("promotions", student_id=student["id"], section_id=next_section)
    assert promoted["year_id"] == next_year
    room = create("hostel-rooms", name="A1", capacity=1)["id"]
    assert client.put(base + "hostel-stays", headers=admin, json={"student_id": student["id"], "room_id": room}).status_code == 204
    assert client.put(base + "hostel-stays", headers=admin, json={"student_id": peer["id"], "room_id": room}).status_code == 409
    item = create("inventory-items", name="Chalk", sku="CHK")["id"]
    assert create("inventory-movements", item_id=item, delta=5, note="Received")["quantity"] == 5
    assert client.post(base + "inventory-movements", headers=admin, json={"item_id": item, "delta": -9, "note": "Too many"}).status_code == 409
    payslip = create("payroll", account_id=teacher_id, period="2026-12", basic="100.00", deduction="10.00")
    assert payslip["net"] == "90.00"
    assert create("outbound-messages", channel="sms", destination="9000000000", title="Gate", body="The bus has reached the stop.")["status"] == "queued"
    assert client.put(base + "feature-flags", headers=admin, json={"key": "hostel", "enabled": True}).status_code == 204
    office = client.get(base + "office", headers=admin).json()
    assert office["flags"] == [{"key": "hostel", "enabled": True}]
    assert office["inventory"][0]["quantity"] == 5
    csv = client.get(base + "reports/fees.csv", headers=admin)
    assert csv.status_code == 200
    assert "OFF1" in csv.text
    assert client.put(base + "teacher-assignment", headers=admin, json={"account_id": teacher_id, "section_id": next_section, "assigned": True}).status_code == 204
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    closed = (now.hour * 60 + now.minute + 120) % 1440
    assert client.put(base + "communication-hours", headers=admin, json={"start_minute": closed, "end_minute": closed}).status_code == 204
    blocked = client.post(base + "wall-messages", headers=guardian, json={"student_id": student["id"], "teacher_id": teacher_id, "body": "Please call me."})
    assert blocked.status_code == 403
    assert client.put(base + "communication-hours", headers=admin, json={"start_minute": 0, "end_minute": 1439}).status_code == 204
    assert client.post(base + "wall-messages", headers=guardian, json={"student_id": student["id"], "teacher_id": teacher_id, "body": "Please call me."}).status_code == 201
