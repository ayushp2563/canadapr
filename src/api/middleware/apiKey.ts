import { createHash, timingSafeEqual } from "crypto";

/**
 * Constant-time API key check.
 * Prefer expectedHashHex (sha256 hex) when set; otherwise hash expectedPlain
 * and the presented key, then compare digests (always 32 bytes).
 */
export function apiKeyMatches(
  provided: string,
  expectedPlainOrEmpty: string,
  expectedHashHex?: string
): boolean {
  if (!provided) return false;

  const providedDigest = createHash("sha256").update(provided, "utf8").digest();

  if (expectedHashHex && expectedHashHex.length === 64) {
    try {
      const expected = Buffer.from(expectedHashHex, "hex");
      if (expected.length !== providedDigest.length) return false;
      return timingSafeEqual(providedDigest, expected);
    } catch {
      return false;
    }
  }

  if (!expectedPlainOrEmpty) return false;
  const expectedDigest = createHash("sha256")
    .update(expectedPlainOrEmpty, "utf8")
    .digest();
  return timingSafeEqual(providedDigest, expectedDigest);
}
