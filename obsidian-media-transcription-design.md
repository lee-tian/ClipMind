# Obsidian 媒体同步 + WhisperX 转录 设计文档

> 状态：草案 v0.1
> 作者：Terry
> 日期：2026-05-15

---

## 1. 背景

当前已有一个 media sync 脚本，作为独立后台进程运行。功能是：当用户在 Obsidian 笔记里粘贴小红书 / 抖音链接时，自动下载视频并附在链接下方。

本设计在此基础上扩展两项能力：

1. 调用 WhisperX 对视频做语音转录；
2. 把转录文案作为独立 `.md` 文件存放，并通过 Obsidian embed 引用到主笔记。

最终用户体验：粘贴链接 → 视频立即出现 → 转录在后台跑 → 完成后转录内容自动嵌入到笔记中视频下方。

---

## 2. 目标与非目标

### 2.1 目标

- 粘贴链接后，视频和转录占位符**同时立即**出现在笔记中。
- 转录在后台异步进行，不阻塞 Obsidian。
- 转录完成后自动把占位符替换为转录文件的 embed。
- 转录失败时在笔记中明确标记，方便后续重试。
- 视频和转录文件按主笔记归类，目录结构整洁。
- 同一个视频 URL 重复粘贴时**幂等**——不重复下载、不重复转录。

### 2.2 非目标（本期不做）

- 说话人分离（diarization）。
- 视频本身的剪辑、压缩或转码。
- Obsidian 笔记重命名时同步移动 attachments 文件夹（列入待决议问题）。
- 多语言混合识别的特殊优化（默认中文）。
- Web UI / 任务面板。

---

## 3. 系统架构

```
┌──────────────────────────────────────────────────────────────┐
│                       Obsidian Vault                          │
│                                                                │
│   note.md ──── 粘贴链接 ────────────────────┐                  │
│                                              ▼                 │
│                              ┌───────────────────────┐         │
│                              │  Watcher (现有脚本扩展) │         │
│                              └───────────┬───────────┘         │
└──────────────────────────────────────────┼─────────────────────┘
                                           │
              ┌────────────────────────────┼────────────────────────────┐
              ▼                            ▼                            ▼
     ┌─────────────────┐         ┌─────────────────┐         ┌─────────────────┐
     │ 视频下载器       │         │ 占位符注入器     │         │ 转录任务队列     │
     │ (xhs/douyin DL)│         │ (写入 note.md)  │         │ (持久化, SQLite) │
     └────────┬────────┘         └─────────────────┘         └────────┬────────┘
              │                                                       │
              ▼                                                       ▼
     attachments/{note-id}/                                  ┌─────────────────┐
       └── video-{vid}.mp4 ◄────────────────────────────────│ WhisperX Worker │
                                                             │ (本地 GPU)       │
                                                             │ large-v3 + VAD  │
                                                             └────────┬────────┘
                                                                      │
                                                                      ▼
                                                       attachments/{note-id}/
                                                         └── transcript-{vid}.md
                                                                      │
                                                                      ▼
                                                       ┌─────────────────────────┐
                                                       │ 占位符替换器              │
                                                       │ 把笔记里 UUID 注释        │
                                                       │ 替换为 ![[transcript]]   │
                                                       └─────────────────────────┘
```

### 3.1 主要组件

- **Watcher**：现有 media sync 的入口，扩展为同时调度下载和转录两条路径。
- **下载器**：保留现有逻辑，输出路径调整为新的目录规则。
- **占位符注入器**：在视频 embed 下方插入一行带 UUID 的 HTML 注释 + "⏳ 转录中..." 文本。
- **任务队列**：持久化（SQLite 即可），记录 `(video_url_hash, note_path, placeholder_uuid, status)`。即使脚本重启也能恢复。
- **WhisperX Worker**：消费队列，调用 WhisperX，输出转录文件。
- **占位符替换器**：把笔记里对应 UUID 的占位符行替换为 embed 或错误标记。

---

## 4. 详细设计

### 4.1 文件布局

主笔记 → attachments 文件夹的映射用**稳定 ID**而非笔记名：

```
vault/
├── notes/
│   └── 我的笔记.md                ← frontmatter 里有 note_id: n8x2k1
└── attachments/
    └── n8x2k1/
        ├── video-9a3f7c.mp4       ← shortuuid = hash(video_url)[:6]
        ├── video-2d1e8b.mp4
        ├── transcript-9a3f7c.md
        └── transcript-2d1e8b.md
```

笔记 frontmatter 自动注入：

```yaml
---
note_id: n8x2k1
---
```

如果笔记没有 `note_id`，脚本在首次处理时自动生成并写入。这样：

- 笔记重命名 → attachments 文件夹不动，引用不断；
- 同一笔记多个视频 → 文件名按视频 URL 哈希区分，不会撞；
- Untitled 笔记 → fallback 到 `attachments/_inbox/{date}/`，等用户重命名时再迁移（人工或后续工具）。

### 4.2 占位符与替换机制

**占位符格式**（单行）：

```markdown
<!-- transcript-job:9a3f7c --> ⏳ 转录中...
```

UUID 用视频 URL 的哈希前缀（同 4.1 里的 shortuuid），这样：

- 替换时正则锚定 `<!-- transcript-job:9a3f7c -->.*` 即可精确命中；
- 同一条笔记里多个"转录中"互不干扰；
- 即使用户手动编辑了占位符旁边的文字，UUID 注释也不会被破坏；
- UUID 同时也是产物文件名，前后一一对应。

**插入后的笔记片段示例**：

```markdown
https://www.xiaohongshu.com/explore/xxx

![[video-9a3f7c.mp4]]
<!-- transcript-job:9a3f7c --> ⏳ 转录中...
```

**完成后**：

```markdown
https://www.xiaohongshu.com/explore/xxx

![[video-9a3f7c.mp4]]
![[transcript-9a3f7c]]
```

**失败后**：

```markdown
<!-- transcript-job:9a3f7c --> ⚠️ 转录失败：CUDA out of memory（点击重试）
```

UUID 注释保留，便于后续 retry 命令重新发起。

### 4.3 幂等性

任务队列里每条 job 的主键是 `sha256(video_url)`。粘贴新链接时：

1. 计算 URL 哈希；
2. 若 `attachments/{note-id}/video-{hash}.mp4` 已存在 → 跳过下载；
3. 若 `transcript-{hash}.md` 已存在 → 跳过转录，直接在新笔记里插入 embed；
4. 若 transcript 不存在但 job 已在队列里（in_progress / queued）→ 复用现有 job，新笔记里也插入对应 UUID 的占位符，完成时一并替换两处。

**注意**：幂等的边界是 video URL 哈希，不是笔记。同一个视频粘贴到不同笔记，两边都会有 embed 指向同一份 transcript 文件——这是想要的行为。

### 4.4 WhisperX 配置

- 模型：`large-v3`
- 设备：本地 GPU（CUDA）
- 语言：默认 `zh`，不做自动检测（小红书 / 抖音 99% 是中文，关掉自动检测可省时间）
- batch_size：根据 VRAM 调整，初始 16
- compute_type：`float16`（GPU），如果 VRAM 紧张可 `int8_float16`
- 不启用 diarization
- 输出格式：纯文本 + 句级时间戳（保留时间戳即使主笔记不显示，转录 .md 文件里留着）

转录 .md 文件的内容模板：

```markdown
---
source_url: https://www.xiaohongshu.com/explore/xxx
video_file: video-9a3f7c.mp4
duration: 47.2s
transcribed_at: 2026-05-15T10:32:14
model: whisperx-large-v3
---

# 视频转录

[00:00] 大家好今天来分享一个超好用的小技巧
[00:04] 我之前一直用的是 ...
...
```

主笔记 embed 时只会显示正文部分（frontmatter 不渲染），既能看时间戳又不暴露元数据噪音。

### 4.5 VAD 预过滤（处理纯 BGM 视频）

抖音里大量纯 BGM + 字幕视频，WhisperX 在无人声音频上会幻觉出歌词或乱句。流程加一道 VAD：

1. 提取音轨为 16kHz mono wav；
2. 跑 Silero VAD（或 WhisperX 内置 `voice_activity_filter`）；
3. 若总人声时长 < 2 秒 或 < 视频总时长 5%，判定"无语音内容"；
4. 跳过 WhisperX，直接产出占位 transcript：

```markdown
---
source_url: ...
duration: 30.1s
transcribed_at: ...
status: no_speech
---

# 视频转录

（视频无语音内容，可能为纯 BGM / 纯字幕视频）
```

### 4.6 失败处理

失败分类与处理：

| 失败类型 | 标记 | 是否可自动重试 |
|---------|------|----------------|
| 下载失败（网络 / 反爬） | `⚠️ 视频下载失败` | 是，指数退避 3 次 |
| CUDA OOM | `⚠️ 转录失败：显存不足` | 是，降 batch_size 重试 |
| WhisperX 进程崩溃 | `⚠️ 转录失败：{stderr 摘要}` | 否，等用户手动重试 |
| 文件系统错误（写不进） | `⚠️ 写入失败：{path}` | 否 |

所有失败都保留 UUID 注释。提供一个 CLI 命令：

```bash
mediasync retry --note "notes/我的笔记.md"
# 或
mediasync retry --all-failed
```

### 4.7 待决议：笔记重命名 / 移动

当前设计用 `note_id` 解耦了笔记名和文件夹名，但 attachments 文件夹本身的位置仍然是固定的 `attachments/{note_id}/`。如果用户把笔记从 `notes/` 移到 `archive/`，attachments 文件夹不会跟着走。

两种处理方案，本期暂不实现，先记录：

- **方案 A**：监听 Obsidian 的文件移动事件（需要 Obsidian 插件配合），同步移动文件夹。
- **方案 B**：彻底放弃"笔记附近"的概念，所有 attachments 统一放 `attachments/` 根下，按 `note_id` 归类。文件夹永远不动。

倾向方案 B，简单稳定。本期就采用方案 B。

---

## 5. 实现路线图

分四个阶段，每个阶段都能独立验证。

### 阶段 1：链路打通（不接 WhisperX）

目标：验证占位符注入 → 后台替换的整条机制，用假转录数据。

- [ ] 扩展现有 watcher，识别粘贴事件后并行触发下载和占位符注入
- [ ] 在笔记 frontmatter 自动注入 `note_id`
- [ ] 实现占位符注入器（写入 UUID 注释行）
- [ ] 实现 SQLite 任务队列
- [ ] 实现一个 dummy worker：`sleep 5; echo "假转录内容"` 然后写文件
- [ ] 实现占位符替换器，把假转录文件 embed 进笔记

**验收**：粘贴链接 → 5 秒后笔记里出现假 transcript embed。

### 阶段 2：接入 WhisperX

- [ ] 在本地 GPU 上跑通 WhisperX large-v3
- [ ] 替换 dummy worker 为真实 WhisperX 调用
- [ ] 实现转录 .md 文件的格式化输出（带 frontmatter + 时间戳）
- [ ] Benchmark：30 秒、1 分钟、3 分钟视频的端到端延迟

**验收**：粘贴一个 1 分钟的小红书视频，能在合理时间内（< 30 秒）拿到准确转录。

### 阶段 3：鲁棒性

- [ ] 加 VAD 预过滤
- [ ] 加幂等检查（URL 哈希）
- [ ] 实现失败分类和标记
- [ ] 实现 retry CLI

**验收**：

- 粘贴一个纯 BGM 的抖音视频 → 转录显示"无语音内容"，不会有幻觉。
- 把同一个链接粘贴到两条不同笔记 → 只下载一次、只转录一次。
- 手动断网测试下载失败 → 笔记里出现错误标记 + 自动重试。

### 阶段 4（未来）

- 笔记移动事件监听（如果方案 B 用着不爽）
- 长视频（> 10 分钟）的分段策略
- Web 任务面板查看队列状态

---

## 6. 待决议问题（开始动手前最好确认）

| # | 问题 | 当前倾向 | 待你确认 |
|---|------|---------|----------|
| 1 | attachments 是否统一放在 vault 根下，不跟笔记走 | 是（方案 B） | ☐ |
| 2 | transcript .md 是否带时间戳 | 带，主笔记 embed 只显示正文 | ☐ |
| 3 | VAD 阈值定多少 | < 2 秒 或 < 5% 判无语音 | ☐ |
| 4 | 长视频是否要硬限制 | 不限制，但首版会 benchmark | ☐ |
| 5 | 现有 media sync 的具体技术栈 | 假设 Python，如果是 Node 需要调整队列实现选择 | ☐ |

按倾向来

---

## 7. 附录：核心数据结构

### 7.1 SQLite jobs 表

```sql
CREATE TABLE jobs (
    id              TEXT PRIMARY KEY,           -- = video_url_hash
    video_url       TEXT NOT NULL,
    video_path      TEXT,                       -- 下载完成后填
    transcript_path TEXT,                       -- 转录完成后填
    status          TEXT NOT NULL,              -- queued | downloading | transcribing | done | failed
    error_message   TEXT,
    retry_count     INTEGER DEFAULT 0,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP
);

CREATE TABLE placeholders (
    job_id        TEXT NOT NULL,
    note_path     TEXT NOT NULL,
    note_id       TEXT NOT NULL,
    placeholder_uuid TEXT NOT NULL,             -- = video_url_hash 前缀
    resolved      BOOLEAN DEFAULT 0,
    PRIMARY KEY (job_id, note_path)
);
```

一个 job 可以对应多个 placeholder（同一视频粘到多条笔记），完成时遍历所有未 resolved 的 placeholder 做替换。
