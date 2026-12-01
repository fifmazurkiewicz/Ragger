/** Zakres długości hasła wymagany przez backend (AUTH-02/03), liczony w znakach. */
export const PASSWORD_MIN_LENGTH = 12;
export const PASSWORD_MAX_LENGTH = 256;

/**
 * Backend liczy znaki (code points), nie jednostki UTF-16 — stąd `[...s]`.
 * Pusty string nie jest „za krótki” (pole jeszcze nieruszane).
 */
export function passwordLengthProblem(s: string): "short" | "long" | null {
  const length = [...s].length;
  if (length > PASSWORD_MAX_LENGTH) return "long";
  if (length > 0 && length < PASSWORD_MIN_LENGTH) return "short";
  return null;
}
