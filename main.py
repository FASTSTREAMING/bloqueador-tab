"""
Bloqueador de Alt+Tab
Bloquea la combinacion Alt+Tab usando un hook de teclado de bajo nivel de Windows.
"""
import sys
import ctypes
import ctypes.wintypes
import threading
import tkinter as tk
import tkinter.font as tkfont
import os

# ── Requires admin on Windows ───────────────────────────────────────────────
def require_admin():
    if sys.platform != "win32":
        return
    if not ctypes.windll.shell32.IsUserAnAdmin():
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, " ".join(sys.argv), None, 1
        )
        sys.exit()

require_admin()

# ── Windows keyboard hook ────────────────────────────────────────────────────
WH_KEYBOARD_LL = 13
WM_KEYDOWN     = 0x0100
WM_SYSKEYDOWN  = 0x0104
VK_TAB         = 0x09
VK_MENU        = 0x12      # Alt
LLKHF_ALTDOWN  = 0x20

user32   = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

LowLevelKeyboardProc = ctypes.WINFUNCTYPE(
    ctypes.c_long, ctypes.c_int, ctypes.wintypes.WPARAM, ctypes.wintypes.LPARAM
)

class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode",      ctypes.wintypes.DWORD),
        ("scanCode",    ctypes.wintypes.DWORD),
        ("flags",       ctypes.wintypes.DWORD),
        ("time",        ctypes.wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]

_hook_id   = None
_hook_proc = None
_blocking  = False

def _keyboard_callback(nCode, wParam, lParam):
    global _blocking
    if nCode >= 0 and _blocking:
        kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
        alt_down = bool(kb.flags & LLKHF_ALTDOWN)
        is_tab   = kb.vkCode == VK_TAB
        is_alt   = kb.vkCode == VK_MENU
        msg_down = wParam in (WM_KEYDOWN, WM_SYSKEYDOWN)

        if msg_down and ((is_tab and alt_down) or (is_alt and is_tab)):
            return 1   # bloquear

    return user32.CallNextHookEx(_hook_id, nCode, wParam, lParam)

def install_hook():
    global _hook_id, _hook_proc
    _hook_proc = LowLevelKeyboardProc(_keyboard_callback)
    _hook_id = user32.SetWindowsHookExW(
        WH_KEYBOARD_LL, _hook_proc,
        kernel32.GetModuleHandleW(None), 0
    )
    msg = ctypes.wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))

def remove_hook():
    global _hook_id
    if _hook_id:
        user32.UnhookWindowsHookEx(_hook_id)
        _hook_id = None

_hook_thread = None

def start_hook():
    global _hook_thread, _blocking
    _blocking = True
    if _hook_thread is None or not _hook_thread.is_alive():
        _hook_thread = threading.Thread(target=install_hook, daemon=True)
        _hook_thread.start()

def stop_hook():
    global _blocking
    _blocking = False
    remove_hook()

# ── UI ───────────────────────────────────────────────────────────────────────
BG          = "#1a1a2e"
CARD        = "#16213e"
ACCENT_OFF  = "#e74c3c"
ACCENT_ON   = "#2ecc71"
TEXT_MAIN   = "#eaeaea"
TEXT_SUB    = "#7f8c8d"
FONT_FAMILY = "Segoe UI"

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Bloqueador de Alt+Tab")
        self.geometry("360x260")
        self.resizable(False, False)
        self.configure(bg=BG)
        self.attributes("-topmost", True)
        self._active = False
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── construccion de la ventana ───────────────────────────────────────
    def _build_ui(self):
        # tarjeta central
        card = tk.Frame(self, bg=CARD, bd=0)
        card.place(relx=0.5, rely=0.5, anchor="center", width=320, height=220)

        # titulo
        tk.Label(card, text="Alt+Tab Blocker", bg=CARD, fg=TEXT_MAIN,
                 font=(FONT_FAMILY, 17, "bold")).pack(pady=(22, 0))

        # indicador LED + estado
        row = tk.Frame(card, bg=CARD)
        row.pack(pady=(8, 0))
        self._led = tk.Canvas(row, width=14, height=14, bg=CARD,
                              highlightthickness=0)
        self._led.pack(side="left", padx=(0, 6))
        self._draw_led(ACCENT_OFF)
        self._status_lbl = tk.Label(row, text="INACTIVO", bg=CARD,
                                    fg=TEXT_SUB,
                                    font=(FONT_FAMILY, 10, "bold"))
        self._status_lbl.pack(side="left")

        # boton principal
        self._btn = tk.Button(
            card, text="Bloquear Tab",
            command=self._toggle,
            font=(FONT_FAMILY, 13, "bold"),
            bg=ACCENT_OFF, fg="white",
            activebackground="#c0392b", activeforeground="white",
            relief="flat", bd=0, cursor="hand2",
            width=18, height=2
        )
        self._btn.pack(pady=(18, 0))

        # nota inferior
        tk.Label(card, text="Requiere ejecutar como Administrador",
                 bg=CARD, fg=TEXT_SUB,
                 font=(FONT_FAMILY, 8)).pack(pady=(12, 0))

    def _draw_led(self, color):
        self._led.delete("all")
        self._led.create_oval(2, 2, 12, 12, fill=color, outline="")

    # ── logica del boton ─────────────────────────────────────────────────
    def _toggle(self):
        if not self._active:
            self._activate()
        else:
            self._deactivate()

    def _activate(self):
        self._active = True
        start_hook()
        self._btn.config(text="Desbloquear Tab",
                         bg=ACCENT_ON, activebackground="#27ae60")
        self._draw_led(ACCENT_ON)
        self._status_lbl.config(text="ACTIVO — Alt+Tab bloqueado",
                                fg=ACCENT_ON)

    def _deactivate(self):
        self._active = False
        stop_hook()
        self._btn.config(text="Bloquear Tab",
                         bg=ACCENT_OFF, activebackground="#c0392b")
        self._draw_led(ACCENT_OFF)
        self._status_lbl.config(text="INACTIVO", fg=TEXT_SUB)

    def _on_close(self):
        if self._active:
            stop_hook()
        self.destroy()


if __name__ == "__main__":
    app = App()
    app.mainloop()
