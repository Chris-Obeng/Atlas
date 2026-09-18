export type ThreadSummary = {
  thread_id: string;
  title: string;
  created_at: string;
  sandbox_id: string | null;
};

export type ThreadListResponse = {
  threads: ThreadSummary[];
  total: number;
  limit: number;
  offset: number;
};

export type ChatMessageSummary = {
  message_id: string;
  thread_id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
};

export type SandboxStreamResponse = {
  thread_id: string;
  sandbox_id: string;
  stream_url: string;
};

const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type GetToken = () => Promise<string | null>;

async function authorizedFetch(
  path: string,
  getToken: GetToken,
  init: RequestInit = {},
): Promise<Response> {
  const token = await getToken();
  if (!token) throw new Error("Sign in to continue.");

  const response = await fetch(`${apiUrl}${path}`, {
    ...init,
    headers: {
      ...init.headers,
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail ?? `Request failed (${response.status}).`);
  }

  return response;
}

export async function listThreads(getToken: GetToken) {
  const response = await authorizedFetch("/v1/threads/", getToken);
  return (await response.json()) as ThreadListResponse;
}

export async function getThread(getToken: GetToken, threadId: string) {
  const response = await authorizedFetch(`/v1/threads/${threadId}`, getToken);
  return (await response.json()) as ThreadSummary;
}

export async function createThread(getToken: GetToken, title = "New conversation") {
  const response = await authorizedFetch("/v1/threads/", getToken, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
  return (await response.json()) as ThreadSummary;
}

export async function getThreadMessages(
  getToken: GetToken,
  threadId: string,
) {
  const response = await authorizedFetch(
    `/v1/threads/${threadId}/messages`,
    getToken,
  );
  return (await response.json()) as ChatMessageSummary[];
}

export async function deleteThread(getToken: GetToken, threadId: string) {
  await authorizedFetch(`/v1/threads/${threadId}`, getToken, {
    method: "DELETE",
  });
}

export async function updateThreadTitle(
  getToken: GetToken,
  threadId: string,
  title: string,
) {
  const response = await authorizedFetch(`/v1/threads/${threadId}`, getToken, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
  return (await response.json()) as ThreadSummary;
}

export type ThreadTitleMessage = { role: string; content: string };

export async function generateThreadTitle(
  getToken: GetToken,
  threadId: string,
  messages: ThreadTitleMessage[],
) {
  const response = await authorizedFetch(
    `/v1/threads/${threadId}/title`,
    getToken,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages }),
    },
  );
  return (await response.json()) as { thread_id: string; title: string };
}

export type VoiceSessionResponse = {
  deepgram_token: string;
  deepgram_expires_in: number;
  think_url: string;
  voice_token: string;
  expires_in: number;
};

export async function fetchVoiceSession(getToken: GetToken, threadId: string) {
  const response = await authorizedFetch("/v1/voice/session", getToken, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ thread_id: threadId }),
  });
  return (await response.json()) as VoiceSessionResponse;
}

export async function getSandboxStream(getToken: GetToken, threadId: string) {
  const response = await authorizedFetch(
    `/v1/threads/${threadId}/sandbox/stream_url`,
    getToken,
  );
  return (await response.json()) as SandboxStreamResponse;
}

export async function sendMessage(
  getToken: GetToken,
  threadId: string,
  message: string,
  signal: AbortSignal,
) {
  return authorizedFetch(`/v1/threads/${threadId}/chat`, getToken, {
    method: "POST",
    headers: {
      Accept: "text/event-stream",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ message }),
    signal,
  });
}
