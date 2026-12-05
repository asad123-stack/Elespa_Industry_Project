import type { ChatSession } from "../types/api";

const RECENT_SESSIONS_KEY = "elespa.recentSessions";

export function readRecentSessions(): ChatSession[] {
  try {
    const raw = localStorage.getItem(RECENT_SESSIONS_KEY);
    return raw ? (JSON.parse(raw) as ChatSession[]) : [];
  } catch {
    return [];
  }
}

export function rememberSession(session: ChatSession): void {
  const sessions = readRecentSessions().filter(
    (item) => item.session_id !== session.session_id,
  );
  localStorage.setItem(
    RECENT_SESSIONS_KEY,
    JSON.stringify([session, ...sessions].slice(0, 20)),
  );
}
