export type Source = {
  title: string;
  url: string;
  snippet: string;
};

export type BuildInfo = {
  sha: string;
  build_time: string;
};

const BACKEND_URL =
  process.env.NEXT_PUBLIC_BACKEND_URL ?? "http://127.0.0.1:8000";

export async function getVersion(): Promise<BuildInfo> {
  const res = await fetch(`${BACKEND_URL}/api/version`);
  if (!res.ok) throw new Error("Failed to fetch version");
  return res.json();
}

export async function streamAgent(
  question: string,
  onToken: (t: string) => void,
  onSources: (s: Source[]) => void,
) {
  const res = await fetch(`${BACKEND_URL}/api/ask-stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ question }),
  });

  if (!res.body) {
    throw new Error("Streaming not supported");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();

  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();

    if (done) break;

    buffer += decoder.decode(value, { stream: true });

    const events = buffer.split("\n\n");

    buffer = events.pop() || "";

    for (const event of events) {
      let eventType = "";
      let data = "";

      const lines = event.split("\n");

      for (const line of lines) {
        if (line.startsWith("event:")) {
          eventType = line.replace("event:", "").trim();
        }

        if (line.startsWith("data:")) {
          // Strip only the "data:" prefix and one optional protocol space.
          // Do NOT .trim() — tokens often start with a space that separates words.
          data += line.replace(/^data: ?/, "");
        }
      }

      if (eventType === "token") {
        onToken(data);
      }

      if (eventType === "sources") {
        try {
          onSources(JSON.parse(data));
        } catch (err) {
          console.error("Invalid sources JSON", err);
        }
      }
    }
  }
}
