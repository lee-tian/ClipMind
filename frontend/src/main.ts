import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import "./style.css";

type TaskName = "download" | "transcribe" | "all";

type TaskEvent =
  | { type: "log"; level?: string; message: string }
  | { type: "progress"; current: number; total: number; text: string }
  | { type: "error"; message: string; traceback?: string }
  | { type: "finished"; success: boolean };

type DownloaderSettingsStatus = {
  xhsConfigured: boolean;
  douyinConfigured: boolean;
};

const terminal = document.querySelector<HTMLDivElement>("#terminal")!;
const progressContainer = document.querySelector<HTMLDivElement>("#progress-container")!;
const progressFill = document.querySelector<HTMLDivElement>("#progress-fill")!;
const progressText = document.querySelector<HTMLSpanElement>("#progress-text")!;
const progressPercentage = document.querySelector<HTMLSpanElement>("#progress-percentage")!;
const targetPathInput = document.querySelector<HTMLInputElement>("#target-path")!;
const btnDownload = document.querySelector<HTMLButtonElement>("#btn-download")!;
const btnTranscribe = document.querySelector<HTMLButtonElement>("#btn-transcribe")!;
const btnBrowse = document.querySelector<HTMLButtonElement>("#btn-browse")!;
const btnAll = document.querySelector<HTMLButtonElement>("#btn-all")!;
const btnStop = document.querySelector<HTMLButtonElement>("#btn-stop")!;
const chkForce = document.querySelector<HTMLInputElement>("#chk-force")!;
const btnRefreshSettings = document.querySelector<HTMLButtonElement>("#btn-refresh-settings")!;
const btnSaveCookies = document.querySelector<HTMLButtonElement>("#btn-save-cookies")!;
const xhsCookie = document.querySelector<HTMLTextAreaElement>("#xhs-cookie")!;
const douyinCookie = document.querySelector<HTMLTextAreaElement>("#douyin-cookie")!;
const xhsCookieStatus = document.querySelector<HTMLElement>("#xhs-cookie-status")!;
const douyinCookieStatus = document.querySelector<HTMLElement>("#douyin-cookie-status")!;
const settingsMessage = document.querySelector<HTMLElement>("#settings-message")!;

const controls = [btnDownload, btnTranscribe, btnAll, btnBrowse, targetPathInput, chkForce];

function appendLog(message: string, level = "info") {
  const line = document.createElement("div");
  line.className = `log-line ${classForLog(message, level)}`;
  line.textContent = message;
  terminal.appendChild(line);
  terminal.scrollTop = terminal.scrollHeight;
}

function classForLog(message: string, level: string) {
  const normalized = `${level} ${message}`.toLowerCase();
  if (normalized.includes("error") || normalized.includes("failed") || message.includes("❌")) {
    return "error";
  }
  if (normalized.includes("warning") || message.includes("⚠")) {
    return "warning";
  }
  if (normalized.includes("success") || message.includes("✅") || message.includes("🎉")) {
    return "success";
  }
  return "info";
}

function setProgress(current: number, total: number, text: string) {
  progressContainer.classList.remove("hidden");
  progressText.textContent = text || "Working...";

  if (total > 0) {
    const pct = Math.max(0, Math.min(100, Math.round((current / total) * 100)));
    progressFill.style.width = `${pct}%`;
    progressPercentage.textContent = `${pct}%`;
  } else {
    progressFill.style.width = "100%";
    progressPercentage.textContent = "";
  }
}

function hideProgressSoon() {
  window.setTimeout(() => {
    progressContainer.classList.add("hidden");
  }, 1000);
}

function setProcessing(processing: boolean) {
  for (const control of controls) {
    control.disabled = processing;
  }
  btnStop.classList.toggle("hidden", !processing);
  btnStop.disabled = false;
  if (processing) {
    terminal.innerHTML = "";
  }
}

async function browseFolder() {
  try {
    const selected = await invoke<string | null>("choose_folder");
    if (selected) {
      targetPathInput.value = selected;
    }
  } catch (error) {
    appendLog(`Failed to choose folder: ${String(error)}`, "error");
  }
}

async function startTask(task: TaskName) {
  const path = targetPathInput.value.trim();
  if (!path) {
    appendLog("Please select a target directory first.", "error");
    return;
  }

  setProcessing(true);
  const force = chkForce.checked;
  appendLog(`> Starting ${task} task in: ${path}${force ? " (Force Mode)" : ""}`);

  try {
    await invoke("start_task", { task, path, force });
  } catch (error) {
    appendLog(String(error), "error");
    setProcessing(false);
    hideProgressSoon();
  }
}

async function stopTask() {
  btnStop.disabled = true;
  appendLog("Requesting task cancellation...", "warning");
  try {
    await invoke("stop_task");
  } catch (error) {
    appendLog(`Failed to stop task: ${String(error)}`, "error");
    btnStop.disabled = false;
  }
}

function renderSettingsStatus(status: DownloaderSettingsStatus) {
  xhsCookieStatus.textContent = status.xhsConfigured ? "Configured" : "Not set";
  douyinCookieStatus.textContent = status.douyinConfigured ? "Configured" : "Not set";
}

async function refreshSettingsStatus() {
  settingsMessage.textContent = "";
  try {
    const status = await invoke<DownloaderSettingsStatus>("get_downloader_settings_status");
    renderSettingsStatus(status);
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

  btnSaveCookies.disabled = true;
  settingsMessage.textContent = "Saving...";

  try {
    const status = await invoke<DownloaderSettingsStatus>("save_downloader_cookies", {
      xhsCookie: xhs || null,
      douyinCookie: douyin || null,
    });
    renderSettingsStatus(status);
    xhsCookie.value = "";
    douyinCookie.value = "";
    settingsMessage.textContent = "Saved. New workflow runs will use the updated cookies.";
  } catch (error) {
    settingsMessage.textContent = `Failed to save cookies: ${String(error)}`;
  } finally {
    btnSaveCookies.disabled = false;
  }
}

function handleTaskEvent(event: TaskEvent) {
  if (event.type === "log") {
    appendLog(event.message, event.level ?? "info");
    return;
  }
  if (event.type === "progress") {
    setProgress(event.current, event.total, event.text);
    return;
  }
  if (event.type === "error") {
    appendLog(event.message, "error");
    if (event.traceback) {
      appendLog(event.traceback, "error");
    }
    return;
  }
  if (event.type === "finished") {
    setProcessing(false);
    hideProgressSoon();
    appendLog(
      event.success
        ? "--- Task Completed Successfully ---"
        : "--- Task Completed with Errors ---",
      event.success ? "success" : "error",
    );
  }
}

void listen<TaskEvent>("clipmind://task-event", ({ payload }) => {
  handleTaskEvent(payload);
});

btnBrowse.addEventListener("click", browseFolder);
btnDownload.addEventListener("click", () => void startTask("download"));
btnTranscribe.addEventListener("click", () => void startTask("transcribe"));
btnAll.addEventListener("click", () => void startTask("all"));
btnStop.addEventListener("click", () => void stopTask());
btnRefreshSettings.addEventListener("click", () => void refreshSettingsStatus());
btnSaveCookies.addEventListener("click", () => void saveCookies());

void refreshSettingsStatus();
