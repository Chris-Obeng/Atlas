import { auth } from "@clerk/nextjs/server";

import { AtlasApp } from "@/components/atlas-app";

/**
 * Persistent chat shell: the runtime, thread list, and composer live in this
 * layout so navigating between `/` and `/chat/[threadId]` never remounts them
 * (previously the thread list re-fetched and flashed on every navigation).
 *
 * Signed-out visitors get no shell — the page renders the landing hero bare.
 */
export default async function ChatLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { userId } = await auth();
  if (!userId) return <>{children}</>;
  return <AtlasApp>{children}</AtlasApp>;
}
