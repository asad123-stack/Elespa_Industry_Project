import { describe, expect, it } from "vitest";
import { ApiError, NetworkError, TimeoutError } from "../api/client";
import { getErrorMessage } from "./StatusMessage";

describe("diagnostic error messages", () => {
  it("explains rejected API keys", () => {
    expect(getErrorMessage(new ApiError(403, "Invalid API key"), "fallback"))
      .toContain("Access denied (403)");
  });

  it("explains missing resources and invalid requests", () => {
    expect(getErrorMessage(new ApiError(404, "Chat session not found"), "fallback"))
      .toContain("not found (404)");
    expect(getErrorMessage(new ApiError(422, "Invalid vehicle_id"), "fallback"))
      .toContain("not valid (422)");
  });

  it("distinguishes backend and Ollama timeouts from network failures", () => {
    expect(getErrorMessage(new NetworkError(), "fallback"))
      .toContain("backend could not be reached");
    expect(getErrorMessage(new TimeoutError(), "fallback"))
      .toContain("timed out");
    expect(getErrorMessage(new ApiError(504, "Gateway timeout"), "fallback"))
      .toContain("Ollama service");
    expect(getErrorMessage(new ApiError(500, "Ollama timed out"), "fallback"))
      .toContain("Ollama service");
  });
});
