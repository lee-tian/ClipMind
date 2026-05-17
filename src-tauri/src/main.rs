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
use sys_locale::get_locale;
use tauri::{AppHandle, Emitter, Manager, State, WebviewUrl, WebviewWindowBuilder};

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

#[derive(Clone, Serialize)]
struct UpdateInfo {
    has_update: bool,
    current_version: String,
    latest_version: String,
    release_url: String,
    release_notes: String,
}

#[derive(Clone, Serialize, Deserialize, Default)]
#[serde(rename_all = "camelCase")]
struct AppSettings {
    language: String, // "system" | "en" | "zh"
}

#[derive(Deserialize)]
struct GithubRelease {
    tag_name: String,
    html_url: String,
    body: Option<String>,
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
fn save_downloader_cookies(
    state: State<AppState>,
    input: CookieInput,
) -> Result<DownloaderSettingsStatus, String> {
    let mut child_slot = state
        .child
        .lock()
        .map_err(|_| "Task state lock is poisoned.".to_string())?;

    if let Some(child) = child_slot.as_mut() {
        if child.try_wait().map_err(|error| error.to_string())?.is_none() {
            return Err(
                "Stop or wait for the current task before changing downloader cookies.".to_string(),
            );
        }
        *child_slot = None;
    }
    drop(child_slot);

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

#[tauri::command]
fn get_app_version() -> String {
    option_env!("CARGO_PKG_VERSION")
        .unwrap_or("0.0.0")
        .to_string()
}

#[tauri::command]
fn get_data_dir() -> String {
    dirs::data_dir()
        .map(|p| p.join("ClipMind").to_string_lossy().to_string())
        .unwrap_or_else(|| "~/Library/Application Support/ClipMind".to_string())
}

#[tauri::command]
fn get_logs_dir() -> String {
    dirs::data_local_dir()
        .map(|p| p.join("ClipMind").join("Logs").to_string_lossy().to_string())
        .unwrap_or_else(|| "~/Library/Logs/ClipMind".to_string())
}

fn settings_path() -> PathBuf {
    dirs::data_dir()
        .unwrap_or_else(|| PathBuf::from("~/Library/Application Support".to_string()))
        .join("ClipMind")
        .join("settings.json")
}

#[tauri::command]
fn get_app_settings() -> Result<AppSettings, String> {
    let path = settings_path();
    if !path.exists() {
        return Ok(AppSettings {
            language: "system".to_string(),
        });
    }
    let contents = fs::read_to_string(&path)
        .map_err(|e| format!("Failed to read settings: {e}"))?;
    let settings: AppSettings = serde_json::from_str(&contents)
        .map_err(|e| format!("Failed to parse settings: {e}"))?;
    Ok(settings)
}

#[tauri::command]
fn save_app_settings(app: AppHandle, settings: AppSettings) -> Result<(), String> {
    // Validate language
    if !["system", "en", "zh"].contains(&settings.language.as_str()) {
        return Err(format!("Invalid language: {}", settings.language));
    }

    let path = settings_path();
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)
            .map_err(|e| format!("Failed to create settings directory: {e}"))?;
    }

    let contents = serde_json::to_string_pretty(&settings)
        .map_err(|e| format!("Failed to serialize settings: {e}"))?;
    fs::write(&path, contents)
        .map_err(|e| format!("Failed to write settings: {e}"))?;

    // Rebuild menu with new language
    rebuild_menu(&app)?;

    // Emit language-changed event to all windows
    let _ = app.emit("language-changed", settings.language.clone());

    Ok(())
}

#[tauri::command]
fn get_system_language() -> String {
    get_locale()
        .map(|l| {
            if l.starts_with("zh") {
                "zh".to_string()
            } else {
                "en".to_string()
            }
        })
        .unwrap_or_else(|| "en".to_string())
}

#[tauri::command]
async fn check_update() -> Result<UpdateInfo, String> {
    let current_version = option_env!("CARGO_PKG_VERSION").unwrap_or("0.0.0");
    let client = reqwest::Client::builder()
        .timeout(Duration::from_secs(10))
        .user_agent("ClipMind-App")
        .build()
        .map_err(|e| format!("Failed to create HTTP client: {e}"))?;

    let response = client
        .get("https://api.github.com/repos/emilyy-liew/ClipMind/releases/latest")
        .send()
        .await
        .map_err(|e| format!("Failed to fetch latest release: {e}"))?;

    if !response.status().is_success() {
        return Err(format!("GitHub API returned status: {}", response.status()));
    }

    let release: GithubRelease = response
        .json()
        .await
        .map_err(|e| format!("Failed to parse GitHub response: {e}"))?;

    let latest_version = release.tag_name.trim_start_matches('v');
    let has_update = version_compare(latest_version, current_version);

    Ok(UpdateInfo {
        has_update,
        current_version: current_version.to_string(),
        latest_version: release.tag_name,
        release_url: release.html_url,
        release_notes: release.body.unwrap_or_default(),
    })
}

/// Returns true if latest > current
fn version_compare(latest: &str, current: &str) -> bool {
    let parse = |s: &str| {
        s.split('.')
            .filter_map(|p| p.parse::<u32>().ok())
            .collect::<Vec<_>>()
    };
    let l = parse(latest);
    let c = parse(current);
    for i in 0..l.len().max(c.len()) {
        let lv = l.get(i).copied().unwrap_or(0);
        let cv = c.get(i).copied().unwrap_or(0);
        if lv != cv {
            return lv > cv;
        }
    }
    false
}

fn show_settings_window(app: &AppHandle) -> Result<(), String> {
    if let Some(window) = app.get_webview_window("settings") {
        let _ = window.set_focus();
        return Ok(());
    }

    WebviewWindowBuilder::new(app, "settings", WebviewUrl::App("settings.html".into()))
        .title("Settings")
        .inner_size(640.0, 520.0)
        .min_inner_size(520.0, 420.0)
        .resizable(true)
        .fullscreen(false)
        .center()
        .build()
        .map_err(|e| format!("Failed to create settings window: {e}"))?;

    Ok(())
}

fn get_menu_labels(lang: &str) -> MenuLabels {
    match lang {
        "zh" => MenuLabels {
            app: "ClipMind",
            about: "关于 ClipMind",
            settings: "设置...",
            check_updates: "检查更新...",
            quit: "退出",
            edit: "编辑",
            window: "窗口",
            minimize: "最小化",
            close: "关闭",
        },
        _ => MenuLabels {
            app: "ClipMind",
            about: "About ClipMind",
            settings: "Settings...",
            check_updates: "Check for Updates...",
            quit: "Quit",
            edit: "Edit",
            window: "Window",
            minimize: "Minimize",
            close: "Close",
        },
    }
}

struct MenuLabels {
    app: &'static str,
    about: &'static str,
    settings: &'static str,
    check_updates: &'static str,
    quit: &'static str,
    edit: &'static str,
    window: &'static str,
    minimize: &'static str,
    close: &'static str,
}

fn build_menu(app: &AppHandle, lang: &str) -> Result<tauri::menu::Menu<tauri::Wry>, String> {
    use tauri::menu::{Menu, MenuItem, PredefinedMenuItem, Submenu};

    let labels = get_menu_labels(lang);
    let menu = Menu::new(app).map_err(|e| e.to_string())?;

    // App menu (macOS)
    #[cfg(target_os = "macos")]
    {
        let app_menu = Submenu::new(app, labels.app, true).map_err(|e| e.to_string())?;
        let about = MenuItem::with_id(app, "about", labels.about, true, None::<&str>).map_err(|e| e.to_string())?;
        let settings = MenuItem::with_id(app, "settings", labels.settings, true, Some("CmdOrCtrl+,")).map_err(|e| e.to_string())?;
        let check_updates = MenuItem::with_id(app, "check_updates", labels.check_updates, true, None::<&str>).map_err(|e| e.to_string())?;
        let sep = PredefinedMenuItem::separator(app).map_err(|e| e.to_string())?;
        let quit = MenuItem::with_id(app, "quit", labels.quit, true, Some("CmdOrCtrl+Q")).map_err(|e| e.to_string())?;

        app_menu.append(&about).map_err(|e| e.to_string())?;
        app_menu.append(&settings).map_err(|e| e.to_string())?;
        app_menu.append(&check_updates).map_err(|e| e.to_string())?;
        app_menu.append(&sep).map_err(|e| e.to_string())?;
        app_menu.append(&quit).map_err(|e| e.to_string())?;
        menu.append(&app_menu).map_err(|e| e.to_string())?;

        // Edit menu
        let edit_menu = Submenu::new(app, labels.edit, true).map_err(|e| e.to_string())?;
        edit_menu.append(&PredefinedMenuItem::undo(app, None).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
        edit_menu.append(&PredefinedMenuItem::redo(app, None).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
        edit_menu.append(&PredefinedMenuItem::separator(app).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
        edit_menu.append(&PredefinedMenuItem::cut(app, None).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
        edit_menu.append(&PredefinedMenuItem::copy(app, None).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
        edit_menu.append(&PredefinedMenuItem::paste(app, None).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
        edit_menu.append(&PredefinedMenuItem::select_all(app, None).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
        menu.append(&edit_menu).map_err(|e| e.to_string())?;

        // Window menu
        let window_menu = Submenu::new(app, labels.window, true).map_err(|e| e.to_string())?;
        window_menu.append(&PredefinedMenuItem::minimize(app, Some(labels.minimize)).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
        window_menu.append(&PredefinedMenuItem::close_window(app, Some(labels.close)).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
        menu.append(&window_menu).map_err(|e| e.to_string())?;
    }

    Ok(menu)
}

fn get_effective_language(settings_lang: &str) -> String {
    if settings_lang == "system" {
        get_locale()
            .map(|l| {
                if l.starts_with("zh") {
                    "zh".to_string()
                } else {
                    "en".to_string()
                }
            })
            .unwrap_or_else(|| "en".to_string())
    } else {
        settings_lang.to_string()
    }
}

fn rebuild_menu(app: &AppHandle) -> Result<(), String> {
    let settings = get_app_settings().unwrap_or(AppSettings {
        language: "system".to_string(),
    });
    let lang = get_effective_language(&settings.language);
    let menu = build_menu(app, &lang)?;
    app.set_menu(menu).map_err(|e| e.to_string())?;
    Ok(())
}

fn main() {
    tauri::Builder::default()
        .manage(AppState {
            child: Arc::new(Mutex::new(None)),
        })
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_process::init())
        .invoke_handler(tauri::generate_handler![
            choose_folder,
            get_downloader_settings_status,
            save_downloader_cookies,
            start_task,
            stop_task,
            get_app_version,
            get_data_dir,
            get_logs_dir,
            get_app_settings,
            save_app_settings,
            get_system_language,
            check_update,
        ])
        .setup(|app| {
            let handle = app.handle().clone();

            // Load language setting for menu
            let settings = get_app_settings().unwrap_or(AppSettings {
                language: "system".to_string(),
            });
            let lang = get_effective_language(&settings.language);
            let menu = build_menu(&handle, &lang)?;
            app.set_menu(menu).map_err(|e| e.to_string())?;

            app.on_menu_event(move |app, event| {
                match event.id().0.as_str() {
                    "about" => {
                        let _ = app.emit("menu-event", "about");
                    }
                    "settings" => {
                        let _ = show_settings_window(app);
                    }
                    "check_updates" => {
                        let _ = app.emit("menu-event", "check-for-updates");
                    }
                    "quit" => {
                        std::process::exit(0);
                    }
                    _ => {}
                }
            });

            // Auto-check for updates on startup
            let app_handle = app.handle().clone();
            tauri::async_runtime::spawn(async move {
                tokio::time::sleep(Duration::from_secs(3)).await;
                if let Ok(update) = check_update_internal().await {
                    if update.has_update {
                        let _ = app_handle.emit("update-available", update);
                    }
                }
            });

            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running ClipMind Tauri app");
}

async fn check_update_internal() -> Result<UpdateInfo, String> {
    let current_version = option_env!("CARGO_PKG_VERSION").unwrap_or("0.0.0");
    let client = reqwest::Client::builder()
        .timeout(Duration::from_secs(10))
        .user_agent("ClipMind-App")
        .build()
        .map_err(|e| format!("Failed to create HTTP client: {e}"))?;

    let response = client
        .get("https://api.github.com/repos/emilyy-liew/ClipMind/releases/latest")
        .send()
        .await
        .map_err(|e| format!("Failed to fetch latest release: {e}"))?;

    if !response.status().is_success() {
        return Err(format!("GitHub API returned status: {}", response.status()));
    }

    let release: GithubRelease = response
        .json()
        .await
        .map_err(|e| format!("Failed to parse GitHub response: {e}"))?;

    let latest_version = release.tag_name.trim_start_matches('v');
    let has_update = version_compare(latest_version, current_version);

    Ok(UpdateInfo {
        has_update,
        current_version: current_version.to_string(),
        latest_version: release.tag_name,
        release_url: release.html_url,
        release_notes: release.body.unwrap_or_default(),
    })
}
