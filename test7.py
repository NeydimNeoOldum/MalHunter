import socket
import time

HOST = "www.google.com"
PORT = 80


def simulate_connection():
    try:
        # Resolve the host at run time instead of hard-coding an IP that can
        # change. This makes an outbound TCP connection the Network Hunter
        # should pick up as a new connection.
        ip = socket.gethostbyname(HOST)
        print(f"[*] Simulating connection to {HOST} ({ip}:{PORT})")

        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(5)
        s.connect((ip, PORT))
        s.sendall(b"GET / HTTP/1.1\r\nHost: " + HOST.encode() + b"\r\n\r\n")
        time.sleep(3)  # keep the connection open long enough to be observed
        s.close()
        print("[+] Connection simulated and closed.")
    except Exception as e:
        print(f"[-] Error during test connection: {e}")


if __name__ == "__main__":
    simulate_connection()
