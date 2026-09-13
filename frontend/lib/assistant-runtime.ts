import type { ChatModelAdapter, ThreadMessage } from "@assistant-ui/react";

import { sendMessage } from "@/lib/api";
import { parseSse } from "@/lib/sse";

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

export function createAtlasAdapter(
  getToken: GetToken,
  callbacks: AtlasAdapterCallbacks = {},
): ChatModelAdapter {
  return {
    async *run({ messages, abortSignal, unstable_threadId }) {
      if (!unstable_threadId) throw new Error("Conversation is not ready.");

      const latestUser = [...messages].reverse().find((message) => message.role === "user");
      if (!latestUser) throw new Error("No user message found.");

      try {
        const response = await sendMessage(
          getToken,
          unstable_threadId,
          messageText(latestUser),
          abortSignal,
        );
        let text = "";

        for await (const item of parseSse(response, abortSignal)) {
          const data = item.data as EventPayload;
          if (item.event === "text_delta" && typeof data.token === "string") {
            text += data.token;
            yield { content: [{ type: "text", text }] };
          } else if (
            item.event === "tool_start" &&
            data.tool_name === "computer_use"
          ) {
            callbacks.onComputerUseStart?.(unstable_threadId);
          } else if (item.event === "error") {
            throw new Error(
              typeof data.message === "string" ? data.message : "Agent run failed.",
            );
          }
        }

        if (!text) yield { content: [{ type: "text", text: "" }] };
      } finally {
        callbacks.onRunSettled?.(unstable_threadId);
      }
    },
  };
}
