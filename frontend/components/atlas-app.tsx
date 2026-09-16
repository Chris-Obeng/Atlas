"use client";

import {
  AssistantRuntimeProvider,
  useLocalRuntime,
  useRemoteThreadListRuntime,
} from "@assistant-ui/react";
import { useAuth } from "@clerk/nextjs";
import dynamic from "next/dynamic";
import { useParams, useRouter } from "next/navigation";
import { MonitorUp, PanelLeftClose, PanelLeftOpen, Sparkles } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ThreadList } from "@/components/thread-list.aui";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { createAtlasAdapter } from "@/lib/assistant-runtime";
import { getSandboxStream } from "@/lib/api";
import { createThreadListAdapter } from "@/lib/thread-list-adapter";
import { cn } from "@/lib/utils";

// Clerk's UserButton renders different markup on server and client, so it
// is mounted client-only to avoid a hydration mismatch.
const UserButton = dynamic(
  () => import("@clerk/nextjs").then((m) => m.UserButton),
  { ssr: false },
);

const POLL_ATTEMPTS = 20;
const POLL_DELAY_MS = 750;

/** Minimal structural view of the runtime's thread list for live remoteId reads. */
type ThreadListLike = {
  mainItem: {
    getState(): { remoteId?: string | undefined };
  };
};

export function AtlasApp({ children }: { children?: React.ReactNode }) {
  const { getToken } = useAuth();
  const params = useParams<{ threadId?: string }>();
  const routeThreadId =
    typeof params.threadId === "string" ? params.threadId : undefined;
  const router = useRouter();
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [desktopOpen, setDesktopOpen] = useState(false);
  const [streamUrl, setStreamUrl] = useState<string>();
  const [error, setError] = useState<string>();
  const [pollController, setPollController] = useState<AbortController>();

  const stopPolling = useCallback(() => {
    setPollController((controller) => {
      controller?.abort();
      return undefined;
    });
  }, []);

  const discoverDesktop = useCallback(
    async (threadId: string) => {
      stopPolling();
      const controller = new AbortController();
      setPollController(controller);

      for (let attempt = 0; attempt < POLL_ATTEMPTS; attempt += 1) {
        try {
          const stream = await getSandboxStream(getToken, threadId);
          setStreamUrl(stream.stream_url);
          setDesktopOpen(true);
          setPollController((current) =>
            current === controller ? undefined : current,
          );
          return;
        } catch {
          if (controller.signal.aborted) return;
          if (attempt === POLL_ATTEMPTS - 1) {
            setError("Desktop did not become available in time.");
            setPollController((current) =>
              current === controller ? undefined : current,
            );
            return;
          }
          await new Promise<void>((resolve) => {
            const timer = window.setTimeout(resolve, POLL_DELAY_MS);
            controller.signal.addEventListener(
              "abort",
              () => {
                window.clearTimeout(timer);
                resolve();
              },
              { once: true },
            );
          });
        }
      }
    },
    [getToken, stopPolling],
  );

  const onComputerUseStart = useCallback(
    (threadId: string) => {
      void discoverDesktop(threadId);
    },
    [discoverDesktop],
  );

  const onRunSettled = useCallback(
    (threadId: string) => {
      if (!desktopOpen || streamUrl || threadId !== routeThreadId) stopPolling();
    },
    [desktopOpen, routeThreadId, stopPolling, streamUrl],
  );

  // Live reader for the main thread's remoteId. The runtime passes
  // `unstable_threadId` to the model adapter from a render-time snapshot
  // that can lag one React render behind the store write on a thread's
  // first send — reading the store directly always returns current data.
  const threadsRef = useRef<ThreadListLike | undefined>(undefined);
  const getLiveRemoteId = useCallback((): string | undefined => {
    try {
      return threadsRef.current?.mainItem.getState().remoteId ?? undefined;
    } catch {
      return undefined;
    }
  }, []);

  const modelAdapter = useMemo(
    () =>
      createAtlasAdapter(
        getToken,
        {
          onComputerUseStart,
          onRunSettled,
        },
        getLiveRemoteId,
      ),
    [getToken, onComputerUseStart, onRunSettled, getLiveRemoteId],
  );
  const threadListAdapter = useMemo(
    () => createThreadListAdapter(getToken),
    [getToken],
  );
  function useRuntime() {
    return useLocalRuntime(modelAdapter);
  }
  const handleThreadIdChange = useCallback(
    (threadId: string | undefined) => {
      stopPolling();
      setDesktopOpen(false);
      setStreamUrl(undefined);
      router.push(threadId ? `/chat/${threadId}` : "/");
    },
    [stopPolling, router],
  );

  const runtime = useRemoteThreadListRuntime({
    adapter: threadListAdapter,
    runtimeHook: useRuntime,
    threadId: routeThreadId,
    onThreadIdChange: handleThreadIdChange,
  });
  threadsRef.current = runtime.threads;

  useEffect(() => {
    return () => pollController?.abort();
  }, [pollController]);

  const openDesktop = useCallback(async () => {
    if (!routeThreadId) {
      setError("Send a computer-use request first.");
      return;
    }
    setError(undefined);
    await discoverDesktop(routeThreadId);
  }, [routeThreadId, discoverDesktop]);

  return (
    <AssistantRuntimeProvider runtime={runtime}>
      <main className="flex h-dvh overflow-hidden bg-background">
        <aside
          className={cn(
            "absolute inset-y-0 left-0 z-30 flex w-72 flex-col border-r bg-sidebar transition-transform md:relative md:translate-x-0",
            !sidebarOpen && "-translate-x-full md:hidden",
          )}
        >
          <div className="flex h-16 items-center gap-2 px-4">
            <div className="flex size-9 items-center justify-center rounded-xl bg-foreground text-background">
              <Sparkles className="size-4" />
            </div>
            <span className="font-semibold tracking-tight">Atlas</span>
            <button
              onClick={() => setSidebarOpen(false)}
              className="ml-auto rounded-lg p-2 hover:bg-sidebar-accent"
              aria-label="Close sidebar"
            >
              <PanelLeftClose className="size-4" />
            </button>
          </div>
          <nav className="flex-1 overflow-y-auto px-3" aria-label="Conversations">
            <ThreadList />
          </nav>
          <div className="flex items-center gap-3 border-t p-4">
            <UserButton />
            <div className="min-w-0 text-xs text-muted-foreground">
              Signed in securely
            </div>
          </div>
        </aside>

        {sidebarOpen && (
          <button
            className="fixed inset-0 z-20 bg-black/20 md:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close sidebar overlay"
          />
        )}

        <section className="flex min-w-0 flex-1 flex-col">
          <header className="flex h-16 shrink-0 items-center border-b px-4">
            {!sidebarOpen && (
              <button
                onClick={() => setSidebarOpen(true)}
                className="mr-2 rounded-lg p-2 hover:bg-muted"
                aria-label="Open sidebar"
              >
                <PanelLeftOpen className="size-4" />
              </button>
            )}
            <h1 className="truncate text-sm font-medium">Atlas</h1>
            {desktopOpen && (
              <button
                onClick={() => void openDesktop()}
                className="ml-auto flex items-center gap-2 rounded-lg border px-3 py-2 text-xs font-medium hover:bg-muted"
              >
                <MonitorUp className="size-3.5" /> View desktop
              </button>
            )}
          </header>
          {error && (
            <div className="mx-4 mt-3 flex items-center justify-between rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive">
              {error}
              <button onClick={() => setError(undefined)} className="ml-3 font-medium">
                Dismiss
              </button>
            </div>
          )}
          <div className="min-h-0 flex-1">{children}</div>
        </section>

        <Dialog
          open={desktopOpen}
          onOpenChange={(open) => {
            setDesktopOpen(open);
            if (!open) setStreamUrl(undefined);
          }}
        >
          <DialogContent className="h-[85dvh] w-[94vw] max-w-none grid-rows-[auto_1fr] sm:max-w-none">
            <DialogHeader>
              <DialogTitle>Atlas desktop</DialogTitle>
              <DialogDescription>
                Live authenticated desktop for current conversation.
              </DialogDescription>
            </DialogHeader>
            {streamUrl && (
              <iframe
                src={streamUrl}
                title="Atlas E2B desktop"
                className="h-full min-h-0 w-full rounded-lg border bg-black"
                allow="clipboard-read; clipboard-write"
              />
            )}
          </DialogContent>
        </Dialog>
      </main>
    </AssistantRuntimeProvider>
  );
}
