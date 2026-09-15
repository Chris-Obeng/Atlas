import { AtlasApp } from "@/components/atlas-app";

/**
 * Persistent chat shell: the runtime, thread list, and composer live in this
 * layout so navigating between `/` and `/chat/[threadId]` never remounts them
 * (previously the thread list re-fetched and flashed on every navigation).
 */
export default function ChatLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <AtlasApp>{children}</AtlasApp>;
}
