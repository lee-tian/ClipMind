import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { open } from "@tauri-apps/plugin-shell";
import { message, confirm } from "@tauri-apps/plugin-dialog";
import { initI18n, applyTranslations, t, type Language } from "./i18n";
import "./style.css";

type TaskName = "download" | "transcribe" | "all";

type TaskEvent =
  | { type: "log"; level?: string; message: string }
  | { type: "progress"; current: number; total: number; text: string }
  | { type: "error"; message: string; traceback?: string }
  | { type: "finished"; success: boolean };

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
  progressText.textContent = text || t().working;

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
    appendLog(`${t().failedChooseFolder}: ${String(error)}`, "error");
  }
}

function getTaskLabel(task: TaskName): string {
  switch (task) {
    case "download":
      return t().download;
    case "transcribe":
      return t().transcribe;
    case "all":
      return t().all;
  }
}

async function startTask(task: TaskName) {
  const path = targetPathInput.value.trim();
  if (!path) {
    appendLog(t().pleaseSelectDirectory, "error");
    return;
  }

  setProcessing(true);
  const force = chkForce.checked;
  const taskLabel = getTaskLabel(task);
  appendLog(`> Starting ${taskLabel} task in: ${path}${force ? t().forceModeSuffix : ""}`);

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
  appendLog(t().requestStop, "warning");
  try {
    await invoke("stop_task");
  } catch (error) {
    appendLog(`${t().failedToStop}: ${String(error)}`, "error");
    btnStop.disabled = false;
  }
}

async function checkForUpdates() {
  try {
    appendLog(t().checkingForUpdates, "info");
    const result = await invoke<{
      hasUpdate: boolean;
      currentVersion: string;
      latestVersion: string;
      releaseUrl: string;
      releaseNotes: string;
    }>("check_update");

    if (result.hasUpdate) {
      appendLog(`${t().updateAvailable}: ${result.latestVersion}`, "success");
      appendLog(`${t().version}: ${result.currentVersion}`, "info");

      const msg = t().updateAvailableMessage
        .replace("{latest}", result.latestVersion)
        .replace("{current}", result.currentVersion);
      const shouldOpen = await confirm(msg, { title: t().updateAvailableTitle, kind: "info" });
      if (shouldOpen) {
        await open(result.releaseUrl);
      }
    } else {
      appendLog(`${t().upToDate} (${result.currentVersion}).`, "success");
    }
  } catch (error) {
    appendLog(`${t().updateCheckFailed}: ${String(error)}`, "warning");
  }
}

async function showVersionInfo() {
  try {
    const version = await invoke<string>("get_app_version");
    const dataDir = await invoke<string>("get_data_dir");
    const logsDir = await invoke<string>("get_logs_dir");
    appendLog(`ClipMind v${version}`, "info");
    appendLog(`${t().dataDirectory}: ${dataDir}`, "info");
    appendLog(`${t().logsDirectory}: ${logsDir}`, "info");
  } catch (error) {
    appendLog(`${t().failedGetVersionInfo}: ${String(error)}`, "error");
  }
}

async function showAboutDialog() {
  try {
    const version = await invoke<string>("get_app_version");
    const msg = t().aboutMessage.replace("{version}", version);
    await message(msg, { title: t().aboutTitle });
  } catch {
    await message("ClipMind\n\nAutomated media sync and WhisperX transcription for Obsidian.", {
      title: t().aboutTitle,
    });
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
      event.success ? t().taskCompleted : t().taskCompletedWithErrors,
      event.success ? "success" : "error",
    );
  }
}

// Initialize i18n and apply translations
async function init() {
  await initI18n();
  applyTranslations();

  // Event listeners
  void listen<TaskEvent>("clipmind://task-event", ({ payload }) => {
    handleTaskEvent(payload);
  });

  // Listen for menu events from Rust backend
  void listen<string>("menu-event", ({ payload }) => {
    if (payload === "about") {
      void showAboutDialog();
    } else if (payload === "check-for-updates") {
      void checkForUpdates();
    }
  });

  // Listen for auto-update notifications on startup
  void listen<{
    hasUpdate: boolean;
    currentVersion: string;
    latestVersion: string;
    releaseUrl: string;
    releaseNotes: string;
  }>("update-available", async ({ payload }) => {
    appendLog(`${t().updateAvailable}: ${payload.latestVersion}`, "success");

    const msg = t().updateAvailableMessage
      .replace("{latest}", payload.latestVersion)
      .replace("{current}", payload.currentVersion);
    const shouldOpen = await confirm(msg, { title: t().updateAvailableTitle, kind: "info" });
    if (shouldOpen) {
      await open(payload.releaseUrl);
    }
  });

  // Listen for language changes to update dynamic content
  window.addEventListener("language-changed", () => {
    // Update progress text if visible
    if (!progressContainer.classList.contains("hidden")) {
      progressText.textContent = t().working;
    }
  });

  btnBrowse.addEventListener("click", browseFolder);
  btnDownload.addEventListener("click", () => void startTask("download"));
  btnTranscribe.addEventListener("click", () => void startTask("transcribe"));
  btnAll.addEventListener("click", () => void startTask("all"));
  btnStop.addEventListener("click", () => void stopTask());

  void showVersionInfo();
}

void init();
