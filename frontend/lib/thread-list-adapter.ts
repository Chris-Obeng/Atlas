import type { RemoteThreadListAdapter } from "@assistant-ui/react";

import {
  createThread,
  deleteThread,
  getThread,
  listThreads,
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

function emptyStream() {
  return new ReadableStream({
    start(controller) {
      controller.close();
    },
  });
}

export function createThreadListAdapter(
  getToken: GetToken,
): RemoteThreadListAdapter {
  return {
    async list() {
      const response = await listThreads(getToken);
      return { threads: response.threads.map(metadata) };
    },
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
    async generateTitle() {
      return emptyStream();
    },
    async rename() {},
    async archive() {},
    async unarchive() {},
  };
}
