import { verifyWebhook } from "@clerk/nextjs/webhooks";
import type { NextRequest } from "next/server";

const backendUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const SYNCED_EVENTS = new Set([
  "user.created",
  "user.updated",
  "user.deleted",
]);

export async function POST(request: NextRequest) {
  let event;

  try {
    event = await verifyWebhook(request);
  } catch {
    return new Response("Webhook verification failed.", { status: 400 });
  }

  if (SYNCED_EVENTS.has(event.type)) {
    const secret = process.env.INTERNAL_API_SECRET;
    if (!secret) {
      // Fail closed: without the shared secret we must not sync silently.
      console.error("INTERNAL_API_SECRET is not configured.");
      return new Response("User sync is not configured.", { status: 503 });
    }

    let response: Response;
    try {
      response = await fetch(`${backendUrl}/v1/users/sync`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Atlas-Internal-Secret": secret,
        },
        body: JSON.stringify({ type: event.type, data: event.data }),
      });
    } catch {
      // Non-2xx (including 5xx) lets Svix retry the delivery.
      return new Response("User sync backend unreachable.", { status: 502 });
    }

    if (!response.ok) {
      return new Response("User sync failed.", { status: response.status });
    }
  }

  return new Response("OK", { status: 200 });
}

