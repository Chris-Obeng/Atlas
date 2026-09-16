"use client";

import { MoonIcon, SunIcon } from "lucide-react";
import { useTheme } from "next-themes";
import { useSyncExternalStore, type FC } from "react";

import { TooltipIconButton } from "@/components/tooltip-icon-button";

const subscribe = () => () => {};

export const ThemeToggle: FC = () => {
  const { resolvedTheme, setTheme } = useTheme();
  // Hydration-safe "is client" check — next-themes only knows the resolved
  // theme in the browser, so render a stable placeholder on first paint.
  const mounted = useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );

  if (!mounted) {
    return <span className="size-6" aria-hidden />;
  }

  const isDark = resolvedTheme === "dark";
  return (
    <TooltipIconButton
      tooltip={isDark ? "Switch to light mode" : "Switch to dark mode"}
      side="top"
      onClick={() => setTheme(isDark ? "light" : "dark")}
      aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}
    >
      {isDark ? <SunIcon className="size-4" /> : <MoonIcon className="size-4" />}
    </TooltipIconButton>
  );
};
