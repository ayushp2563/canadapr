import { afterEach, describe, expect, it, vi } from "vitest";
import {
  gatewayComplete,
  gatewayEnabled,
} from "../src/llm/gatewayClient.js";

describe("gatewayEnabled", () => {
  afterEach(() => {
    delete process.env.USE_GATEWAY;
  });

  it("is false by default", () => {
    delete process.env.USE_GATEWAY;
    expect(gatewayEnabled()).toBe(false);
  });

  it("is true only when USE_GATEWAY=true", () => {
    process.env.USE_GATEWAY = "true";
    expect(gatewayEnabled()).toBe(true);
  });
});

describe("gatewayComplete", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    delete process.env.GATEWAY_URL;
    delete process.env.GATEWAY_API_KEY;
  });

  it("posts to /v1/chat with the app API key and returns content", async () => {
    process.env.GATEWAY_URL = "http://gateway.test";
    process.env.GATEWAY_API_KEY = "dev-agent-key-not-for-prod";

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: { get: (name: string) => (name === "x-fallback-used" ? "false" : null) },
      json: async () => ({
        model: "fake-model",
        choices: [{ message: { role: "assistant", content: "hello from gateway" } }],
      }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const result = await gatewayComplete(
      [{ role: "user", content: "hi" }],
      { model: "fake-model" }
    );

    expect(result.content).toBe("hello from gateway");
    expect(result.fallbackUsed).toBe(false);
    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://gateway.test/v1/chat");
    expect((init.headers as Record<string, string>)["X-API-Key"]).toBe(
      "dev-agent-key-not-for-prod"
    );
  });

  it("throws when the gateway returns a non-OK status", async () => {
    process.env.GATEWAY_URL = "http://gateway.test";
    process.env.GATEWAY_API_KEY = "dev-agent-key-not-for-prod";
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 502,
        headers: { get: () => null },
        json: async () => ({ error: { message: "upstream down" } }),
      })
    );

    await expect(
      gatewayComplete([{ role: "user", content: "hi" }], { model: "fake-model" })
    ).rejects.toThrow(/502/);
  });
});
