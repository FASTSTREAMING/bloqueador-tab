"""
Bloqueador de Alt+Tab para Windows
Hook de teclado de bajo nivel via ctypes (sin dependencias externas)
"""
import sys
import ctypes
import ctypes.wintypes
import threading
import tkinter as tk
import tkinter.font as tkfont

# ── Elevar privilegios si no es admin ───────────────────────────────────────
def _elevate():
    if sys.platform != "win32":
        return
    try:
        is_admin = ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        is_admin = False
    if not is_admin:
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable,
            " ".join(f'"{a}"' for a in sys.argv), None, 1
        )
        sys.exit(0)

_elevate()

# ── Constantes Windows ───────────────────────────────────────────────────────
WH_KEYBOARD_LL = 13
WM_KEYDOWN     = 0x0100
WM_SYSKEYDOWN  = 0x0104
WM_QUIT        = 0x0012
VK_TAB         = 0x09
LLKHF_ALTDOWN  = 0x20

user32   = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

HOOKPROC = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_int,
    ctypes.wintypes.WPARAM, ctypes.wintypes.LPARAM
)

class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode",      ctypes.wintypes.DWORD),
        ("scanCode",    ctypes.wintypes.DWORD),
        ("flags",       ctypes.wintypes.DWORD),
        ("time",        ctypes.wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]

# ── Estado global del hook ───────────────────────────────────────────────────
_hook_id    = None
_proc_ref   = None   # evita que el GC elimine el callback
_thread_id  = None
_blocking   = False
_hook_ready = threading.Event()

def _callback(nCode, wParam, lParam):
    if nCode >= 0 and _blocking:
        kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
        alt_down = bool(kb.flags & LLKHF_ALTDOWN)
        if wParam in (WM_KEYDOWN, WM_SYSKEYDOWN) and kb.vkCode == VK_TAB and alt_down:
            return 1  # bloquear Alt+Tab / Alt+Shift+Tab
    return user32.CallNextHookEx(None, nCode, wParam, lParam)

def _hook_loop():
    global _hook_id, _proc_ref, _thread_id
    _thread_id = kernel32.GetCurrentThreadId()
    _proc_ref  = HOOKPROC(_callback)
    _hook_id   = user32.SetWindowsHookExW(
        WH_KEYBOARD_LL, _proc_ref,
        kernel32.GetModuleHandleW(None), 0
    )
    _hook_ready.set()
    msg = ctypes.wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    if _hook_id:
        user32.UnhookWindowsHookEx(_hook_id)
        _hook_id = None

_thread = None

def hook_start():
    global _blocking, _thread, _hook_ready
    _blocking   = True
    _hook_ready = threading.Event()
    _thread = threading.Thread(target=_hook_loop, daemon=True)
    _thread.start()
    _hook_ready.wait(timeout=2)

def hook_stop():
    global _blocking, _thread_id
    _blocking = False
    if _thread_id:
        user32.PostThreadMessageW(_thread_id, WM_QUIT, 0, 0)
        _thread_id = None

# ── UI ───────────────────────────────────────────────────────────────────────
BG         = "#1a1a2e"
CARD       = "#16213e"
RED        = "#e74c3c"
GREEN      = "#2ecc71"
TEXT       = "#eaeaea"
MUTED      = "#7f8c8d"
FONT       = "Segoe UI"

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Bloqueador Alt+Tab")
        self.geometry("360x270")
        self.resizable(False, False)
        self.configure(bg=BG)
        self.attributes("-topmost", True)
        self._active = False
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _build(self):
        card = tk.Frame(self, bg=CARD, bd=0)
        card.place(relx=.5, rely=.5, anchor="center", width=320, height=240)

        tk.Label(card, text="Alt+Tab Blocker", bg=CARD, fg=TEXT,
                 font=(FONT, 17, "bold")).pack(pady=(26, 0))

        row = tk.Frame(card, bg=CARD)
        row.pack(pady=(10, 0))
        self._led = tk.Canvas(row, width=14, height=14, bg=CARD,
                              highlightthickness=0)
        self._led.pack(side="left", padx=(0, 7))
        self._draw_led(RED)
        self._slbl = tk.Label(row, text="INACTIVO", bg=CARD, fg=MUTED,
                              font=(FONT, 10, "bold"))
        self._slbl.pack(side="left")

        self._btn = tk.Button(
            card, text="  Bloquear Tab  ",
            command=self._toggle,
            font=(FONT, 13, "bold"),
            bg=RED, fg="white",
            activebackground="#c0392b", activeforeground="white",
            relief="flat", bd=0, cursor="hand2",
            padx=10, pady=11
        )
        self._btn.pack(pady=(20, 0))

        tk.Label(card, text="Ejecutar como Administrador para que funcione",
                 bg=CARD, fg=MUTED, font=(FONT, 8)).pack(pady=(14, 0))

    def _draw_led(self, color):
        self._led.delete("all")
        self._led.create_oval(1, 1, 13, 13, fill=color, outline="")

    def _toggle(self):
        if not self._active:
            self._active = True
            hook_start()
            self._btn.config(text="  Desbloquear Tab  ",
                             bg=GREEN, activebackground="#27ae60")
            self._draw_led(GREEN)
            self._slbl.config(text="ACTIVO — Alt+Tab bloqueado", fg=GREEN)
        else:
            self._active = False
            hook_stop()
            self._btn.config(text="  Bloquear Tab  ",
                             bg=RED, activebackground="#c0392b")
            self._draw_led(RED)
            self._slbl.config(text="INACTIVO", fg=MUTED)

    def _close(self):
        if self._active:
            hook_stop()
        self.destroy()

if __name__ == "__main__":
    App().mainloop()
