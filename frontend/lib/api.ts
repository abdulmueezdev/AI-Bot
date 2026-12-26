export type ApiErrorCode =
  | "llm_unavailable"
  | "validation_error"
  | "auth_expired"
  | "stream_interrupted"
  | "not_found"
  | "network_error"
  | "unknown";

export class ApiError extends Error {
  readonly status: number;
  readonly code: ApiErrorCode;
  readonly retryable: boolean;
  readonly userMessage: string;

  constructor(
    status: number,
    code: ApiErrorCode,
    retryable: boolean,
    userMessage: string
  ) {
    super(userMessage);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.retryable = retryable;
    this.userMessage = userMessage;
  }
}

export interface StreamDelta {
  token: string;
  citations: string[];
  memory_hits_count: number;
  message_id: string;
}

export interface StreamResult {
  messageId: string;
  citations: string[];
  memoryHitsCount: number;
}

export interface MemoryItem {
  id: string;
  content: string;
  confidence: number;
  valid_from: string | null;
}

export interface MemoryListResponse {
  memories: MemoryItem[];
  count: number;
}

export interface DeleteMemoryResponse {
  id: string;
  deleted: boolean;
}

export interface FeedbackResponse {
  message_id: string;
  rating: "up" | "down";
  reason: string | null;
  created_at: string;
  updated: boolean;
}

const API_BASE = (
  process.env.NEXT_PUBLIC_API_URL || "https://ai-bot-tp8d.onrender.com"
).replace(/\/+$/, "");

const USER_MESSAGES: Record<ApiErrorCode, string> = {
  llm_unavailable:
    "The correspondence desk is momentarily overwhelmed. Try sending your letter again.",
  validation_error:
    "The registry could not accept that note. Keep your message between 1 and 2,000 characters.",
  auth_expired:
    "Your session seal expired and could not be renewed. Retry to open a fresh folio.",
  stream_interrupted:
    "The dispatch cut off before the final line. What arrived remains above; retry for a complete reply.",
  not_found: "That record could not be located in the Prague archive.",
  network_error:
    "Could not reach the Prague archive. Check your connection and try again.",
  unknown: "An unexpected registry fault occurred. Try again in a moment.",
};

function mapHttpError(status: number): ApiError {
  if (status === 503) {
    return new ApiError(503, "llm_unavailable", true, USER_MESSAGES.llm_unavailable);
  }
  if (status === 422) {
    return new ApiError(422, "validation_error", false, USER_MESSAGES.validation_error);
  }
  if (status === 401) {
    return new ApiError(401, "auth_expired", true, USER_MESSAGES.auth_expired);
  }
  if (status === 404) {
    return new ApiError(404, "not_found", false, USER_MESSAGES.not_found);
  }
  return new ApiError(status, "unknown", status >= 500, USER_MESSAGES.unknown);
}

// Never emit X-User-Id; backend rejects forged identity headers with 403.
function buildHeaders(accessToken: string | null, includeJson: boolean): Headers {
  const headers = new Headers();
  if (includeJson) {
    headers.set("Content-Type", "application/json");
  }
  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }
  return headers;
}

export const getSessionId = (): string => {
  if (typeof window === "undefined") return "";
  let sessionId = sessionStorage.getItem("alucard_session_id");
  if (!sessionId) {
    sessionId = crypto.randomUUID();
    sessionStorage.setItem("alucard_session_id", sessionId);
  }
  return sessionId;
};

export const resetSessionId = (): string => {
  if (typeof window === "undefined") return "";
  const sessionId = crypto.randomUUID();
  sessionStorage.setItem("alucard_session_id", sessionId);
  return sessionId;
};

async function fetchWithRefresh(
  url: string,
  init: Omit<RequestInit, "headers">,
  opts: {
    accessToken: string | null;
    refreshToken?: () => Promise<string | null>;
    includeJson: boolean;
  }
): Promise<Response> {
  const doFetch = async (token: string | null): Promise<Response> => {
    try {
      return await fetch(url, {
        ...init,
        headers: buildHeaders(token, opts.includeJson),
      });
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") {
        throw new ApiError(0, "network_error", true, USER_MESSAGES.network_error);
      }
      throw new ApiError(0, "network_error", true, USER_MESSAGES.network_error);
    }
  };

  let res = await doFetch(opts.accessToken);
  if (res.status === 401 && opts.refreshToken) {
    const nextToken = await opts.refreshToken();
    if (nextToken) {
      res = await doFetch(nextToken);
    }
  }
  return res;
}

function parseSseFrame(rawFrame: string): { event: string; data: string } | null {
  if (!rawFrame.trim()) return null;
  let event = "message";
  const dataLines: string[] = [];

  for (const line of rawFrame.split("\n")) {
    if (!line || line.startsWith(":")) continue;
    if (line.startsWith("event:")) {
      event = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trimStart());
    }
  }

  if (dataLines.length === 0) return null;
  return { event, data: dataLines.join("\n") };
}

export interface StreamChatParams {
  message: string;
  sessionId: string;
  accessToken: string | null;
  refreshToken?: () => Promise<string | null>;
  signal?: AbortSignal;
  onDelta: (delta: StreamDelta) => void;
}

export async function streamChat({
  message,
  sessionId,
  accessToken,
  refreshToken,
  signal,
  onDelta,
}: StreamChatParams): Promise<StreamResult> {
  const res = await fetchWithRefresh(
    `${API_BASE}/api/chat/stream/alucard`,
    {
      method: "POST",
      body: JSON.stringify({ message, session_id: sessionId }),
      signal,
    },
    { accessToken, refreshToken, includeJson: true }
  );

  if (!res.ok) {
    throw mapHttpError(res.status);
  }
  if (!res.body) {
    throw new ApiError(0, "stream_interrupted", true, USER_MESSAGES.stream_interrupted);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let doneReceived = false;
  let messageId = "";
  let citations: string[] = [];
  let memoryHitsCount = 0;

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
      let boundary = buffer.indexOf("\n\n");

      while (boundary !== -1) {
        const frameText = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        boundary = buffer.indexOf("\n\n");

        const frame = parseSseFrame(frameText);
        if (!frame) continue;

        if (frame.event === "error") {
          throw new ApiError(
            0,
            "stream_interrupted",
            true,
            USER_MESSAGES.stream_interrupted
          );
        }

        if (frame.data === "[DONE]") {
          doneReceived = true;
          break;
        }

        let parsed: StreamDelta;
        try {
          parsed = JSON.parse(frame.data) as StreamDelta;
        } catch {
          continue;
        }

        messageId = parsed.message_id || messageId;
        if (Array.isArray(parsed.citations)) {
          citations = parsed.citations;
        }
        if (typeof parsed.memory_hits_count === "number") {
          memoryHitsCount = parsed.memory_hits_count;
        }
        onDelta({
          token: typeof parsed.token === "string" ? parsed.token : "",
          citations,
          memory_hits_count: memoryHitsCount,
          message_id: messageId,
        });
      }

      if (doneReceived) break;
    }
  } catch (err) {
    if (err instanceof ApiError) throw err;
    throw new ApiError(0, "stream_interrupted", true, USER_MESSAGES.stream_interrupted);
  } finally {
    reader.releaseLock();
  }

  if (!doneReceived) {
    throw new ApiError(0, "stream_interrupted", true, USER_MESSAGES.stream_interrupted);
  }

  return { messageId, citations, memoryHitsCount };
}

export interface SubmitFeedbackParams {
  messageId: string;
  rating: "up" | "down";
  reason?: string;
  accessToken: string | null;
  refreshToken?: () => Promise<string | null>;
}

export async function submitFeedback({
  messageId,
  rating,
  reason,
  accessToken,
  refreshToken,
}: SubmitFeedbackParams): Promise<FeedbackResponse> {
  const payload: { message_id: string; rating: "up" | "down"; reason?: string } = {
    message_id: messageId,
    rating,
  };
  if (reason && reason.trim()) {
    payload.reason = reason.trim();
  }

  const res = await fetchWithRefresh(
    `${API_BASE}/api/feedback`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    { accessToken, refreshToken, includeJson: true }
  );

  if (!res.ok) throw mapHttpError(res.status);
  return (await res.json()) as FeedbackResponse;
}

export async function fetchMemories(
  accessToken: string | null,
  refreshToken?: () => Promise<string | null>
): Promise<MemoryListResponse> {
  const res = await fetchWithRefresh(
    `${API_BASE}/api/memories`,
    { method: "GET" },
    { accessToken, refreshToken, includeJson: false }
  );

  if (!res.ok) throw mapHttpError(res.status);
  return (await res.json()) as MemoryListResponse;
}

export async function deleteMemory(
  memoryId: string,
  accessToken: string | null,
  refreshToken?: () => Promise<string | null>
): Promise<DeleteMemoryResponse> {
  const res = await fetchWithRefresh(
    `${API_BASE}/api/memories/${encodeURIComponent(memoryId)}`,
    { method: "DELETE" },
    { accessToken, refreshToken, includeJson: false }
  );

  if (!res.ok) throw mapHttpError(res.status);
  return (await res.json()) as DeleteMemoryResponse;
}
