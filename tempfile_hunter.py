import os
import queue
import threading
import datetime
import win32file, win32con, win32event
import pywintypes
import customtkinter as ctk

# Constant for directory access
FILE_LIST_DIRECTORY = 0x0001

# Action codes from WinAPI
_ACTIONS = {
    1: "CREATED",
    2: "DELETED",
    3: "MODIFIED",
    4: "RENAMED_FROM",
    5: "RENAMED_TO"
}

# === GUI update tuning ===
# Worker threads can produce hundreds of events per second from %TEMP%.
# Instead of scheduling one Tk callback per event (which floods and freezes
# the event loop), workers enqueue lines and the GUI thread drains them in
# batches on a timer.
DRAIN_INTERVAL_MS = 250     # how often the GUI pulls queued lines
MAX_LINES_PER_DRAIN = 300   # cap lines inserted per drain so a backlog can't stall the GUI
MAX_TEXTBOX_LINES = 2000    # trim the textbox so it never grows without bound

# How long a watcher waits on its overlapped event before re-checking the
# stop flag. Keeps shutdown responsive (~this many ms) without busy-looping.
WAIT_TIMEOUT_MS = 300

# Watch flags for the directories.
WATCH_FLAGS = (
    win32con.FILE_NOTIFY_CHANGE_FILE_NAME
    | win32con.FILE_NOTIFY_CHANGE_DIR_NAME
    | win32con.FILE_NOTIFY_CHANGE_LAST_WRITE
)

# Global variables
_output_text = None
_stop_event = threading.Event()   # current session's stop signal
_monitor_threads = []
_event_queue = queue.Queue()
_drain_after_id = None


def create_ui(parent_frame, colors):
    """
    Called from main.py when module is opened. Sets up the purple UI area.
    """
    # Build the UI only. Watching does not begin until start() is called.
    global _output_text, _drain_after_id

    # Drop any stale lines queued by a previous session.
    while not _event_queue.empty():
        try:
            _event_queue.get_nowait()
        except queue.Empty:
            break

    # Title
    title = ctk.CTkLabel(
        parent_frame,
        text="File Activity Monitor",
        font=ctk.CTkFont(size=20, weight="bold"),
        text_color=colors["text_gold"]
    )
    title.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")

    # Outer frame (purple)
    output_frame = ctk.CTkFrame(parent_frame, fg_color=colors["highlight"], corner_radius=6)
    output_frame.grid(row=1, column=0, padx=20, pady=20, sticky="nsew")
    output_frame.grid_columnconfigure(0, weight=1)
    output_frame.grid_rowconfigure(0, weight=1)

    # Scrollable textbox
    textbox = ctk.CTkTextbox(
        output_frame,
        fg_color=colors["highlight"],
        text_color="white",
        font=ctk.CTkFont(family="Consolas", size=12),
        activate_scrollbars=True
    )
    textbox.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
    textbox.insert("1.0", "Monitoring %TEMP% and %APPDATA% for changes...\n")
    textbox.configure(state="disabled")

    _output_text = textbox

    # Start the batched GUI drain (runs on the GUI thread).
    _drain_after_id = _output_text.after(DRAIN_INTERVAL_MS, _drain_queue)

    return lambda: _cleanup()


def start():
    """Begin watching TEMP/APPDATA/Documents/Downloads when monitoring is on."""
    global _stop_event, _monitor_threads

    # Fresh session; stop any previous run first so start() is idempotent.
    _stop_event.set()
    _stop_event = threading.Event()
    _monitor_threads = []
    _start_monitors(_stop_event)


def stop():
    """Stop watching. The daemon watcher threads tear themselves down."""
    global _monitor_threads
    _stop_event.set()
    _monitor_threads = []


def _write_to_ui(line):
    """Queue a line for the GUI. Safe to call from any worker thread.

    Worker threads must NOT touch Tk widgets directly. They only append to a
    thread-safe queue; the GUI thread drains it in batches (see _drain_queue).
    """
    try:
        _event_queue.put_nowait(line)
    except Exception:
        pass


def _drain_queue():
    """Pull queued lines and insert them in one batch. Runs on the GUI thread.

    Tied to the panel's lifetime (not the monitoring state).
    """
    global _drain_after_id

    if not _output_text or not _output_text.winfo_exists():
        _drain_after_id = None
        return

    lines = []
    for _ in range(MAX_LINES_PER_DRAIN):
        try:
            lines.append(_event_queue.get_nowait())
        except queue.Empty:
            break

    if lines:
        try:
            _output_text.configure(state="normal")
            _output_text.insert("end", "".join(lines))

            line_count = int(float(_output_text.index("end-1c").split(".")[0]))
            if line_count > MAX_TEXTBOX_LINES:
                _output_text.delete("1.0", f"{line_count - MAX_TEXTBOX_LINES}.0")

            _output_text.see("end")
            _output_text.configure(state="disabled")
        except Exception:
            pass

    try:
        _drain_after_id = _output_text.after(DRAIN_INTERVAL_MS, _drain_queue)
    except Exception:
        _drain_after_id = None


def _monitor_directory(path, label, stop_event):
    """
    Watch one directory using OVERLAPPED (async) I/O.

    The watcher waits on its own event with a short timeout so it can notice
    `stop_event` and cancel/close its handle *in this same thread*. Closing a
    handle from another thread while a synchronous ReadDirectoryChangesW is
    pending is undefined behaviour on Windows and can crash the process --
    this design avoids that entirely.
    """
    try:
        handle = win32file.CreateFile(
            path,
            FILE_LIST_DIRECTORY,
            win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE | win32con.FILE_SHARE_DELETE,
            None,
            win32con.OPEN_EXISTING,
            win32con.FILE_FLAG_BACKUP_SEMANTICS | win32con.FILE_FLAG_OVERLAPPED,
            None
        )
    except Exception as e:
        _write_to_ui(f"ERROR setting up {label} monitor: {str(e)}\n")
        return

    buf = win32file.AllocateReadBuffer(8192)
    overlapped = pywintypes.OVERLAPPED()
    overlapped.hEvent = win32event.CreateEvent(None, 0, 0, None)

    _write_to_ui(f"Started monitoring {label}: {path}\n")

    try:
        while not stop_event.is_set():
            try:
                win32file.ReadDirectoryChangesW(
                    handle, buf, False, WATCH_FLAGS, overlapped, None
                )
            except Exception as e:
                if not stop_event.is_set():
                    _write_to_ui(f"Error in {label} monitor: {str(e)}\n")
                break

            # Wait for a change OR the stop signal.
            ready = False
            while not stop_event.is_set():
                rc = win32event.WaitForSingleObject(overlapped.hEvent, WAIT_TIMEOUT_MS)
                if rc == win32event.WAIT_OBJECT_0:
                    ready = True
                    break

            if not ready:  # stop requested
                win32file.CancelIo(handle)
                break

            try:
                nbytes = win32file.GetOverlappedResult(handle, overlapped, True)
                results = win32file.FILE_NOTIFY_INFORMATION(buf, nbytes)
            except Exception:
                results = []

            now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            for action, filename in results:
                # Skip common temp/hidden files.
                if (filename.startswith('~') or
                        filename.endswith('.tmp') or
                        filename.endswith('.TMP') or
                        filename.startswith('.')):
                    continue

                action_str = _ACTIONS.get(action, "UNKNOWN")
                full_path = os.path.join(path, filename)

                file_info = ""
                if action in [1, 3] and os.path.exists(full_path) and os.path.isfile(full_path):
                    try:
                        file_info = f" | Size: {os.path.getsize(full_path)} bytes"
                    except Exception:
                        pass

                _write_to_ui(f"[{now}] {label} | {action_str} | {filename}{file_info}\n")

    finally:
        # All handle teardown happens here, in the watcher's own thread.
        try:
            win32file.CancelIo(handle)
        except Exception:
            pass
        try:
            win32file.CloseHandle(handle)
        except Exception:
            pass
        try:
            win32file.CloseHandle(overlapped.hEvent)
        except Exception:
            pass


def _cleanup():
    """Clean up when the panel is closed/switched away.

    Runs on the GUI thread: stops the watchers and cancels the GUI drain.
    Never blocks or closes watcher handles from here.
    """
    global _output_text, _drain_after_id

    try:
        # Stop any running watchers for this panel.
        stop()

        # Cancel the periodic GUI drain while the widget still exists.
        if _drain_after_id is not None and _output_text is not None:
            try:
                _output_text.after_cancel(_drain_after_id)
            except Exception:
                pass
        _drain_after_id = None

        # Clear the reference to the textbox.
        _output_text = None

        print("File monitor cleanup completed successfully")
    except Exception as e:
        print(f"Error during file monitor cleanup: {e}")


def _start_monitors(stop_event):
    """
    Launches threads to monitor TEMP, APPDATA, Documents and Downloads.
    """
    global _monitor_threads

    targets = {
        "TEMP": os.getenv("TEMP"),
        "APPDATA": os.getenv("APPDATA"),
        "DOCUMENTS": os.path.join(os.path.expanduser("~"), "Documents"),
        "DOWNLOADS": os.path.join(os.path.expanduser("~"), "Downloads")
    }

    for label, path in targets.items():
        if path and os.path.exists(path):
            thread = threading.Thread(
                target=_monitor_directory,
                args=(path, label, stop_event),
                daemon=True,
                name=f"FileMonitor-{label}"
            )
            thread.start()
            _monitor_threads.append(thread)
        elif path:
            _write_to_ui(f"Warning: {label} directory not found at {path}\n")


def monitor():
    """Dummy function for the main module loop"""
    pass
