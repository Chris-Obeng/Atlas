import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export default function NotFound() {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-5 px-6 text-center">
      <span className="font-serif text-6xl">404</span>
      <div className="space-y-1.5">
        <h1 className="font-serif text-xl">This page doesn&apos;t exist</h1>
        <p className="text-muted-foreground text-sm">
          The conversation may have been deleted, or the link is wrong.
        </p>
      </div>
      <Link href="/" className={cn(buttonVariants({ variant: "outline" }), "rounded-full px-5")}>
        Back to Atlas
      </Link>
    </main>
  );
}
