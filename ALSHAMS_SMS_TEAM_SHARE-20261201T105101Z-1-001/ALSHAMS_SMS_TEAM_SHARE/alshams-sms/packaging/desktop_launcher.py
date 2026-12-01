"""
Entry point for the packaged desktop build (see packaging/build.bat).

Starts the server, automatically finds a free port, opens the dashboard in the
default browser, and provides detailed error handling and logging so crashes
never silently disappear.
"""
import os
import sys
import socket
import threading
import time
import traceback
import webbrowser


def show_error_dialog(title: str, message: str):
    """Display a native Windows message box if possible."""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, message, title, 0x10 | 0x10000)  # MB_ICONERROR | MB_SETFOREGROUND
    except Exception:
        pass


def log_error(err_text: str, folder: str = ""):
    """Write crash details to error.log."""
    try:
        target = os.path.join(folder, "error.log") if folder else "error.log"
        with open(target, "a", encoding="utf-8") as f:
            f.write(f"--- Crash Report at {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
            f.write(err_text)
            f.write("\n\n")
    except Exception:
        pass


def get_local_ip() -> str:
    """Retrieve the primary local LAN IP address of this computer."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def already_running(port: int) -> bool:
    """True if AlShams itself (not some other program) is already answering on this port."""
    try:
        import urllib.request
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
            return b"AlShams" in r.read()
    except Exception:
        return False


def find_available_port(start_port: int = 8000, max_attempts: int = 50, host: str = "127.0.0.1") -> int:
    """Find a free TCP port starting from start_port."""
    for port in range(start_port, start_port + max_attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    return start_port


def disable_console_quick_edit():
    """Clicking inside a Windows console window starts "select" mode, which PAUSES the program
    until Esc is pressed. Office staff click the black window by accident, and then every computer
    gets "Cannot reach the school server". Turn that mode off."""
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-10)  # STD_INPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            ENABLE_QUICK_EDIT_MODE = 0x0040
            ENABLE_EXTENDED_FLAGS = 0x0080
            kernel32.SetConsoleMode(handle, (mode.value & ~ENABLE_QUICK_EDIT_MODE) | ENABLE_EXTENDED_FLAGS)
    except Exception:
        pass


def wait_until_listening(port: int, timeout: float = 90.0) -> bool:
    """Wait until the web server accepts connections (slow PCs / antivirus scans can take a while)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def main():
    disable_console_quick_edit()
    app_dir = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
    if getattr(sys, "frozen", False):
        os.chdir(app_dir)

    # 1. Detect if running directly inside a temporary Windows zip viewer
    lower_dir = app_dir.lower()
    if "temp" in lower_dir and any(x in lower_dir for x in ["zip", "temp1_", "7z", "rar", "extract"]):
        msg = (
            "It looks like you are running AlShams SMS directly from inside a compressed ZIP file!\n\n"
            "Windows does not extract the necessary program files in temporary view.\n\n"
            "HOW TO FIX:\n"
            "1. Close this window.\n"
            "2. Right-click the downloaded ZIP file.\n"
            "3. Select 'Extract All...'.\n"
            "4. Open the extracted folder and run AlShamsSMS.exe."
        )
        show_error_dialog("ZIP File Not Extracted", msg)
        print("\n" + "=" * 60)
        print(msg)
        print("=" * 60)
        input("\nPress Enter to exit...")
        sys.exit(1)

    # 2. Check if _internal folder exists in frozen mode
    if getattr(sys, "frozen", False):
        internal_dir = os.path.join(app_dir, "_internal")
        if not os.path.isdir(internal_dir):
            msg = (
                "Critical program files are missing!\n\n"
                "The '_internal' folder could not be found next to AlShamsSMS.exe.\n\n"
                "Did you move or drag AlShamsSMS.exe onto your Desktop by itself?\n\n"
                "HOW TO FIX:\n"
                "- Keep AlShamsSMS.exe inside its installation folder.\n"
                "- To create a Desktop shortcut, double-click Create_Desktop_Shortcut.bat\n"
                "  or Right-click AlShamsSMS.exe -> Send to -> Desktop (create shortcut)."
            )
            show_error_dialog("Missing Files", msg)
            print("\n" + "=" * 60)
            print(msg)
            print("=" * 60)
            input("\nPress Enter to exit...")
            sys.exit(1)

    # 3. Ensure minimal .env exists so config doesn't fail
    env_file = os.path.join(app_dir, ".env")
    if not os.path.exists(env_file):
        try:
            with open(env_file, "w", encoding="utf-8") as f:
                f.write("ENVIRONMENT=development\nDATABASE_URL=sqlite:///./alshams.db\nSECRET_KEY=demo-secret-key-123\n")
        except Exception:
            pass

    # 4. One-computer mode (default): only this PC can open AlShams, so Windows Firewall never asks.
    #    To let other computers on the school network connect later, put an empty file named
    #    NETWORK_MODE_ON.txt next to AlShamsSMS.exe.
    network_mode = os.path.exists(os.path.join(app_dir, "NETWORK_MODE_ON.txt"))
    bind_host = "0.0.0.0" if network_mode else "127.0.0.1"

    # Already running (icon double-clicked twice)? Just open it again instead of a second copy.
    if already_running(8000):
        print(" AlShams is already running. Opening it in the browser...")
        webbrowser.open("http://127.0.0.1:8000/")
        time.sleep(2)
        sys.exit(0)

    port = find_available_port(8000, host=bind_host)
    local_ip = get_local_ip() if network_mode else "127.0.0.1"

    print("=" * 65)
    print("   ALSHAMS SCHOOL MANAGEMENT SYSTEM")
    print("=" * 65)
    print(" Starting... please wait (first start on a new PC can take a minute).")

    # 5. Import FastAPI application
    try:
        from app.main import app
        import uvicorn
    except Exception as e:
        err = traceback.format_exc()
        log_error(err, app_dir)
        msg = (
            f"Failed to load application modules:\n\n{e}\n\n"
            "If this PC is missing Microsoft Visual C++ components, run Install_Prerequisites.bat\n"
            "or install Visual C++ 2015-2022 Redistributable (x64).\n\n"
            "Detailed technical logs written to error.log in this folder."
        )
        show_error_dialog("Application Startup Error", msg)
        print("\n" + "=" * 60)
        print("ERROR:")
        print(err)
        print("=" * 60)
        input("\nPress Enter to exit...")
        sys.exit(1)

    # 6. Open the browser only once the server really answers (it used to open after a fixed
    #    1.8 s, before a slow PC was ready, which showed "Cannot reach the school server").
    def open_browser():
        if not wait_until_listening(port):
            print("\n [PROBLEM] The server did not start. Close this window and start AlShams again.")
            return
        print(" [OK] AlShams is running.")
        print(f"  * Open in Chrome:        http://127.0.0.1:{port}/")
        if network_mode and local_ip != "127.0.0.1":
            host = socket.gethostname()
            print(f"  * On other computers:    http://{host}:{port}/")
            print(f"      (or by number:       http://{local_ip}:{port}/)")
            print(f"    Main computer name: {host}  <- type this in Connect_To_Main_Computer.bat")
            print("    on the other computers. Do NOT run AlShamsSMS.exe on them.")
            print("    If they cannot connect, run Allow_Other_Computers.bat once on THIS computer.")
        print()
        print(" Login:  admin@alshams.edu.pk  /  ChangeMe123")
        print("=" * 65)
        print(" KEEP THIS WINDOW OPEN while using AlShams (minimise it).")
        print(" Closing this window stops AlShams.")
        print("=" * 65)
        webbrowser.open(f"http://127.0.0.1:{port}/")

    threading.Thread(target=open_browser, daemon=True).start()

    # 7. Start Uvicorn web server
    try:
        uvicorn.run(app, host=bind_host, port=port, log_level="warning")
    except Exception as e:
        err = traceback.format_exc()
        log_error(err, app_dir)
        show_error_dialog("Server Error", f"The server stopped unexpectedly:\n\n{e}\n\nSee error.log for details.")
        print("\n" + "=" * 60)
        print("SERVER ERROR:")
        print(err)
        print("=" * 60)
        input("\nPress Enter to exit...")
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        app_dir = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
        err = traceback.format_exc()
        log_error(err, app_dir)
        show_error_dialog("Startup Error", f"Fatal startup error:\n\n{e}\n\nSee error.log for details.")
        print("\n" + "=" * 60)
        print("FATAL ERROR:")
        print(err)
        print("=" * 60)
        input("\nPress Enter to exit...")
        sys.exit(1)

