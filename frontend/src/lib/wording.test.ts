/// <reference types="vite/client" />
import ts from "typescript";
import { expect, it } from "vitest";

/** Words a teacher should never have to read. */
const BANNED = [
  "WebSocket",
  "heartbeat",
  "SQLite",
  "WAL",
  "Rev #",
  "Classroom Mode",
  "snapshot",
  "ScoreVersion",
  "ReceiptVersion",
  "localhost",
  "CANCELLED",
  "CLOSED",
  "REVIEWED",
  "PUBLISHED",
  "WAITING",
  "RUNNING",
  "PENDING_APPROVAL",
  "OMR",
];
const PATTERN = new RegExp(`(?<![\\p{L}\\d_])(${BANNED.join("|")})(?![\\p{L}\\d_])`, "iu");
const SHOWN_ATTRIBUTES = new Set(["label", "title", "placeholder", "aria-label", "detail", "message"]);

/** Text a person can see: JSX text, shown attributes, and any string that reads like a sentence. */
function shownText(source: string): string[] {
  const found: string[] = [];
  const visit = (node: ts.Node) => {
    if (ts.isImportDeclaration(node)) return;
    if (ts.isJsxText(node)) found.push(node.text);
    else if (ts.isStringLiteralLike(node) || ts.isTemplateHead(node) || ts.isTemplateMiddleOrTemplateTail(node)) {
      const attribute = ts.isJsxAttribute(node.parent) ? node.parent.name.getText() : "";
      if (SHOWN_ATTRIBUTES.has(attribute) || /\s/.test(node.text.trim())) found.push(node.text);
    }
    ts.forEachChild(node, visit);
  };
  visit(ts.createSourceFile("page.tsx", source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX));
  return found;
}

const files = import.meta.glob<string>(
  [
    "../layouts/*.tsx",
    "../pages/teacher/exams/*.{ts,tsx}",
    "../pages/teacher/{LateAnswersPanel,PaperBridgePage,RoomAlerts}.tsx",
    "!../**/*.test.{ts,tsx}",
  ],
  { query: "?raw", import: "default", eager: true }
);

it("nhận ra từ kỹ thuật trong chữ hiển thị, bỏ qua mã", () => {
  const page = `
    import x from "./snapshot";
    const s = exam.status === "RUNNING" ? "Phòng đang RUNNING rồi" : "";
    export const P = () => <p title="OMR">Lưu ở SQLite {\`Rev #\${n}\`}</p>;`;
  const bad = shownText(page).filter((text) => PATTERN.test(text));
  expect(bad).toEqual(["Phòng đang RUNNING rồi", "OMR", "Lưu ở SQLite ", "Rev #"]);
});

it.each(Object.entries(files))("%s không có từ kỹ thuật", (_path, source) => {
  expect(shownText(source).filter((text) => PATTERN.test(text))).toEqual([]);
});

it("có tệp để kiểm", () => {
  expect(Object.keys(files).length).toBeGreaterThan(0);
});
