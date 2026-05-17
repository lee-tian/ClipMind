#!/usr/bin/env python3
import argparse
import contextlib
import json
import signal
import sys
import threading
import traceback
from pathlib import Path

from . import media_sync, transcribe


class TaskStoppedError(Exception):
    pass


class JsonLineEmitter:
    def __init__(self, stream):
        self.stream = stream
        self.lock = threading.Lock()

    def emit(self, event_type, **payload):
        event = {"type": event_type, **payload}
        with self.lock:
            self.stream.write(json.dumps(event, ensure_ascii=False) + "\n")
            self.stream.flush()

    def log(self, message, level="info"):
        text = str(message)
        if text:
            self.emit("log", level=level, message=text)

    def progress(self, current, total, text=""):
        self.emit("progress", current=current, total=total, text=text)


class StdoutToJsonLines:
    def __init__(self, emitter, level="info"):
        self.emitter = emitter
        self.level = level
        self.buffer = ""

    def write(self, text):
        if not text:
            return
        self.buffer += text
        while "\n" in self.buffer:
            line, self.buffer = self.buffer.split("\n", 1)
            self.emitter.log(line, self.level)
        if "\r" in self.buffer:
            parts = self.buffer.split("\r")
            for part in parts[:-1]:
                if part.strip():
                    self.emitter.log(part.strip(), self.level)
            self.buffer = parts[-1]

    def flush(self):
        if self.buffer:
            self.emitter.log(self.buffer, self.level)
            self.buffer = ""


class StopToken:
    def __init__(self):
        self.event = threading.Event()

    def request_stop(self, *_args):
        self.event.set()

    def check(self):
        if self.event.is_set():
            raise TaskStoppedError("Task stopped by user.")


def run_task(task, path, force, emitter, stop_token):
    if task == "download":
        media_sync.sync_directory(path, emitter.progress, stop_token.check, force)
        return
    if task == "transcribe":
        transcribe.transcribe_directory(path, emitter.progress, force, stop_token.check)
        return
    if task == "all":
        emitter.log("Starting Auto-Workflow: Download then Transcribe")
        emitter.log("================ STEP 1: DOWNLOAD ================")
        media_sync.sync_directory(path, emitter.progress, stop_token.check, force)
        stop_token.check()
        emitter.log("================ STEP 2: TRANSCRIBE ================")
        transcribe.transcribe_directory(path, emitter.progress, force, stop_token.check)
        return
    raise ValueError(f"Unknown task: {task}")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="clipmind",
        description="ClipMind command line tools",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser(
        "run",
        description="Run a ClipMind workflow task",
    )
    run_parser.add_argument(
        "task",
        choices=("download", "transcribe", "all"),
        help="Workflow task to run",
    )
    run_parser.add_argument(
        "--path",
        required=True,
        help="Directory containing Obsidian note files",
    )
    run_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing downloaded/transcribed outputs where supported",
    )

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    emitter = JsonLineEmitter(sys.__stdout__)
    stop_token = StopToken()
    signal.signal(signal.SIGTERM, stop_token.request_stop)
    signal.signal(signal.SIGINT, stop_token.request_stop)

    if args.command != "run":
        parser.error(f"Unknown command: {args.command}")

    try:
        if not Path(args.path).is_dir():
            raise FileNotFoundError(f"Directory does not exist: {args.path}")
        with contextlib.redirect_stdout(StdoutToJsonLines(emitter)):
            with contextlib.redirect_stderr(StdoutToJsonLines(emitter, "error")):
                run_task(args.task, args.path, args.force, emitter, stop_token)
        emitter.emit("finished", success=True)
        return 0
    except TaskStoppedError as exc:
        emitter.log(str(exc), "warning")
        emitter.emit("finished", success=False)
        return 130
    except Exception as exc:
        emitter.emit(
            "error",
            message=f"{type(exc).__name__}: {exc}",
            traceback=traceback.format_exc(),
        )
        emitter.emit("finished", success=False)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
