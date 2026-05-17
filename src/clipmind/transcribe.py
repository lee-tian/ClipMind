#!/usr/bin/env python3
"""
transcribe.py — 扫描笔记里的 ![[视频/...]] embed，调用 WhisperX 转录，
                把转录写入 文案/xxx.md，并在笔记里追加 ![[文案/xxx.md]]。

用法:
    python transcribe.py [目录]        # 默认当前目录
    python transcribe.py --force [目录] # 即使转录文件已存在也重跑
    python transcribe.py --device cpu [目录]

依赖:
    pip install whisperx
    brew install ffmpeg   (macOS)

说明:
- 设备自动检测: cuda 可用就用 cuda(float16)，否则 cpu(int8)。
  Apple Silicon 的 MPS 在 WhisperX (faster-whisper 后端) 上不支持，
  默认会落到 cpu + int8 量化，M 系列芯片上速度可以接受。
- 幂等: 已存在的 文案/{stem}.md 默认跳过 (--force 强制覆盖)；
        笔记里若已经有 ![[文案/{stem}.md]] 也不会重复插入。
- 无语音检测: 总语音时长 < 2 秒 或 < 视频时长 5%，标为 no_speech，
              避免 WhisperX 在纯 BGM 视频上产生幻觉。
"""
import argparse
import datetime as dt
import os
import re
import sys
import threading
import time
from pathlib import Path

# ---- 配置 ----
TRANSCRIPT_FOLDER = "文案"
VIDEO_FOLDER = "视频"
TEXT_NOTE_SUFFIXES = {".md", ".txt"}
DEFAULT_MODEL = "large-v3"
LANGUAGE = "zh"
# 给 Whisper 一段带标点的中文样本作为风格提示，能显著提升中文转录的标点输出率
INITIAL_PROMPT = (
    "以下是普通话的转录。"
    "你好，欢迎收看。今天我们来聊一聊这个话题，希望对你有帮助。"
    "首先，我会介绍一下背景。然后，我们看看具体的例子。"
)
NO_SPEECH_MIN_DURATION = 2.0   # 秒
NO_SPEECH_MIN_RATIO = 0.05     # 占总时长比例

# 中文断句：先按句末标点切，没有再退回到逗号/分号
SENTENCE_END_RE = re.compile(r'([。！？!?])')
SECONDARY_BREAK_RE = re.compile(r'([，；,;])')

VIDEO_EMBED_REGEX = re.compile(
    r'!\[\[(?:[^\]]*/)?' + re.escape(VIDEO_FOLDER) + r'/([^/\]]+\.(?:mp4|mov|avi|MP4|MOV|AVI))\]\]'
)
URL_REGEX = re.compile(
    r'(https?://(?:www\.)?xiaohongshu\.com/[^\s)\"]+'
    r'|https?://(?:www\.)?xhslink\.com/[^\s)\"]+'
    r'|https?://v\.douyin\.com/[^\s)\"]+'
    r'|https?://(?:www\.)?douyin\.com/[^\s)\"]+)'
)


def format_timestamp(seconds):
    if seconds is None:
        return "??:??"
    m = int(seconds // 60)
    s = int(seconds % 60)
    return f"{m:02d}:{s:02d}"


def _split_on_pattern(text, pattern):
    """按 regex 拆分，把标点附回到前一段，返回非空片段列表。"""
    parts = pattern.split(text)
    out = []
    i = 0
    while i < len(parts):
        chunk = parts[i]
        if i + 1 < len(parts):
            chunk += parts[i + 1]  # 把标点贴回去
            i += 2
        else:
            i += 1
        chunk = chunk.strip()
        if chunk:
            out.append(chunk)
    return out


def split_into_sentences(text):
    """优先按句末标点切，没有就退回逗号/分号；都没有就整段返回。"""
    text = (text or "").strip()
    if not text:
        return []
    primary = _split_on_pattern(text, SENTENCE_END_RE)
    if len(primary) > 1:
        return primary
    if SECONDARY_BREAK_RE.search(text):
        return _split_on_pattern(text, SECONDARY_BREAK_RE)
    return [text]


def expand_segments(segments):
    """把每个 segment 按句号切成多句，时间戳按字符比例插值。"""
    out = []
    for seg in segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        start = seg.get("start", 0) or 0
        end = seg.get("end", start) or start
        sentences = split_into_sentences(text)
        if len(sentences) <= 1:
            out.append({"start": start, "end": end, "text": text})
            continue
        total_chars = sum(len(s) for s in sentences) or 1
        span = max(0.0, end - start)
        cum = 0
        for s in sentences:
            s_chars = len(s)
            s_start = start + span * cum / total_chars
            s_end = start + span * (cum + s_chars) / total_chars
            cum += s_chars
            out.append({"start": s_start, "end": s_end, "text": s})
    return out


def detect_device():
    """优先 CUDA, 否则 CPU。WhisperX 后端 faster-whisper 不支持 MPS。"""
    try:
        import torch
        if torch.cuda.is_available():
            return "cuda", "float16"
    except ImportError:
        pass
    return "cpu", "int8"


def find_source_url(lines, video_line_idx, lookback=5):
    """在视频 embed 所在行及之前 lookback 行内查找小红书/抖音 URL。"""
    for i in range(video_line_idx, max(-1, video_line_idx - lookback), -1):
        if i < 0 or i >= len(lines):
            continue
        m = URL_REGEX.search(lines[i])
        if m:
            return m.group(0)
    return ""


def robust_load_audio(file: str, sr: int = 16000):
    """
    Load audio using ffmpeg. Bypasses whisperx.load_audio's strict check=True
    so that if a video file is partially corrupted (ffmpeg exits with error),
    it still returns the valid audio frames extracted up to the error.
    """
    import subprocess
    import numpy as np
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-threads", "0",
        "-i", str(file),
        "-f", "s16le",
        "-ac", "1",
        "-acodec", "pcm_s16le",
        "-ar", str(sr),
        "-"
    ]
    out = subprocess.run(cmd, capture_output=True)
    if len(out.stdout) == 0:
        raise RuntimeError(f"Failed to load audio: ffmpeg exited with {out.returncode}\n{out.stderr.decode('utf-8')}")
    
    # Return whatever audio was successfully decoded despite potential stream errors
    return np.frombuffer(out.stdout, np.int16).flatten().astype(np.float32) / 32768.0


def transcribe_video(video_path, model, batch_size, device="cpu"):
    """运行 WhisperX 并显示一个基于时长估算的进度条。
    返回 (segments, duration, no_speech, error)。
    """
    import whisperx
    try:
        # 先加载音频（拿到时长后才能算进度）
        print(f"  📥 解码音频 ...", end="", flush=True)
        t0 = time.time()
        audio = robust_load_audio(str(video_path))
        duration = len(audio) / 16000.0
        print(f" 完成 ({duration:.1f}s 音频, {time.time() - t0:.1f}s)")

        # 设备速度估算: GPU 约 0.2x 实时, CPU int8 约 2.5x 实时
        speed_factor = 0.2 if device == "cuda" else 2.5
        est_total = max(5.0, duration * speed_factor)

        # 在后台线程跑转录，主线程刷新进度条
        result_box = {}
        done = threading.Event()

        def worker():
            try:
                result_box["data"] = model.transcribe(
                    audio, batch_size=batch_size, language=LANGUAGE
                )
            except Exception as exc:
                result_box["error"] = exc
            finally:
                done.set()

        t = threading.Thread(target=worker, daemon=True)
        t.start()

        try:
            from tqdm import tqdm
            with tqdm(
                total=100,
                desc=f"  🎙  转录中",
                bar_format="{desc} |{bar}| {n_fmt}% (已用 {elapsed}, 估剩 {remaining})",
                ncols=80,
            ) as pbar:
                start = time.time()
                while not done.is_set():
                    time.sleep(0.3)
                    elapsed = time.time() - start
                    # 时间估算驱动进度，封顶 95%，留给实际结束跳到 100%
                    pct = min(95, int(100 * elapsed / est_total))
                    pbar.n = pct
                    pbar.refresh()
                pbar.n = 100
                pbar.refresh()
        except ImportError:
            # 没装 tqdm: 退回到简单的"已用 Ns"打印
            start = time.time()
            while not done.is_set():
                time.sleep(1)
                print(f"\r  🎙  转录中 ... 已用 {int(time.time() - start)}s",
                      end="", flush=True)
            print()

        t.join()

        if "error" in result_box:
            exc = result_box["error"]
            return None, duration, False, f"{type(exc).__name__}: {exc}"

        result = result_box["data"]
        segments = result.get("segments", []) or []
        total_speech = sum(
            max(0.0, (seg.get("end", 0) or 0) - (seg.get("start", 0) or 0))
            for seg in segments
        )
        no_speech = (
            total_speech < NO_SPEECH_MIN_DURATION
            or (duration > 0 and total_speech / duration < NO_SPEECH_MIN_RATIO)
        )
        return segments, duration, no_speech, None
    except Exception as e:
        return None, 0.0, False, f"{type(e).__name__}: {e}"


def write_transcript_md(out_path, video_filename, source_url,
                        duration, segments, no_speech, error, model_name):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    status = "failed" if error else ("no_speech" if no_speech else "ok")

    lines = ["---"]
    if source_url:
        lines.append(f"source_url: {source_url}")
    lines.append(f"video_file: {video_filename}")
    lines.append(f"duration: {duration:.1f}s")
    lines.append(f"transcribed_at: {now}")
    lines.append(f"model: whisperx-{model_name}")
    lines.append(f"status: {status}")
    lines.append("---")
    lines.append("")
    lines.append("# 视频转录")
    lines.append("")

    if error:
        lines.append(f"⚠️ 转录失败：{error}")
    elif no_speech:
        lines.append("（视频无语音内容，可能为纯 BGM / 纯字幕视频）")
    else:
        for seg in expand_segments(segments):
            ts = format_timestamp(seg.get("start"))
            text = (seg.get("text") or "").strip()
            if text:
                lines.append(f"[{ts}] {text}")

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def find_vault_root(path):
    """Return the outermost Obsidian vault root for path, falling back to path."""
    path = Path(path).resolve()
    current = path if path.is_dir() else path.parent
    matches = []
    for candidate in [current, *current.parents]:
        if (candidate / ".obsidian").is_dir():
            matches.append(candidate)
    return matches[-1] if matches else current


def obsidian_embed_path(path, vault_root):
    return Path(path).resolve().relative_to(Path(vault_root).resolve()).as_posix()


def video_title(video_filename):
    return Path(video_filename).stem


def video_heading(video_filename):
    return f"### {video_title(video_filename)}"


def transcript_embed(transcript_path, vault_root):
    return f"![[{obsidian_embed_path(transcript_path, vault_root)}]]"


def legacy_transcript_embed(video_filename):
    stem = Path(video_filename).stem
    return f"![[{TRANSCRIPT_FOLDER}/{stem}.md]]"


def find_video_embed_line(lines, video_filename, fallback_idx=None):
    pattern = re.compile(
        r'!\[\[(?:[^\]]*/)?' + re.escape(VIDEO_FOLDER) + r'/' + re.escape(video_filename) + r'\]\]'
    )
    if fallback_idx is not None and 0 <= fallback_idx < len(lines) and pattern.search(lines[fallback_idx]):
        return fallback_idx
    for i, line in enumerate(lines):
        if pattern.search(line):
            return i
    return fallback_idx


def already_has_video_heading(lines, video_line_idx, video_filename, lookback=3):
    """检查视频 embed 前方是否已有对应标题。"""
    expected = video_heading(video_filename)
    for j in range(video_line_idx - 1, max(-1, video_line_idx - lookback - 1), -1):
        stripped = lines[j].strip()
        if not stripped:
            continue
        return stripped == expected
    return False


def find_transcript_embed_line(lines, video_line_idx, embed_str, lookahead=10):
    for j in range(video_line_idx, min(video_line_idx + lookahead + 1, len(lines))):
        if embed_str in lines[j]:
            return j
    return None


def find_legacy_transcript_embed_line(lines, video_line_idx, legacy_embed_str, lookahead=10):
    for j in range(video_line_idx, min(video_line_idx + lookahead + 1, len(lines))):
        if legacy_embed_str in lines[j]:
            return j
    return None


def note_structure_edits(lines, line_idx, video_fname, transcript_path, vault_root):
    edits = []
    if not already_has_video_heading(lines, line_idx, video_fname):
        edits.append(("before", line_idx, "\n" + video_heading(video_fname) + "\n"))

    embed_str = transcript_embed(transcript_path, vault_root)
    legacy_embed_str = legacy_transcript_embed(video_fname)
    if find_transcript_embed_line(lines, line_idx, embed_str) is not None:
        return edits

    legacy_idx = find_legacy_transcript_embed_line(lines, line_idx, legacy_embed_str)
    if legacy_idx is not None:
        edits.append(("replace", legacy_idx, embed_str + "\n"))
    else:
        edits.append(("after", line_idx, "\n" + embed_str + "\n"))
    return edits


def apply_note_structure_edits(lines, edits):
    if not edits:
        return False

    # 从下往上插入，避免索引漂移；同一行先插入 after，再插入 before。
    priority = {"after": 2, "replace": 1, "before": 0}
    for where, idx, text in sorted(edits, key=lambda x: (-x[1], -priority[x[0]])):
        if where == "after":
            if not lines[idx].endswith("\n"):
                lines[idx] = lines[idx] + "\n"
            lines.insert(idx + 1, text)
        elif where == "replace":
            lines[idx] = text
        else:
            lines.insert(idx, text)
    return True


def transcribe_directory(directory, progress_callback=None, force=False, stop_callback=None):
    cwd = Path(directory).resolve()
    if not cwd.is_dir():
        print(f"❌ 目录不存在: {cwd}")
        return
    vault_root = find_vault_root(cwd)

    print(f"🔍 扫描目录: {cwd}")
    note_files = sorted([
        f for f in cwd.iterdir()
        if f.suffix.lower() in TEXT_NOTE_SUFFIXES and f.is_file()
    ])
    if not note_files:
        print("❌ 没有找到 .md 或 .txt 文件")
        return

    # ---- 第一遍: 收集所有需要转录的视频 ----
    work_items = []  # (md_file, line_idx, video_fname, source_url, video_path, transcript_path)
    structure_items = []  # (md_file, line_idx, video_fname)
    for md_file in note_files:
        try:
            content = md_file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            print(f"⚠️ 无法以 UTF-8 读取 {md_file.name}，跳过")
            continue
        lines = content.splitlines(keepends=True)
        for i, line in enumerate(lines):
            for m in VIDEO_EMBED_REGEX.finditer(line):
                video_fname = m.group(1)
                stem = Path(video_fname).stem
                transcript_path = cwd / TRANSCRIPT_FOLDER / f"{stem}.md"
                video_path = cwd / VIDEO_FOLDER / video_fname

                if not video_path.exists():
                    print(f"⚠️ 视频文件不存在: {video_path.name}")
                    continue
                if not force and transcript_path.exists():
                    print(f"⏭  跳过 (转录已存在): {video_fname}")
                    structure_items.append((md_file, i, video_fname))
                    continue
                src_url = find_source_url(lines, i)
                work_items.append((md_file, i, video_fname, src_url,
                                   video_path, transcript_path))

    by_note_structure = {}
    for item in structure_items:
        by_note_structure.setdefault(item[0], []).append(item)

    for md_file, items in by_note_structure.items():
        content = md_file.read_text(encoding="utf-8")
        lines = content.splitlines(keepends=True)
        edits = []
        for _, line_idx, video_fname in items:
            current_line_idx = find_video_embed_line(lines, video_fname, line_idx)
            if current_line_idx is None:
                print(f"⚠️ 无法在笔记中重新定位视频 embed: {video_fname}")
                continue
            stem = Path(video_fname).stem
            transcript_path = cwd / TRANSCRIPT_FOLDER / f"{stem}.md"
            edits.extend(note_structure_edits(lines, current_line_idx, video_fname, transcript_path, vault_root))
        if apply_note_structure_edits(lines, edits):
            md_file.write_text("".join(lines), encoding="utf-8")
            print(f"✍️  已补全文档结构: {md_file.name}")

    if not work_items:
        print("✅ 没有需要转录的视频。")
        if progress_callback:
            progress_callback(1, 1, "Transcription Complete!")
        return

    print(f"📋 需要转录 {len(work_items)} 个视频。")

    # ---- 加载 WhisperX 模型 ----
    device, compute_type = detect_device()
    print(f"🧠 加载 WhisperX 模型: {DEFAULT_MODEL} on {device} ({compute_type}) ...")

    try:
        import whisperx
    except ImportError:
        print("❌ 没有安装 whisperx。请先运行: pip install whisperx")
        sys.exit(1)

    try:
        model = whisperx.load_model(
            DEFAULT_MODEL, device,
            compute_type=compute_type, language=LANGUAGE,
            asr_options={"initial_prompt": INITIAL_PROMPT},
        )
    except Exception as e:
        print(f"❌ 加载模型失败: {e}")
        return

    # ---- 第二遍: 按笔记分组转录并回写 ----
    by_note = {}
    for item in work_items:
        by_note.setdefault(item[0], []).append(item)

    total_done = 0
    total_failed = 0
    total = len(work_items)
    counter = 0
    for md_file, items in by_note.items():
        # 重新读取笔记（其它进程可能改过）
        content = md_file.read_text(encoding="utf-8")
        lines = content.splitlines(keepends=True)

        edits = []
        for _, line_idx, video_fname, src_url, video_path, transcript_path in items:
            if stop_callback:
                stop_callback()
            counter += 1
            if progress_callback:
                progress_callback(counter, total, f"Transcribing {video_fname}...")
            print(f"\n⏳ [{counter}/{total}] 转录: {video_fname}")
            segments, duration, no_speech, error = transcribe_video(
                video_path, model, 16, device=device
            )
            write_transcript_md(
                transcript_path, video_fname, src_url, duration,
                segments or [], no_speech, error, DEFAULT_MODEL
            )

            if error:
                print(f"❌ 转录失败: {error}")
                total_failed += 1
            elif no_speech:
                print(f"🔇 无语音 (总语音 {sum_speech(segments):.1f}s / {duration:.1f}s)")
                total_done += 1
            else:
                print(f"✅ 完成 ({len(segments)} 段, {duration:.1f}s)")
                total_done += 1

            current_line_idx = find_video_embed_line(lines, video_fname, line_idx)
            if current_line_idx is None:
                print(f"⚠️ 无法在笔记中重新定位视频 embed: {video_fname}")
                continue
            edits.extend(note_structure_edits(lines, current_line_idx, video_fname, transcript_path, vault_root))

        if apply_note_structure_edits(lines, edits):
            md_file.write_text("".join(lines), encoding="utf-8")
            print(f"✍️  已写回 {md_file.name}")

    if progress_callback:
        progress_callback(total, total, "Transcription Complete!")
    print(f"\n🎉 完成: {total_done} 成功, {total_failed} 失败")

def main():
    parser = argparse.ArgumentParser(
        description="Transcribe video embeds in Markdown notes using WhisperX"
    )
    parser.add_argument("directory", nargs="?", default=os.getcwd(),
                        help="包含 .md / .txt 文件的目录 (默认当前目录)")
    parser.add_argument("--force", action="store_true",
                        help="即使 文案/{stem}.md 已存在也重跑")
    args = parser.parse_args()
    
    transcribe_directory(args.directory, force=args.force)


def sum_speech(segments):
    if not segments:
        return 0.0
    return sum(
        max(0.0, (seg.get("end", 0) or 0) - (seg.get("start", 0) or 0))
        for seg in segments
    )


if __name__ == "__main__":
    main()
