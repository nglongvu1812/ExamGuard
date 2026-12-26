import type { ClassroomWifiDTO } from "../api/client";

export const wifiOff = (over: Partial<ClassroomWifiDTO> = {}): ClassroomWifiDTO => ({
  can_host: true,
  on: false,
  name: "",
  password: "",
  qr_svg: "",
  connected: 0,
  problem: null,
  exam_open: false,
  manual_steps: [],
  ...over,
});

export const wifiOn = (over: Partial<ClassroomWifiDTO> = {}): ClassroomWifiDTO =>
  wifiOff({ on: true, name: "ExamGuard-AB23", password: "matkhau234", qr_svg: "<svg></svg>", connected: 3, ...over });
