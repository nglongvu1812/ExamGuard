/** What the server noted about one student's phone, in plain words. */
export const EVENT_TEXT: Record<string, string> = {
  HEARTBEAT_SUSPECTED: "Tín hiệu yếu",
  HEARTBEAT_TIMEOUT: "Mất mạng",
  RECONNECTED: "Có mạng lại",
  ACTIVE: "Bắt đầu có tín hiệu",
  LOCKED_PENDING_REVIEW: "Bài được tạm khóa",
  APP_HIDDEN: "Rời màn hình làm bài",
  PAGE_UNLOADED: "Đóng trang làm bài",
  NETWORK_LOST: "Máy của em báo mất mạng",
  CLIENT_RELOAD: "Mở lại trang làm bài",
  TEACHER_MANUAL_LOCK: "Thầy/cô khóa tạm",
  TEACHER_UNLOCK: "Thầy/cô mở khóa",
  TEACHER_EXTEND_TIME: "Thầy/cô cộng giờ riêng",
  TEACHER_REBIND: "Đổi sang máy khác",
  TEACHER_TERMINATE: "Thầy/cô kết thúc bài",
};
