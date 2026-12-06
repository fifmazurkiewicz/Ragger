import { useCallback, useEffect, useId, useState } from "react";
import type { AnswerSource, Fragment } from "../../api/types";
import {
  answerTextForSpeech,
  answerTextHasCitationMarkers,
  buildAnswerSourceLocators,
  formatAnswerSourceLocator,
} from "./answerSourceLocators";
import {
  VOICE_READ_ALOUD_CHANNEL_NOTE,
  VOICE_SPEECH_PREVIEW_LABEL,
} from "./answerVoiceLabels";

/** FAZA 3 (thin): skrót cytatu/locator pod odpowiedź + odczyt Web Speech — bez ElevenLabs. */
export function AnswerReadAloudPanel({
  text,
  sources,
  fragments,
  onLocatorClick,
  disabled = false,
}: {
  text: string;
  sources: AnswerSource[];
  fragments: Fragment[];
  onLocatorClick?: (citation: number) => void;
  disabled?: boolean;
}) {
  const headingId = useId();
  const [speaking, setSpeaking] = useState(false);
  const [speechUnsupported, setSpeechUnsupported] = useState(false);

  const locators = buildAnswerSourceLocators(sources, fragments);
  const speechText = answerTextForSpeech(text);
  const showSpeechPreview =
    speechText.length > 0 && answerTextHasCitationMarkers(text);

  const stopSpeaking = useCallback(() => {
    if (typeof window !== "undefined" && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
  }, []);

  useEffect(() => () => stopSpeaking(), [stopSpeaking]);

  const onReadClick = () => {
    if (speaking) {
      stopSpeaking();
      return;
    }
    if (!speechText) return;
    if (typeof window === "undefined" || !window.speechSynthesis) {
      setSpeechUnsupported(true);
      return;
    }
    setSpeechUnsupported(false);
    const utterance = new SpeechSynthesisUtterance(speechText);
    utterance.lang = "pl-PL";
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
    setSpeaking(true);
  };

  if (!speechText && locators.length === 0) return null;

  return (
    <section
      className="mt-3 border-t border-slate-100 pt-3"
      aria-labelledby={headingId}
    >
      <div className="flex flex-wrap items-center gap-2">
        <h4 id={headingId} className="sr-only">
          Odczyt odpowiedzi i źródeł
        </h4>
        <button
          type="button"
          className="min-h-11 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-900 hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600 disabled:opacity-50"
          onClick={onReadClick}
          disabled={disabled || !speechText}
          aria-pressed={speaking}
        >
          {speaking ? "Zatrzymaj odczyt" : "Odczytaj odpowiedź"}
        </button>
        <span className="text-xs text-slate-500">
          Web Speech API · {VOICE_READ_ALOUD_CHANNEL_NOTE}
        </span>
      </div>
      {showSpeechPreview ? (
        <p className="mt-2 text-xs leading-snug text-slate-600" role="note">
          <span className="font-medium text-slate-700">
            {VOICE_SPEECH_PREVIEW_LABEL}:
          </span>{" "}
          {speechText}
        </p>
      ) : null}
      {speechUnsupported ? (
        <p className="mt-2 text-xs text-amber-800" role="status">
          Przeglądarka nie udostępnia syntezy mowy.
        </p>
      ) : null}
      {locators.length > 0 ? (
        <ul className="mt-2 space-y-2" aria-label="Skróty źródeł">
          {locators.map((locator) => {
            const label = formatAnswerSourceLocator(locator);
            return (
              <li
                key={locator.citation}
                className="rounded-lg border border-slate-100 bg-slate-50 px-2 py-1.5"
              >
                {onLocatorClick ? (
                  <button
                    type="button"
                    className="min-h-11 w-full text-left text-xs font-semibold text-sky-900 underline decoration-sky-300 underline-offset-2 hover:bg-sky-50/80 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600"
                    onClick={() => onLocatorClick(locator.citation)}
                  >
                    {label}
                  </button>
                ) : (
                  <p className="text-xs font-semibold text-slate-800">
                    {label}
                  </p>
                )}
                {locator.quote ? (
                  <p className="mt-0.5 text-xs leading-snug text-slate-600">
                    „{locator.quote}”
                  </p>
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : null}
    </section>
  );
}
