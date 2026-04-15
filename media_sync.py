#!/usr/bin/env python3
import os
import re
import shutil
import subprocess
import sys

XHS_DOWNLOADER_DIR = "/Users/emily/Documents/Code/XHS-Downloader"
DOUK_DOWNLOADER_DIR = "/Users/emily/Documents/Code/XHS-Downloader/DouK-Downloader"
DOWNLOAD_DIR = "/Users/emily/Downloads/自媒体视频下载"

# Regex handles variations of the URL
URL_REGEX = re.compile(r'(https?://(?:www\.)?xiaohongshu\.com/[^\s)\"]+|http://xhslink\.com/[^\s)\"]+|https?://v\.douyin\.com/[^\s)\"]+|https?://(?:www\.)?douyin\.com/[^\s)\"]+)')

def main():
    if len(sys.argv) > 1:
        # Join all argument parts together in case the user forgot to wrap spaces in quotes
        raw_path = " ".join(sys.argv[1:])
        cwd = os.path.abspath(raw_path)
        if not os.path.isdir(cwd):
            print(f"❌ Error: '{cwd}' is not a valid directory.")
            return
    else:
        cwd = os.getcwd()
        
    print(f"🔍 Scanning for Markdown files in: {cwd}")
    
    # Ensure download dir exists for baseline
    if not os.path.exists(DOWNLOAD_DIR):
        os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    
    md_files = [f for f in os.listdir(cwd) if f.endswith('.md')]
    if not md_files:
        print("❌ No markdown files found in current directory.")
        return

    total_downloads = 0

    for md_file in md_files:
        filepath = os.path.join(cwd, md_file)
        
        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            
        modified = False
        new_lines = []
        
        for i, line in enumerate(lines):
            new_lines.append(line)
            
            urls = URL_REGEX.findall(line)
            if not urls:
                continue
                
            # Iterate through all detected URLs on this line
            # Often it's just 1, but we handle multiple if they happen
            for url in urls:
                # Basic Idempotency: Check if there's already an embed block nearby
                already_embedded = False
                for j in range(i+1, min(i+10, len(lines))):
                    strip_line = lines[j].strip()
                    if not strip_line:
                        continue
                    if "![[图片/" in strip_line or "![[视频/" in strip_line or "Notion/共享附件" in strip_line:
                        already_embedded = True
                        continue # Check next lines in case of multiple embeds
                    else:
                        # Hit some other unrelated text (like headers or previous text), stop checking!
                        break
                
                if already_embedded:
                    print(f"⏭  Skipping: Embeds already detected near: {url}")
                    continue
                    
                print(f"\n⏳ Downloading: {url} from {md_file}...")
                
                # Snapshot state
                before_files = set(os.listdir(DOWNLOAD_DIR))
                
                # Run Downloader
                try:
                    is_douyin = "douyin.com" in url.lower()
                    if is_douyin:
                        douyin_script_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "douyin_dl.py")
                        res = subprocess.run(
                            [os.path.join(DOUK_DOWNLOADER_DIR, ".venv/bin/python"), douyin_script_path, url],
                            cwd=DOUK_DOWNLOADER_DIR,
                            capture_output=True,
                            text=True
                        )
                    else:
                        res = subprocess.run(
                            [os.path.join(XHS_DOWNLOADER_DIR, ".venv/bin/python"), "main.py", "--url", url],
                            cwd=XHS_DOWNLOADER_DIR,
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
                embeds = []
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
                    embeds.append(f"![[{folder_name}/{fname}]]\n")
                
                # Attach to target array
                if embeds:
                    modified = True
                    for embed in embeds:
                        new_lines.append(embed)

        if modified:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.writelines(new_lines)
            print(f"✍️  Applied embed links back directly into: {md_file}")

    print(f"\n🎉 Sync completed! Total new media items synced: {total_downloads}")

if __name__ == "__main__":
    main()
