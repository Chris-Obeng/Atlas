import { auth } from "@clerk/nextjs/server";

import { Thread } from "@/components/thread.aui";

/**
 * The URL is the source of truth for the active conversation: `AtlasApp`
 * reads `threadId` from `useParams()` and drives the remote runtime, so a
 * reload re-attaches to this thread instead of creating a new one.
 */
export default async function ChatThreadPage() {
  await auth.protect();
  return <Thread />;
}
