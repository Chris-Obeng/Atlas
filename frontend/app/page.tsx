import { auth } from "@clerk/nextjs/server";

import { AtlasApp } from "@/components/atlas-app";

export default async function Home() {
  await auth.protect();

  return <AtlasApp />;
}
