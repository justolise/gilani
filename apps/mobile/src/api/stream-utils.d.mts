export interface ParsedSseLine {
  done: boolean;
  event?: unknown;
}

export interface ParsedApiError {
  message: string;
  code?: string;
  retryAfter?: number;
  requestId?: string;
}

export function parseSseLine(rawLine: string): ParsedSseLine | null;
export function parseApiErrorBody(
  raw: string,
  status: number,
  retryAfterHeader?: string | null,
): ParsedApiError;

export function getIncompleteStreamError(receivedDoneFrame: boolean): string | null;
