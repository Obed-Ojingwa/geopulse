import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiConnectionError, apiFetch } from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("apiFetch", () => {
  it("sends the dashboard bearer token and decodes JSON", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "ok" }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiFetch<{ status: string }>("/health", "test-token")).resolves.toEqual({ status: "ok" });
    expect(fetchMock.mock.calls[0][1].headers.get("Authorization")).toBe("Bearer test-token");
  });

  it("preserves the backend error message and status", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { code: "rate_limited", message: "Try again soon." } }), { status: 429 })),
    );

    await expect(apiFetch("/keys", "test-token")).rejects.toMatchObject({
      message: "Try again soon.",
      status: 429,
    });
  });

  it("explains browser network failures without exposing the browser error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("NetworkError when attempting to fetch resource.")));

    await expect(apiFetch("/me", "test-token")).rejects.toMatchObject({
      name: ApiConnectionError.name,
      message: expect.stringContaining("Render's ALLOWED_ORIGINS"),
    });
  });
});
