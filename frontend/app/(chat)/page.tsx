import { auth } from "@clerk/nextjs/server";

import { LandingHero } from "@/components/landing-hero";
import { Thread } from "@/components/thread.aui";

export default async function Home() {
  const { userId } = await auth();
  if (!userId) return <LandingHero />;
  return <Thread />;
}
