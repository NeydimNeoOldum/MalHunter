import subprocess
import re
import threading
import customtkinter as ctk
from datetime import datetime

# Global variables to hold UI references and connection state
_output_text = None
_prev_conns = set()
_stop_event = threading.Event()

def create_ui(parent_frame, colors):
    """
    This function will be called from main.py to render the UI in the purple box.
    It stores the text widget for later use and displays an initial message.
    """
    global _output_text, _prev_conns

    # Title label (optional if your main app already adds one)
    title = ctk.CTkLabel(
        parent_frame,
        text="Network Hunter",
        font=ctk.CTkFont(size=20, weight="bold"),
        text_color=colors["text_gold"]
    )
    title.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")

    # Purple output frame
    output_frame = ctk.CTkFrame(parent_frame, fg_color=colors["highlight"], corner_radius=6)
    output_frame.grid(row=1, column=0, padx=20, pady=20, sticky="nsew")
    output_frame.grid_columnconfigure(0, weight=1)
    output_frame.grid_rowconfigure(0, weight=1)

    # Scrollable output textbox
    textbox = ctk.CTkTextbox(
        output_frame,
        fg_color=colors["highlight"],
        text_color="white",
        font=ctk.CTkFont(family="Consolas", size=12),
        activate_scrollbars=True
    )
    textbox.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
    textbox.insert("1.0", "Network Hunter is ready.\n\nStart monitoring to see results here.\n")
    textbox.configure(state="disabled")

    # Save reference
    _output_text = textbox

    # The UI is built but monitoring does not begin until start() is called.
    return lambda: _cleanup()


def start():
    """Establish the connection baseline and begin diffing. Monitoring on."""
    global _prev_conns
    _stop_event.clear()
    _prev_conns = set()

    # Build the baseline OFF the GUI thread: netstat can take a second or two.
    def _init_baseline():
        global _prev_conns
        try:
            conns = get_active_connections()
            if _stop_event.is_set():
                return
            _prev_conns = conns
            _write_to_ui(f"Initialized with {len(conns)} active connections\n")
        except Exception as e:
            _write_to_ui(f"Error initializing network connections: {str(e)}\n")

    threading.Thread(target=_init_baseline, daemon=True).start()


def stop():
    """Stop diffing network connections."""
    _stop_event.set()


def get_active_connections():
    """
    Uses netstat to get a set of current TCP/UDP connections.
    Returns a set of connection strings.
    """
    try:
        # Set a timeout to prevent hanging
        result = subprocess.run(
            ['netstat', '-ano'], 
            capture_output=True, 
            text=True, 
            timeout=5
        )
        
        if result.returncode != 0:
            _write_to_ui(f"Warning: netstat returned error code {result.returncode}\n")
            if result.stderr:
                _write_to_ui(f"Error: {result.stderr}\n")
            return set()
            
        lines = result.stdout.splitlines()
        conns = set()
        for line in lines:
            if "TCP" in line or "UDP" in line:
                try:
                    parts = re.split(r'\s+', line.strip())
                    if len(parts) >= 5:
                        proto = parts[0]
                        local = parts[1]
                        remote = parts[2]
                        state = parts[3] if proto == 'TCP' else 'N/A'
                        pid = parts[-1]
                        conn_str = f"{proto} {local} -> {remote} [{state}] (PID: {pid})"
                        conns.add(conn_str)
                except Exception as parse_err:
                    continue  # Skip lines that can't be parsed
                    
        return conns
    except subprocess.TimeoutExpired:
        _write_to_ui("Error: netstat command timed out\n")
        return set()
    except Exception as e:
        _write_to_ui(f"Error getting connections: {str(e)}\n")
        return set()

def _write_to_ui(message):
    """Write to the textbox in a thread-safe way"""
    global _output_text
    if _output_text and _output_text.winfo_exists():
        # Schedule the UI update to happen in the main thread
        _output_text.after(0, _update_text_safely, _output_text, message)

def _update_text_safely(textbox, message):
    """Update the text widget from the main thread"""
    textbox.configure(state="normal")
    textbox.insert("end", message)
    textbox.see("end")
    textbox.configure(state="disabled")

def _cleanup():
    """Clean up resources when the module is unloaded"""
    global _stop_event, _output_text
    
    # Signal threads to stop
    _stop_event.set()
    
    # Clear the reference to the textbox
    _output_text = None

def monitor():
    """
    Call this function periodically (e.g., every 1s from main.py).
    It diffs the connection state and writes new/closed entries to the UI.
    """
    global _prev_conns, _stop_event
    
    # Skip if we're stopping or the UI isn't ready
    if _stop_event.is_set() or _output_text is None:
        return

    try:
        current = get_active_connections()
        
        # Calculate differences
        new_conns = current - _prev_conns
        closed_conns = _prev_conns - current

        # Log changes with timestamp
        if new_conns or closed_conns:
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            for conn in new_conns:
                _write_to_ui(f"[{ts}] NEW CONNECTION: {conn}\n")

            for conn in closed_conns:
                _write_to_ui(f"[{ts}] CLOSED CONNECTION: {conn}\n")

        # Update previous state
        _prev_conns = current
        
    except Exception as e:
        if not _stop_event.is_set():  # Only log if we're not stopping
            _write_to_ui(f"Error during connection monitoring: {str(e)}\n")