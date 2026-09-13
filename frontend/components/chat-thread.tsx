"use client";

import {
  ActionBarPrimitive,
  ComposerPrimitive,
  MessagePrimitive,
  ThreadPrimitive,
  useAuiState,
} from "@assistant-ui/react";
import {
  ArrowDown,
  Bot,
  Copy,
  Globe2,
  RotateCcw,
  SendHorizontal,
  Square,
} from "lucide-react";

import { MarkdownText } from "@/components/markdown-text";
import { cn } from "@/lib/utils";

function Message() {
  const role = useAuiState((state) => state.message.role);
  return (
    <MessagePrimitive.Root
      className={cn(
        "mx-auto flex w-full max-w-3xl gap-3 px-4 py-5",
        role === "user" && "justify-end",
      )}
    >
      {role === "assistant" && (
        <div className="mt-1 flex size-8 shrink-0 items-center justify-center rounded-xl bg-foreground text-background">
          <Bot className="size-4" />
        </div>
      )}
      <div
        className={cn(
          "min-w-0 max-w-[85%] text-[15px] leading-7",
          role === "user"
            ? "rounded-2xl rounded-br-sm bg-foreground px-4 py-2.5 text-background"
            : "flex-1",
        )}
      >
        <MessagePrimitive.Parts
          components={{
            Text: role === "assistant" ? MarkdownText : undefined,
          }}
        />
        {role === "assistant" && (
          <ActionBarPrimitive.Root className="mt-2 flex gap-1 text-muted-foreground">
            <ActionBarPrimitive.Copy className="rounded-md p-1.5 hover:bg-muted" aria-label="Copy message">
              <Copy className="size-3.5" />
            </ActionBarPrimitive.Copy>
            <ActionBarPrimitive.Reload className="rounded-md p-1.5 hover:bg-muted" aria-label="Regenerate response">
              <RotateCcw className="size-3.5" />
            </ActionBarPrimitive.Reload>
          </ActionBarPrimitive.Root>
        )}
      </div>
    </MessagePrimitive.Root>
  );
}

function EmptyState() {
  return (
    <ThreadPrimitive.Empty>
      <div className="mx-auto flex min-h-[55vh] max-w-xl flex-col items-center justify-center px-6 text-center">
        <div className="mb-5 flex size-14 items-center justify-center rounded-2xl border bg-card shadow-sm">
          <Globe2 className="size-6" />
        </div>
        <h2 className="text-2xl font-semibold tracking-tight">What can Atlas do for you?</h2>
        <p className="mt-2 text-sm leading-6 text-muted-foreground">
          Research the web, reason through complex tasks, and use a secure cloud desktop when needed.
        </p>
        <div className="mt-7 grid w-full gap-2 sm:grid-cols-2">
          {["Research a topic and cite sources", "Plan a multi-step project", "Compare current products", "Open a website and inspect it"].map((prompt) => (
            <ThreadPrimitive.Suggestion
              key={prompt}
              prompt={prompt}
              method="replace"
              autoSend
              className="rounded-xl border bg-card px-4 py-3 text-left text-sm transition hover:bg-muted"
            >
              {prompt}
            </ThreadPrimitive.Suggestion>
          ))}
        </div>
      </div>
    </ThreadPrimitive.Empty>
  );
}

export function ChatThread() {
  return (
    <ThreadPrimitive.Root className="relative flex min-h-0 flex-1 flex-col bg-background">
      <ThreadPrimitive.Viewport className="flex-1 overflow-y-auto pb-4">
        <EmptyState />
        <ThreadPrimitive.Messages components={{ Message }} />
        <ThreadPrimitive.ViewportFooter className="sticky bottom-0 mx-auto w-full max-w-3xl px-4 pb-4">
          <ThreadPrimitive.ScrollToBottom className="mx-auto mb-2 flex size-9 items-center justify-center rounded-full border bg-background shadow-sm data-[hidden]:invisible">
            <ArrowDown className="size-4" />
          </ThreadPrimitive.ScrollToBottom>
          <ComposerPrimitive.Root className="relative flex items-end rounded-2xl border bg-card p-2 shadow-lg shadow-black/5 focus-within:ring-2 focus-within:ring-ring/20">
            <ComposerPrimitive.Input
              autoFocus
              placeholder="Message Atlas..."
              className="max-h-40 min-h-11 flex-1 resize-none bg-transparent px-3 py-2.5 text-[15px] outline-none placeholder:text-muted-foreground"
            />
            <ComposerPrimitive.Send className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-foreground text-background disabled:opacity-30" aria-label="Send message">
              <SendHorizontal className="size-4" />
            </ComposerPrimitive.Send>
            <ComposerPrimitive.Cancel className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-foreground text-background" aria-label="Stop response">
              <Square className="size-3.5 fill-current" />
            </ComposerPrimitive.Cancel>
          </ComposerPrimitive.Root>
          <p className="mt-2 text-center text-[11px] text-muted-foreground">Atlas may make mistakes. Verify important results.</p>
        </ThreadPrimitive.ViewportFooter>
      </ThreadPrimitive.Viewport>
    </ThreadPrimitive.Root>
  );
}
