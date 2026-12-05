import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getSession } from "../api/client";
import { getErrorMessage, StatusMessage } from "../components/StatusMessage";
import { Icon } from "../components/Icon";
import { readRecentSessions } from "../context/localStorage";
import type { ChatSession, ChatSessionWithMessages } from "../types/api";

export function HistoryScreen() {
  const [sessions] = useState<ChatSession[]>(readRecentSessions);
  const [details, setDetails] = useState<ChatSessionWithMessages[]>([]);
  const [loading, setLoading] = useState(sessions.length > 0);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    if (sessions.length === 0) {
      setLoading(false);
      return () => { active = false; };
    }
    Promise.all(sessions.map((session) => getSession(session.session_id)))
      .then((loaded) => {
        if (active) setDetails(loaded);
      })
      .catch((cause: unknown) => {
        if (active) setError(getErrorMessage(cause, "Could not load saved sessions."));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [sessions]);

  return (
    <section className="screen-page">
      <div className="page-heading">
        <div>
          <span className="eyebrow accent">PAST HISTORY / LOGBOOK</span>
          <h1>Session history</h1>
          <p>Reopen a saved diagnostic conversation and review its persisted messages.</p>
        </div>
        <Link className="button button-primary" to="/">
          <Icon name="add_circle" />
          Start session
        </Link>
      </div>

      {error && <StatusMessage>{error}</StatusMessage>}
      {loading && (
        <div className="panel loading-panel">
          <span className="loading-spinner" />
          <span>Loading saved sessions…</span>
        </div>
      )}
      {!loading && sessions.length === 0 && (
        <div className="panel empty-state page-empty">
          <Icon name="inventory_2" />
          <h2>No saved sessions</h2>
          <p>Sessions started on this device appear here. Start a session to begin a diagnostic log.</p>
          <Link className="button button-secondary" to="/">Start a session</Link>
        </div>
      )}

      {!loading && details.length > 0 && (
        <div className="history-list">
          {details.map((session) => (
            <article className="panel history-card" key={session.session_id}>
              <div className="history-card-heading">
                <div className="vehicle-mark"><Icon name="two_wheeler" /></div>
                <div className="history-identity">
                  <span className="eyebrow">VEHICLE ID</span>
                  <h2>{session.vehicle_id}</h2>
                  <span>{session.technician_id} <i>//</i> {new Date(session.created_at).toLocaleString()}</span>
                </div>
                <span className="count-badge">{session.messages.length} MSG</span>
                <Link aria-label={`Open session for ${session.vehicle_id}`} className="icon-link" to={`/session/${session.session_id}`}>
                  <Icon name="arrow_forward" />
                </Link>
              </div>
              <div className="history-messages">
                {session.messages.length === 0 ? (
                  <p className="history-no-messages">No messages have been recorded for this session.</p>
                ) : session.messages.slice(-3).map((message) => (
                  <div className="history-message" key={message.message_id}>
                    <span className={`message-role${message.role === "assistant" ? " is-assistant" : ""}`}>{message.role === "assistant" ? "ASSISTANT" : "TECHNICIAN"}</span>
                    <p>{message.content}</p>
                  </div>
                ))}
              </div>
              <Link className="history-open-link" to={`/session/${session.session_id}`}>OPEN DIAGNOSTIC SESSION <span aria-hidden="true">→</span></Link>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
