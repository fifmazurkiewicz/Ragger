/** Etykiety operatora — kanał głosowy F3 (`docs/api/voice-channel.md`). */

export const ANSWER_DEGRADED_LABELS: Record<string, string> = {
  answer_timeout: "Budżet tury głosowej minął — klient: „nie zdążyłem”",
  answer_unavailable: "LLM niedostępny — komunikat techniczny",
  answer_invalid: "Odpowiedź odrzucona — nie czytać podglądu tokenów",
  drex_skipped: "Drex pominięty",
  gemini_decisions_skipped: "Gemini decisions pominięty",
  rerank_skipped: "Rerank pominięty",
};

export const VOICE_READ_ALOUD_CHANNEL_NOTE =
  "Jak w kanale głosowym (F3): odczyt bez znaczników [n]";

export const VOICE_SPEECH_PREVIEW_LABEL = "Podgląd do mowy (bez [n])";

export function formatAnswerDegradedNote(degraded: string[]): string | null {
  if (degraded.length === 0) return null;
  return degraded.map((key) => ANSWER_DEGRADED_LABELS[key] ?? key).join(" · ");
}
