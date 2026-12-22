import { ApiError } from "../api/client";

/** The server's own sentence, or a plain one when the server could not be reached. */
export function errorText(err: unknown): string {
  return err instanceof ApiError ? err.message : "Chưa kết nối được với máy chủ. Hãy thử lại.";
}
