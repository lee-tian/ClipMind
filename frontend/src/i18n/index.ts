import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { messages, type Language, type Messages } from "./messages";

let currentLanguage: Exclude<Language, "system"> = "en";
let isInitialized = false;

/**
 * Initialize i18n with the saved language setting.
 * Call this once at app startup.
 */
export async function initI18n(): Promise<void> {
  if (isInitialized) return;

  try {
    // Get saved language setting
    const settings = await invoke<{ language: Language }>("get_app_settings");

    if (settings.language === "system") {
      // Get system language
      const systemLang = await invoke<string>("get_system_language");
      currentLanguage = systemLang as Exclude<Language, "system">;
    } else {
      currentLanguage = settings.language as Exclude<Language, "system">;
    }
  } catch {
    // Default to English on error
    currentLanguage = "en";
  }

  isInitialized = true;

  // Listen for language changes
  listen<string>("language-changed", ({ payload }) => {
    if (payload === "system") {
      // Get system language
      invoke<string>("get_system_language").then((systemLang) => {
        currentLanguage = systemLang as Exclude<Language, "system">;
        applyTranslations();
      });
    } else {
      currentLanguage = payload as Exclude<Language, "system">;
      applyTranslations();
    }
  });
}

/**
 * Get the current language
 */
export function getCurrentLanguage(): Exclude<Language, "system"> {
  return currentLanguage;
}

/**
 * Get translations for the current language
 */
export function t(): Messages {
  return messages[currentLanguage];
}

/**
 * Get a specific translation by key
 */
export function translate(key: keyof Messages): string {
  return messages[currentLanguage][key];
}

/**
 * Apply translations to all elements with data-i18n attribute
 */
export function applyTranslations(): void {
  // Apply to elements with data-i18n attribute
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n") as keyof Messages;
    if (key && messages[currentLanguage][key] !== undefined) {
      el.textContent = messages[currentLanguage][key];
    }
  });

  // Apply to elements with data-i18n-placeholder attribute
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    const key = el.getAttribute("data-i18n-placeholder") as keyof Messages;
    if (key && messages[currentLanguage][key] !== undefined) {
      (el as HTMLInputElement).placeholder = messages[currentLanguage][key];
    }
  });

  // Apply to elements with data-i18n-title attribute
  document.querySelectorAll("[data-i18n-title]").forEach((el) => {
    const key = el.getAttribute("data-i18n-title") as keyof Messages;
    if (key && messages[currentLanguage][key] !== undefined) {
      el.setAttribute("title", messages[currentLanguage][key]);
    }
  });

  // Apply to elements with data-i18n-aria-label attribute
  document.querySelectorAll("[data-i18n-aria-label]").forEach((el) => {
    const key = el.getAttribute("data-i18n-aria-label") as keyof Messages;
    if (key && messages[currentLanguage][key] !== undefined) {
      el.setAttribute("aria-label", messages[currentLanguage][key]);
    }
  });

  // Dispatch custom event for components to react
  window.dispatchEvent(new CustomEvent("language-changed"));
}

/**
 * Set the language and save to settings
 */
export async function setLanguage(lang: Language): Promise<void> {
  await invoke("save_app_settings", { settings: { language: lang } });
  // Note: The backend will emit "language-changed" event which the listener
  // in initI18n will handle to correctly update the language
}

/**
 * Get available language options
 */
export function getLanguageOptions(): { value: Language; label: string }[] {
  return [
    { value: "system", label: messages[currentLanguage].followSystem },
    { value: "en", label: messages[currentLanguage].english },
    { value: "zh", label: messages[currentLanguage].chinese },
  ];
}

// Re-export types
export type { Language, Messages };
