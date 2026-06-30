import ctypes
from ctypes import wintypes
import winreg
import time
import threading
import customtkinter as ctk
from datetime import datetime

# Constants
HKEY_LOCAL_MACHINE = 0x80000002
KEY_NOTIFY = 0x0010
KEY_READ = 0x20019
REG_NOTIFY_NAME = 0x00000001

advapi32 = ctypes.WinDLL("Advapi32.dll", use_last_error=True)

# === Global State ===
_output_text = None
_py_key = None
_hKey = wintypes.HKEY() 
_initial_services = set()
_stop_event = threading.Event()

def create_ui(parent_frame, colors):
    """CustomTkinter UI function to create service registry monitoring panel."""
    global _output_text

    # Title
    title = ctk.CTkLabel(
        parent_frame,
        text="Service Registry Monitor",
        font=ctk.CTkFont(size=20, weight="bold"),
        text_color=colors["text_gold"]
    )
    title.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")

    # Output box frame
    output_frame = ctk.CTkFrame(parent_frame, fg_color=colors["highlight"], corner_radius=6)
    output_frame.grid(row=1, column=0, padx=20, pady=20, sticky="nsew")
    output_frame.grid_columnconfigure(0, weight=1)
    output_frame.grid_rowconfigure(0, weight=1)

    # Textbox
    textbox = ctk.CTkTextbox(
        output_frame,
        fg_color=colors["highlight"],
        text_color="white",
        font=ctk.CTkFont(family="Consolas", size=12),
        activate_scrollbars=True
    )
    textbox.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
    textbox.insert("1.0", "Service Registry Monitor is ready.\n\nMonitoring HKEY_LOCAL_MACHINE\\SYSTEM\\CurrentControlSet\\Services...\n")
    textbox.configure(state="disabled")

    _output_text = textbox

    # The UI is built but monitoring does not begin until start() is called.
    return lambda: _cleanup()


def start():
    """Open registry handles, take the service baseline, begin polling."""
    global _stop_event, _py_key, _hKey
    _stop_event.clear()

    # Close any stale handles before re-initializing.
    if _py_key:
        try:
            winreg.CloseKey(_py_key)
        except Exception:
            pass
        _py_key = None
    if _hKey.value:
        try:
            advapi32.RegCloseKey(_hKey)
        except Exception:
            pass
        _hKey = wintypes.HKEY()

    _init_registry_monitor()


def stop():
    """Stop polling for service changes."""
    _stop_event.set()


def _log_to_ui(message):
    """Append text to the GUI output box."""
    global _output_text
    if _output_text and _output_text.winfo_exists():
        _output_text.after(0, _update_text_safely, _output_text, message)

def _update_text_safely(textbox, message):
    """Update the text widget from the main thread"""
    textbox.configure(state="normal")
    textbox.insert("end", message)
    textbox.see("end")
    textbox.configure(state="disabled")

def _init_registry_monitor():
    """Initialize registry handles and initial service list."""
    global _py_key, _hKey, _initial_services

    services_key_path = r"SYSTEM\CurrentControlSet\Services"

    try:
        _py_key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, services_key_path, 0, KEY_READ)
        
        # Close any existing handle before creating a new one
        if _hKey.value:
            advapi32.RegCloseKey(_hKey)
            _hKey = wintypes.HKEY()
            
        result = advapi32.RegOpenKeyExW(
            HKEY_LOCAL_MACHINE,
            services_key_path,
            0,
            KEY_NOTIFY,
            ctypes.byref(_hKey)
        )
        if result != 0:
            raise ctypes.WinError(ctypes.get_last_error())

        # Collect initial service list
        try:
            initial_count = winreg.QueryInfoKey(_py_key)[0]
            _initial_services = set(winreg.EnumKey(_py_key, i) for i in range(initial_count))
            _log_to_ui(f"Monitoring {len(_initial_services)} services...\n")
        except Exception as e:
            _log_to_ui(f"[WARNING] Could not enumerate all services: {e}\n")
            _initial_services = set()

    except Exception as e:
        _log_to_ui(f"[ERROR] Failed to initialize registry monitor: {e}\n")

def _cleanup():
    """Clean up resources when the module is unloaded"""
    global _stop_event, _output_text, _py_key, _hKey
    
    # Signal all threads to stop
    _stop_event.set()
    
    # Close registry handles
    if _py_key:
        try:
            winreg.CloseKey(_py_key)
            print("Closed services Python registry key")
        except Exception as e:
            print(f"Error closing Python registry key: {e}")
        _py_key = None
        
    if _hKey.value:
        try:
            advapi32.RegCloseKey(_hKey)
            print("Closed services registry notification handle")
        except Exception as e:
            print(f"Error closing registry notification handle: {e}")
        _hKey = wintypes.HKEY()
    
    # Clear the reference to the textbox
    _output_text = None

def monitor():
    """
    Called by main.py every second from the monitor loop.

    Re-enumerates the Services key and reports added/removed services by
    diffing against the previous snapshot. This uses a plain enumeration
    (no blocking RegNotifyChangeKeyValue wait) so the call returns
    immediately and never stalls the shared monitor loop.
    """
    global _py_key, _initial_services, _stop_event

    if _stop_event.is_set():
        return

    services_key_path = r"SYSTEM\CurrentControlSet\Services"
    try:
        # Re-open the key each poll so we always see a fresh subkey list.
        try:
            if _py_key:
                winreg.CloseKey(_py_key)
        except Exception:
            pass
        _py_key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, services_key_path, 0, KEY_READ)

        current_count = winreg.QueryInfoKey(_py_key)[0]
        current_services = set()
        for i in range(current_count):
            try:
                current_services.add(winreg.EnumKey(_py_key, i))
            except OSError:
                continue  # Skip keys that can't be enumerated

        added_services = current_services - _initial_services
        removed_services = _initial_services - current_services
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        for svc in added_services:
            _log_to_ui(f"[{ts}] New service added: {svc}\n")

            # Pull a couple of useful details about the new service.
            try:
                service_key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                            f"{services_key_path}\\{svc}", 0, KEY_READ)
                try:
                    display_name, _ = winreg.QueryValueEx(service_key, "DisplayName")
                    _log_to_ui(f"    - Display Name: {display_name}\n")
                except Exception:
                    pass

                try:
                    image_path, _ = winreg.QueryValueEx(service_key, "ImagePath")
                    _log_to_ui(f"    - Image Path: {image_path}\n")
                except Exception:
                    pass

                winreg.CloseKey(service_key)
            except Exception:
                pass

        for svc in removed_services:
            _log_to_ui(f"[{ts}] Service removed: {svc}\n")

        # Advance the baseline so each change is reported only once.
        _initial_services = current_services

    except Exception as e:
        if not _stop_event.is_set():  # Only log if we're not stopping
            _log_to_ui(f"[ERROR] Monitor error: {e}\n")