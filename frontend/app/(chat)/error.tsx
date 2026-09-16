"use client";

import { useEffect } from "react";

import { Button } from "@/components/ui/button";

export default function ChatError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // Surface to the console for diagnostics; the user sees a calm banner.
    console.error("Chat route error:", error);
  }, [error]);

  return (
    <div className="flex h-full flex-col items-center justify-center gap-4 px-6 text-center">
      <div className="space-y-1.5">
        <h2 className="font-serif text-xl">Something went wrong</h2>
        <p className="text-muted-foreground max-w-sm text-sm">
          The conversation hit an unexpected error. Your threads are safe —
          try again.
        </p>
      </div>
      <Button onClick={reset} variant="outline" className="rounded-full px-5">
        Try again
      </Button>
    </div>
  );
}
