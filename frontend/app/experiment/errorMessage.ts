/**
 * Turns a failed experiment request into a sentence a person can read.
 * The API client throws "API 500 : {json problem document}". The page used to print
 * that string as is. Only real fields are used: the status, the server's own detail
 * for client errors, and the request id as the reference to quote.
 */
import { NETWORK_FAILURE_MESSAGE } from "../../lib/apiProblem";

export interface ExperimentErrorView {
  message: string;
  reference?: string;
}

export function describeExperimentError(err: unknown): ExperimentErrorView {
  const raw = err instanceof Error ? err.message : typeof err === "string" ? err : "";
  const m = /^API\s+(\d{3})\s*:?\s*([\s\S]*)$/.exec(raw.trim());
  const status = m ? Number(m[1]) : undefined;
  let detail: string | undefined;
  let reference: string | undefined;
  if (m && m[2].trim().startsWith("{")) {
    try {
      const body = JSON.parse(m[2]) as Record<string, unknown>;
      if (typeof body.detail === "string") detail = body.detail;
      if (typeof body.request_id === "string") reference = body.request_id;
    } catch {
      /* body was not JSON, fall through to the status text */
    }
  }
  if (status === undefined) {
    // No answer arrived. A cold API and a dropped connection look identical from here,
    // so the sentence names neither and does not send anyone to check their own network.
    return { message: NETWORK_FAILURE_MESSAGE };
  }
  if (status === 401) return { message: "Your session has ended. Sign in again, then run the experiment." };
  if (status === 403) return { message: detail ?? "Your plan does not include running experiments.", reference };
  if (status === 429) return { message: "Too many requests. Wait a moment, then retry." };
  if (status >= 400 && status < 500) return { message: detail ?? "The server rejected this experiment.", reference };
  return {
    message: "The solver could not finish this experiment and nothing was saved. Retry once. If it fails again, send the reference below to support.",
    reference,
  };
}
