export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");
const TOKEN_KEY = "ragchat_jwt_token";

export interface User {
  id: string;
  name: string;
  email: string;
  created_at: string;
}

export interface DocumentItem {
  id: string;
  user_id: string;
  name: string;
  source_type: "pdf" | "file" | "url";
  mime_type: string;
  source_url: string | null;
  status: "processing" | "ready" | "error";
  chunk_count: number;
  error_message: string | null;
  created_at: string;
}

export interface DocumentChunk {
  chunk_index: number;
  page: number | null;
  content: string;
}

export interface SourceCitation {
  doc_id: string;
  doc_name: string;
  source_type?: string;
  chunk_index: number;
  page: number | null;
  score: number;
  content: string;
}

export interface Conversation {
  id: string;
  user_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  conversation_id?: string;
  role: "user" | "assistant";
  content: string;
  sources: SourceCitation[];
  created_at?: string;
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(TOKEN_KEY);
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(options.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") {
        message = data.detail;
      } else if (Array.isArray(data?.detail) && data.detail[0]?.msg) {
        message = data.detail[0].msg;
      }
    } catch {
      // ignore json parse error
    }
    const error = new Error(message) as Error & { status?: number };
    error.status = res.status;
    throw error;
  }

  return res.json() as Promise<T>;
}

// ---- Auth ----

export async function registerUser(name: string, email: string, password: string) {
  return request<{ token: string; user: User }>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify({ name, email, password }),
  });
}

export async function loginUser(email: string, password: string) {
  return request<{ token: string; user: User }>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function fetchMe() {
  return request<{ user: User }>("/api/auth/me");
}

// ---- Documents ----

export async function fetchDocuments() {
  return request<{ documents: DocumentItem[] }>("/api/documents");
}

export async function uploadFiles(files: File[]) {
  const form = new FormData();
  for (const file of files) {
    form.append("files", file);
  }
  return request<{ documents: DocumentItem[]; errors: Array<{ name: string; error: string }> }>(
    "/api/documents/upload",
    {
      method: "POST",
      body: form,
    }
  );
}

export async function ingestUrl(url: string) {
  return request<{ document: DocumentItem }>("/api/documents/url", {
    method: "POST",
    body: JSON.stringify({ url }),
  });
}

export async function fetchDocumentChunks(docId: string) {
  return request<{ document: DocumentItem; chunks: DocumentChunk[] }>(
    `/api/documents/${docId}/chunks`
  );
}

export async function deleteDocument(docId: string) {
  return request<{ success: boolean }>(`/api/documents/${docId}`, {
    method: "DELETE",
  });
}

// ---- Conversations & Streaming Chat ----

export async function fetchConversations() {
  return request<{ conversations: Conversation[] }>("/api/conversations");
}

export async function fetchConversationMessages(conversationId: string) {
  return request<{ conversation: Conversation; messages: ChatMessage[] }>(
    `/api/conversations/${conversationId}/messages`
  );
}

export async function deleteConversation(conversationId: string) {
  return request<{ success: boolean }>(`/api/conversations/${conversationId}`, {
    method: "DELETE",
  });
}

export interface StreamHandlers {
  onConversation?: (conv: Conversation) => void;
  onSources?: (sources: SourceCitation[]) => void;
  onChunk?: (delta: string) => void;
  onDone?: (payload: { message_id: string; conversation: Conversation }) => void;
  onError?: (error: string) => void;
}

export async function streamRagChat(
  params: {
    message: string;
    conversation_id?: string | null;
    doc_ids?: string[] | null;
    top_k?: number;
  },
  handlers: StreamHandlers
) {
  const token = getToken();
  const res = await fetch(`${API_BASE_URL}/api/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(params),
  });

  if (!res.ok || !res.body) {
    let message = `Chat request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) message = data.detail;
    } catch {
      // ignore
    }
    throw new Error(message);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const events = buffer.split("\n\n");
    buffer = events.pop() || "";

    for (const rawEvent of events) {
      const line = rawEvent
        .split("\n")
        .find((l) => l.startsWith("data:"));
      if (!line) continue;

      const jsonText = line.slice(5).trim();
      if (!jsonText) continue;

      try {
        const event = JSON.parse(jsonText);
        if (event.type === "conversation" && event.conversation) {
          handlers.onConversation?.(event.conversation);
        } else if (event.type === "sources" && Array.isArray(event.sources)) {
          handlers.onSources?.(event.sources);
        } else if (event.type === "chunk" && typeof event.delta === "string") {
          handlers.onChunk?.(event.delta);
        } else if (event.type === "done") {
          handlers.onDone?.(event);
        } else if (event.type === "error") {
          handlers.onError?.(event.error || "Failed to generate answer.");
        }
      } catch {
        // skip malformed SSE chunk
      }
    }
  }
}
