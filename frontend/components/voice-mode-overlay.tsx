"use client";

import { useEffect } from "react";
import {
  AuiIf,
  useVoiceControls,
  useVoiceState,
} from "@assistant-ui/react";

import { VoiceConversation } from "@/components/assistant-ui/elements/voice-conversation.aui";

/**
 * Full voice-mode surface: covers the app while a realtime call is live.
 * Voice turns land in the thread behind it, so ending the call reveals the
 * transcript in place. Esc hangs up.
 */
export function VoiceModeOverlay() {
  const { disconnect } = useVoiceControls();
  const voice = useVoiceState();
  const active = voice !== undefined && voice.status.type !== "ended";

  useEffect(() => {
    if (!active) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") disconnect();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [active, disconnect]);

  return (
    <AuiIf
      condition={(s) =>
        s.thread.voice != null && s.thread.voice.status.type !== "ended"
      }
    >
      <div
        role="dialog"
        aria-label="Voice mode"
        className="animate-in fade-in fixed inset-0 z-50 flex flex-col items-center justify-center gap-8 bg-background/95 backdrop-blur-md duration-300"
      >
        <VoiceConversation className="scale-110 sm:scale-125" />
        <p className="text-muted-foreground/50 text-xs">
          Speak naturally — Atlas can search the web and use a desktop. Press
          Esc to end.
        </p>
      </div>
    </AuiIf>
  );
}
