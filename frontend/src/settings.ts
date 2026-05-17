import { invoke } from "@tauri-apps/api/core";
import "./style.css";

type DownloaderSettingsStatus = {
  xhsConfigured: boolean;
  douyinConfigured: boolean;
};

const btnRefreshSettings = document.querySelector<HTMLButtonElement>("#btn-refresh-settings")!;
const btnSaveCookies = document.querySelector<HTMLButtonElement>("#btn-save-cookies")!;
const xhsCookie = document.querySelector<HTMLTextAreaElement>("#xhs-cookie")!;
const douyinCookie = document.querySelector<HTMLTextAreaElement>("#douyin-cookie")!;
const xhsCookieStatus = document.querySelector<HTMLElement>("#xhs-cookie-status")!;
const douyinCookieStatus = document.querySelector<HTMLElement>("#douyin-cookie-status")!;
const settingsMessage = document.querySelector<HTMLElement>("#settings-message")!;

const cookieInputs = [xhsCookie, douyinCookie];

function renderSettingsStatus(status: DownloaderSettingsStatus) {
  xhsCookieStatus.textContent = status.xhsConfigured ? "Configured" : "Not set";
  douyinCookieStatus.textContent = status.douyinConfigured ? "Configured" : "Not set";
}

function setFormEnabled(enabled: boolean) {
  btnSaveCookies.disabled = !enabled;
  for (const input of cookieInputs) {
    input.disabled = !enabled;
  }
}

async function refreshSettingsStatus() {
  settingsMessage.textContent = "";
  try {
    const status = await invoke<DownloaderSettingsStatus>("get_downloader_settings_status");
    renderSettingsStatus(status);
    setFormEnabled(true);
  } catch (error) {
    settingsMessage.textContent = `Failed to read settings: ${String(error)}`;
  }
}

async function saveCookies() {
  const xhs = xhsCookie.value.trim();
  const douyin = douyinCookie.value.trim();

  if (!xhs && !douyin) {
    settingsMessage.textContent = "Paste at least one cookie before saving.";
    return;
  }

  setFormEnabled(false);
  settingsMessage.textContent = "Saving...";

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
    settingsMessage.textContent = "Saved. New workflow runs will use the updated cookies.";
  } catch (error) {
    settingsMessage.textContent = String(error);
  } finally {
    setFormEnabled(true);
  }
}

btnRefreshSettings.addEventListener("click", () => void refreshSettingsStatus());
btnSaveCookies.addEventListener("click", () => void saveCookies());

void refreshSettingsStatus();
