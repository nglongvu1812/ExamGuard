import "@testing-library/jest-dom";
import { afterEach, vi } from "vitest";

// Node 22+ ships its own empty `localStorage` global, which hides the one jsdom provides.
if (!globalThis.localStorage) {
  const items = new Map<string, string>();
  const storage: Storage = {
    get length() {
      return items.size;
    },
    key: (index) => [...items.keys()][index] ?? null,
    getItem: (key) => items.get(key) ?? null,
    setItem: (key, value) => void items.set(key, String(value)),
    removeItem: (key) => void items.delete(key),
    clear: () => items.clear(),
  };
  Object.defineProperty(globalThis, "localStorage", { value: storage, configurable: true, writable: true });
}

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});
