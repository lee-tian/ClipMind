export type Language = "system" | "en" | "zh";

export interface Messages {
  // Main window
  appTitle: string;
  selectDirectory: string;
  directoryPlaceholder: string;
  browse: string;
  download: string;
  transcribe: string;
  all: string;
  stop: string;
  forceMode: string;
  working: string;
  taskCompleted: string;
  taskCompletedWithErrors: string;
  requestStop: string;
  failedToStop: string;
  pleaseSelectDirectory: string;
  startTask: string;
  forceModeSuffix: string;
  taskStarted: string;

  // Settings window
  settings: string;
  settingsDescription: string;
  general: string;
  appSettings: string;
  language: string;
  languageDescription: string;
  followSystem: string;
  english: string;
  chinese: string;
  version: string;
  checkForUpdates: string;
  checking: string;
  upToDate: string;
  updateAvailable: string;
  downloadUpdate: string;
  dismiss: string;
  updateCheckFailed: string;
  downloaderCookies: string;
  downloaderCookiesDescription: string;
  xiaohongshuCookie: string;
  douyinCookie: string;
  pasteXiaohongshuCookie: string;
  pasteDouyinCookie: string;
  saveCookies: string;
  configured: string;
  notSet: string;
  failedToReadSettings: string;
  pasteAtLeastOneCookie: string;
  saving: string;
  cookiesSaved: string;

  // Dialogs
  aboutTitle: string;
  aboutMessage: string;
  updateAvailableTitle: string;
  updateAvailableMessage: string;

  // Errors
  failedChooseFolder: string;
  failedGetVersionInfo: string;
  failedToStartTask: string;
  taskAlreadyRunning: string;
  taskStateLockError: string;
  taskMonitorStopped: string;
  directoryNotValid: string;
  unknownTask: string;
  stopOrWaitTask: string;

  // Misc
  dataDirectory: string;
  logsDirectory: string;
  checkingForUpdates: string;
  systemReady: string;
  chooseFolder: string;
}

export const en: Messages = {
  // Main window
  appTitle: "ClipMind Workflow",
  selectDirectory: "Target Directory",
  directoryPlaceholder: "Select or enter the path to your Obsidian notes folder...",
  browse: "Browse",
  download: "1. Download Videos",
  transcribe: "2. Transcribe Videos",
  all: "Auto: Download & Transcribe",
  stop: "Stop Task",
  forceMode: "Advanced: Force Overwrite",
  working: "Working...",
  taskCompleted: "--- Task Completed Successfully ---",
  taskCompletedWithErrors: "--- Task Completed with Errors ---",
  requestStop: "Requesting task cancellation...",
  failedToStop: "Failed to stop task",
  pleaseSelectDirectory: "Please select a target directory first.",
  startTask: "> Starting task in: path",
  forceModeSuffix: " (Force Mode)",
  taskStarted: "Started ClipMind task process",

  // Settings window
  settings: "Settings",
  settingsDescription: "Configure language and downloader access.",
  general: "General",
  appSettings: "Application settings and updates",
  language: "Language",
  languageDescription: "Choose your preferred language.",
  followSystem: "Follow System",
  english: "English",
  chinese: "中文",
  version: "Version",
  checkForUpdates: "Check for updates",
  checking: "Checking…",
  upToDate: "You are running the latest version",
  updateAvailable: "A new version is available",
  downloadUpdate: "Download Update",
  dismiss: "Dismiss",
  updateCheckFailed: "Failed to check for updates",
  downloaderCookies: "Downloader Cookies",
  downloaderCookiesDescription: "Paste browser cookies for Xiaohongshu and Douyin without editing settings files.",
  xiaohongshuCookie: "Xiaohongshu cookie",
  douyinCookie: "Douyin cookie",
  pasteXiaohongshuCookie: "Paste xiaohongshu.com cookie here",
  pasteDouyinCookie: "Paste douyin.com cookie here",
  saveCookies: "Save Cookies",
  configured: "Configured",
  notSet: "Not set",
  failedToReadSettings: "Failed to read settings",
  pasteAtLeastOneCookie: "Paste at least one cookie before saving.",
  saving: "Saving...",
  cookiesSaved: "Saved. New workflow runs will use the updated cookies.",

  // Dialogs
  aboutTitle: "About ClipMind",
  aboutMessage: "ClipMind v{version}\n\nAutomated media sync and WhisperX transcription for Obsidian.",
  updateAvailableTitle: "Update Available",
  updateAvailableMessage: "A new version of ClipMind is available: {latest}\n\nYou are currently on {current}.\n\nWould you like to open the download page?",

  // Errors
  failedChooseFolder: "Failed to choose folder",
  failedGetVersionInfo: "Failed to get version info",
  failedToStartTask: "Failed to start Python task",
  taskAlreadyRunning: "A ClipMind task is already running.",
  taskStateLockError: "Task state lock is poisoned.",
  taskMonitorStopped: "Task monitor stopped after an error.",
  directoryNotValid: "is not a directory.",
  unknownTask: "Unknown task",
  stopOrWaitTask: "Stop or wait for the current task before changing downloader cookies.",

  // Misc
  dataDirectory: "Data directory",
  logsDirectory: "Logs directory",
  checkingForUpdates: "Checking for updates...",
  systemReady: "> System initialized. Ready to process.",
  chooseFolder: "Choose folder",
};

export const zh: Messages = {
  // Main window
  appTitle: "ClipMind 工作流",
  selectDirectory: "目标目录",
  directoryPlaceholder: "选择或输入您的 Obsidian 笔记文件夹路径...",
  browse: "浏览",
  download: "1. 下载视频",
  transcribe: "2. 转录视频",
  all: "自动：下载并转录",
  stop: "停止任务",
  forceMode: "高级：强制覆盖",
  working: "工作中...",
  taskCompleted: "--- 任务成功完成 ---",
  taskCompletedWithErrors: "--- 任务完成但有错误 ---",
  requestStop: "正在请求取消任务...",
  failedToStop: "停止任务失败",
  pleaseSelectDirectory: "请先选择目标目录。",
  startTask: "> 开始任务: path",
  forceModeSuffix: " (强制模式)",
  taskStarted: "已启动 ClipMind 任务进程",

  // Settings window
  settings: "设置",
  settingsDescription: "配置语言和下载器访问。",
  general: "通用",
  appSettings: "应用程序设置和更新",
  language: "语言",
  languageDescription: "选择您偏好的语言。",
  followSystem: "跟随系统",
  english: "English",
  chinese: "中文",
  version: "版本",
  checkForUpdates: "检查更新",
  checking: "检查中…",
  upToDate: "您正在使用最新版本",
  updateAvailable: "发现新版本",
  downloadUpdate: "下载更新",
  dismiss: "忽略",
  updateCheckFailed: "检查更新失败",
  downloaderCookies: "下载器 Cookie",
  downloaderCookiesDescription: "无需编辑配置文件，即可粘贴小红书和抖音的浏览器 Cookie。",
  xiaohongshuCookie: "小红书 Cookie",
  douyinCookie: "抖音 Cookie",
  pasteXiaohongshuCookie: "在此粘贴 xiaohongshu.com 的 Cookie",
  pasteDouyinCookie: "在此粘贴 douyin.com 的 Cookie",
  saveCookies: "保存 Cookie",
  configured: "已配置",
  notSet: "未设置",
  failedToReadSettings: "读取设置失败",
  pasteAtLeastOneCookie: "请先粘贴至少一个 Cookie。",
  saving: "保存中...",
  cookiesSaved: "已保存。新工作流运行将使用更新后的 Cookie。",

  // Dialogs
  aboutTitle: "关于 ClipMind",
  aboutMessage: "ClipMind v{version}\n\n用于 Obsidian 的自动化媒体同步和 WhisperX 转录。",
  updateAvailableTitle: "有可用更新",
  updateAvailableMessage: "ClipMind 新版本可用: {latest}\n\n您当前使用的是 {current}。\n\n是否打开下载页面？",

  // Errors
  failedChooseFolder: "选择文件夹失败",
  failedGetVersionInfo: "获取版本信息失败",
  failedToStartTask: "启动 Python 任务失败",
  taskAlreadyRunning: "ClipMind 任务正在运行中。",
  taskStateLockError: "任务状态锁已损坏。",
  taskMonitorStopped: "任务监视器因错误停止。",
  directoryNotValid: "不是有效目录。",
  unknownTask: "未知任务",
  stopOrWaitTask: "更改下载器 Cookie 前请先停止或等待当前任务。",

  // Misc
  dataDirectory: "数据目录",
  logsDirectory: "日志目录",
  checkingForUpdates: "正在检查更新...",
  systemReady: "> 系统已初始化，准备就绪。",
  chooseFolder: "选择文件夹",
};

export const messages: Record<Exclude<Language, "system">, Messages> = {
  en,
  zh,
};
