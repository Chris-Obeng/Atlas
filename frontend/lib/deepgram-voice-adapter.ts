"use client";

import { AgentMicrophone, AgentPlayer, AgentSession } from "@deepgram/agents";
import {
  createVoiceSession,
  type RealtimeVoiceAdapter,
  type VoiceSessionControls,
  type VoiceSessionHelpers,
} from "@assistant-ui/react";

import { fetchVoiceSession } from "@/lib/api";

type GetToken = () => Promise<string | null>;

export type DeepgramVoiceAdapterOptions = {
  getToken: GetToken;
  /**
   * Resolve the remote thread the call belongs to — the live remoteId, or a
   * freshly initialized thread when the user starts a call on a blank chat.
   */
  resolveThread: () => Promise<string>;
  /** Surface non-fatal voice problems (agent errors, dropped turns). */
  onError?: (message: string) => void;
};

/**
 * Deepgram Voice Agent (speech-to-speech) settings.
 *
 * - listen: Flux (`flux-general-en`, v2) — Deepgram's conversational STT with
 *   built-in end-of-turn detection. Eager EOT is deliberately left off: a
 *   speculative think call cancelled mid-turn would leave a phantom user
 *   message in the agent's checkpoint.
 * - think: `open_ai` provider pointed at our backend's OpenAI-compatible
 *   endpoint, so the Atlas deep agent (tools, memory, computer use) stays
 *   the brain — Deepgram only orchestrates audio + turn-taking.
 * - speak: Flux TTS (`flux-alexis-en`, v2) — streaming-first, cross-turn
 *   voice consistency. Fallback voices: `flux-sienna-en`, `flux-hannah-en`,
 *   or Aura-2 `aura-2-thalia-en` on `version: "v1"`.
 */
const LISTEN_MODEL = "flux-general-en";
const SPEAK_MODEL = "flux-alexis-en";
const GREETING = "Hey, I'm Atlas. What are we working on?";

export class DeepgramVoiceAdapter implements RealtimeVoiceAdapter {
  private controls: VoiceSessionControls | null = null;
  private sessionThreadId: string | null = null;

  constructor(private readonly options: DeepgramVoiceAdapterOptions) {}

  connect(options: {
    abortSignal?: AbortSignal;
  }): RealtimeVoiceAdapter.Session {
    return createVoiceSession(options, async (helpers) => {
      const controls = await this.startSession(helpers);
      this.controls = controls;
      return controls;
    });
  }

  /** Kill the live session from outside (thread switch, sign-out). */
  disconnect() {
    this.controls?.disconnect();
  }

  /**
   * End the call only when it belongs to a different thread than `threadId`.
   * Navigation mid-call must not leave an invisible live mic, but switching
   * TO the call's own thread (e.g. right after initializing it) must keep it.
   */
  disconnectIfNot(threadId: string | undefined) {
    if (this.sessionThreadId && this.sessionThreadId !== threadId) {
      this.disconnect();
    }
  }

  private async startSession(
    helpers: VoiceSessionHelpers,
  ): Promise<VoiceSessionControls> {
    const threadId = await this.options.resolveThread();
    this.sessionThreadId = threadId;
    const creds = await fetchVoiceSession(this.options.getToken, threadId);

    const player = new AgentPlayer({ sampleRate: 24_000 });
    let disposed = false;

    const session = new AgentSession({
      // Temp tokens live ~300s — re-mint on every (re)connect rather than
      // replaying the one issued at call start.
      auth: {
        tokenFactory: () =>
          fetchVoiceSession(this.options.getToken, threadId).then(
            (fresh) => fresh.deepgram_token,
          ),
      },
      agent: {
        listen: {
          provider: {
            type: "deepgram",
            version: "v2",
            model: LISTEN_MODEL,
          },
        },
        think: {
          provider: { type: "open_ai", model: "atlas", temperature: 0.7 },
          endpoint: {
            url: creds.think_url,
            headers: { authorization: `Bearer ${creds.voice_token}` },
          },
          // Sent to our endpoint as the system message; the real voice
          // prompt lives in the backend's VOICE_SYSTEM_PROMPT.
          prompt: "You are Atlas. Answer briefly, in plain spoken sentences.",
        },
        speak: {
          provider: {
            type: "deepgram",
            version: "v2",
            model: SPEAK_MODEL,
          },
        },
        greeting: GREETING,
      },
      audio: {
        input: { encoding: "linear16", sampleRate: 16_000 },
        output: { encoding: "linear16", sampleRate: 24_000 },
      },
    });

    session.on("audio", (chunk) => player.queue(chunk));

    session.on("conversation-text", (msg) => {
      helpers.emitTranscript({
        role: msg.role === "assistant" ? "assistant" : "user",
        text: msg.content ?? "",
        isFinal: true,
      });
    });

    session.on("user-started-speaking", () => {
      // Barge-in: drop queued agent audio the moment the user talks over it.
      player.interrupt();
      helpers.emitMode("listening");
    });

    session.on("agent-started-speaking", () => {
      helpers.emitMode("speaking");
    });

    session.on("agent-audio-done", () => {
      // The server is done sending, but queued audio may still be playing —
      // hold "speaking" until the playback buffer actually drains.
      const drainMs = Math.ceil(player.getRemainingPlaybackTime() * 1000);
      window.setTimeout(() => {
        if (!disposed) helpers.emitMode("listening");
      }, drainMs);
    });

    session.on("settings-applied", () => {
      helpers.setStatus({ type: "running" });
    });

    session.on("disconnected", () => {
      helpers.end("finished");
    });

    session.on("sdk-error", (err) => {
      helpers.end("error", err);
    });

    session.on("error", (msg) => {
      // Turn-level agent errors (e.g. FAILED_TO_THINK) are non-fatal — the
      // call stays up, the user hears silence once and can just retry.
      const description =
        typeof msg === "object" && msg !== null && "description" in msg
          ? String((msg as { description: unknown }).description)
          : "Voice agent error.";
      this.options.onError?.(description);
    });

    const mic = new AgentMicrophone((data) => session.sendAudio(data), {
      sampleRate: 16_000,
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    });
    mic.on("error", (err) => helpers.end("error", err));

    let raf = 0;
    const pumpVolume = () => {
      helpers.emitVolume(mic.getInputVolume());
      raf = requestAnimationFrame(pumpVolume);
    };

    await session.connect();
    await mic.start();
    raf = requestAnimationFrame(pumpVolume);

    return {
      disconnect: () => {
        if (disposed) return;
        disposed = true;
        this.controls = null;
        this.sessionThreadId = null;
        cancelAnimationFrame(raf);
        mic.stop();
        session.disconnect();
        player.dispose();
      },
      mute: () => mic.mute(),
      unmute: () => mic.unmute(),
    };
  }
}
