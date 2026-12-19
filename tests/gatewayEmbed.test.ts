import { afterEach, describe, expect, it, vi } from "vitest";
import { gatewayEmbed } from "../src/llm/gatewayClient.js";

describe("gatewayEmbed", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    delete process.env.GATEWAY_URL;
    delete process.env.GATEWAY_API_KEY;
  });

  it("posts to /v1/embeddings and returns vectors in index order", async () => {
    process.env.GATEWAY_URL = "http://gateway.test";
    process.env.GATEWAY_API_KEY = "dev-agent-key-not-for-prod";

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: { get: () => null },
      json: async () => ({
        data: [
          { index: 1, embedding: [0.3, 0.4] },
          { index: 0, embedding: [0.1, 0.2] },
        ],
      }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const vectors = await gatewayEmbed(["a", "b"], "fake-embed");
    expect(vectors).toEqual([
      [0.1, 0.2],
      [0.3, 0.4],
    ]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("http://gateway.test/v1/embeddings");
    expect((init.headers as Record<string, string>)["X-API-Key"]).toBe(
      "dev-agent-key-not-for-prod"
    );
  });
});
