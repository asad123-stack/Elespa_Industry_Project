import { FormEvent, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError, getSession, submitQuery } from "../api/client";
import { getErrorMessage, StatusMessage } from "../components/StatusMessage";
import { Icon } from "../components/Icon";
import { MarkdownContent } from "../components/MarkdownContent";
import { useSession } from "../context/SessionContext";
import type { ChatMessage, TechnicianQueryResponse } from "../types/api";

function messageTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? ""
    : date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function SessionScreen() {
  const { id = "" } = useParams<{ id: string }>();
  const { setCurrentSession } = useSession();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [sessionLoaded, setSessionLoaded] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [sources, setSources] = useState<TechnicianQueryResponse["sources"]>([]);
  const [hasQueryResponse, setHasQueryResponse] = useState(false);
  const [degradedSteps, setDegradedSteps] = useState<string[]>([]);
  const [retryQuery, setRetryQuery] = useState("");
  const threadRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setSessionLoaded(false);
    setError("");
    setMessages([]);
    setSources([]);
    setDegradedSteps([]);
    getSession(id)
      .then((session) => {
        if (!active) return;
        setMessages(session.messages);
        setSessionLoaded(true);
        setCurrentSession(session.session_id, session.vehicle_id);
      })
      .catch((cause: unknown) => {
        if (!active) return;
        setError(getErrorMessage(cause, "Could not load this diagnostic session."));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [id, setCurrentSession]);

  useEffect(() => {
    if (threadRef.current) {
      threadRef.current.scrollTop = threadRef.current.scrollHeight;
    }
  }, [messages, sending]);

  async function sendQuery(nextQuery: string) {
    if (!nextQuery || !id || sending) return;
    setQuery("");
    setError("");
    setRetryQuery("");
    setSources([]);
    setHasQueryResponse(false);
    setDegradedSteps([]);
    setSending(true);
    setMessages((current) => [
      ...current,
      {
        message_id: `local-user-${Date.now()}`,
        session_id: id,
        role: "user",
        content: nextQuery,
        created_at: new Date().toISOString(),
      },
    ]);
    try {
      const result: TechnicianQueryResponse = await submitQuery(id, nextQuery);
      setSources(result.sources);
      setHasQueryResponse(true);
      setDegradedSteps(result.degraded_steps);
      setMessages((current) => [
        ...current,
        {
          message_id: `local-assistant-${Date.now()}`,
          session_id: id,
          role: "assistant",
          content: result.response,
          created_at: new Date().toISOString(),
        },
      ]);
    } catch (cause) {
      setRetryQuery(nextQuery);
      setError(getErrorMessage(cause, "The diagnostic query failed."));
    } finally {
      setSending(false);
    }
  }

  async function send(event: FormEvent) {
    event.preventDefault();
    await sendQuery(query.trim());
  }

  return (
    <section className="screen-page chat-page">
      <div className="page-heading chat-heading">
        <div>
          <span className="eyebrow accent">DIAGNOSTIC AI CHAT</span>
          <h1>Technician assistant</h1>
          <p>Session <code>{id}</code></p>
        </div>
        <div className="heading-actions">
          <Link className="button button-secondary" to="/">
            <Icon name="add_circle" />
            New session
          </Link>
        </div>
      </div>

      <section className="panel chat-panel">
        <div className="chat-agent-header">
          <div className="agent-avatar"><Icon name="psychology" /></div>
          <div className="agent-details">
            <strong>ELESPA DIAGNOSTIC ASSISTANT</strong>
            <span>HYBRID VEHICLE SUPPORT</span>
          </div>
          <span className="status-badge"><i />{loading ? "LOADING" : error ? "UNAVAILABLE" : sessionLoaded ? "SESSION LOADED" : "SESSION"}</span>
        </div>

        {error && (
          <div className="chat-error">
            <StatusMessage>{error}</StatusMessage>
            {retryQuery && (
              <button className="button button-secondary retry-button" onClick={() => void sendQuery(retryQuery)} type="button">
                <Icon name="refresh" />
                Retry query
              </button>
            )}
          </div>
        )}
        {degradedSteps.length > 0 && (
          <div className="notice notice-warning">
            <Icon name="warning" />
            <div>
              <strong>Some diagnostic steps were degraded</strong>
              <ul>{degradedSteps.map((step, index) => <li key={`${step}-${index}`}>{step}</li>)}</ul>
            </div>
          </div>
        )}

        <div aria-live="polite" className="chat-thread" ref={threadRef}>
          {loading && (
            <div className="loading-state">
              <span className="loading-spinner" />
              <span>Loading saved diagnostic messages…</span>
            </div>
          )}
          {!loading && messages.length === 0 && (
            <div className="empty-state chat-empty">
              <Icon name="forum" />
              <h2>Start the diagnosis</h2>
              <p>Describe the vehicle issue or ask a question to begin.</p>
            </div>
          )}
          {messages.map((message) => (
            <article className={`chat-message ${message.role === "assistant" ? "from-assistant" : "from-technician"}`} key={message.message_id}>
              <div className="message-label">
                {message.role === "assistant" && <Icon name="smart_toy" />}
                <span>{message.role === "assistant" ? "ELESPA ASSISTANT" : "FIELD TECHNICIAN"}</span>
                {messageTime(message.created_at) && <time>{messageTime(message.created_at)}</time>}
              </div>
              <div className="message-bubble">
                {message.role === "assistant" ? <MarkdownContent content={message.content} /> : <p>{message.content}</p>}
              </div>
            </article>
          ))}
          {sending && (
            <article className="chat-message from-assistant">
              <div className="message-label">
                <Icon name="smart_toy" />
                <span>ELESPA ASSISTANT</span>
                <span className="analyzing-dots"><i /><i /><i /></span>
              </div>
              <div className="message-bubble analysis-bubble">
                <span className="loading-spinner" />
                <div><strong>Analyzing diagnostics…</strong><span>Reviewing the question and available technical sources.</span></div>
              </div>
            </article>
          )}
        </div>

        {sources.length > 0 && (
          <section aria-label="Response sources" className="sources-panel">
            <div className="sources-heading">
              <Icon name="library_books" />
              <strong>RESPONSE SOURCES</strong>
              <span className="count-badge">{sources.length.toString().padStart(2, "0")}</span>
            </div>
            <div className="source-list">
              {sources.map((source, index) => (
                <details className="source-item" key={`${JSON.stringify(source)}-${index}`}>
                  <summary>
                    <span className="source-index">{String(index + 1).padStart(2, "0")}</span>
                    <span>{typeof source.title === "string" ? source.title : typeof source.source === "string" ? source.source : `Source ${index + 1}`}</span>
                    <Icon name="keyboard_arrow_down" />
                  </summary>
                  <pre>{JSON.stringify(source, null, 2)}</pre>
                </details>
              ))}
            </div>
          </section>
        )}
        {hasQueryResponse && !loading && !sending && sources.length === 0 && (
          <p className="sources-empty">No source citations were returned with the latest response.</p>
        )}

        <form className="chat-composer" onSubmit={send}>
          <label className="visually-hidden" htmlFor="diagnostic-query">Diagnostic question</label>
          <input
            id="diagnostic-query"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            disabled={sending || loading}
            placeholder="Describe the issue or ask a diagnostic question…"
          />
          <button className="button button-primary send-button" disabled={sending || loading || !query.trim()} type="submit">
            <span>Send</span>
            <Icon name="arrow_upward" />
          </button>
        </form>
        <p className="composer-note">Responses are generated from the connected diagnostic service and returned sources.</p>
      </section>
    </section>
  );
}
