export const ANSWER_STREAM_TOKENS_PREF_KEY = "ragger.answerStreamTokens";

export function readAnswerStreamTokensPref(): boolean {
  try {
    return localStorage.getItem(ANSWER_STREAM_TOKENS_PREF_KEY) === "1";
  } catch {
    return false;
  }
}

export function saveAnswerStreamTokensPref(enabled: boolean): void {
  try {
    if (enabled) localStorage.setItem(ANSWER_STREAM_TOKENS_PREF_KEY, "1");
    else localStorage.removeItem(ANSWER_STREAM_TOKENS_PREF_KEY);
  } catch {
    /* private mode / quota */
  }
}
