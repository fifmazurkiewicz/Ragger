import { afterEach, describe, expect, it } from "vitest";
import {
  ANSWER_STREAM_TOKENS_PREF_KEY,
  readAnswerStreamTokensPref,
  saveAnswerStreamTokensPref,
} from "./answerStreamTokensPref";

afterEach(() => {
  localStorage.clear();
});

describe("answerStreamTokensPref", () => {
  it("defaults to false", () => {
    expect(readAnswerStreamTokensPref()).toBe(false);
  });

  it("persists enabled in localStorage", () => {
    saveAnswerStreamTokensPref(true);
    expect(localStorage.getItem(ANSWER_STREAM_TOKENS_PREF_KEY)).toBe("1");
    expect(readAnswerStreamTokensPref()).toBe(true);
    saveAnswerStreamTokensPref(false);
    expect(localStorage.getItem(ANSWER_STREAM_TOKENS_PREF_KEY)).toBeNull();
  });
});
