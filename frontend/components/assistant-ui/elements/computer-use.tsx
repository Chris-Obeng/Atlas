"use client";

import { ExternalLinkIcon, MonitorIcon, MousePointer2Icon } from "lucide-react";
import type { ComponentProps, ReactNode } from "react";
import { cn } from "@/lib/utils";
import { field, mono } from "./surfaces";

export type ComputerStep = {
  id: string;
  action: string;
  target: string;
  /** Position as a percentage of the frame, 0–100. Undefined for non-pointer actions. */
  x?: number;
  y?: number;
};

const TRAIL_LENGTH = 3;

export function ComputerUse({
  url,
  steps,
  activeIndex,
  busy = false,
  onOpenLive,
  className,
  children,
  ...props
}: Omit<ComponentProps<"div">, "children" | "steps" | "url" | "busy"> & {
  url: string;
  steps: readonly ComputerStep[];
  activeIndex: number;
  /** Whether the agent is still driving the desktop right now. */
  busy?: boolean;
  /** Opens the live desktop viewer (wired by the app shell). */
  onOpenLive?: (() => void) | undefined;
  children: ReactNode;
}) {
  const clamped = Math.min(Math.max(activeIndex, 0), Math.max(steps.length - 1, 0));
  const active = steps[clamped];
  const trailStart = Math.max(0, clamped - (TRAIL_LENGTH - 1));
  const trail = steps.slice(trailStart, clamped + 1);

  return (
    <div
      data-slot="computer-use"
      className={cn(
        "w-full max-w-2xl overflow-hidden rounded-2xl border border-border/60 bg-background dark:bg-popover",
        className,
      )}
      {...props}
    >
      {/* browser chrome */}
      <div className="flex items-center gap-2 border-b border-border/60 px-3.5 py-2.5">
        <span className="flex gap-1.5" aria-hidden>
          <span className="size-2.5 rounded-full bg-foreground/15" />
          <span className="size-2.5 rounded-full bg-foreground/15" />
          <span className="size-2.5 rounded-full bg-foreground/15" />
        </span>
        <span
          className={cn(
            field,
            "text-foreground/50 mx-1 flex min-w-0 flex-1 items-center gap-1.5 rounded-full px-3 py-1 text-xs",
          )}
        >
          <MonitorIcon className="size-3 shrink-0" />
          <span className="truncate">{url}</span>
          {busy && (
            <span className="ms-auto inline-flex items-center gap-1 text-[10px] font-medium text-emerald-600 dark:text-emerald-400">
              <span className="size-1.5 animate-pulse rounded-full bg-emerald-500" />
              live
            </span>
          )}
        </span>
        {onOpenLive && (
          <button
            type="button"
            onClick={onOpenLive}
            className="text-foreground/50 hover:text-foreground/90 inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-1 text-xs transition-colors hover:bg-foreground/[0.06]"
          >
            <ExternalLinkIcon className="size-3" />
            Open
          </button>
        )}
      </div>

      {/* screen */}
      <div className="relative aspect-[16/10] w-full overflow-hidden bg-[#1a1a1a]">
        {children}
        {/* cursor trail — last few steps fade toward the active marker */}
        {trail.map((step, i) => {
          if (step.x === undefined || step.y === undefined) return null;
          const isActive = trailStart + i === clamped;
          return (
            <MousePointer2Icon
              key={step.id}
              aria-hidden
              className={cn(
                "pointer-events-none absolute size-4 -translate-x-0.5 -translate-y-0.5 transition-[left,top,opacity] duration-500",
                isActive
                  ? "fill-blue-500 text-blue-500 opacity-100 drop-shadow"
                  : "fill-blue-400 text-blue-400",
              )}
              style={{
                left: `${step.x}%`,
                top: `${step.y}%`,
                opacity: isActive ? 1 : 0.18 * (i + 1),
              }}
            />
          );
        })}
      </div>

      {/* footer — what the agent is doing right now */}
      {active && (
        <div className="flex items-center gap-2 border-t border-border/60 px-3.5 py-2">
          <span
            className={cn(
              "text-foreground/80 min-w-0 flex-1 truncate text-xs",
              busy && "shimmer motion-reduce:animate-none",
            )}
          >
            <span className="font-medium capitalize">{active.action}</span>
            {active.target && (
              <span className="text-foreground/45"> · {active.target}</span>
            )}
          </span>
          <span className={cn(mono, "text-foreground/35 shrink-0 tabular-nums")}>
            {clamped + 1}/{steps.length}
          </span>
        </div>
      )}
    </div>
  );
}
