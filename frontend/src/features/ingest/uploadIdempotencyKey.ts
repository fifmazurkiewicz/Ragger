/** API-03: jeden klucz idempotencji na paczkę `POST /v1/documents` (R5; R0 go ignoruje). */
export function newUploadIdempotencyKey(): string {
  return crypto.randomUUID();
}
