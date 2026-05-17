import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-shell";

const versionLabel = document.querySelector<HTMLSpanElement>("#version-label")!;
const versionValue = document.querySelector<HTMLSpanElement>("#version-value")!;
const btnCheckUpdate = document.querySelector<HTMLButtonElement>("#btn-check-update")!;
const updateStatus = document.querySelector<HTMLDivElement>("#update-status")!;
const updateActions = document.querySelector<HTMLDivElement>("#update-actions")!;
const btnDownloadUpdate = document.querySelector<HTMLButtonElement>("#btn-download-update")!;
const btnDismissUpdate = document.querySelector<HTMLButtonElement>("#btn-dismiss-update")!;

let currentReleaseUrl = "";

async function loadVersion() {
  try {
    const version = await invoke<string>("get_app_version");
    versionValue.textContent = version;
    versionLabel.textContent = "Version";
  } catch {
    versionValue.textContent = "Unknown";
  }
}

function showStatus(message: string, type: "success" | "info" | "error") {
  updateStatus.textContent = message;
  updateStatus.className = `update-status visible ${type}`;
}

function hideStatus() {
  updateStatus.className = "update-status";
  updateStatus.textContent = "";
}

function showActions() {
  updateActions.style.display = "flex";
}

function hideActions() {
  updateActions.style.display = "none";
}

async function checkForUpdates() {
  btnCheckUpdate.disabled = true;
  btnCheckUpdate.innerHTML = '<span class="spinner"></span>Checking…';
  hideStatus();
  hideActions();

  try {
    const result = await invoke<{
      hasUpdate: boolean;
      currentVersion: string;
      latestVersion: string;
      releaseUrl: string;
      releaseNotes: string;
    }>("check_update");

    if (result.hasUpdate) {
      currentReleaseUrl = result.releaseUrl;
      showStatus(
        `A new version is available: ${result.latestVersion}\nYou are currently on ${result.currentVersion}.`,
        "info"
      );
      showActions();
    } else {
      showStatus(`You are running the latest version (${result.currentVersion}).`, "success");
    }
  } catch (error) {
    showStatus(`Failed to check for updates: ${String(error)}`, "error");
  } finally {
    btnCheckUpdate.disabled = false;
    btnCheckUpdate.textContent = "Check for updates";
  }
}

async function downloadUpdate() {
  if (!currentReleaseUrl) return;
  try {
    await open(currentReleaseUrl);
  } catch (error) {
    showStatus(`Failed to open browser: ${String(error)}`, "error");
  }
}

btnCheckUpdate.addEventListener("click", () => void checkForUpdates());
btnDownloadUpdate.addEventListener("click", () => void downloadUpdate());
btnDismissUpdate.addEventListener("click", () => {
  hideStatus();
  hideActions();
});

void loadVersion();
