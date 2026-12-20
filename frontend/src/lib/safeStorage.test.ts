import { describe, expect, it, vi } from "vitest";
import { listKeys, readItem, removeItem, writeItem } from "./safeStorage";

describe("safeStorage", () => {
  it("đọc lại đúng thứ đã ghi và liệt kê theo tiền tố", () => {
    expect(writeItem("eg_a:1", "x")).toBe(true);
    expect(writeItem("eg_b:1", "y")).toBe(true);
    expect(readItem("eg_a:1")).toBe("x");
    expect(listKeys("eg_a:")).toEqual(["eg_a:1"]);
    removeItem("eg_a:1");
    expect(readItem("eg_a:1")).toBeNull();
  });

  it("không ném lỗi khi trình duyệt chặn bộ nhớ", () => {
    vi.stubGlobal("localStorage", undefined);
    expect(readItem("k")).toBeNull();
    expect(writeItem("k", "v")).toBe(false);
    expect(listKeys("k")).toEqual([]);
    expect(() => removeItem("k")).not.toThrow();
  });

  it("báo false khi bộ nhớ đầy", () => {
    vi.stubGlobal("localStorage", {
      setItem: () => {
        throw new DOMException("full", "QuotaExceededError");
      },
    });
    expect(writeItem("k", "v")).toBe(false);
  });
});
