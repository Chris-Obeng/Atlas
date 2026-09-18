export type SseEvent = {
  event: string;
  data: unknown;
};

function parseBlock(block: string): SseEvent | null {
  let event = "message";
  const data: string[] = [];

  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
  }

  if (data.length === 0) return null;
  const value = data.join("\n");
  try {
    return { event, data: JSON.parse(value) };
  } catch {
    return { event, data: value };
  }
}

export async function* parseSse(
  response: Response,
  signal: AbortSignal,
): AsyncGenerator<SseEvent> {
  if (!response.body) throw new Error("Backend returned an empty stream.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      if (signal.aborted) throw new DOMException("Aborted", "AbortError");
      const { done, value } = await reader.read();
      buffer += decoder.decode(value, { stream: !done }).replace(/\r\n/g, "\n");

      let boundary = buffer.indexOf("\n\n");
      while (boundary >= 0) {
        const parsed = parseBlock(buffer.slice(0, boundary));
        buffer = buffer.slice(boundary + 2);
        if (parsed) yield parsed;
        boundary = buffer.indexOf("\n\n");
      }

      if (done) {
        const parsed = parseBlock(buffer.trim());
        if (parsed) yield parsed;
        break;
      }
    }
  } finally {
    // The run can end before the server closes the body — cancel so the
    // connection doesn't linger until GC.
    reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
