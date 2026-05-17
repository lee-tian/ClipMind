#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import sys
import json
import hashlib
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
XHS_DOWNLOADER_DIR = PROJECT_ROOT / "vendor" / "xhs-downloader"
DOUK_DOWNLOADER_DIR = PROJECT_ROOT / "vendor" / "douk-downloader"
DOWNLOAD_DIR = "/Users/emily/Downloads/自媒体视频下载"
TEXT_NOTE_SUFFIXES = {".md", ".txt"}

HISTORY_FILE = Path.home() / ".media-sync" / "history.json"

def load_history():
    if HISTORY_FILE.exists():
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            pass
    return {}

def save_history(history):
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

# Regex handles variations of the URL
URL_REGEX = re.compile(r'(https?://(?:www\.)?xiaohongshu\.com/[^\s()\[\]\"]+|https?://(?:www\.)?xhslink\.com/[^\s()\[\]\"]+|https?://v\.douyin\.com/[^\s()\[\]\"]+|https?://(?:www\.)?douyin\.com/[^\s()\[\]\"]+)')
MEDIA_EMBED_REGEX = re.compile(r'!\[\[(?:[^\]]*/)?(?:图片|视频)/')

def find_vault_root(path):
    path = Path(path).resolve()
    current = path if path.is_dir() else path.parent
    matches = []
    for candidate in [current, *current.parents]:
        if (candidate / ".obsidian").is_dir():
            matches.append(candidate)
    return matches[-1] if matches else current

def obsidian_embed_path(path, vault_root):
    return Path(path).resolve().relative_to(Path(vault_root).resolve()).as_posix()

def build_embed_block(folder_name, fname, cwd, vault_root):
    embed_path = obsidian_embed_path(Path(cwd) / folder_name / fname, vault_root)
    if folder_name == "视频":
        title = Path(fname).stem
        return [f"\n### {title}\n", f"![[{embed_path}]]\n"]
    return [f"![[{embed_path}]]\n"]

def sync_directory(cwd, progress_callback=None, stop_callback=None, force=False):
    vault_root = find_vault_root(cwd)
    print(f"🔍 Scanning for text note files in: {cwd}")
    
    # Ensure download dir exists for baseline
    if not os.path.exists(DOWNLOAD_DIR):
        os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    
    note_files = [
        f for f in os.listdir(cwd)
        if Path(f).suffix.lower() in TEXT_NOTE_SUFFIXES
    ]
    if not note_files:
        print("❌ No .md or .txt files found in current directory.")
        return

    total_downloads = 0
    total_files = len(note_files)

    for file_index, note_file in enumerate(note_files):
        if stop_callback:
            stop_callback()
        if progress_callback:
            progress_callback(file_index, total_files, f"Scanning {note_file}...")
        
        filepath = os.path.join(cwd, note_file)
        
        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            
        modified = False
        new_lines = []
        
        for i, line in enumerate(lines):
            new_lines.append(line)
            
            urls = list(set(URL_REGEX.findall(line)))
            if not urls:
                continue
                
            # Iterate through all detected URLs on this line
            # Often it's just 1, but we handle multiple if they happen
            for url in urls:
                if stop_callback:
                    stop_callback()
                
                # Basic Idempotency: Check if there's already an embed block nearby
                if not force:
                    already_embedded = False
                    for j in range(i+1, min(i+10, len(lines))):
                        strip_line = lines[j].strip()
                        if MEDIA_EMBED_REGEX.search(strip_line) or "Notion/共享附件" in strip_line:
                            already_embedded = True
                            break
                    
                    if already_embedded:
                        print(f"⏭  Skipping: Embeds already detected near: {url}")
                        continue
                        
                # Not embedded nearby. Check history to avoid re-downloading
                url_hash = hashlib.sha256(url.encode()).hexdigest()[:16]
                history = load_history()
                cached_fname = history.get(url_hash)
                
                embeds = []
                
                if not force and cached_fname:
                    vid_path = os.path.join(cwd, '视频', cached_fname)
                    pic_path = os.path.join(cwd, '图片', cached_fname)
                    if os.path.exists(vid_path):
                        print(f"⏭  Found in history! Using existing video: {cached_fname}")
                        embeds.extend(build_embed_block("视频", cached_fname, cwd, vault_root))
                    elif os.path.exists(pic_path):
                        print(f"⏭  Found in history! Using existing picture: {cached_fname}")
                        embeds.extend(build_embed_block("图片", cached_fname, cwd, vault_root))
                    else:
                        print(f"⚠️ History found but file missing on disk. Re-downloading...")
                    
                if not embeds:
                    print(f"\n⏳ Downloading: {url} from {note_file}...")
                    
                    # Snapshot state
                    before_files = set(os.listdir(DOWNLOAD_DIR))
                    
                    # Run Downloader
                    try:
                        is_douyin = "douyin.com" in url.lower()
                        if is_douyin:
                            douyin_script_path = Path(__file__).resolve().parent / "douyin_dl.py"
                            res = subprocess.run(
                                [str(DOUK_DOWNLOADER_DIR / ".venv/bin/python"), str(douyin_script_path), url],
                                cwd=str(DOUK_DOWNLOADER_DIR),
                                capture_output=True,
                                text=True
                            )
                        else:
                            res = subprocess.run(
                                [str(XHS_DOWNLOADER_DIR / ".venv/bin/python"), "main.py", "--url", url],
                                cwd=str(XHS_DOWNLOADER_DIR),
                                capture_output=True,
                                text=True
                            )
                        # Downloader often returns 0 even on parse errors. We check the outcome files context anyway.
                    except subprocess.CalledProcessError as e:
                        print(f"❌ Download failed for {url}")
                        print(f"Details: {e.stderr}")
                        continue
                        
                    # Snapshot after
                    after_files = set(os.listdir(DOWNLOAD_DIR))
                    new_files = after_files - before_files
                    
                    if not new_files:
                        print(f"⚠️ No new files detected. The link might be expired, private, or already fetched.")
                        print(f"Script output snippet: {res.stdout[-100:].strip() if res.stdout else 'No output'}")
                        continue
                        
                    print(f"✅ Found {len(new_files)} new files for {url}.")
                    total_downloads += len(new_files)
                    
                    # Relocate files
                    for original_fname in new_files:
                        if original_fname.endswith('.db') or original_fname.endswith('.log') or original_fname.startswith('.'):
                            continue

                        src_path = os.path.join(DOWNLOAD_DIR, original_fname)

                        # Sanitize filename to prevent Obsidian embed bugs (e.g., # being treated as a heading anchor)
                        fname = re.sub(r'[#|^\[\]\\]+', '_', original_fname)

                        if fname.lower().endswith(('.mp4', '.mov', '.avi')):
                            dest_folder = os.path.join(cwd, '视频')
                            folder_name = '视频'
                        else:
                            dest_folder = os.path.join(cwd, '图片')
                            folder_name = '图片'

                        os.makedirs(dest_folder, exist_ok=True)
                        dest_path = os.path.join(dest_folder, fname)

                        # Handle name collisions edge case
                        if os.path.exists(dest_path):
                            if force:
                                os.remove(dest_path)
                                print(f"  Overwriting existing file: {dest_path}")
                            else:
                                base, ext = os.path.splitext(fname)
                                counter = 1
                                while True:
                                    new_fname = f"{base}_{counter}{ext}"
                                    dest_path = os.path.join(dest_folder, new_fname)
                                    if not os.path.exists(dest_path):
                                        fname = new_fname
                                        break
                                    counter += 1

                        shutil.move(src_path, dest_path)
                        embeds.extend(build_embed_block(folder_name, fname, cwd, vault_root))

                        # Update history
                        history[url_hash] = fname
                        save_history(history)
                
                # Attach to target array
                if embeds:
                    modified = True
                    for embed in embeds:
                        new_lines.append(embed)

        if modified:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.writelines(new_lines)
            print(f"✍️  Applied embed links back directly into: {note_file}")

    if progress_callback:
        progress_callback(total_files, total_files, "Sync Complete!")

    print(f"\n🎉 Sync completed! Total new media items synced: {total_downloads}")

def main():
    if len(sys.argv) > 1:
        raw_path = " ".join(sys.argv[1:])
        cwd = os.path.abspath(raw_path)
        if not os.path.isdir(cwd):
            print(f"❌ Error: '{cwd}' is not a valid directory.")
            return
    else:
        cwd = os.getcwd()
    sync_directory(cwd)

if __name__ == "__main__":
    main()
