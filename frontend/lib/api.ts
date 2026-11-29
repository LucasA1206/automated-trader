import { AuthFetchFn } from '@/lib/types';

export class ApiRequestError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiRequestError';
    this.status = status;
  }
}

/**
 * Typed JSON API helper wrapping authFetch with consistent error extraction.
 */
export async function apiRequest<T>(
  authFetch: AuthFetchFn,
  url: string,
  init: RequestInit = {},
): Promise<T> {
  const res = await authFetch(url, init);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (typeof errBody?.detail === 'string' && errBody.detail) {
        detail = errBody.detail;
      }
    } catch {
      // Ignore non-JSON error bodies
    }
    throw new ApiRequestError(detail, res.status);
  }
  return (await res.json()) as T;
}
