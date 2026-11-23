const CANVAS_LANGUAGES: Readonly<Record<string, string>> = {
  en: "en",
  ru: "ru-RU",
  ar: "ar-SA",
  de: "de-DE",
  es: "es-ES",
  fr: "fr-FR",
  hi: "hi-IN",
  id: "id-ID",
  it: "it-IT",
  ja: "ja-JP",
  ko: "ko-KR",
  nl: "nl-NL",
  "pt-BR": "pt-BR",
  tr: "tr-TR",
  vi: "vi-VN",
  "zh-Hant": "zh-TW",
};

export const canvasLanguage = (language: string) => CANVAS_LANGUAGES[language] ?? "en";
