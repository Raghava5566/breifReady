import type { AnalyzeResponse } from "./types";

const API_BASE_URL = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/+$/, "");

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export async function analyzeRequest(requestText: string): Promise<AnalyzeResponse> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/analyze`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ request_text: requestText }),
    });
  } catch {
    throw new ApiError(
      `Could not reach the BriefReady backend at ${API_BASE_URL}. Make sure the server is running and CORS allows this origin.`,
      0,
      "network_error",
    );
  }

  let data: Record<string, unknown> | null = null;
  try {
    data = (await response.json()) as Record<string, unknown>;
  } catch {
    data = null;
  }

  if (!response.ok) {
    const message =
      (data && typeof data.error === "string" && data.error) ||
      `Request failed with status ${response.status}.`;
    const code = (data && typeof data.code === "string" && data.code) || "http_error";
    throw new ApiError(message, response.status, code);
  }

  return data as unknown as AnalyzeResponse;
}
