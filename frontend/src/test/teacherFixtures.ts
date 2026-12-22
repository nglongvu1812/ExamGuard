import type {
  ClassroomDTO,
  ExamDetailDTO,
  QuestionSetDetailDTO,
  QuestionSetDTO,
  RoomMonitoringSnapshotDTO,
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
