"""Đợt 3: students join by tapping their name; no personal invite codes."""

from __future__ import annotations

import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from app.core.config import Settings
from app.db.locks import EXAM_WRITE_LOCK
from app.db.migrate import alembic_config, upgrade_to_head
from app.db.models import Attempt, AuditEvent, ClassMembership, DeviceBinding, Exam, StudentInvite
from fastapi import WebSocketDisconnect
from httpx import Response
from sqlalchemy import func, select

from conftest import Room, join_by_name, roster_ids

V009 = "0009_no_lost_answers"


def _settings(tmp_path: Path) -> Settings:
    s = Settings(data_dir=tmp_path / "Data")
    s.ensure_data_dirs()
    return s


def _v009_database_with_invite(s: Settings) -> None:
    command.upgrade(alembic_config(s), V009)
    stamp = datetime.now(UTC).replace(tzinfo=None).isoformat(sep=" ")
    later = (datetime.now(UTC) + timedelta(hours=1)).replace(tzinfo=None).isoformat(sep=" ")
    with sqlite3.connect(s.db_path) as conn:
        conn.execute(
            "INSERT INTO teacher_profiles (id, display_name, settings_json, created_at) VALUES (1, 'GV', '{}', ?)",
            (stamp,),
        )
        conn.execute(
            "INSERT INTO classrooms (id, name, academic_year, teacher_id, created_at)"
            " VALUES ('c1', '12A1', '2026', 1, ?)",
            (stamp,),
        )
        conn.execute(
            "INSERT INTO students (id, roster_code, full_name, metadata_json, created_at, updated_at)"
            " VALUES ('s1', 'HS1', 'Em Giả', '{}', ?, ?)",
            (stamp, stamp),
        )
        conn.execute(
            "INSERT INTO exams (id, classroom_id, room_code, title, duration_s, status, seed, shuffle_questions,"
            " shuffle_options, paused_total_s, policy_json, created_at)"
            " VALUES ('e1', 'c1', 'ROOM01', 'Cũ', 900, 'CLOSED', 1, 1, 1, 0, '{}', ?)",
            (stamp,),
        )
        conn.execute(
            "INSERT INTO attempts (id, exam_id, student_id, session_id, state, presence_state, latest_revision,"
            " reconnect_count, hidden_event_count, extra_time_s, created_at, last_seen)"
            " VALUES ('a1', 'e1', 's1', 'sess', 'SUBMITTED', 'OFFLINE', 1, 0, 0, 0, ?, ?)",
            (stamp, stamp),
        )
        conn.execute(
            "INSERT INTO student_invites (id, exam_id, student_id, code_hash, invite_code, issued_at, expires_at)"
            " VALUES ('i1', 'e1', 's1', 'HASH', 'ABC123', ?, ?)",
            (stamp, later),
        )


def test_migration_0010_wipes_plaintext_invites(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    _v009_database_with_invite(s)

    backup = upgrade_to_head(s)

    with sqlite3.connect(s.db_path) as conn:
        assert conn.execute("SELECT invite_code, code_hash FROM student_invites").fetchone() == (None, "HASH")
        assert conn.execute("SELECT join_flags FROM attempts").fetchone() == ("[]",)
    assert backup is not None
    with sqlite3.connect(backup) as conn:
        assert conn.execute("SELECT invite_code FROM student_invites").fetchone() == ("ABC123",)


def test_migration_0010_downgrade(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    _v009_database_with_invite(s)
    upgrade_to_head(s)

    command.downgrade(alembic_config(s), V009)

    with sqlite3.connect(s.db_path) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(attempts)")}
        assert "join_flags" not in columns
        assert conn.execute("SELECT state FROM attempts").fetchone() == ("SUBMITTED",)


# --- Task 2: the names of an open room -------------------------------------------------------------


def open_waiting(room: Room, names: list[str]) -> tuple[str, str, list[str]]:
    """A new class holding ``names`` with a WAITING room; returns (exam_id, room_code, student_ids)."""
    class_id = room.teacher("POST", "/classes", json={"name": "12B", "academic_year": "2026-2027"}).json()["id"]
    student_ids = [
        room.teacher(
            "POST", f"/classes/{class_id}/students", json={"roster_code": f"B{i:02d}", "full_name": name}
        ).json()["id"]
        for i, name in enumerate(names)
    ]
    versions = [item["version_id"] for item in room.teacher("GET", "/questions/bank").json()]
    created = room.teacher(
        "POST",
        "/exams",
        json={
            "classroom_id": class_id,
            "title": "Phòng chờ",
            "duration_s": 600,
            "question_version_ids": versions,
            "open_waiting": True,
        },
    ).json()
    return created["exam"]["exam_id"], created["exam"]["room_code"], student_ids


def running_room_code(room: Room) -> str:
    with room.db() as db:
        return str(db.get(Exam, room.exam_id).room_code)


def test_names_only_for_open_room(room: Room) -> None:
    exam_id, code, _ = open_waiting(room, ["Lê An"])
    assert room.phone.get(f"/api/v1/room/{code}/names").status_code == 200
    running = running_room_code(room)
    assert room.phone.get(f"/api/v1/room/{running}/names").status_code == 200

    assert room.teacher("POST", f"/exams/{room.exam_id}/close").status_code == 200
    assert room.teacher("POST", f"/exams/{exam_id}/cancel").status_code == 200
    for gone in (running, code, "ZZZZZZ"):
        res = room.phone.get(f"/api/v1/room/{gone}/names")
        assert res.status_code == 404
        assert res.json()["detail"] == "Không tìm thấy phòng thi đang mở với mã này."


def test_names_fields_are_minimal(room: Room) -> None:
    _, code, ids = open_waiting(room, ["Trần Bình", "Lê An", "Lê An"])
    body = room.phone.get(f"/api/v1/room/{code}/names").json()
    assert body["exam_title"] == "Phòng chờ" and body["class_name"] == "12B" and body["exam_status"] == "WAITING"
    names = body["names"]
    assert [n["full_name"] for n in names] == ["Lê An", "Lê An", "Trần Bình"]
    assert all(set(n) == {"student_id", "full_name", "roster_code", "taken"} for n in names)
    assert {n["roster_code"] for n in names[:2]} == {"B01", "B02"}
    assert names[2]["roster_code"] is None
    assert {n["student_id"] for n in names} == set(ids)
    raw = room.phone.get(f"/api/v1/room/{code.lower()}/names").text
    for leak in ("join_flags", "answer", "score", "correct"):
        assert leak not in raw


def test_names_mark_taken(room: Room) -> None:
    names = room.phone.get(f"/api/v1/room/{running_room_code(room)}/names").json()["names"]
    assert [n["taken"] for n in names] == [True, True]

    s = room.students[0]
    reset = room.teacher(
        "POST", f"/rooms/{room.exam_id}/attempts/{s.attempt_id}/reset-device", json={"reason": "Đổi máy"}
    )
    assert reset.status_code == 200
    names = room.phone.get(f"/api/v1/room/{running_room_code(room)}/names").json()["names"]
    assert {n["student_id"]: n["taken"] for n in names}[s.principal.student_id] is False


def test_names_skip_archived_and_left_students(room: Room) -> None:
    _, code, ids = open_waiting(room, ["Lê An", "Trần Bình"])
    assert room.teacher("DELETE", f"/students/{ids[0]}").status_code == 200
    names = room.phone.get(f"/api/v1/room/{code}/names").json()["names"]
    assert [n["student_id"] for n in names] == [ids[1]]


def test_names_rate_limited(room: Room) -> None:
    code = running_room_code(room)
    # Reloading the list of a real room never counts against the student.
    for _ in range(15):
        assert room.phone.get(f"/api/v1/room/{code}/names").status_code == 200
    for _ in range(10):
        assert room.phone.get("/api/v1/room/ZZZZZZ/names").status_code == 404
    assert room.phone.get("/api/v1/room/ZZZZZY/names").status_code == 429
    # Once blocked, guessing the right code does not reveal the names either.
    assert room.phone.get(f"/api/v1/room/{code}/names").status_code == 429


# --- Task 3: joining by name -------------------------------------------------------------------------

CONTESTED = "Tên này đã có máy khác chọn. Hãy báo thầy/cô để được kiểm tra."


def join(room: Room, code: str, student_id: str, key: str) -> Response:
    return room.phone.post(f"/api/v1/room/{code}/join", json={"student_id": student_id, "browser_key": key})


def attempt_of(room: Room, exam_id: str, student_id: str) -> Attempt:
    with room.db() as db:
        att = db.execute(
            select(Attempt).where(Attempt.exam_id == exam_id, Attempt.student_id == student_id)
        ).scalar_one()
        db.expunge(att)
        return att


def active_bindings(room: Room, attempt_id: str) -> int:
    with room.db() as db:
        return int(
            db.execute(
                select(func.count())
                .select_from(DeviceBinding)
                .where(DeviceBinding.attempt_id == attempt_id, DeviceBinding.revoked_at.is_(None))
            ).scalar_one()
        )


def reset_device(room: Room, exam_id: str, attempt_id: str) -> None:
    res = room.teacher("POST", f"/rooms/{exam_id}/attempts/{attempt_id}/reset-device", json={"reason": "Đổi máy"})
    assert res.status_code == 200


def test_join_by_name_without_code(room: Room) -> None:
    exam_id, code, (an,) = open_waiting(room, ["Lê An"])
    res = join(room, code, an, "phone-an-0001")
    assert res.status_code == 200
    assert res.json()["attempt"]["state"] == "PENDING_APPROVAL"
    assert attempt_of(room, exam_id, an).join_flags == []


def test_same_device_rejoins(room: Room) -> None:
    exam_id, code, (an,) = open_waiting(room, ["Lê An"])
    first = join(room, code, an, "phone-an-0001").json()
    again = join(room, code, an, "phone-an-0001").json()
    assert again["attempt"]["attempt_id"] == first["attempt"]["attempt_id"]
    assert attempt_of(room, exam_id, an).join_flags == []


def test_second_device_refused_and_flagged(room: Room) -> None:
    exam_id, code, (an,) = open_waiting(room, ["Lê An"])
    assert join(room, code, an, "phone-an-0001").status_code == 200
    res = join(room, code, an, "phone-other-02")
    assert res.status_code == 409 and res.json()["detail"] == CONTESTED
    att = attempt_of(room, exam_id, an)
    assert att.join_flags == ["NAME_CONTESTED"]
    with room.db() as db:
        actions = db.execute(select(AuditEvent.action).where(AuditEvent.target_id == att.id)).scalars().all()
    assert "DUPLICATE_ATTEMPT_BLOCKED" in actions and "JOIN_FLAGGED" in actions


def _race(room: Room, code: str, student_id: str, keys: tuple[str, str]) -> list[int]:
    barrier = threading.Barrier(2)
    codes: list[int] = []

    def go(key: str) -> None:
        barrier.wait()
        codes.append(join(room, code, student_id, key).status_code)

    threads = [threading.Thread(target=go, args=(k,)) for k in keys]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return sorted(codes)


def test_two_phones_same_name_race(room: Room) -> None:
    exam_id, code, (an,) = open_waiting(room, ["Lê An"])
    assert _race(room, code, an, ("race-phone-a1", "race-phone-b1")) == [200, 409]
    att = attempt_of(room, exam_id, an)
    assert active_bindings(room, att.id) == 1
    # The name was just handed back: again exactly one phone may take it.
    reset_device(room, exam_id, att.id)
    assert _race(room, code, an, ("race-phone-a2", "race-phone-b2")) == [200, 409]
    assert active_bindings(room, att.id) == 1


def test_device_claiming_second_name_is_flagged(room: Room) -> None:
    exam_id, code, (an, binh) = open_waiting(room, ["Lê An", "Trần Bình"])
    assert join(room, code, an, "shared-phone-1").status_code == 200
    assert join(room, code, binh, "shared-phone-1").status_code == 200
    assert attempt_of(room, exam_id, an).join_flags == []
    assert attempt_of(room, exam_id, binh).join_flags == ["SECOND_NAME"]


def test_late_join_flagged(room: Room) -> None:
    late = room.teacher(
        "POST", f"/classes/{room.class_id}/students", json={"roster_code": "HS499", "full_name": "Em Đến Muộn"}
    ).json()["id"]
    assert join(room, running_room_code(room), late, "late-phone-01").status_code == 200
    assert attempt_of(room, room.exam_id, late).join_flags == ["LATE_JOIN"]


def test_lost_browser_key_is_flagged_not_locked(room: Room) -> None:
    s = room.students[0]
    code = running_room_code(room)
    before = attempt_of(room, room.exam_id, s.principal.student_id).state
    res = join(room, code, s.principal.student_id, "new-key-after-wipe")
    assert res.status_code == 409 and res.json()["detail"] == CONTESTED
    att = attempt_of(room, room.exam_id, s.principal.student_id)
    assert att.state == before and att.join_flags == ["NAME_CONTESTED"]

    reset_device(room, room.exam_id, s.attempt_id)
    assert join(room, code, s.principal.student_id, "new-key-after-wipe").status_code == 200


def test_student_left_class_refused(room: Room) -> None:
    _, code, (an,) = open_waiting(room, ["Lê An"])
    assert room.teacher("DELETE", f"/students/{an}").status_code == 200
    assert join(room, code, an, "phone-an-0001").status_code == 403


def test_open_waiting_issues_no_codes(room: Room) -> None:
    exam_id, _, _ = open_waiting(room, ["Lê An"])
    with room.db() as db:
        count = db.execute(
            select(func.count()).select_from(StudentInvite).where(StudentInvite.exam_id == exam_id)
        ).scalar_one()
    assert count == 0


# --- Task 4: handing a name back, "Cần xem", the room's QR link --------------------------------------

AFTER_APPROVAL = "Thầy/cô đã cho em vào phòng, nên chỉ thầy/cô đổi được tên."


def release(room: Room, joined: Response) -> Response:
    body = joined.json()
    return room.phone.post(
        f"/api/v1/attempts/{body['attempt']['attempt_id']}/release",
        headers={"Authorization": f"Bearer {body['attempt_token']}"},
    )


def taken(room: Room, code: str, student_id: str) -> bool:
    names = room.phone.get(f"/api/v1/room/{code}/names").json()["names"]
    return bool({n["student_id"]: n["taken"] for n in names}[student_id])


def test_release_before_approval(room: Room) -> None:
    exam_id, code, (an,) = open_waiting(room, ["Lê An"])
    joined = join(room, code, an, "phone-an-0001")
    res = release(room, joined)
    assert res.status_code == 200 and res.json() == {"status": "released"}

    att = attempt_of(room, exam_id, an)
    assert att.state == "PENDING_APPROVAL" and active_bindings(room, att.id) == 0
    assert taken(room, code, an) is False
    token = {"Authorization": f"Bearer {joined.json()['attempt_token']}"}
    assert room.phone.get("/api/v1/attempts/me", headers=token).status_code == 401
    assert join(room, code, an, "phone-other-02").status_code == 200


def test_release_after_approval_refused(room: Room) -> None:
    exam_id, code, (an,) = open_waiting(room, ["Lê An"])
    joined = join(room, code, an, "phone-an-0001")
    att_id = joined.json()["attempt"]["attempt_id"]
    assert room.teacher("POST", f"/rooms/{exam_id}/attempts/{att_id}/approve").status_code == 200

    res = release(room, joined)
    assert res.status_code == 409 and res.json()["detail"] == AFTER_APPROVAL
    assert active_bindings(room, att_id) == 1 and taken(room, code, an) is True


def test_approve_all_skips_flagged(room: Room) -> None:
    exam_id, code, (an, binh, chi) = open_waiting(room, ["Lê An", "Trần Bình", "Đỗ Chi"])
    join(room, code, an, "phone-an-0001")
    join(room, code, binh, "phone-binh-001")
    join(room, code, chi, "phone-binh-001")  # same phone, second name -> SECOND_NAME
    res = room.teacher("POST", f"/rooms/{exam_id}/approve-all")
    assert res.json() == {"approved_count": 2, "skipped_count": 1}
    flagged = attempt_of(room, exam_id, chi)
    assert flagged.state == "PENDING_APPROVAL"

    assert room.teacher("POST", f"/rooms/{exam_id}/attempts/{flagged.id}/approve").status_code == 200
    after = attempt_of(room, exam_id, chi)
    assert after.state == "READY" and after.join_flags == []


def test_dismiss_review_clears_flags(room: Room) -> None:
    exam_id, code, (an,) = open_waiting(room, ["Lê An"])
    join(room, code, an, "phone-an-0001")
    join(room, code, an, "phone-other-02")
    att = attempt_of(room, exam_id, an)
    assert att.join_flags == ["NAME_CONTESTED"]

    res = room.teacher("POST", f"/rooms/{exam_id}/attempts/{att.id}/dismiss-review")
    assert res.status_code == 200
    assert attempt_of(room, exam_id, an).join_flags == []
    with room.db() as db:
        actions = db.execute(select(AuditEvent.action).where(AuditEvent.target_id == att.id)).scalars().all()
    assert "JOIN_REVIEW_DISMISSED" in actions


def test_join_link_contains_room_code(room: Room) -> None:
    exam_id, code, _ = open_waiting(room, ["Lê An"])
    room.app.state.student_port = 8123
    link = room.teacher("GET", f"/rooms/{exam_id}/join-link").json()
    assert link["room_code"] == code
    assert link["url"].endswith(f":8123/join?room={code}")
    assert link["url"].startswith(link["short_url"]) and link["short_url"].endswith(":8123")
    assert link["qr_svg"].startswith("<")
    assert room.phone.get(f"/api/v1/rooms/{exam_id}/join-link").status_code == 404


def test_snapshot_has_join_flags(room: Room) -> None:
    exam_id, code, (an, binh) = open_waiting(room, ["Lê An", "Trần Bình"])
    join(room, code, an, "shared-phone-1")
    join(room, code, binh, "shared-phone-1")
    snap = room.teacher("GET", f"/monitoring/exams/{exam_id}").json()
    flags = {e["student_id"]: e["join_flags"] for e in snap["roster"]}
    assert flags == {an: [], binh: ["SECOND_NAME"]}
    assert snap["summary"]["review_count"] == 1


# --- Final review #1: a phone that picks up a removed name waits for the teacher ----------------------


def _rebind_after_reset(room: Room) -> tuple[str, dict[str, str], Response]:
    """The teacher removes student 0's phone; a new phone taps the name. Returns (attempt_id, headers, join)."""
    s = room.students[0]
    assert room.save(s).status_code == 200
    reset_device(room, room.exam_id, s.attempt_id)
    res = join(room, running_room_code(room), s.principal.student_id, "new-phone-0001")
    assert res.status_code == 200
    return s.attempt_id, {"Authorization": f"Bearer {res.json()['attempt_token']}"}, res


def test_rebound_phone_waits_for_teacher(room: Room) -> None:
    att_id, headers, res = _rebind_after_reset(room)
    before = room.students[0]
    assert res.json()["attempt"]["state"] == "PENDING_APPROVAL"
    with room.db() as db:
        att = db.get(Attempt, att_id)
        assert att.state not in {"PENDING_APPROVAL"} and att.join_flags == ["REBOUND"]
    assert room.phone.get("/api/v1/attempts/me", headers=headers).json()["state"] == "PENDING_APPROVAL"
    assert room.phone.get("/api/v1/attempts/me/paper", headers=headers).status_code == 403
    q = before.questions[0]
    save = room.phone.post(
        f"/api/v1/attempts/{att_id}/answers",
        json={
            "question_version_id": q["question_version_id"],
            "selected_option_ids": [q["options"][1]["option_id"]],
            "idempotency_key": "rebound-save-1",
        },
        headers=headers,
    )
    assert save.status_code == 403
    token = headers["Authorization"].removeprefix("Bearer ")
    with pytest.raises(WebSocketDisconnect), room.phone.websocket_connect(
        f"ws://127.0.0.1/ws/v1/room/{room.exam_id}?token={token}"
    ):
        pass


def test_teacher_lets_rebound_phone_in(room: Room) -> None:
    att_id, headers, _ = _rebind_after_reset(room)
    with room.db() as db:
        state_before = db.get(Attempt, att_id).state
    assert room.teacher("POST", f"/rooms/{room.exam_id}/attempts/{att_id}/approve").status_code == 200
    with room.db() as db:
        att = db.get(Attempt, att_id)
        assert att.state == state_before and att.join_flags == []
        actions = db.execute(select(AuditEvent.action).where(AuditEvent.target_id == att_id)).scalars().all()
    assert "APPROVE_REBOUND_DEVICE" in actions
    assert room.phone.get("/api/v1/attempts/me", headers=headers).json()["state"] == state_before
    assert room.phone.get("/api/v1/attempts/me/paper", headers=headers).status_code == 200


def test_rebound_phone_may_hand_name_back(room: Room) -> None:
    att_id, _, res = _rebind_after_reset(room)
    assert release(room, res).status_code == 200
    with room.db() as db:
        assert db.get(Attempt, att_id).join_flags == ["REBOUND"]
    assert active_bindings(room, att_id) == 0


def test_reset_before_approval_adds_no_rebound(room: Room) -> None:
    exam_id, code, (an,) = open_waiting(room, ["Lê An"])
    att_id = join(room, code, an, "phone-an-0001").json()["attempt"]["attempt_id"]
    reset_device(room, exam_id, att_id)
    assert join(room, code, an, "phone-an-0002").status_code == 200
    assert attempt_of(room, exam_id, an).join_flags == []


# --- Leftovers from the final review ---------------------------------------------------------------


def test_reset_waits_for_a_join_in_progress(room: Room) -> None:
    s = room.students[0]
    done = threading.Event()

    def reset() -> None:
        reset_device(room, room.exam_id, s.attempt_id)
        done.set()

    worker = threading.Thread(target=reset)
    with EXAM_WRITE_LOCK:  # what a join holds while it reads the holders and binds the phone
        worker.start()
        assert not done.wait(0.5)
        assert active_bindings(room, s.attempt_id) == 1
    worker.join(10)
    assert done.is_set() and active_bindings(room, s.attempt_id) == 0


def test_release_and_approve_race(room: Room) -> None:
    exam_id, code, ids = open_waiting(room, ["Lê An", "Trần Bình", "Đỗ Chi", "Vũ Dũng"])
    for i, student_id in enumerate(ids):
        joined = join(room, code, student_id, f"race-phone-{i:04d}")
        att_id = joined.json()["attempt"]["attempt_id"]
        barrier = threading.Barrier(2)
        codes: dict[str, int] = {}

        def hand_back(b: threading.Barrier = barrier, j: Response = joined, c: dict[str, int] = codes) -> None:
            b.wait()
            c["release"] = release(room, j).status_code

        def let_in(b: threading.Barrier = barrier, a: str = att_id, c: dict[str, int] = codes) -> None:
            b.wait()
            c["approve"] = room.teacher("POST", f"/rooms/{exam_id}/attempts/{a}/approve").status_code

        threads = [threading.Thread(target=hand_back), threading.Thread(target=let_in)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert codes["approve"] == 200 and codes["release"] in {200, 409}
        assert attempt_of(room, exam_id, student_id).state == "READY"
        # Handed back: nobody holds it. Refused: the phone still does. Never something in between.
        assert active_bindings(room, att_id) == (0 if codes["release"] == 200 else 1)
        if codes["release"] == 200:
            # The approval was for the old phone; the next one still has to be let in.
            again = join(room, code, student_id, f"next-phone-{i:04d}").json()
            assert again["attempt"]["state"] == "PENDING_APPROVAL"


def test_student_who_moved_class_is_refused(room: Room) -> None:
    _, code, (an, binh) = open_waiting(room, ["Lê An", "Trần Bình"])
    assert join(room, code, an, "phone-an-0001").status_code == 200
    with room.db() as db:
        membership = db.execute(select(ClassMembership).where(ClassMembership.student_id == an)).scalar_one()
        membership.active_to = datetime.now(UTC)
        db.commit()
    names = room.phone.get(f"/api/v1/room/{code}/names").json()["names"]
    assert [n["student_id"] for n in names] == [binh]
    assert join(room, code, an, "phone-an-0001").status_code == 403


def test_join_cannot_probe_room_codes(room: Room) -> None:
    code = running_room_code(room)
    guesses = [join(room, f"ZZZZ{i:02d}", "no-such-student", "probe-phone-1").status_code for i in range(12)]
    assert guesses == [404] * 10 + [429] * 2
    # Blocked: the right code looks the same as a wrong one, here and on the list of names.
    assert join(room, code, "no-such-student", "probe-phone-1").status_code == 429
    assert room.phone.get(f"/api/v1/room/{code}/names").status_code == 429


def test_dismiss_never_lets_a_rebound_phone_in(room: Room) -> None:
    s = room.students[0]
    code = running_room_code(room)
    join(room, code, s.principal.student_id, "other-phone-01")  # NAME_CONTESTED, on the teacher's screen
    att_id, headers, _ = _rebind_after_reset(room)
    # "Đã xem" tapped on a screen that does not show the new phone yet.
    assert room.teacher("POST", f"/rooms/{room.exam_id}/attempts/{att_id}/dismiss-review").status_code == 200
    assert attempt_of(room, room.exam_id, s.principal.student_id).join_flags == ["REBOUND"]
    assert room.phone.get("/api/v1/attempts/me/paper", headers=headers).status_code == 403


def test_a_class_behind_one_address_joins_at_once(room: Room) -> None:
    """Some routers show every phone under one address, and a whole class taps its names in the same second."""
    count = 20
    for i in range(count):
        student = {"roster_code": f"NAT{i:02}", "full_name": f"Em {i}"}
        assert room.teacher("POST", f"/classes/{room.class_id}/students", json=student).status_code == 201
    ids = [i for c, i in roster_ids(room.client, room.headers, room.class_id).items() if c.startswith("NAT")]
    with room.db() as db:
        code = db.get(Exam, room.exam_id).room_code
    with ThreadPoolExecutor(count) as phones:
        codes = list(phones.map(lambda i: join_by_name(room.client, code, i, f"browser-{i}").status_code, ids))
    assert codes == [200] * count
