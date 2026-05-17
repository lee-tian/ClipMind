import { invoke } from "@tauri-apps/api/core";
import { initI18n, setLanguage, applyTranslations, t, type Language } from "./i18n";
import "./style.css";

type DownloaderSettingsStatus = {
  xhsConfigured: boolean;
  douyinConfigured: boolean;
};

const btnSaveCookies = document.querySelector<HTMLButtonElement>("#btn-save-cookies")!;
const xhsCookie = document.querySelector<HTMLTextAreaElement>("#xhs-cookie")!;
const douyinCookie = document.querySelector<HTMLTextAreaElement>("#douyin-cookie")!;
const xhsCookieStatus = document.querySelector<HTMLElement>("#xhs-cookie-status")!;
const douyinCookieStatus = document.querySelector<HTMLElement>("#douyin-cookie-status")!;
const settingsMessage = document.querySelector<HTMLElement>("#settings-message")!;
const languageSelect = document.querySelector<HTMLSelectElement>("#language-select")!;

const cookieInputs = [xhsCookie, douyinCookie];

function renderSettingsStatus(status: DownloaderSettingsStatus) {
  const configured = t().configured;
  const notSet = t().notSet;
  xhsCookieStatus.textContent = status.xhsConfigured ? configured : notSet;
  douyinCookieStatus.textContent = status.douyinConfigured ? configured : notSet;
}

function setFormEnabled(enabled: boolean) {
  btnSaveCookies.disabled = !enabled;
  for (const input of cookieInputs) {
    input.disabled = !enabled;
  }
}

async function loadSettings() {
  try {
    const settings = await invoke<{ language: Language }>("get_app_settings");
    languageSelect.value = settings.language;
  } catch {
    languageSelect.value = "system";
  }
}

async function refreshSettingsStatus() {
  settingsMessage.textContent = "";
  try {
    const status = await invoke<DownloaderSettingsStatus>("get_downloader_settings_status");
    renderSettingsStatus(status);
    setFormEnabled(true);
  } catch (error) {
    settingsMessage.textContent = `${t().failedToReadSettings}: ${String(error)}`;
  }
}

async function saveCookies() {
  const xhs = xhsCookie.value.trim();
  const douyin = douyinCookie.value.trim();

  if (!xhs && !douyin) {
    settingsMessage.textContent = t().pasteAtLeastOneCookie;
    return;
  }

  setFormEnabled(false);
  settingsMessage.textContent = t().saving;

  try {
    const status = await invoke<DownloaderSettingsStatus>("save_downloader_cookies", {
      input: {
        xhsCookie: xhs || null,
        douyinCookie: douyin || null,
      },
    });
    renderSettingsStatus(status);
    xhsCookie.value = "";
    douyinCookie.value = "";
    settingsMessage.textContent = t().cookiesSaved;
  } catch (error) {
    settingsMessage.textContent = String(error);
  } finally {
    setFormEnabled(true);
  }
}

async function onLanguageChange() {
  const newLang = languageSelect.value as Language;
  await setLanguage(newLang);
}

languageSelect.addEventListener("change", () => void onLanguageChange());
btnSaveCookies.addEventListener("click", () => void saveCookies());

async function init() {
  await initI18n();
  applyTranslations();
  await loadSettings();
  await refreshSettingsStatus();
}

void init();
