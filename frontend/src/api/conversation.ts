import { apiClient } from "./client";
import type { ChatSession, ConversationContext } from "../types/api";

export async function getSession(sessionId: string): Promise<ChatSession> {
  const response = await apiClient.get<ChatSession>(`/chat/session/${sessionId}`);
  return response.data;
}

export async function submitQuery(
  sessionId: string,
  query: string,
): Promise<ConversationContext> {
  const response = await apiClient.post<ConversationContext>(
    `/chat/session/${sessionId}/query`,
    { query },
  );
  return response.data;
}
