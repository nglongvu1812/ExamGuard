import { ApiError, type SaveAnswerAckResponse } from "../api/client";
import { listKeys, readItem, removeItem, writeItem } from "./safeStorage";

export interface QueuedAnswer {
  question_version_id: string;
  selected_option_ids: string[];
  idempotency_key: string;
  client_timestamp: string;
  seq: number;
  attempted: boolean;
}

export type QuestionSaveStatus = "sending" | "saved" | "waiting" | "late" | "refused";

export interface QueueSnapshot {
  /** Answers the server has not given a final reply for. */
  items: readonly QueuedAnswer[];
  status: Readonly<Record<string, QuestionSaveStatus>>;
  /** Why the server is making us wait: exam paused, attempt locked, session replaced. */
  holdReason: string | null;
  refusedReason: string | null;
  storageOk: boolean;
}

export interface AnswerQueue {
  enqueue(questionVersionId: string, optionIds: string[]): void;
  flush(): Promise<void>;
  getSnapshot(): QueueSnapshot;
  subscribe(listener: () => void): () => void;
}

const HOLD_CODES = new Set(["EXAM_PAUSED", "ATTEMPT_LOCKED", "NOT_APPROVED"]);

/** crypto.randomUUID is missing on plain http://, which is how phones open the exam. */
export function newKey(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}

function parseStored(raw: string | null): QueuedAnswer | null {
  try {
    const item = JSON.parse(raw ?? "null") as QueuedAnswer | null;
    return item?.idempotency_key && item.question_version_id && Array.isArray(item.selected_option_ids)
      ? item
      : null;
  } catch {
    return null;
  }
}

/**
 * The only path from a tapped option to the server. Answers are stored on the phone first and sent one
 * at a time, oldest first, so an old choice can never land on top of a newer one. Tabs showing the same
 * attempt share that storage: each one works on everything in it, whichever tab put it there.
 */
export function createAnswerQueue(opts: {
  attemptId: string;
  send: (item: QueuedAnswer) => Promise<SaveAnswerAckResponse>;
}): AnswerQueue {
  const itemPrefix = `eg_answer_${opts.attemptId}:`;
  const latePrefix = `eg_late_${opts.attemptId}:`;
  const markerKey = `eg_queue_${opts.attemptId}`;

  let items: QueuedAnswer[] = [];
  const onlyInMemory = new Set<string>();

  const status: Record<string, QuestionSaveStatus> = {};
  for (const key of listKeys(latePrefix)) status[key.slice(latePrefix.length)] = "late";

  let holdReason: string | null = null;
  let refusedReason: string | null = null;
  let storageOk = writeItem(markerKey, "1");

  const listeners = new Set<() => void>();
  let running: Promise<void> | null = null;
  let snapshot: QueueSnapshot;

  const publish = () => {
    snapshot = { items: [...items], status: { ...status }, holdReason, refusedReason, storageOk };
    listeners.forEach((listener) => listener());
  };

  const store = (item: QueuedAnswer) => {
    storageOk = writeItem(itemPrefix + item.idempotency_key, JSON.stringify(item));
    if (storageOk) onlyInMemory.delete(item.idempotency_key);
    else onlyInMemory.add(item.idempotency_key);
  };

  /** Take in what other tabs added, and let go of what they have already sent or replaced. */
  const readShared = () => {
    // No marker: the browser's data was cleared, so a missing answer does not mean another tab handled it.
    if (readItem(markerKey) === null) {
      writeItem(markerKey, "1");
      items.forEach(store);
    }
    const shared = listKeys(itemPrefix)
      .map((key) => parseStored(readItem(key)))
      .filter((item): item is QueuedAnswer => item !== null);
    const sharedKeys = new Set(shared.map((item) => item.idempotency_key));
    const mine = items.filter(
      (item) => onlyInMemory.has(item.idempotency_key) && !sharedKeys.has(item.idempotency_key)
    );
    const next = [...shared, ...mine].sort((a, b) => a.seq - b.seq);
    if (JSON.stringify(next) === JSON.stringify(items)) return false;

    const known = new Set(items.map((item) => item.idempotency_key));
    const waiting = new Set(next.map((item) => item.question_version_id));
    for (const { question_version_id: question } of items) {
      if (!waiting.has(question)) delete status[question];
    }
    for (const item of next) {
      if (!known.has(item.idempotency_key)) status[item.question_version_id] = "waiting";
    }
    items = next;
    return true;
  };

  const drop = (item: QueuedAnswer) => {
    items = items.filter((other) => other.idempotency_key !== item.idempotency_key);
    removeItem(itemPrefix + item.idempotency_key);
  };

  /** Record the server's final reply, unless the student has since chosen something newer. */
  const finish = (item: QueuedAnswer, result: "saved" | "late" | "refused") => {
    const question = item.question_version_id;
    drop(item);
    if (result === "late") writeItem(latePrefix + question, "1");
    if (result === "saved") removeItem(latePrefix + question);
    if (!items.some((other) => other.question_version_id === question)) status[question] = result;
    if (!Object.values(status).includes("refused")) refusedReason = null;
    publish();
  };

  const sendAll = async () => {
    for (;;) {
      if (readShared()) publish();
      let item = items[0];
      if (!item) return;
      if (!item.attempted) {
        const attempted = { ...item, attempted: true };
        items = [attempted, ...items.slice(1)];
        item = attempted;
        store(item);
        publish();
      }
      try {
        const ack = await opts.send(item);
        holdReason = null;
        finish(item, ack.status);
      } catch (err) {
        const reply = err instanceof ApiError ? err : null;
        const onHold = reply !== null && (reply.status === 401 || HOLD_CODES.has(reply.code ?? ""));
        const tryLater =
          reply === null || reply.status >= 500 || reply.status === 408 || reply.status === 429;
        holdReason = onHold ? reply.message : null;
        if (onHold || tryLater) {
          for (const left of items) status[left.question_version_id] = "waiting";
          publish();
          return;
        }
        refusedReason = reply.message;
        finish(item, "refused");
      }
    }
  };

  const flush = () => {
    running ??= sendAll().finally(() => {
      running = null;
    });
    return running;
  };

  readShared();
  publish();

  return {
    enqueue(questionVersionId, optionIds) {
      readShared();
      const replaced = items.find(
        (item) => item.question_version_id === questionVersionId && !item.attempted
      );
      const item: QueuedAnswer = {
        question_version_id: questionVersionId,
        selected_option_ids: optionIds,
        idempotency_key: newKey(),
        client_timestamp: new Date().toISOString(),
        seq: Math.max(Date.now(), (items.at(-1)?.seq ?? 0) + 1),
        attempted: false,
      };
      store(item); // before removing the old one, so a crash here leaves at least one of them
      if (replaced) drop(replaced);
      items = [...items, item];
      status[questionVersionId] = "sending";
      publish();
      void flush();
    },
    flush,
    getSnapshot: () => snapshot,
    subscribe(listener) {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
  };
}
