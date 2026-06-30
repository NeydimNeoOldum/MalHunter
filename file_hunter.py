import threading
import time
import os
import queue
import win32file, win32con, win32event
import pywintypes
from datetime import datetime
import customtkinter as ctk

# === GUI update tuning ===
# Watching every fixed drive recursively can emit a huge number of events.
# Worker threads must not touch Tk directly; they enqueue lines and the GUI
# thread drains them in batches on a timer. Otherwise the Tk event loop is
# flooded with one callback per event and the window freezes.
DRAIN_INTERVAL_MS = 250     # how often the GUI pulls queued lines
MAX_LINES_PER_DRAIN = 300   # cap lines inserted per drain so a backlog can't stall the GUI
MAX_TEXTBOX_LINES = 2000    # trim the textbox so it never grows without bound

# How long a watcher waits on its overlapped event before re-checking stop.
WAIT_TIMEOUT_MS = 300

# === Constants ===
FILE_LIST_DIRECTORY = 0x0001
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
FILE_SHARE_DELETE = 0x00000004
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
FILE_FLAG_OVERLAPPED = 0x40000000
FILE_NOTIFY_CHANGE_FILE_NAME = 0x00000001
FILE_NOTIFY_CHANGE_DIR_NAME = 0x00000002
FILE_NOTIFY_CHANGE_ATTRIBUTES = 0x00000004
FILE_NOTIFY_CHANGE_SIZE = 0x00000008
FILE_NOTIFY_CHANGE_LAST_WRITE = 0x00000010

FILE_ACTION_ADDED = 0x00000001
FILE_ACTION_REMOVED = 0x00000002
FILE_ACTION_MODIFIED = 0x00000003
FILE_ACTION_RENAMED_OLD_NAME = 0x00000004
FILE_ACTION_RENAMED_NEW_NAME = 0x00000005

WATCH_FLAGS = (
    FILE_NOTIFY_CHANGE_FILE_NAME |
    FILE_NOTIFY_CHANGE_DIR_NAME |
    FILE_NOTIFY_CHANGE_ATTRIBUTES |
    FILE_NOTIFY_CHANGE_SIZE |
    FILE_NOTIFY_CHANGE_LAST_WRITE
)

ACTION_NAMES = {
    FILE_ACTION_ADDED: "Created",
    FILE_ACTION_REMOVED: "Deleted",
    FILE_ACTION_MODIFIED: "Modified",
    FILE_ACTION_RENAMED_OLD_NAME: "Renamed (From)",
    FILE_ACTION_RENAMED_NEW_NAME: "Renamed (To)",
}

# Get list of fixed drives
DRIVES = []
for d in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    try:
        if win32file.GetDriveType(f"{d}:\\") == win32con.DRIVE_FIXED:
            DRIVES.append(f"{d}:\\")
    except:
        pass  # Skip drives that cause errors

SUSPICIOUS_EXTENSIONS = {
    '.encrypted', '.crypto', '.locked', '.ransom', '.crypt',
    '.enc', '.pay', '.wallet', '.bit', '.encr', '.lock', '.crypted',
    '.enigma', '.cerber', '.locky', '.cryp1', '.zzzzz'
}

RANSOMWARE_MARKERS = {
    'readme.txt', 'how_to_decrypt.txt', 'recovery_instructions.txt',
    'help_recover_files.txt', 'your_files.html', 'recover_file.html',
    'how_to_recover.html', 'decrypt_instructions.html', 'ransom.txt'
}

suspicious_activity_count = 0
activity_threshold = 100
last_alert_time = time.time()
alert_cooldown = 60  # seconds

# === GUI Globals ===
_output_text = None
_stop_event = threading.Event()   # current session's stop signal
_monitor_threads = []
_event_queue = queue.Queue()
_drain_after_id = None


def create_ui(parent_frame, colors):
    # Build the UI only. Watching does not begin until start() is called
    # (i.e. when the user presses "Start Monitoring").
    global _output_text, _drain_after_id

    # Drop any stale lines queued by a previous session.
    while not _event_queue.empty():
        try:
            _event_queue.get_nowait()
        except queue.Empty:
            break

    title = ctk.CTkLabel(
        parent_frame,
        text="File System Monitor",
        font=ctk.CTkFont(size=20, weight="bold"),
        text_color=colors["text_gold"]
    )
    title.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")

    output_frame = ctk.CTkFrame(parent_frame, fg_color=colors["highlight"], corner_radius=6)
    output_frame.grid(row=1, column=0, padx=20, pady=20, sticky="nsew")
    output_frame.grid_columnconfigure(0, weight=1)
    output_frame.grid_rowconfigure(0, weight=1)

    textbox = ctk.CTkTextbox(
        output_frame,
        fg_color=colors["highlight"],
        text_color="white",
        font=ctk.CTkFont(family="Consolas", size=12),
        activate_scrollbars=True
    )
    textbox.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
    textbox.insert("1.0", "File System Monitor is ready.\n\nMonitoring all fixed drives...\n")
    textbox.configure(state="disabled")

    _output_text = textbox

    # Start the batched GUI drain (runs on the GUI thread).
    _drain_after_id = _output_text.after(DRAIN_INTERVAL_MS, _drain_queue)

    return lambda: _cleanup()


def start():
    """Begin watching all fixed drives. Called when monitoring is turned on."""
    global _stop_event, _monitor_threads

    # Fresh session; stop any previous run first so start() is idempotent.
    _stop_event.set()
    _stop_event = threading.Event()
    _monitor_threads = []
    start_monitoring(_stop_event)


def stop():
    """Stop watching. The daemon watcher threads tear themselves down."""
    global _monitor_threads
    _stop_event.set()
    _monitor_threads = []


def _log_to_ui(message):
    """Queue a line for the GUI. Safe to call from any worker thread.

    Worker threads must NOT touch Tk widgets directly. They only append to a
    thread-safe queue; the GUI thread drains it in batches (see _drain_queue).
    """
    try:
        _event_queue.put_nowait(message)
    except Exception:
        pass


def _drain_queue():
    """Pull queued lines and insert them in one batch. Runs on the GUI thread.

    Tied to the panel's lifetime (not the monitoring state), so it keeps
    showing queued lines whether or not watchers are currently running.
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


def is_suspicious(filename):
    file_lower = filename.lower()
    return (
        any(file_lower.endswith(ext) for ext in SUSPICIOUS_EXTENSIONS) or
        any(marker in file_lower for marker in RANSOMWARE_MARKERS)
    )


def alert_suspicious_activity(message):
    global last_alert_time
    if time.time() - last_alert_time > alert_cooldown:
        _log_to_ui("\n!!! SUSPICIOUS ACTIVITY DETECTED !!!\n")
        _log_to_ui(message + "\n")
        last_alert_time = time.time()


def watch_path(path, stop_event):
    """Watch one drive recursively using OVERLAPPED (async) I/O.

    The handle is created, used and closed entirely within this thread. The
    watcher waits on its own event with a short timeout so it can notice
    `stop_event` and cancel cleanly -- never closing the handle from another
    thread (which can crash the process).
    """
    global suspicious_activity_count

    try:
        handle = win32file.CreateFile(
            path,
            FILE_LIST_DIRECTORY,
            FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
            None,
            win32con.OPEN_EXISTING,
            FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OVERLAPPED,
            None
        )
    except Exception as e:
        _log_to_ui(f"[ERROR] Failed to monitor {path}: {e}\n")
        return

    buf = win32file.AllocateReadBuffer(8192)
    overlapped = pywintypes.OVERLAPPED()
    overlapped.hEvent = win32event.CreateEvent(None, 0, 0, None)

    _log_to_ui(f"Monitoring started on {path}\n")

    try:
        while not stop_event.is_set():
            try:
                win32file.ReadDirectoryChangesW(
                    handle, buf, True, WATCH_FLAGS, overlapped, None
                )
            except Exception as read_err:
                if not stop_event.is_set():
                    _log_to_ui(f"Error reading directory changes: {read_err}\n")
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

            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            for action, filename in results:
                full_path = os.path.join(path, filename)
                action_str = ACTION_NAMES.get(action, f"Unknown ({action})")
                _log_to_ui(f"[{ts}] {action_str}: {full_path}\n")

                if is_suspicious(filename):
                    suspicious_activity_count += 1
                    if suspicious_activity_count >= activity_threshold:
                        alert_suspicious_activity(f"Suspicious pattern detected! Last: {full_path}")
                        suspicious_activity_count = 0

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


def start_monitoring(stop_event):
    global _monitor_threads

    # Thread to reset suspicious activity counter periodically.
    def reset_counter():
        global suspicious_activity_count
        while not stop_event.is_set():
            stop_event.wait(timeout=3600)
            suspicious_activity_count = 0

    counter_thread = threading.Thread(target=reset_counter, daemon=True)
    counter_thread.start()
    _monitor_threads.append(counter_thread)

    # Start monitoring each drive in a separate thread.
    for d in DRIVES:
        t = threading.Thread(target=watch_path, args=(d, stop_event), daemon=True)
        t.start()
        _monitor_threads.append(t)


def _cleanup():
    """Clean up when the panel is closed/switched away.

    Runs on the GUI thread: stops the watchers (they tear themselves down) and
    cancels the GUI drain. Never blocks or closes watcher handles from here.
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

        print("File system monitor cleanup complete")
    except Exception as e:
        print(f"Error during file system monitor cleanup: {e}")


def monitor():
    """Dummy function to fit into main.py update loop."""
    pass
