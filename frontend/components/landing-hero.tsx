import Link from "next/link";
import {
  ArrowRight,
  Brain,
  Globe,
  MonitorUp,
  Search,
  Sparkles,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const features = [
  { icon: Globe, label: "Live web research, cited" },
  { icon: MonitorUp, label: "Real computer use" },
  { icon: Brain, label: "Persistent memory" },
] as const;

const sources = ["postgresql.org", "qdrant.tech", "pinecone.io"];

/** Public hero shown at `/` when signed out. Server component — CSS-only motion. */
export function LandingHero() {
  return (
    <div className="relative flex min-h-svh flex-col overflow-x-clip bg-background text-foreground">
      {/* background: dot grid + radial glow */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_1px_1px,var(--border)_1px,transparent_0)] bg-[size:26px_26px] [mask-image:radial-gradient(ellipse_60%_55%_at_50%_38%,black,transparent)]"
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 -top-32 h-[420px] bg-[radial-gradient(ellipse_50%_60%_at_50%_40%,color-mix(in_oklch,var(--primary)_8%,transparent),transparent)]"
      />

      {/* top bar */}
      <header className="relative z-10 mx-auto flex w-full max-w-6xl items-center justify-between px-4 py-4 sm:px-6 sm:py-5">
        <div className="flex items-center gap-2.5">
          <div className="bg-primary text-primary-foreground flex size-8 items-center justify-center rounded-lg shadow-sm">
            <Sparkles className="size-4" />
          </div>
          <span className="text-[15px] font-semibold tracking-tight">Atlas</span>
        </div>
        <nav className="flex items-center gap-2">
          <Link
            href="/sign-in"
            className={cn(buttonVariants({ variant: "ghost" }), "px-3")}
          >
            Sign in
          </Link>
          <Link
            href="/sign-up"
            className={cn(buttonVariants({}), "px-3.5")}
          >
            Get started
          </Link>
        </nav>
      </header>

      {/* hero */}
      <main className="relative z-10 mx-auto flex w-full max-w-6xl flex-1 flex-col items-center px-4 pt-10 pb-16 text-center sm:px-6 sm:pt-16 md:pt-20">
        <Badge
          variant="secondary"
          className="animate-in fade-in slide-in-from-bottom-3 fill-mode-both gap-1.5 px-3 py-1 duration-500"
        >
          <span className="bg-primary inline-block size-1.5 rounded-full" />
          Now with real computer use
        </Badge>

        <h1 className="animate-in fade-in slide-in-from-bottom-4 fill-mode-both mt-6 font-serif text-4xl leading-[1.08] font-normal tracking-tight text-balance delay-100 duration-700 sm:text-6xl lg:text-7xl">
          Hand it a task,
          <br />
          <span className="from-foreground to-muted-foreground/60 bg-gradient-to-b bg-clip-text text-transparent">
            not a question.
          </span>
        </h1>

        <p className="text-muted-foreground animate-in fade-in slide-in-from-bottom-5 fill-mode-both mt-5 max-w-xl text-base leading-relaxed text-pretty delay-200 duration-700 sm:text-lg md:text-xl">
          Atlas searches the live web, reads and cites its sources, drives a
          real desktop, and remembers what matters between sessions — an agent
          that finishes work, not one that just talks about it.
        </p>

        <div className="animate-in fade-in slide-in-from-bottom-6 fill-mode-both mt-8 flex w-full max-w-xs flex-col items-center gap-3 delay-300 duration-700 sm:w-auto sm:max-w-none sm:flex-row">
          <Link
            href="/sign-up"
            className={cn(
              buttonVariants({ size: "lg" }),
              "h-10 w-full justify-center gap-2 px-5 text-sm shadow-sm sm:w-auto"
            )}
          >
            Start using Atlas
            <ArrowRight className="size-4" />
          </Link>
          <Link
            href="/sign-in"
            className={cn(
              buttonVariants({ variant: "outline", size: "lg" }),
              "h-10 w-full justify-center px-5 text-sm sm:w-auto"
            )}
          >
            Sign in
          </Link>
        </div>

        <div className="animate-in fade-in fill-mode-both mt-8 flex max-w-xs flex-wrap items-center justify-center gap-x-6 gap-y-2 delay-500 duration-700 sm:max-w-none">
          {features.map(({ icon: Icon, label }) => (
            <span
              key={label}
              className="text-muted-foreground inline-flex items-center gap-1.5 text-[13px]"
            >
              <Icon className="size-3.5" />
              {label}
            </span>
          ))}
        </div>

        {/* product preview — mirrors the real thread UI */}
        <div className="animate-in fade-in slide-in-from-bottom-8 fill-mode-both relative mt-12 w-full max-w-2xl delay-700 duration-1000 sm:mt-14">
          <div
            aria-hidden
            className="bg-primary/5 absolute -inset-x-3 -top-6 -bottom-10 rounded-[32px] blur-2xl sm:-inset-x-8"
          />
          <div className="border-border/70 bg-background/90 relative rounded-2xl border text-left shadow-2xl backdrop-blur">
            <div className="border-border/60 flex items-center gap-2 border-b px-4 py-2.5">
              <span className="bg-border size-2.5 rounded-full" />
              <span className="bg-border size-2.5 rounded-full" />
              <span className="bg-border size-2.5 rounded-full" />
              <span className="text-muted-foreground ml-2 text-xs font-medium">
                Atlas · research agent
              </span>
              <span className="ml-auto inline-flex items-center gap-1.5 text-[11px] text-emerald-600 dark:text-emerald-400">
                <span className="inline-block size-1.5 animate-pulse rounded-full bg-emerald-500" />
                live
              </span>
            </div>

            <div className="space-y-4 px-4 py-4 sm:px-5 sm:py-5">
              <div className="bg-muted text-foreground ml-auto w-fit max-w-[92%] rounded-2xl rounded-br-md px-3.5 py-2 text-sm sm:max-w-[85%]">
                What&apos;s the best vector database for a production RAG
                pipeline?
              </div>

              <div className="space-y-3">
                <div className="text-muted-foreground inline-flex items-center gap-2 rounded-full border border-emerald-500/25 bg-emerald-500/10 px-3 py-1 text-xs font-medium">
                  <Search className="size-3" />
                  Searched the web · 6 sources
                </div>

                <p className="text-sm leading-relaxed">
                  <strong className="font-semibold">pgvector</strong> wins for
                  most teams — it runs in the Postgres you already operate, with
                  ACID filters and no extra infrastructure. Graduate to{" "}
                  <strong className="font-semibold">Qdrant</strong> or{" "}
                  <strong className="font-semibold">Pinecone</strong> past ~50M
                  vectors or when you need managed sharding.
                </p>

                <div className="flex flex-wrap gap-1.5 pt-1">
                  {sources.map((domain) => (
                    <span
                      key={domain}
                      className="border-border/60 bg-muted/50 text-muted-foreground inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11px]"
                    >
                      <Globe className="size-3" />
                      {domain}
                    </span>
                  ))}
                </div>
              </div>
            </div>

            <div className="border-border/60 flex items-center border-t px-4 py-3">
              <span className="text-muted-foreground/70 text-sm">
                Ask anything…
              </span>
              <ArrowRight className="text-muted-foreground/50 ml-auto size-4" />
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
