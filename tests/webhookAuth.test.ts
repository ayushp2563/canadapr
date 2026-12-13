import { createHash } from "crypto";
import { describe, expect, it } from "vitest";
import { apiKeyMatches } from "../src/api/middleware/apiKey.js";

describe("apiKeyMatches", () => {
  const secret = "test-webhook-secret";

  it("accepts the correct plaintext secret via hashed compare", () => {
    expect(apiKeyMatches(secret, secret)).toBe(true);
  });

  it("rejects a wrong secret", () => {
    expect(apiKeyMatches("nope", secret)).toBe(false);
  });

  it("rejects an empty provided key", () => {
    expect(apiKeyMatches("", secret)).toBe(false);
  });

  it("accepts when a sha256 hex hash is supplied", () => {
    const hex = createHash("sha256").update(secret, "utf8").digest("hex");
    expect(apiKeyMatches(secret, "", hex)).toBe(true);
    expect(apiKeyMatches("wrong", "", hex)).toBe(false);
  });
});
