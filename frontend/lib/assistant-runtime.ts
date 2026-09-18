import type {
  ChatModelAdapter,
  SourceMessagePart,
  ThreadAssistantMessagePart,
  ThreadMessage,
  ToolCallMessagePart,
} from "@assistant-ui/react";

import { sendMessage } from "@/lib/api";
import { parseSse } from "@/lib/sse";
import { extractDomain } from "@/lib/utils";

type GetToken = () => Promise<string | null>;

type EventPayload = Record<string, unknown>;

type AtlasAdapterCallbacks = {
  onComputerUseStart?: (threadId: string) => void;
  onRunSettled?: (threadId: string) => void;
};

function messageText(message: ThreadMessage): string {
  return message.content
    .filter((part) => part.type === "text")
    .map((part) => part.text)
    .join("\n");
}

/** Collect `url` sources out of a Tavily `internet_search` tool result. */
function extractSearchSources(output: unknown): SourceMessagePart[] {
  if (typeof output !== "object" || output === null) return [];
  const results = (output as { results?: unknown }).results;
  if (!Array.isArray(results)) return [];

  const sources: SourceMessagePart[] = [];
  for (const item of results) {
    if (typeof item !== "object" || item === null) continue;
    const url = (item as { url?: unknown }).url;
    if (typeof url !== "string" || !url) continue;
    const title = (item as { title?: unknown }).title;
    sources.push({
      type: "source",
      sourceType: "url",
      id: url,
      url,
      title: typeof title === "string" && title ? title : extractDomain(url),
    });
  }
  return sources;
}

export function createAtlasAdapter(
  getToken: GetToken,
  callbacks: AtlasAdapterCallbacks = {},
  getRemoteId?: () => string | undefined,
): ChatModelAdapter {
  return {
    async *run({ messages, abortSignal, unstable_threadId }) {
      // `unstable_threadId` is a render-time snapshot of the thread's
      // remoteId. On the first send of a fresh thread the remote row already
      // exists (the runtime awaited initialize()) but the snapshot can lag
      // one React render behind the store write — so re-read the live value
      // from the thread list, and wait briefly only if it is still missing.
      let threadId = unstable_threadId ?? getRemoteId?.();
      for (
        let waited = 0;
        !threadId && waited < 5_000;
        waited += 50
      ) {
        if (abortSignal.aborted) return;
        await new Promise((resolve) => setTimeout(resolve, 50));
        threadId = getRemoteId?.();
      }
      if (!threadId) throw new Error("Conversation is not ready.");

      const latestUser = [...messages].reverse().find((message) => message.role === "user");
      if (!latestUser) throw new Error("No user message found.");

      // The message content is rebuilt as a full snapshot on every yield:
      // text parts stream incrementally, tool-call parts appear on tool_start
      // and resolve on tool_end, and source parts land when the run finishes.
      const parts: ThreadAssistantMessagePart[] = [];
      const pendingTools = new Map<string, number>();
      const sources: SourceMessagePart[] = [];
      const seenSourceUrls = new Set<string>();
      let textPart: { type: "text"; text: string } | null = null;

      try {
        const response = await sendMessage(
          getToken,
          threadId,
          messageText(latestUser),
          abortSignal,
        );

        for await (const item of parseSse(response, abortSignal)) {
          const data = item.data as EventPayload;

          if (item.event === "text_delta" && typeof data.token === "string") {
            if (!textPart) {
              textPart = { type: "text", text: "" };
              parts.push(textPart);
            }
            textPart.text += data.token;
            yield { content: [...parts] };
          } else if (item.event === "tool_start") {
            textPart = null; // close the current text run
            const toolName =
              typeof data.tool_name === "string" ? data.tool_name : "unknown";
            const toolInput =
              typeof data.tool_input === "object" && data.tool_input !== null
                ? data.tool_input
                : {};
            const toolCallId =
              typeof data.run_id === "string" && data.run_id
                ? data.run_id
                : crypto.randomUUID();

            pendingTools.set(toolCallId, parts.length);
            parts.push({
              type: "tool-call",
              toolCallId,
              toolName,
              args: toolInput as ToolCallMessagePart["args"],
              argsText: JSON.stringify(toolInput),
            });
            yield { content: [...parts] };

            if (toolName === "computer_use") {
              callbacks.onComputerUseStart?.(threadId);
            }
          } else if (item.event === "tool_end") {
            const toolCallId =
              typeof data.run_id === "string" ? data.run_id : undefined;
            const index =
              toolCallId !== undefined
                ? pendingTools.get(toolCallId)
                : undefined;
            const existing =
              index !== undefined ? parts[index] : undefined;
            if (index !== undefined && existing?.type === "tool-call") {
              parts[index] = { ...existing, result: data.tool_output };
              pendingTools.delete(toolCallId!);

              if (existing.toolName === "internet_search") {
                for (const source of extractSearchSources(data.tool_output)) {
                  if (source.sourceType !== "url") continue;
                  if (seenSourceUrls.has(source.url)) continue;
                  seenSourceUrls.add(source.url);
                  sources.push(source);
                }
              }
            }
            yield { content: [...parts] };
          } else if (item.event === "done" || item.event === "interrupt") {
            // Terminal event — flush the final content and finish the run
            // immediately rather than waiting for the server to close the
            // response body (server-side cleanup can outlive `done`).
            if (sources.length) parts.push(...sources);
            if (!parts.length) parts.push({ type: "text", text: "" });
            yield { content: [...parts] };
            return;
          } else if (item.event === "error") {
            throw new Error(
              typeof data.message === "string" ? data.message : "Agent run failed.",
            );
          }
        }

      } finally {
        callbacks.onRunSettled?.(threadId);
      }
    },
  };
}
