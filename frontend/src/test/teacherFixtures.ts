import type {
  ClassroomDTO,
  ExamDetailDTO,
  QuestionSetDetailDTO,
  QuestionSetDTO,
  RoomMonitoringSnapshotDTO,
  TeacherResultsOverviewDTO,
} from "../api/client";

type Roster = RoomMonitoringSnapshotDTO["roster"][number];

export const student = (extra: Partial<Roster> = {}): Roster => ({
  student_id: "s1",
  roster_code: "HS1",
  full_name: "Em Giả",
  attempt_id: "att-1",
  attempt_state: "ACTIVE",
  presence_state: "ACTIVE",
  device_bound: true,
  latest_revision: 0,
  answered_count: 0,
  last_heartbeat_at: null,
  heartbeat_age_s: 1,
  reconnect_count: 0,
  hidden_event_count: 0,
  extra_time_s: 0,
  open_incident_id: null,
  open_incident_summary: null,
  submitted_at: null,
  join_flags: [],
  ...extra,
});

export function snapshot(
  extra: Partial<Omit<RoomMonitoringSnapshotDTO, "summary">> = {},
  summary: Partial<RoomMonitoringSnapshotDTO["summary"]> = {}
): RoomMonitoringSnapshotDTO {
  return {
    exam_id: "ex",
    room_code: "PHONG1",
    title: "Kiểm tra giả lập",
    status: "RUNNING",
    is_paused: false,
    interruption: null,
    remaining_s: 600,
    question_count: 3,
    server_time_utc: "2026-12-20T00:00:00Z",
    policy: { heartbeat_s: 3, suspected_s: 5, disconnect_s: 15, lock_after_s: 0, grace_submit_s: 30 },
    open_incidents: [],
    roster: [student()],
    ...extra,
    summary: {
      total_students: 1,
      active_count: 1,
      submitted_count: 0,
      pending_count: 0,
      suspected_count: 0,
      disconnected_count: 0,
      locked_count: 0,
      review_count: 0,
      open_incidents_count: 0,
      time_up_unsubmitted_count: 0,
      extra_time_running_count: 0,
      ...summary,
    },
  };
}

export const exam = (extra: Partial<ExamDetailDTO> = {}): ExamDetailDTO => ({
  exam_id: "ex",
  classroom_id: "c1",
  room_code: "PHONG1",
  title: "Kiểm tra giả lập",
  duration_s: 900,
  status: "CLOSED",
  question_count: 3,
  shuffle_questions: true,
  shuffle_options: true,
  remaining_s: 0,
  is_paused: false,
  start_at: null,
  deadline_at: null,
  closed_at: null,
  archived_at: null,
  interruption: null,
  backup_warning: null,
  policy: {},
  ...extra,
});

export const classroom = (extra: Partial<ClassroomDTO> = {}): ClassroomDTO => ({
  id: "c1",
  name: "12A9",
  academic_year: "2026-2027",
  student_count: 40,
  archived: false,
  ...extra,
});

export const questionSet = (extra: Partial<QuestionSetDTO> = {}): QuestionSetDTO => ({
  id: "set",
  title: "Hàm số",
  question_count: 3,
  waiting_count: 0,
  archived_at: null,
  created_at: "2026-12-20T00:00:00Z",
  ...extra,
});

/** A set with questions v1..vN reading "Câu giả 1".."Câu giả N". */
export const questionSetDetail = (count = 3, extra: Partial<QuestionSetDetailDTO> = {}): QuestionSetDetailDTO => ({
  id: "set",
  title: "Hàm số",
  import_job_id: null,
  archived_at: null,
  created_at: "2026-12-20T00:00:00Z",
  questions: Array.from({ length: count }, (_, i) => ({
    position: i + 1,
    question_id: `q${i + 1}`,
    version_id: `v${i + 1}`,
    bank_name: "Hàm số",
    version_number: 1,
    question_type: "single_choice",
    blocks: [{ type: "text", text: `Câu giả ${i + 1}` }],
    options: [
      { option_id: "a", label: "A", blocks: [{ type: "text", text: "một" }] },
      { option_id: "b", label: "B", blocks: [{ type: "text", text: "hai" }] },
    ],
    correct_option_ids: ["b"],
    approved_at: "2026-12-20T00:00:00Z",
  })),
  ...extra,
});

/** One submitted student, one question, one answer that came in late; graded once unless told otherwise. */
export function resultsOverview(
  pendingLate: boolean,
  examExtra: Partial<TeacherResultsOverviewDTO["exam"]> = {},
  extra: Partial<Omit<TeacherResultsOverviewDTO, "exam">> = {}
): TeacherResultsOverviewDTO {
  const text = (value: string) => [{ type: "text" as const, text: value }];
  return {
    exam: {
      exam_id: "ex",
      classroom_id: "c1",
      classroom_name: "12A9",
      room_code: "PHONG1",
      title: "Kiểm tra giả lập",
      status: "CLOSED",
      closed_at: null,
      reviewed_at: null,
      published_at: null,
      unresolved_attempts: 0,
      pending_late_count: pendingLate ? 1 : 0,
      question_count: 1,
      ...examExtra,
    },
    stats: {
      total_students: 2,
      graded_count: 1,
      unsubmitted_count: 1,
      mean_score: 7.5,
      median_score: 7.5,
      max_score: 7.5,
      min_score: 7.5,
      bins: { excellent: 0, good: 1, average: 0, below_average: 0 },
    },
    students: [
      {
        student_id: "s1",
        roster_code: "HS1",
        full_name: "Em Giả",
        attempt_id: "att-1",
        attempt_state: "SUBMITTED",
        status_label: "Đã nộp bài",
        submission_id: "sub-1",
        submitted_at: "2026-12-20T00:14:00Z",
        snapshot_hash: "abcdef1234567890",
        raw_correct: 3,
        total_questions: 4,
        earned_points: 3,
        max_points: 4,
        score_10: 7.5,
        score_version: 1,
        regrade_count: 0,
        receipt_code: null,
        receipt_version: 0,
        open_incidents: 0,
      },
    ],
    grade_runs: [
      { id: "g1", run_number: 1, code_version: "v1", reason: "Chấm lần đầu", created_at: "2026-12-20T00:20:00Z" },
    ],
    questions: [
      {
        position: 1,
        question_version_id: "q1",
        question_type: "single_choice",
        weight: 1,
        blocks: text("1 + 1 bằng?"),
        options: [
          { option_id: "a", label: "A", blocks: text("một") },
          { option_id: "b", label: "B", blocks: text("hai") },
        ],
        correct_option_ids: ["b"],
        key_version_number: 1,
        key_history: [],
      },
    ],
    late_answers: [
      {
        attempt_id: "att-1",
        roster_code: "HS1",
        full_name: "Em Giả",
        decision: pendingLate ? "PENDING" : "ACCEPTED",
        decision_reason: pendingLate ? null : "Mất Wi-Fi",
        items: [
          {
            late_answer_id: "late-1",
            question_version_id: "q1",
            position: 1,
            previous_option_ids: ["a"],
            selected_option_ids: ["b"],
            client_timestamp: "2026-12-20T00:14:00Z",
            received_at: "2026-12-20T00:16:30+00:00",
          },
        ],
      },
    ],
    ...extra,
  };
}
