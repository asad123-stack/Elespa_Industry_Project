import { ApiError, NetworkError, TimeoutError } from "../api/client";
import { Icon } from "./Icon";

function formatDetail(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (detail === undefined || detail === null) return "";
  try {
    return JSON.stringify(detail);
  } catch {
    return String(detail);
  }
}

export function getErrorMessage(cause: unknown, fallback: string): string {
  if (cause instanceof ApiError) {
    const detail = formatDetail(cause.detail);
    if (
      cause.status === 504 ||
      /ollama[\s\S]{0,80}(?:time[\s-]?out|timed out)|(?:time[\s-]?out|timed out)[\s\S]{0,80}ollama/i.test(detail)
    ) {
      return `Diagnostic model timeout. The Ollama service did not respond in time.${detail ? ` ${detail}` : ""}`;
    }
    if (cause.status === 403) {
      return `Access denied (403). Check that VITE_API_KEY is valid.${detail ? ` ${detail}` : ""}`;
    }
    if (cause.status === 404) {
      return `The requested session or vehicle was not found (404).${detail ? ` ${detail}` : ""}`;
    }
    if (cause.status === 422) {
      return `The request was not valid (422). Check the provided IDs and message.${detail ? ` ${detail}` : ""}`;
    }
    if (cause.status >= 500) {
      return `The backend returned a server error (${cause.status}). It may be unavailable or unable to process this request.${detail ? ` ${detail}` : ""}`;
    }
    return `Request failed (${cause.status}).${detail ? ` ${detail}` : ""}`;
  }
  if (cause instanceof TimeoutError) {
    return "Diagnostic analysis timed out. The model or backend may be busy; please try again.";
  }
  if (cause instanceof NetworkError) {
    return "The backend could not be reached. Check that the service is running and try again.";
  }
  return cause instanceof Error ? cause.message : fallback;
}

export function StatusMessage({ children }: { children: string }) {
  return (
    <div className="notice notice-error" role="alert">
      <Icon name="error" />
      <span>{children}</span>
    </div>
  );
}
