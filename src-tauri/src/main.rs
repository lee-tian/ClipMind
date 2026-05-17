use std::{
    fs,
    io::{BufRead, BufReader},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{Arc, Mutex},
    thread,
    time::Duration,
};

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use tauri::{AppHandle, Emitter, State};

const TASK_EVENT: &str = "clipmind://task-event";

struct AppState {
    child: Arc<Mutex<Option<Child>>>,
}

#[derive(Clone, Serialize)]
#[serde(rename_all = "camelCase")]
struct DownloaderSettingsStatus {
    xhs_configured: bool,
    douyin_configured: bool,
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct CookieInput {
    xhs_cookie: Option<String>,
    douyin_cookie: Option<String>,
}

#[derive(Clone, Serialize)]
#[serde(tag = "type")]
enum UiEvent {
    #[serde(rename = "log")]
    Log { level: String, message: String },
    #[serde(rename = "error")]
    Error { message: String },
    #[serde(rename = "finished")]
    Finished { success: bool },
}

fn emit_event<T: Clone + Serialize>(app: &AppHandle, payload: T) {
    if let Err(error) = app.emit(TASK_EVENT, payload) {
        eprintln!("failed to emit task event: {error}");
    }
}

fn project_root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("src-tauri should live under the project root")
        .to_path_buf()
}

fn python_path(root: &Path) -> Result<PathBuf, String> {
    let python = root.join(".venv/bin/python");
    if python.exists() {
        return Ok(python);
    }
    Err(format!(
        "Python environment not found at {}. Run `python3 -m venv .venv` and `.venv/bin/pip install -e .` first.",
        python.display()
    ))
}

fn xhs_settings_paths(root: &Path) -> [PathBuf; 2] {
    [
        root.join("vendor/xhs-downloader/Volume/settings.json"),
        root.join("config/xhs/settings.json"),
    ]
}

fn douyin_settings_paths(root: &Path) -> [PathBuf; 2] {
    [
        root.join("vendor/douk-downloader/Volume/settings.json"),
        root.join("config/douyin/settings.json"),
    ]
}

fn read_json_object(path: &Path) -> Result<Map<String, Value>, String> {
    let contents = fs::read_to_string(path)
        .map_err(|error| format!("Failed to read {}: {error}", path.display()))?;
    let value = serde_json::from_str::<Value>(&contents)
        .map_err(|error| format!("Failed to parse {}: {error}", path.display()))?;
    value
        .as_object()
        .cloned()
        .ok_or_else(|| format!("{} must contain a JSON object.", path.display()))
}

fn read_cookie(path: &Path) -> Result<Option<String>, String> {
    if !path.exists() {
        return Ok(None);
    }
    let object = read_json_object(path)?;
    Ok(object
        .get("cookie")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|value| !value.is_empty())
        .map(ToOwned::to_owned))
}

fn has_cookie(paths: &[PathBuf]) -> Result<bool, String> {
    for path in paths {
        if read_cookie(path)?.is_some() {
            return Ok(true);
        }
    }
    Ok(false)
}

fn write_cookie(paths: &[PathBuf], cookie: &str) -> Result<(), String> {
    for path in paths {
        if !path.exists() {
            continue;
        }
        let mut object = read_json_object(path)?;
        object.insert("cookie".to_string(), Value::String(cookie.to_string()));
        let serialized = serde_json::to_string_pretty(&Value::Object(object))
            .map_err(|error| format!("Failed to serialize {}: {error}", path.display()))?;
        fs::write(path, format!("{serialized}\n"))
            .map_err(|error| format!("Failed to write {}: {error}", path.display()))?;
    }
    Ok(())
}

fn downloader_settings_status(root: &Path) -> Result<DownloaderSettingsStatus, String> {
    Ok(DownloaderSettingsStatus {
        xhs_configured: has_cookie(&xhs_settings_paths(root))?,
        douyin_configured: has_cookie(&douyin_settings_paths(root))?,
    })
}

fn emit_json_line(app: &AppHandle, line: &str, fallback_level: &str) {
    let trimmed = line.trim();
    if trimmed.is_empty() {
        return;
    }

    match serde_json::from_str::<serde_json::Value>(trimmed) {
        Ok(value) => emit_event(app, value),
        Err(_) => emit_event(
            app,
            UiEvent::Log {
                level: fallback_level.to_string(),
                message: trimmed.to_string(),
            },
        ),
    }
}

fn stream_reader(app: AppHandle, reader: impl std::io::Read + Send + 'static, level: &'static str) {
    thread::spawn(move || {
        let reader = BufReader::new(reader);
        for line in reader.lines() {
            match line {
                Ok(line) => emit_json_line(&app, &line, level),
                Err(error) => {
                    emit_event(
                        &app,
                        UiEvent::Error {
                            message: format!("Failed to read task output: {error}"),
                        },
                    );
                    break;
                }
            }
        }
    });
}

fn monitor_child(app: AppHandle, child_state: Arc<Mutex<Option<Child>>>) {
    thread::spawn(move || loop {
        thread::sleep(Duration::from_millis(500));

        let mut child_slot = match child_state.lock() {
            Ok(guard) => guard,
            Err(_) => {
                emit_event(
                    &app,
                    UiEvent::Error {
                        message: "Task state lock is poisoned.".to_string(),
                    },
                );
                break;
            }
        };

        let Some(child) = child_slot.as_mut() else {
            break;
        };

        match child.try_wait() {
            Ok(Some(status)) => {
                *child_slot = None;
                if !status.success() {
                    emit_event(
                        &app,
                        UiEvent::Log {
                            level: "error".to_string(),
                            message: format!("Task process exited with status {status}."),
                        },
                    );
                }
                break;
            }
            Ok(None) => {}
            Err(error) => {
                *child_slot = None;
                emit_event(
                    &app,
                    UiEvent::Error {
                        message: format!("Failed to monitor task process: {error}"),
                    },
                );
                emit_event(
                    &app,
                    UiEvent::Log {
                        level: "error".to_string(),
                        message: "Task monitor stopped after an error.".to_string(),
                    },
                );
                break;
            }
        }
    });
}

#[tauri::command]
fn choose_folder() -> Result<Option<String>, String> {
    Ok(rfd::FileDialog::new()
        .pick_folder()
        .map(|path| path.to_string_lossy().to_string()))
}

#[tauri::command]
fn get_downloader_settings_status() -> Result<DownloaderSettingsStatus, String> {
    downloader_settings_status(&project_root())
}

#[tauri::command]
fn save_downloader_cookies(input: CookieInput) -> Result<DownloaderSettingsStatus, String> {
    let root = project_root();

    if let Some(cookie) = input.xhs_cookie.as_deref().map(str::trim).filter(|v| !v.is_empty()) {
        write_cookie(&xhs_settings_paths(&root), cookie)?;
    }
    if let Some(cookie) = input
        .douyin_cookie
        .as_deref()
        .map(str::trim)
        .filter(|v| !v.is_empty())
    {
        write_cookie(&douyin_settings_paths(&root), cookie)?;
    }

    downloader_settings_status(&root)
}

#[tauri::command]
fn start_task(
    app: AppHandle,
    state: State<AppState>,
    task: String,
    path: String,
    force: bool,
) -> Result<(), String> {
    if !matches!(task.as_str(), "download" | "transcribe" | "all") {
        return Err(format!("Unknown task: {task}"));
    }

    let target = PathBuf::from(&path);
    if !target.is_dir() {
        return Err(format!("{path} is not a directory."));
    }

    let root = project_root();
    let python = python_path(&root)?;

    let mut child_slot = state
        .child
        .lock()
        .map_err(|_| "Task state lock is poisoned.".to_string())?;

    if let Some(child) = child_slot.as_mut() {
        if child.try_wait().map_err(|error| error.to_string())?.is_none() {
            return Err("A ClipMind task is already running.".to_string());
        }
        *child_slot = None;
    }

    let mut command = Command::new(python);
    command
        .current_dir(&root)
        .env("PYTHONUNBUFFERED", "1")
        .env("PYTHONPATH", root.join("src"))
        .args(["-m", "clipmind.cli", "run", task.as_str(), "--path", path.as_str()])
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());

    if force {
        command.arg("--force");
    }

    let mut child = command
        .spawn()
        .map_err(|error| format!("Failed to start Python task: {error}"))?;

    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| "Failed to capture task stdout.".to_string())?;
    let stderr = child
        .stderr
        .take()
        .ok_or_else(|| "Failed to capture task stderr.".to_string())?;

    stream_reader(app.clone(), stdout, "info");
    stream_reader(app.clone(), stderr, "error");

    let pid = child.id();
    emit_event(
        &app,
        UiEvent::Log {
            level: "info".to_string(),
            message: format!("Started ClipMind task process {pid}."),
        },
    );

    *child_slot = Some(child);
    monitor_child(app, state.child.clone());
    Ok(())
}

#[tauri::command]
fn stop_task(app: AppHandle, state: State<AppState>) -> Result<(), String> {
    let mut child_slot = state
        .child
        .lock()
        .map_err(|_| "Task state lock is poisoned.".to_string())?;

    let Some(mut child) = child_slot.take() else {
        return Ok(());
    };

    child
        .kill()
        .map_err(|error| format!("Failed to stop task: {error}"))?;
    let _ = child.wait();

    emit_event(
        &app,
        UiEvent::Log {
            level: "warning".to_string(),
            message: "Task stopped. Partial files may remain; rerun the workflow to resume."
                .to_string(),
        },
    );
    emit_event(&app, UiEvent::Finished { success: false });
    Ok(())
}

fn main() {
    tauri::Builder::default()
        .manage(AppState {
            child: Arc::new(Mutex::new(None)),
        })
        .invoke_handler(tauri::generate_handler![
            choose_folder,
            get_downloader_settings_status,
            save_downloader_cookies,
            start_task,
            stop_task
        ])
        .run(tauri::generate_context!())
        .expect("error while running ClipMind Tauri app");
}
