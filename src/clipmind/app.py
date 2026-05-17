import os
import sys
import threading
import webview
import traceback
import queue

try:
    from . import media_sync, transcribe
except ImportError:
    import media_sync
    import transcribe

# A thread-safe queue to pass UI updates from background threads to the main webview thread
ui_queue = queue.Queue()

class TaskStoppedError(Exception):
    pass

class Api:
    def __init__(self):
        self.window = None
        self.stop_event = threading.Event()

    def stop_task(self):
        self.log("⚠️ Stopping task... Please wait.")
        self.stop_event.set()

    def check_stop(self):
        if self.stop_event.is_set():
            raise TaskStoppedError("Task stopped by user.")

    def set_window(self, window):
        self.window = window
        # Start the queue processor
        self.process_queue()

    def process_queue(self):
        """Continuously check the queue for UI updates and execute them."""
        def worker():
            while True:
                task = ui_queue.get()
                if self.window:
                    self.window.evaluate_js(task)
                ui_queue.task_done()
        threading.Thread(target=worker, daemon=True).start()

    def choose_folder(self):
        if not self.window:
            return
        
        def run_dialog():
            import subprocess
            try:
                # Use macOS native folder dialog via applescript, completely independent of pywebview threading!
                cmd = ['osascript', '-e', 'POSIX path of (choose folder with prompt "Select target directory")']
                result = subprocess.check_output(cmd, stderr=subprocess.DEVNULL).decode('utf-8').strip()
                if result:
                    ui_queue.put(f"window.setPath(`{result}`);")
            except subprocess.CalledProcessError:
                # User cancelled the dialog
                pass
            except Exception as e:
                self.log(f"Dialog error: {e}")

        # Run the dialog in a separate thread to avoid blocking anything
        threading.Thread(target=run_dialog, daemon=True).start()

    def log(self, msg):
        # Escape backticks and backslashes for JS string
        safe_msg = str(msg).replace('\\', '\\\\').replace('`', '\\`').replace('\n', '\\n')
        ui_queue.put(f"window.logMessage(`{safe_msg}`);")

    def progress(self, current, total, text=""):
        safe_text = str(text).replace('\\', '\\\\').replace('`', '\\`')
        ui_queue.put(f"window.updateProgress({current}, {total}, `{safe_text}`);")

    def start_download(self, target_path, force=False):
        self.stop_event.clear()
        def run():
            try:
                # Capture stdout
                old_stdout = sys.stdout
                sys.stdout = StdoutRedirector(self.log)
                
                # Execute refactored media_sync
                media_sync.sync_directory(target_path, self.progress, self.check_stop, force)
                
                ui_queue.put("window.taskFinished(true);")
            except TaskStoppedError:
                self.log("🛑 Download cancelled.")
                ui_queue.put("window.taskFinished(false);")
            except Exception as e:
                self.log(f"❌ Error: {traceback.format_exc()}")
                ui_queue.put("window.taskFinished(false);")
            finally:
                sys.stdout = old_stdout

        threading.Thread(target=run, daemon=True).start()

    def start_transcribe(self, target_path, force=False):
        self.stop_event.clear()
        def run():
            try:
                old_stdout = sys.stdout
                sys.stdout = StdoutRedirector(self.log)
                
                # Single transcription runs are intentionally idempotent.
                transcribe.transcribe_directory(target_path, self.progress, False, self.check_stop)
                
                ui_queue.put("window.taskFinished(true);")
            except TaskStoppedError:
                self.log("🛑 Transcription cancelled.")
                ui_queue.put("window.taskFinished(false);")
            except Exception as e:
                self.log(f"❌ Error: {traceback.format_exc()}")
                ui_queue.put("window.taskFinished(false);")
            finally:
                sys.stdout = old_stdout

        threading.Thread(target=run, daemon=True).start()

    def start_all(self, target_path, force=False):
        self.stop_event.clear()
        def run():
            try:
                old_stdout = sys.stdout
                sys.stdout = StdoutRedirector(self.log)
                
                self.log("🚀 Starting Auto-Workflow: Download then Transcribe")
                
                self.log("\n================ STEP 1: DOWNLOAD ================")
                media_sync.sync_directory(target_path, self.progress, self.check_stop, force)
                
                self.check_stop()
                
                self.log("\n================ STEP 2: TRANSCRIBE ================")
                transcribe.transcribe_directory(target_path, self.progress, force, self.check_stop)
                
                ui_queue.put("window.taskFinished(true);")
            except TaskStoppedError:
                self.log("🛑 Auto-Workflow cancelled.")
                ui_queue.put("window.taskFinished(false);")
            except Exception as e:
                self.log(f"❌ Error: {traceback.format_exc()}")
                ui_queue.put("window.taskFinished(false);")
            finally:
                sys.stdout = old_stdout

        threading.Thread(target=run, daemon=True).start()

class StdoutRedirector:
    def __init__(self, log_func):
        self.log_func = log_func
        self.buffer = ""

    def write(self, text):
        if not text:
            return
        self.buffer += text
        if '\n' in self.buffer:
            lines = self.buffer.split('\n')
            for line in lines[:-1]:
                # Don't log purely empty lines to keep it clean
                if line.strip() or True: 
                    self.log_func(line)
            self.buffer = lines[-1]
            
        # Also log tqdm output which often uses carriage return without newline
        if '\r' in self.buffer:
            parts = self.buffer.split('\r')
            if parts[-1].strip():
                self.log_func(parts[-1].strip())
            self.buffer = ""

    def flush(self):
        if self.buffer:
            self.log_func(self.buffer)
            self.buffer = ""

def main():
    api = Api()
    
    # Get absolute path to gui.html
    html_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gui.html')
    
    window = webview.create_window(
        'ClipMind Media & Transcription Workflow', 
        url=f'file://{html_path}', 
        js_api=api,
        width=900,
        height=700,
        min_size=(600, 500)
    )
    api.set_window(window)
    webview.start()

if __name__ == '__main__':
    main()
