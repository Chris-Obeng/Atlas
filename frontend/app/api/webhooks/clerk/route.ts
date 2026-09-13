import { verifyWebhook } from "@clerk/nextjs/webhooks";
import type { NextRequest } from "next/server";

export async function POST(request: NextRequest) {
  let event;

  try {
    event = await verifyWebhook(request);
  } catch {
    return new Response("Webhook verification failed.", { status: 400 });
  }

  switch (event.type) {
    case "user.created":
    case "user.updated":
    case "user.deleted":
      // Atlas derives identity from verified session tokens and has no user table.
      break;
    default:
      break;
  }

  return new Response("OK", { status: 200 });
}
