import { useMemo } from "react";
import {
  useAui,
  type RemoteThreadListAdapter,
  type RuntimeAdapters,
  type ThreadAssistantMessage,
  type ThreadHistoryAdapter,
  type ThreadMessage,
  type ThreadUserMessage,
} from "@assistant-ui/react";

import { createAssistantStream } from "assistant-stream";

import {
  createThread,
  deleteThread,
  generateThreadTitle,
  getThread,
  getThreadMessages,
  listThreads,
  updateThreadTitle,
  type ChatMessageSummary,
  type ThreadSummary,
} from "@/lib/api";

type GetToken = () => Promise<string | null>;

function metadata(thread: ThreadSummary) {
  return {
    status: "regular" as const,
    remoteId: thread.thread_id,
    externalId: thread.thread_id,
    title: thread.title,
    lastMessageAt: new Date(thread.created_at),
  };
}

function toThreadMessage(row: ChatMessageSummary): ThreadMessage {
  const common = {
    id: row.message_id,
    createdAt: new Date(row.created_at),
  };

  if (row.role === "user") {
    return {
      ...common,
      role: "user",
      content: [{ type: "text", text: row.content }],
      attachments: [],
      metadata: { custom: {} },
    } satisfies ThreadUserMessage;
  }

  return {
    ...common,
    role: "assistant",
    content: [{ type: "text", text: row.content }],
    status: { type: "complete", reason: "stop" },
    metadata: {
      unstable_state: null,
      unstable_annotations: [],
      unstable_data: [],
      steps: [],
      custom: {},
    },
  } satisfies ThreadAssistantMessage;
}

export function createThreadListAdapter(
  getToken: GetToken,
): RemoteThreadListAdapter {
  return {
    async list() {
      const response = await listThreads(getToken);
      return { threads: response.threads.map(metadata) };
    },
    /**
     * Called by the runtime the first time a draft thread actually needs a
     * remote counterpart — i.e. when the first message is sent — not on
     * mount. Draft threads must stay client-side only until then.
     */
    async initialize() {
      const thread = await createThread(getToken);
      return {
        remoteId: thread.thread_id,
        externalId: thread.thread_id,
      };
    },
    async delete(remoteId) {
      await deleteThread(getToken, remoteId);
    },
    async fetch(threadId) {
      return metadata(await getThread(getToken, threadId));
    },
    async generateTitle(remoteId, unstable_messages) {
      const transcript = unstable_messages
        .map((message) => ({
          role: message.role,
          content: message.content
            .filter((part) => part.type === "text")
            .map((part) => part.text)
            .join("\n"),
        }))
        .filter((message) => message.content.length > 0);
      return createAssistantStream(async (controller) => {
        const { title } = await generateThreadTitle(getToken, remoteId, transcript);
        controller.appendText(title);
      });
    },
    async rename(remoteId, newTitle) {
      await updateThreadTitle(getToken, remoteId, newTitle);
    },
    async archive() {},
    async unarchive() {},
    /**
     * Per-thread adapters. `threadListItem` belongs to whichever thread
     * mounted this hook, so it must be resolved lazily inside each call —
     * never captured at hook mount.
     *
     * Draft ("new") threads have no `remoteId` yet and must return an empty
     * history. If `load()` returned messages for a draft, the runtime marks
     * the thread initialized and calls `initialize()` above — which would
     * create a phantom remote thread on every page load.
     */
    unstable_useAdapters: () => {
      const aui = useAui();
      return useMemo<RuntimeAdapters>(
        () => ({
          history: {
            async load() {
              const { remoteId } = aui.threadListItem.getState();
              if (!remoteId) return { headId: null, messages: [] };

              const rows = await getThreadMessages(getToken, remoteId);
              let parentId: string | null = null;
              const messages = rows.map((row) => {
                const message = toThreadMessage(row);
                const item = { message, parentId };
                parentId = message.id;
                return item;
              });
              return { headId: parentId, messages };
            },
            // The backend persists user and assistant messages during the
            // chat run, so there is nothing to append client-side.
            async append() {},
          } satisfies ThreadHistoryAdapter,
        }),
        [aui],
      );
    },
  };
}
