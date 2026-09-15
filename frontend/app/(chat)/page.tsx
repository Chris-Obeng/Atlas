import { auth } from "@clerk/nextjs/server";

import { Thread } from "@/components/thread.aui";

export default async function Home() {
  await auth.protect();
  return <Thread />;
}
