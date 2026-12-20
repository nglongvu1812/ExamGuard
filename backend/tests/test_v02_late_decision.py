"""The teacher accepts or rejects a student's late answers before the results can be approved."""

from __future__ import annotations

import json
import re
from typing import Any

from app.db.models import AuditEvent, ScoreVersion
from httpx import Response
from sqlalchemy import select

from conftest import Room, StudentSession


def _option(question: dict[str, Any], *, correct: bool) -> int:
    number = int(re.findall(r"\d+", question["blocks"][0]["text"])[0])
    texts = [o["blocks"][0]["text"].strip() for o in question["options"]]
    right = texts.index(str(number + 1))
    return right if correct else (right + 1) % len(texts)


def _close_with_late_fix(room: Room, s: StudentSession) -> None:
    """The student saved a wrong answer in time; the right one arrives after closing."""
    question = s.questions[0]
    assert room.save(s, opt=_option(question, correct=False)).json()["status"] == "saved"
    assert room.teacher("POST", f"/exams/{room.exam_id}/close", json={"reason": "hết giờ"}).status_code == 200
    assert room.save(s, opt=_option(question, correct=True)).json()["status"] == "late"


def _shown(room: Room, s: StudentSession) -> list[str]:
    """What the teacher's screen lists as waiting for a decision."""
    groups = room.teacher("GET", f"/results/exams/{room.exam_id}").json()["late_answers"]
    return [
        item["late_answer_id"]
        for g in groups
        if g["attempt_id"] == s.attempt_id and g["decision"] == "PENDING"
        for item in g["items"]
    ]


def _decide(
    room: Room,
    s: StudentSession,
    accept: bool,
    reason: str = "Mất Wi-Fi cuối giờ",
    shown: list[str] | None = None,
) -> Response:
    ids = _shown(room, s) if shown is None else shown
    return room.teacher(
        "POST",
        f"/results/exams/{room.exam_id}/attempts/{s.attempt_id}/late-answers/decision",
        json={"accept": accept, "reason": reason, "late_answer_ids": ids},
    )


def _scores(room: Room, s: StudentSession) -> list[ScoreVersion]:
    with room.db() as db:
        return list(
            db.execute(
                select(ScoreVersion)
                .where(ScoreVersion.attempt_id == s.attempt_id)
                .order_by(ScoreVersion.version)
            )
            .scalars()
            .all()
        )


def _audit_actions(room: Room) -> list[str]:
    with room.db() as db:
        return list(db.execute(select(AuditEvent.action)).scalars().all())


def _grade(room: Room, **body: Any) -> None:
    res = room.teacher("POST", f"/results/exams/{room.exam_id}/grade", json=body)
    assert res.status_code == 200, res.text


def test_overview_lists_pending_late_answers(room: Room) -> None:
    s = room.students[0]
    _close_with_late_fix(room, s)
    overview = room.teacher("GET", f"/results/exams/{room.exam_id}").json()
    assert overview["exam"]["pending_late_count"] == 1
    (group,) = overview["late_answers"]
    assert (group["attempt_id"], group["decision"]) == (s.attempt_id, "PENDING")
    (item,) = group["items"]
    question = s.questions[0]
    assert item["selected_option_ids"] == [question["options"][_option(question, correct=True)]["option_id"]]
    assert item["previous_option_ids"] == [question["options"][_option(question, correct=False)]["option_id"]]
    assert item["received_at"].endswith("+00:00")  # browsers read a time without a zone as local


def test_accept_creates_new_score_version(room: Room) -> None:
    s = room.students[0]
    _close_with_late_fix(room, s)
    before = room.submission(s)
    _grade(room)

    res = _decide(room, s, accept=True)

    assert (res.status_code, res.json()) == (200, {"decided_count": 1})
    v1, v2 = _scores(room, s)
    assert (v1.version, v1.raw_correct, v1.is_current) == (1, 0, False)
    assert (v2.version, v2.raw_correct, v2.is_current) == (2, 1, True)
    assert "Mất Wi-Fi cuối giờ" in v2.reason
    after = room.submission(s)
    assert before is not None and after is not None
    assert (after.answer_snapshot_json, after.snapshot_hash) == (before.answer_snapshot_json, before.snapshot_hash)
    assert "ACCEPT_LATE_ANSWERS" in _audit_actions(room)


def test_accept_does_not_touch_other_students(room: Room) -> None:
    s1, s2 = room.students
    _close_with_late_fix(room, s1)
    _decide(room, s1, accept=True)
    assert [(v.version, "Wi-Fi" in v.reason) for v in _scores(room, s2)] == [(1, False)]


def test_accept_before_any_grading_keeps_original_score_as_version_one(room: Room) -> None:
    s = room.students[0]
    _close_with_late_fix(room, s)
    assert _decide(room, s, accept=True).status_code == 200
    assert [v.raw_correct for v in _scores(room, s)] == [0, 1]


def test_reject_keeps_score(room: Room) -> None:
    s = room.students[0]
    _close_with_late_fix(room, s)
    _grade(room)
    assert _decide(room, s, accept=False).json() == {"decided_count": 1}
    assert [v.raw_correct for v in _scores(room, s)] == [0]
    assert "REJECT_LATE_ANSWERS" in _audit_actions(room)


def test_review_blocked_while_pending(room: Room) -> None:
    s = room.students[0]
    _close_with_late_fix(room, s)
    blocked = room.teacher("POST", f"/results/exams/{room.exam_id}/review", json={})
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "Còn đáp án đến muộn của 1 em chưa xử lý."
    _decide(room, s, accept=False)
    assert room.teacher("POST", f"/results/exams/{room.exam_id}/review", json={}).status_code == 200


def test_decision_only_while_closed(room: Room) -> None:
    s = room.students[0]
    room.set_deadline(-60)
    assert room.save(s).json()["status"] == "late"
    assert _decide(room, s, accept=True).status_code == 409
    room.teacher("POST", f"/exams/{room.exam_id}/close", json={"reason": "đóng"})
    assert _decide(room, s, accept=True).status_code == 200
    assert room.teacher("POST", f"/results/exams/{room.exam_id}/review", json={}).status_code == 200
    assert _decide(room, s, accept=False).status_code == 409


def test_decision_needs_reason_and_pending_answers(room: Room) -> None:
    s1, s2 = room.students
    _close_with_late_fix(room, s1)
    assert _decide(room, s1, accept=True, reason="  ").status_code == 422
    assert _decide(room, s2, accept=True).status_code == 404


def test_regrade_keeps_accepted_late_answers(room: Room) -> None:
    s = room.students[0]
    _close_with_late_fix(room, s)
    _decide(room, s, accept=True)
    _grade(room, reason="chấm lại toàn bộ")
    assert _scores(room, s)[-1].raw_correct == 1


def test_student_api_hides_late_decision(room: Room) -> None:
    s = room.students[0]
    _close_with_late_fix(room, s)
    _decide(room, s, accept=True)
    for path in (f"/api/v1/attempts/{s.attempt_id}/sync", "/api/v1/attempts/me/result"):
        body = json.dumps(room.client.get(path, headers=s.headers).json())
        for secret in ("ACCEPTED", "decision", "score"):
            assert secret not in body


def test_newer_normal_answer_wins_over_accepted_late_one(room: Room) -> None:
    """Time ran out, the teacher gave more time, and the student answered the question again."""
    s = room.students[0]
    question = s.questions[0]
    room.set_deadline(-60)
    assert room.save(s, opt=_option(question, correct=False)).json()["status"] == "late"
    room.set_deadline(300)
    assert room.save(s, opt=_option(question, correct=True)).json()["status"] == "saved"
    room.teacher("POST", f"/exams/{room.exam_id}/close", json={"reason": "đóng"})

    overview = room.teacher("GET", f"/results/exams/{room.exam_id}").json()
    assert (overview["exam"]["pending_late_count"], overview["late_answers"]) == (0, [])
    assert room.teacher("POST", f"/results/exams/{room.exam_id}/review", json={}).status_code == 200
    assert _scores(room, s)[-1].raw_correct == 1


def test_trace_shows_accepted_late_answer(room: Room) -> None:
    s = room.students[0]
    _close_with_late_fix(room, s)
    _decide(room, s, accept=True)
    trace = room.teacher(
        "GET", f"/results/exams/{room.exam_id}/students/{s.principal.student_id}/trace"
    ).json()
    question = s.questions[0]
    right = [question["options"][_option(question, correct=True)]["option_id"]]
    (traced,) = [
        q for q in trace["questions"] if q["question_version_id"] == question["question_version_id"]
    ]
    assert (traced["selected_option_ids"], traced["is_correct"]) == (right, True)
    assert [(g["decision"], g["decision_reason"]) for g in trace["late_answers"]] == [
        ("ACCEPTED", "Mất Wi-Fi cuối giờ")
    ]


def test_decision_covers_only_what_the_teacher_saw(room: Room) -> None:
    s = room.students[0]
    _close_with_late_fix(room, s)
    shown = _shown(room, s)
    assert room.save(s, q=1).json()["status"] == "late"  # arrives while the teacher is reading

    stale = _decide(room, s, accept=True, shown=shown)

    assert (stale.status_code, len(_scores(room, s))) == (409, 0)
    assert "ACCEPT_LATE_ANSWERS" not in _audit_actions(room)
    assert _decide(room, s, accept=True).json() == {"decided_count": 2}
