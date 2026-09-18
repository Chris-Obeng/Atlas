"use client";

import {
  AssistantRuntimeProvider,
  AuiConfig,
  Suggestions,
  useAuiState,
  useLocalRuntime,
  useRemoteThreadListRuntime,
  WebSpeechDictationAdapter,
} from "@assistant-ui/react";
import { useAuth } from "@clerk/nextjs";
import dynamic from "next/dynamic";
import { useParams, useRouter } from "next/navigation";
import { ExternalLinkIcon, Loader2Icon, MonitorUp, PanelLeft, RefreshCwIcon, Sparkles } from "lucide-react";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type FC,
} from "react";

import { ThreadList } from "@/components/thread-list.aui";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { createAtlasAdapter } from "@/lib/assistant-runtime";
import { getSandboxStream } from "@/lib/api";
import { DeepgramVoiceAdapter } from "@/lib/deepgram-voice-adapter";
import { VoiceModeOverlay } from "@/components/voice-mode-overlay";
import { createThreadListAdapter } from "@/lib/thread-list-adapter";
import { cn } from "@/lib/utils";
import { ThemeToggle } from "@/components/theme-toggle";
import { TooltipIconButton } from "@/components/tooltip-icon-button";

// Clerk's UserButton renders different markup on server and client, so it
// is mounted client-only to avoid a hydration mismatch.
const UserButton = dynamic(
  () => import("@clerk/nextjs").then((m) => m.UserButton),
  { ssr: false },
);

const subscribeDesktopMedia = (onChange: () => void) => {
  const query = window.matchMedia("(min-width: 768px)");
  query.addEventListener("change", onChange);
  return () => query.removeEventListener("change", onChange);
};

const POLL_ATTEMPTS = 40;
const POLL_DELAY_MS = 750;

/** Custom event the thread dispatches to open the desktop viewer. */
export const OPEN_DESKTOP_EVENT = "atlas:open-desktop";

/** Minimal structural view of the runtime's thread list for live remoteId reads. */
type ThreadListLike = {
  mainItem: {
    getState(): { remoteId?: string | undefined };
    initialize(): Promise<{ remoteId: string }>;
  };
};

const auiConfig = AuiConfig({
  suggestions: Suggestions([
    {
      title: "Research a topic",
      label: "with cited sources",
      prompt: "Research the latest developments in AI agents and cite your sources.",
    },
    {
      title: "Compare products",
      label: "live web data",
      prompt: "Compare the top vector databases for a production RAG pipeline.",
    },
    {
      title: "Use the desktop",
      label: "real computer",
      prompt: "Open a browser on your desktop and take a screenshot of wikipedia.org.",
    },
    {
      title: "Remember something",
      label: "persistent memory",
      prompt: "Remember that I prefer concise answers with code examples.",
    },
  ]),
});

export function AtlasApp({ children }: { children?: React.ReactNode }) {
  const { getToken } = useAuth();
  const params = useParams<{ threadId?: string }>();
  const routeThreadId =
    typeof params.threadId === "string" ? params.threadId : undefined;
  const router = useRouter();
  const [sidebarToggled, setSidebarToggled] = useState<boolean | null>(null);
  const isDesktopViewport = useSyncExternalStore(
    subscribeDesktopMedia,
    () => window.matchMedia("(min-width: 768px)").matches,
    () => true,
  );
  // Sidebar starts open on desktop, closed on mobile where it overlays.
  const sidebarOpen = sidebarToggled ?? isDesktopViewport;
  const setSidebarOpen = setSidebarToggled;
  const [sandboxAvailable, setSandboxAvailable] = useState(false);
  const [desktopOpen, setDesktopOpen] = useState(false);
  const [desktopLoading, setDesktopLoading] = useState(false);
  const [streamUrl, setStreamUrl] = useState<string>();
  const [error, setError] = useState<string>();
  // A ref — not state — because nothing renders from the controller itself;
  // it's mutated only inside handlers and effect cleanup.
  const pollControllerRef = useRef<AbortController | undefined>(undefined);

  const stopPolling = useCallback(() => {
    pollControllerRef.current?.abort();
    pollControllerRef.current = undefined;
  }, []);

  /**
   * Poll the sandbox endpoint until the agent's desktop exists. A 404 while
   * the sandbox spins up is normal — this stays bounded (POLL_ATTEMPTS) and
   * aborts on thread switch, unmount, or success.
   */
  const discoverDesktop = useCallback(
    async (threadId: string, openOnSuccess = false) => {
      stopPolling();
      const controller = new AbortController();
      pollControllerRef.current = controller;

      const settle = () => {
        if (pollControllerRef.current === controller) {
          pollControllerRef.current = undefined;
        }
      };

      for (let attempt = 0; attempt < POLL_ATTEMPTS; attempt += 1) {
        try {
          const stream = await getSandboxStream(getToken, threadId);
          setStreamUrl(stream.stream_url);
          setSandboxAvailable(true);
          if (openOnSuccess) setDesktopOpen(true);
          settle();
          return;
        } catch {
          if (controller.signal.aborted) return;
          if (attempt === POLL_ATTEMPTS - 1) {
            setError("Desktop did not become available in time.");
            settle();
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

  const handleThreadIdChange = useCallback(
    (threadId: string | undefined) => {
      stopPolling();
      setSandboxAvailable(false);
      setDesktopOpen(false);
      setStreamUrl(undefined);
      router.push(threadId ? `/chat/${threadId}` : "/");
    },
    [stopPolling, router],
  );

  /* eslint-disable react-hooks/refs -- the callbacks and the live remoteId
     reader are only ever invoked inside adapter callbacks and async work —
     never during render. The ref exists solely because the remoteId store
     write can lag one React render behind on a thread's first send. */
  /**
   * The thread a voice call belongs to — the live remoteId, or a freshly
   * initialized remote thread when the call starts on a blank chat.
   */
  const resolveThread = useCallback(async (): Promise<string> => {
    const existing = getLiveRemoteId();
    if (existing) return existing;
    const threads = threadsRef.current;
    if (!threads) throw new Error("Conversation is not ready.");
    const { remoteId } = await threads.mainItem.initialize();
    handleThreadIdChange(remoteId);
    return remoteId;
  }, [getLiveRemoteId, handleThreadIdChange]);

  const voiceAdapter = useMemo(
    () =>
      new DeepgramVoiceAdapter({
        getToken,
        resolveThread,
        onError: (message) => setError(message),
      }),
    [getToken, resolveThread],
  );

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
  /* eslint-enable react-hooks/refs */
  const threadListAdapter = useMemo(
    () => createThreadListAdapter(getToken),
    [getToken],
  );
  const dictationAdapter = useMemo(() => new WebSpeechDictationAdapter(), []);
  function useRuntime() {
    return useLocalRuntime(modelAdapter, {
      adapters: { dictation: dictationAdapter, voice: voiceAdapter },
    });
  }
  const runtime = useRemoteThreadListRuntime({
    adapter: threadListAdapter,
    runtimeHook: useRuntime,
    threadId: routeThreadId,
    onThreadIdChange: handleThreadIdChange,
  });
  // Mutating a ref during render is an anti-pattern — keep it in an effect.
  useEffect(() => {
    threadsRef.current = runtime.threads;
  });

  // A voice call belongs to one thread — ending it on navigation avoids an
  // invisible live mic while another conversation is on screen.
  useEffect(() => {
    voiceAdapter.disconnectIfNot(routeThreadId);
  }, [routeThreadId, voiceAdapter]);

  // Abort any in-flight desktop discovery on thread change and on unmount.
  useEffect(() => {
    return () => pollControllerRef.current?.abort();
  }, [routeThreadId]);

  // Back/forward navigation changes the route without going through
  // onThreadIdChange — reset desktop state for the new thread either way.
  // (Guarded setState during render is the documented reset-on-prop-change
  // pattern, so no effect is needed for the state itself.)
  const [prevThreadId, setPrevThreadId] = useState(routeThreadId);
  if (routeThreadId !== prevThreadId) {
    setPrevThreadId(routeThreadId);
    setSandboxAvailable(false);
    setDesktopOpen(false);
    setStreamUrl(undefined);
  }

  // Let the in-thread computer-use surface open the desktop viewer.
  const openDesktopRef = useRef<() => Promise<void>>(async () => {});
  useEffect(() => {
    const handler = () => void openDesktopRef.current();
    window.addEventListener(OPEN_DESKTOP_EVENT, handler);
    return () => window.removeEventListener(OPEN_DESKTOP_EVENT, handler);
  }, []);

  const openDesktop = useCallback(async () => {
    if (!routeThreadId) {
      setError("Send a computer-use request first.");
      return;
    }
    setError(undefined);
    setDesktopLoading(true);
    try {
      if (sandboxAvailable) {
        // The auth key in a stream URL can expire — always fetch a fresh
        // one when the user explicitly opens the viewer.
        try {
          const stream = await getSandboxStream(getToken, routeThreadId);
          setStreamUrl(stream.stream_url);
          setDesktopOpen(true);
          return;
        } catch {
          // Sandbox may have died — fall through to rediscovery.
          setSandboxAvailable(false);
        }
      }
      await discoverDesktop(routeThreadId, true);
    } finally {
      setDesktopLoading(false);
    }
  }, [routeThreadId, sandboxAvailable, getToken, discoverDesktop]);
  useEffect(() => {
    openDesktopRef.current = openDesktop;
  });

  return (
    <AssistantRuntimeProvider runtime={runtime} config={auiConfig}>
      <main className="flex h-dvh overflow-hidden bg-background">
        <aside
          className={cn(
            "absolute inset-y-0 left-0 z-30 flex w-72 flex-col border-r bg-sidebar transition-transform md:relative md:translate-x-0",
            !sidebarOpen && "-translate-x-full md:hidden",
          )}
        >
          <div className="flex h-12 items-center gap-2 px-4">
            <div className="flex size-9 items-center justify-center rounded-xl bg-primary text-primary-foreground">
              <Sparkles className="size-4" />
            </div>
            <span className="font-semibold tracking-tight">Atlas</span>
            <button
              onClick={() => setSidebarOpen(false)}
              className="ml-auto rounded-lg p-2 hover:bg-sidebar-accent"
              aria-label="Close sidebar"
            >
              <PanelLeft className="size-4" />
            </button>
          </div>
          <nav className="flex-1 overflow-y-auto px-3" aria-label="Conversations">
            <ThreadList />
          </nav>
          <div className="flex items-center gap-3 border-t p-4">
            <UserButton />
            <div className="min-w-0 flex-1 text-xs text-muted-foreground">
              Signed in securely
            </div>
            <ThemeToggle />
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
          <header className="border-border/50 flex h-12 shrink-0 items-center gap-2 border-b px-4">
            {!sidebarOpen && (
              <button
                onClick={() => setSidebarOpen(true)}
                className="mr-2 rounded-lg p-2 hover:bg-muted"
                aria-label="Open sidebar"
              >
                <PanelLeft className="size-4" />
              </button>
            )}
            <ActiveThreadTitle />
            {sandboxAvailable && (
              <button
                onClick={() => void openDesktop()}
                disabled={desktopLoading}
                className="ml-auto flex items-center gap-2 rounded-lg border px-3 py-2 text-xs font-medium transition-colors hover:bg-muted disabled:opacity-60"
              >
                {desktopLoading ? (
                  <Loader2Icon className="size-3.5 animate-spin" />
                ) : (
                  <MonitorUp className="size-3.5" />
                )}
                View desktop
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

        <VoiceModeOverlay />

        <Sheet
          open={desktopOpen}
          onOpenChange={(open) => {
            setDesktopOpen(open);
            if (!open) setStreamUrl(undefined);
          }}
        >
          <SheetContent
            side="right"
            className="flex w-full flex-col gap-0 p-0 sm:max-w-xl lg:max-w-3xl"
          >
            <SheetHeader className="border-border/60 flex-row items-center justify-between gap-4 border-b px-4 py-3">
              <div className="min-w-0">
                <SheetTitle>Atlas desktop</SheetTitle>
                <SheetDescription className="truncate">
                  Live view of the desktop Atlas is driving for this conversation.
                </SheetDescription>
              </div>
              <div className="flex shrink-0 items-center gap-1 pe-8">
                <TooltipIconButton
                  tooltip="Reload stream"
                  side="bottom"
                  onClick={() => void openDesktop()}
                >
                  <RefreshCwIcon className="size-4" />
                </TooltipIconButton>
                <TooltipIconButton
                  tooltip="Open in new tab"
                  side="bottom"
                  disabled={!streamUrl}
                  onClick={() => {
                    if (streamUrl)
                      window.open(
                        streamUrl,
                        "_blank",
                        "noopener,noreferrer",
                      );
                  }}
                >
                  <ExternalLinkIcon className="size-4" />
                </TooltipIconButton>
              </div>
            </SheetHeader>
            {streamUrl ? (
              <iframe
                src={streamUrl}
                title="Atlas E2B desktop"
                className="min-h-0 w-full flex-1 bg-black"
                allow="clipboard-read; clipboard-write"
              />
            ) : (
              <div className="flex min-h-0 flex-1 items-center justify-center bg-muted/40">
                <Loader2Icon className="text-muted-foreground size-6 animate-spin" />
              </div>
            )}
          </SheetContent>
        </Sheet>
      </main>
    </AssistantRuntimeProvider>
  );
}

/** Current conversation title in the header — falls back to the app name. */
const ActiveThreadTitle: FC = () => {
  const title = useAuiState((s) =>
    s.threads.threadItems.find((item) => item.id === s.threads.mainThreadId)
      ?.title,
  );
  return (
    <h1 className="text-muted-foreground truncate text-sm font-medium">
      {title && title !== "New conversation" ? title : "Atlas"}
    </h1>
  );
};
