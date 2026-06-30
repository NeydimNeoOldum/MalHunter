import subprocess
import time
import os

def test_create_process():
    print("[*] Launching Notepad as a test process...")

    try:
        # Launch Notepad (safe and harmless)
        process = subprocess.Popen(["notepad.exe"])
        print(f"[+] Notepad launched with PID: {process.pid}")

        # Let it run for 10 seconds so it can be captured
        time.sleep(10)

        # Optionally terminate it after delay
        print("[*] Terminating Notepad...")
        process.terminate()
        process.wait()
        print("[+] Notepad terminated successfully.")

    except FileNotFoundError:
        print("[-] Notepad not found. This test must be run on Windows.")
    except Exception as e:
        print(f"[!] An error occurred: {e}")

if __name__ == "__main__":
    test_create_process()
