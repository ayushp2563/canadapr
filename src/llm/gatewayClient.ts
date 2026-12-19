/**
 * HTTP client for the Python LLM gateway.
 * Reads process.env directly so unit tests do not load env.ts (which exits).
 */

export interface GatewayMessage {
  role: "system" | "user" | "assistant";
  content: string;
}

export interface GatewayCompleteOptions {
  model: string;
  temperature?: number;
  max_tokens?: number;
  response_format?: { type: string };
}

export interface GatewayCompleteResult {
  content: string;
  model: string;
  fallbackUsed: boolean;
}

export function gatewayEnabled(): boolean {
  return process.env["USE_GATEWAY"] === "true";
}

function gatewayBaseUrl(): string {
  return (process.env["GATEWAY_URL"] ?? "http://localhost:8080").replace(/\/$/, "");
}

function gatewayApiKey(): string {
  const key = process.env["GATEWAY_API_KEY"];
  if (!key) {
    throw new Error("GATEWAY_API_KEY is required when USE_GATEWAY=true");
  }
  return key;
}

export async function gatewayEmbed(
  texts: string[],
  model: string
): Promise<number[][]> {
  if (texts.length === 0) return [];

  const response = await fetch(`${gatewayBaseUrl()}/v1/embeddings`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": gatewayApiKey(),
    },
    body: JSON.stringify({ model, input: texts }),
  });

  const payload = (await response.json()) as {
    data?: { index?: number; embedding?: number[] }[];
    error?: { message?: string };
  };

  if (!response.ok) {
    const detail = payload.error?.message ?? "gateway embeddings failed";
    throw new Error(`Gateway error ${response.status}: ${detail}`);
  }

  const rows = [...(payload.data ?? [])].sort(
    (a, b) => (a.index ?? 0) - (b.index ?? 0)
  );
  return rows.map((row) => {
    if (!row.embedding) {
      throw new Error("Gateway returned an embedding row without a vector");
    }
    return row.embedding;
  });
}

export async function gatewayComplete(
  messages: GatewayMessage[],
  options: GatewayCompleteOptions
): Promise<GatewayCompleteResult> {
  const response = await fetch(`${gatewayBaseUrl()}/v1/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": gatewayApiKey(),
    },
    body: JSON.stringify({
      model: options.model,
      messages,
      temperature: options.temperature,
      max_tokens: options.max_tokens,
      response_format: options.response_format,
    }),
  });

  const payload = (await response.json()) as {
    model?: string;
    choices?: { message?: { content?: string } }[];
    error?: { message?: string };
  };

  if (!response.ok) {
    const detail = payload.error?.message ?? "gateway request failed";
    throw new Error(`Gateway error ${response.status}: ${detail}`);
  }

  const content = payload.choices?.[0]?.message?.content;
  if (!content) {
    throw new Error("Gateway returned an empty completion");
  }

  return {
    content,
    model: payload.model ?? options.model,
    fallbackUsed: response.headers.get("x-fallback-used") === "true",
  };
}
