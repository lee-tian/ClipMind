import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { open } from "@tauri-apps/plugin-shell";
import { message, confirm } from "@tauri-apps/plugin-dialog";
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

async function checkForUpdates() {
  try {
    appendLog("Checking for updates...", "info");
    const result = await invoke<{
      hasUpdate: boolean;
      currentVersion: string;
      latestVersion: string;
      releaseUrl: string;
      releaseNotes: string;
    }>("check_update");

    if (result.hasUpdate) {
      appendLog(`Update available: ${result.latestVersion}`, "success");
      appendLog(`Current version: ${result.currentVersion}`, "info");

      const shouldOpen = await confirm(
        `A new version of ClipMind is available: ${result.latestVersion}\n\nYou are currently on ${result.currentVersion}.\n\nWould you like to open the download page?`,
        { title: "Update Available", kind: "info" }
      );
      if (shouldOpen) {
        await open(result.releaseUrl);
      }
    } else {
      appendLog(`You are running the latest version (${result.currentVersion}).`, "success");
    }
  } catch (error) {
    appendLog(`Update check failed: ${String(error)}`, "warning");
  }
}

async function showVersionInfo() {
  try {
    const version = await invoke<string>("get_app_version");
    const dataDir = await invoke<string>("get_data_dir");
    const logsDir = await invoke<string>("get_logs_dir");
    appendLog(`ClipMind v${version}`, "info");
    appendLog(`Data directory: ${dataDir}`, "info");
    appendLog(`Logs directory: ${logsDir}`, "info");
  } catch (error) {
    appendLog(`Failed to get version info: ${String(error)}`, "error");
  }
}

async function showAboutDialog() {
  try {
    const version = await invoke<string>("get_app_version");
    await message(
      `ClipMind v${version}\n\nAutomated media sync and WhisperX transcription for Obsidian.`,
      { title: "About ClipMind" }
    );
  } catch {
    await message("ClipMind\n\nAutomated media sync and WhisperX transcription for Obsidian.", {
      title: "About ClipMind",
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
  appendLog(`Update available: ${payload.latestVersion}`, "success");

  const shouldOpen = await confirm(
    `A new version of ClipMind is available: ${payload.latestVersion}\n\nYou are currently on ${payload.currentVersion}.\n\nWould you like to open the download page?`,
    { title: "Update Available", kind: "info" }
  );
  if (shouldOpen) {
    await open(payload.releaseUrl);
  }
});

btnBrowse.addEventListener("click", browseFolder);
btnDownload.addEventListener("click", () => void startTask("download"));
btnTranscribe.addEventListener("click", () => void startTask("transcribe"));
btnAll.addEventListener("click", () => void startTask("all"));
btnStop.addEventListener("click", () => void stopTask());

void showVersionInfo();
