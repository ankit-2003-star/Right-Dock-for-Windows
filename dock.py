"""
RightDock — auto-hide right-edge dock for Windows
Build:
  pip install pillow
  pyinstaller --onefile --noconsole --name RightDock dock.py
"""
import tkinter as tk
from tkinter import messagebox, filedialog, simpledialog
import json, os, subprocess, traceback, shutil
import ctypes
import ctypes.wintypes
import sys

try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# ══════════════════════════════════════════════════════════════════════════════
#  WINDOWS ACRYLIC / ROUNDED-CORNER HELPERS
# ══════════════════════════════════════════════════════════════════════════════

# DWM accent policy structures
class ACCENTPOLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState",   ctypes.c_int),
        ("AccentFlags",   ctypes.c_int),
        ("GradientColor", ctypes.c_uint),
        ("AnimationId",   ctypes.c_int),
    ]

class WINCOMPATTRDATA(ctypes.Structure):
    _fields_ = [
        ("Attribute",  ctypes.c_int),
        ("pData",      ctypes.c_void_p),
        ("ulDataSize", ctypes.c_ulong),
    ]

# DWM rounded corner attribute (Windows 11+)
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND        = 2   # full round
DWMWCP_ROUNDSMALL   = 3   # small round

# Accent states
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4   # acrylic (Win10 1803+)
ACCENT_ENABLE_BLURBEHIND        = 3   # plain blur (fallback)

def _get_hwnd(win):
    """Return the Win32 HWND for a Tk window."""
    return ctypes.windll.user32.GetParent(win.winfo_id())

def apply_acrylic(win, tint_color: int = 0xCC1c1c2e):
    """
    Apply an acrylic/blur-behind effect to a Tk Toplevel.
    tint_color: 0xAARRGGBB — AA=opacity of tint (higher = more opaque/less see-through).
    Falls back silently on older Windows versions.
    """
    try:
        hwnd = _get_hwnd(win)
        accent          = ACCENTPOLICY()
        accent.AccentState   = ACCENT_ENABLE_ACRYLICBLURBEHIND
        accent.AccentFlags   = 0x02                    # draw on full window
        accent.GradientColor = tint_color              # AABBGGRR in memory (little-endian)
        accent.AnimationId   = 0

        data          = WINCOMPATTRDATA()
        data.Attribute  = 19                           # WCA_ACCENT_POLICY
        data.pData      = ctypes.cast(ctypes.byref(accent), ctypes.c_void_p)
        data.ulDataSize = ctypes.sizeof(accent)

        ctypes.windll.user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))
    except Exception:
        # Silently ignore — non-Windows or missing API
        pass

def apply_rounded_corners(win, style=DWMWCP_ROUNDSMALL):
    """
    Ask DWM to round the corners of a borderless window (Windows 11+).
    On Windows 10 this is a no-op.
    """
    try:
        hwnd  = _get_hwnd(win)
        value = ctypes.c_int(style)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd,
            DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(value),
            ctypes.sizeof(value),
        )
    except Exception:
        pass

# ══════════════════════════════════════════════════════════════════════════════
#  CONSTANTS
# ══════════════════════════════════════════════════════════════════════════════
DOCK_W     = 68
ICON_SZ    = 42
PEEK_W     = 5
SLIDE_STEP = 18
SLIDE_MS   = 11
HIDE_DELAY = 500

# Acrylic tint: 0xAA_BB_GG_RR  (little-endian / Windows COLORREF+alpha order)
# 0x28 alpha ≈ 15% opaque tint — very light frosted glass, mostly see-through blur
ACRYLIC_TINT = 0x281f1f2a   # barely-there dark tint, frosted glass feel

BG      = "#13131f"          # used for non-dock widgets (dialogs, menus)
DOCK_BG = ""                 # empty string = transparent bg key for the dock canvas
CARD    = "#1c1c2e"
HOV     = "#2a2a40"
ACCENT  = "#6366f1"
ACCENT2 = "#818cf8"
SEP     = "#252538"
TEXT    = "#e2e8f0"
MUTED   = "#64748b"
DANGER  = "#f87171"

ICONS_DIR = os.path.join(os.path.expanduser("~"), ".rightdock_icons")
SAVE_FILE = os.path.join(os.path.expanduser("~"), ".rightdock.json")
os.makedirs(ICONS_DIR, exist_ok=True)

# ══════════════════════════════════════════════════════════════════════════════
#  PERSISTENCE  — empty by default
# ══════════════════════════════════════════════════════════════════════════════
def load_apps():
    if os.path.exists(SAVE_FILE):
        try:
            with open(SAVE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for a in data:
                a.pop("running", None)
                a.setdefault("ico",  "")
                a.setdefault("args", "")
            return data
        except Exception:
            pass
    return []

def save_apps(apps):
    try:
        with open(SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(apps, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

# ══════════════════════════════════════════════════════════════════════════════
#  ICON LOADING
# ══════════════════════════════════════════════════════════════════════════════
_photo_cache: dict = {}

def load_icon(ico_path: str, size: int = ICON_SZ):
    if not HAS_PIL or not ico_path or not os.path.exists(ico_path):
        return None
    key = (ico_path, size)
    if key in _photo_cache:
        return _photo_cache[key]
    try:
        img    = Image.open(ico_path)
        frames = []
        try:
            while True:
                frames.append(img.copy())
                img.seek(img.tell() + 1)
        except EOFError:
            pass
        if frames:
            img = min(frames, key=lambda f: abs(f.size[0] - size))
        img   = img.convert("RGBA").resize((size, size), Image.LANCZOS)
        # The dock punches transparency via an exact color-key match against
        # the canvas bg. Anti-aliased icon edges have semi-transparent alpha,
        # which Tk blends with that bg color BEFORE the color-key check runs —
        # producing a dark halo around icons since the blended pixel no
        # longer matches the key exactly. Collapsing alpha to a hard 0/255
        # mask means every pixel is either pure bg (gets keyed out) or pure
        # icon color (no blend), eliminating the halo.
        r, g, b, a = img.split()
        a = a.point(lambda v: 255 if v >= 128 else 0)
        img   = Image.merge("RGBA", (r, g, b, a))
        photo = ImageTk.PhotoImage(img)
        _photo_cache[key] = photo
        return photo
    except Exception:
        return None

def copy_ico(src: str, name: str) -> str:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)
    ext  = os.path.splitext(src)[1] or ".ico"
    dst  = os.path.join(ICONS_DIR, f"{safe}{ext}")
    try:
        shutil.copy2(src, dst)
        return dst
    except Exception:
        return src

# ══════════════════════════════════════════════════════════════════════════════
#  CANVAS TOOLTIP
# ══════════════════════════════════════════════════════════════════════════════
class CanvasTooltip:
    def __init__(self, canvas, text):
        self.cv      = canvas
        self.text    = text
        self.tip_win = None

    def attach(self, *ids):
        for iid in ids:
            self.cv.tag_bind(iid, "<Enter>", self._show, add="+")
            self.cv.tag_bind(iid, "<Leave>", self._hide, add="+")
        return self

    def _show(self, ev):
        self._hide()
        try:
            tw = tk.Toplevel(self.cv)
            tw.overrideredirect(True)
            tw.attributes("-topmost", True)
            tk.Label(tw, text=self.text, bg="#1a1a2e", fg=TEXT,
                     font=("Segoe UI", 10, "bold"),
                     padx=12, pady=6).pack()
            tw.update_idletasks()
            tw.geometry(f"+{ev.x_root - tw.winfo_width() - 14}"
                        f"+{ev.y_root - tw.winfo_height()//2}")
            self.tip_win = tw
        except Exception:
            pass

    def _hide(self, _=None):
        if self.tip_win:
            try:   self.tip_win.destroy()
            except Exception: pass
            self.tip_win = None

# ══════════════════════════════════════════════════════════════════════════════
#  CUSTOM CONTEXT MENU
# ══════════════════════════════════════════════════════════════════════════════
class CtxMenu(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=SEP)
        self._frame = tk.Frame(self, bg=CARD, padx=1, pady=1)
        self._frame.pack(fill="both", expand=True, padx=1, pady=1)
        self.withdraw()
        self.bind("<FocusOut>", lambda e: self.hide())

    def clear(self):
        for w in self._frame.winfo_children():
            w.destroy()

    def add(self, label, command, color=TEXT, sep_before=False):
        if sep_before:
            tk.Frame(self._frame, bg=SEP, height=1).pack(fill="x", pady=(2, 0))
        row = tk.Label(self._frame, text=label, bg=CARD, fg=color,
                       font=("Segoe UI", 10), anchor="w",
                       padx=14, pady=7, cursor="hand2")
        row.pack(fill="x")
        row.bind("<Enter>",    lambda e, r=row: r.config(bg=HOV))
        row.bind("<Leave>",    lambda e, r=row: r.config(bg=CARD))
        row.bind("<Button-1>", lambda e, cmd=command: self._run(cmd))

    def _run(self, cmd):
        self.hide()
        cmd()

    def popup(self, x, y):
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w = self._frame.winfo_reqwidth()  + 2
        h = self._frame.winfo_reqheight() + 2
        if x + w > sw: x = sw - w - 4
        if y + h > sh: y = sh - h - 4
        self.geometry(f"+{x}+{y}")
        self.deiconify()
        self.focus_set()
        self.lift()

    def hide(self):
        self.withdraw()

# ══════════════════════════════════════════════════════════════════════════════
#  ADD / EDIT APP DIALOG
#  Layout is fully static — no dynamic pack/forget tricks.
#  Both exe_frame and store_frame exist in a fixed-size slot; we show/hide
#  them by toggling their visibility with place() inside a fixed container.
# ══════════════════════════════════════════════════════════════════════════════
class AppDialog(tk.Toplevel):
    def __init__(self, parent, existing_names, mode="add", app=None):
        super().__init__(parent)
        self.result       = None
        self.existing     = existing_names
        self.mode         = mode
        self._app         = app or {}
        self._ico_path    = self._app.get("ico", "")
        self._preview_img = None

        self.title("Pin an App" if mode == "add" else "Edit App")
        self.resizable(False, False)
        self.configure(bg=BG)
        self.attributes("-topmost", True)

        W, H = 490, 500
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{W}x{H}+{sw//2 - W//2}+{sh//2 - H//2}")

        self._build()
        self.grab_set()
        self.focus_force()

    # ─────────────────────────────────────────────────────────────────────────
    def _build(self):
        PAD = 22

        # ── 1. Header (fixed top) ────────────────────────────────────────────
        hdr = tk.Frame(self, bg=CARD, height=52)
        hdr.pack(side="top", fill="x")
        hdr.pack_propagate(False)
        title_txt = "📌   Pin an App to Dock" if self.mode == "add" else "✏️   Edit App"
        tk.Label(hdr, text=title_txt, bg=CARD, fg=TEXT,
                 font=("Segoe UI", 12, "bold")).pack(side="left", padx=18)

        # ── 2. Footer (fixed bottom, packed BEFORE body so it never gets pushed out) ──
        foot = tk.Frame(self, bg="#0b0b18", height=62)
        foot.pack(side="bottom", fill="x")
        foot.pack_propagate(False)

        tk.Button(foot, text="  Cancel  ",
                  bg="#22223a", fg=MUTED,
                  activebackground=HOV, activeforeground=TEXT,
                  font=("Segoe UI", 10), relief="flat", bd=0,
                  cursor="hand2", padx=16, pady=8,
                  command=self.destroy
                  ).pack(side="right", padx=(6, 18), pady=12)

        pin_lbl = "  ＋  Pin App  " if self.mode == "add" else "  ✔  Save  "
        tk.Button(foot, text=pin_lbl,
                  bg=ACCENT, fg="white",
                  activebackground=ACCENT2, activeforeground="white",
                  font=("Segoe UI", 10, "bold"), relief="flat", bd=0,
                  cursor="hand2", padx=16, pady=8,
                  command=self._submit
                  ).pack(side="right", pady=12)

        # ── 3. Scrollable body (fills remaining space) ───────────────────────
        body = tk.Frame(self, bg=BG, padx=PAD, pady=6)
        body.pack(side="top", fill="both", expand=True)

        # App name
        self._lbl(body, "App name")
        self.name_var = tk.StringVar(value=self._app.get("name", ""))
        name_e = self._mkentry(body, self.name_var)
        name_e.pack(fill="x", ipady=8)
        name_e.focus_set()

        # Launch type radios
        self._lbl(body, "Launch type")
        self.launch_type = tk.StringVar(
            value="store" if self._app.get("args") else "exe")
        rb_row = tk.Frame(body, bg=BG)
        rb_row.pack(fill="x", pady=(0, 4))
        for val, lbl in (("exe",   "Regular .exe app"),
                         ("store", "Microsoft Store / protocol")):
            tk.Radiobutton(rb_row, text=lbl,
                           variable=self.launch_type, value=val,
                           bg=BG, fg=TEXT, selectcolor=CARD,
                           activebackground=BG, activeforeground=TEXT,
                           font=("Segoe UI", 9),
                           command=self._on_type_change
                           ).pack(side="left", padx=(0, 18))

        # ── Dynamic slot: fixed-height container that holds ONE visible frame ─
        # Height is enough for the taller (store) option
        self.slot = tk.Frame(body, bg=BG, height=148)
        self.slot.pack(fill="x")
        self.slot.pack_propagate(False)   # keep fixed height regardless of content

        # -- EXE sub-frame (placed inside slot) --
        self.exe_frame = tk.Frame(self.slot, bg=BG)
        self._lbl(self.exe_frame, "Executable path (.exe)")
        exe_row = tk.Frame(self.exe_frame, bg=BG)
        exe_row.pack(fill="x")
        self.path_var = tk.StringVar(value=self._app.get("path", "")
                                     if not self._app.get("args") else "")
        self._mkentry(exe_row, self.path_var).pack(
            side="left", fill="x", expand=True, ipady=8)
        tk.Button(exe_row, text=" Browse ",
                  bg=CARD, fg=TEXT, activebackground=HOV, activeforeground=TEXT,
                  font=("Segoe UI", 9), relief="flat", bd=0,
                  cursor="hand2", padx=6,
                  command=self._browse_exe
                  ).pack(side="left", padx=(6, 0), ipady=8)

        # -- Store sub-frame (placed inside slot) --
        self.store_frame = tk.Frame(self.slot, bg=BG)
        self._lbl(self.store_frame, "Launcher  (usually C:\\Windows\\explorer.exe)")
        sp_row = tk.Frame(self.store_frame, bg=BG)
        sp_row.pack(fill="x")
        self.store_path_var = tk.StringVar(
            value=self._app.get("path", r"C:\Windows\explorer.exe"))
        self._mkentry(sp_row, self.store_path_var).pack(
            side="left", fill="x", expand=True, ipady=8)
        tk.Button(sp_row, text=" Browse ",
                  bg=CARD, fg=TEXT, activebackground=HOV, activeforeground=TEXT,
                  font=("Segoe UI", 9), relief="flat", bd=0,
                  cursor="hand2", padx=6,
                  command=self._browse_exe_store
                  ).pack(side="left", padx=(6, 0), ipady=8)

        self._lbl(self.store_frame, "App ID arguments")
        self.args_var = tk.StringVar(value=self._app.get("args", ""))
        self._mkentry(self.store_frame, self.args_var).pack(fill="x", ipady=8)

        tk.Label(self.store_frame,
                 text="💡 Get ID:  Win+R → shell:AppsFolder → right-click app"
                      " → Create shortcut → check shortcut Target field",
                 bg=BG, fg=MUTED, font=("Segoe UI", 8),
                 wraplength=440, justify="left"
                 ).pack(anchor="w", pady=(4, 0))

        # Both sub-frames placed at same position; we show one at a time
        self.exe_frame.place(x=0, y=0, relwidth=1)
        self.store_frame.place(x=0, y=0, relwidth=1)

        # ── Icon row ─────────────────────────────────────────────────────────
        self._lbl(body, "App icon  (.ico / .png / .jpg)")
        ico_row = tk.Frame(body, bg=BG)
        ico_row.pack(fill="x")

        self.ico_label = tk.Label(
            ico_row,
            text=os.path.basename(self._ico_path) if self._ico_path else "No icon chosen",
            bg=BG, fg=TEXT if self._ico_path else MUTED,
            font=("Segoe UI", 9))
        self.ico_label.pack(side="left", fill="x", expand=True)

        self.preview_cv = tk.Canvas(ico_row, width=36, height=36,
                                    bg=BG, highlightthickness=0)
        self.preview_cv.pack(side="left", padx=(8, 0))

        tk.Button(ico_row, text=" Choose icon ",
                  bg=ACCENT, fg="white",
                  activebackground=ACCENT2, activeforeground="white",
                  font=("Segoe UI", 9, "bold"), relief="flat", bd=0,
                  cursor="hand2", padx=8,
                  command=self._browse_ico
                  ).pack(side="left", padx=(8, 0), ipady=6)

        if self._ico_path:
            self._show_preview(self._ico_path)

        # Show correct sub-frame
        self._on_type_change()

    # ── type toggle ───────────────────────────────────────────────────────────
    def _on_type_change(self):
        if self.launch_type.get() == "exe":
            self.store_frame.lower()   # hide behind exe_frame
            self.exe_frame.lift()      # bring exe_frame to front
        else:
            self.exe_frame.lower()
            self.store_frame.lift()

    # ── helpers ───────────────────────────────────────────────────────────────
    def _lbl(self, p, t):
        tk.Label(p, text=t, bg=BG, fg=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(8, 2))

    def _mkentry(self, parent, var):
        return tk.Entry(parent, textvariable=var,
                        bg=CARD, fg=TEXT, insertbackground=TEXT,
                        relief="flat", font=("Segoe UI", 10),
                        highlightthickness=1,
                        highlightbackground=SEP, highlightcolor=ACCENT)

    def _browse_exe(self):
        p = filedialog.askopenfilename(
            parent=self, title="Select executable",
            filetypes=[("Executable", "*.exe"), ("All files", "*.*")])
        if p:
            self.path_var.set(p)
            if not self.name_var.get().strip():
                self.name_var.set(os.path.splitext(os.path.basename(p))[0])

    def _browse_exe_store(self):
        p = filedialog.askopenfilename(
            parent=self, title="Select launcher",
            filetypes=[("Executable", "*.exe"), ("All files", "*.*")])
        if p:
            self.store_path_var.set(p)

    def _browse_ico(self):
        p = filedialog.askopenfilename(
            parent=self, title="Choose icon file",
            filetypes=[("Icon / image", "*.ico *.png *.jpg *.jpeg"),
                       ("All files", "*.*")])
        if not p: return
        self._ico_path = p
        short = os.path.basename(p)
        if len(short) > 34: short = "…" + short[-32:]
        self.ico_label.config(text=short, fg=TEXT)
        self._show_preview(p)

    def _show_preview(self, path):
        if not HAS_PIL: return
        try:
            img = Image.open(path).convert("RGBA").resize((32, 32), Image.LANCZOS)
            self._preview_img = ImageTk.PhotoImage(img)
            self.preview_cv.delete("all")
            self.preview_cv.create_image(18, 18,
                                         image=self._preview_img,
                                         anchor="center")
        except Exception:
            pass

    def _submit(self):
        name = self.name_var.get().strip()
        t    = self.launch_type.get()

        if not name:
            messagebox.showwarning("Missing name",
                "Please enter an app name.", parent=self); return

        if self.mode == "add" and name in self.existing:
            messagebox.showwarning("Already pinned",
                f'"{name}" is already on the dock.', parent=self); return

        if t == "exe":
            path = self.path_var.get().strip()
            args = ""
            if not path:
                messagebox.showwarning("Missing path",
                    "Please enter or browse for the .exe path.", parent=self)
                return
        else:
            path = self.store_path_var.get().strip()
            args = self.args_var.get().strip()
            if not path:
                messagebox.showwarning("Missing path",
                    "Please enter the launcher path.", parent=self); return
            if not args:
                messagebox.showwarning("Missing arguments",
                    "Please enter the Store app ID arguments.", parent=self)
                return

        ico_stored = copy_ico(self._ico_path, name) if self._ico_path else ""
        self.result = {"name": name, "path": path,
                       "args": args, "ico": ico_stored}
        self.destroy()

# ══════════════════════════════════════════════════════════════════════════════
#  DOCK
# ══════════════════════════════════════════════════════════════════════════════
class Dock:
    def __init__(self, root):
        self.root     = root
        self.apps     = load_apps()
        self.visible  = False
        self._anim_id = None
        self._hide_id = None
        self._photos  = []

        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()
        self.sw, self.sh = sw, sh
        self._calc_geo()
        self._cur_x = self.hidden_x

        # trigger strip — sized to dock height/position, not full screen
        self.trig = tk.Toplevel(root)
        self.trig.overrideredirect(True)
        self.trig.attributes("-topmost", True)
        self.trig.attributes("-alpha", 0.01)
        self.trig.geometry(f"{PEEK_W}x{self.dock_h}+{sw - PEEK_W}+{self.dock_y}")
        self.trig.bind("<Enter>", self._trigger_enter)

        # dock window
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        # Use a transparent color-key so the acrylic effect shows through
        self.win.configure(bg=BG)
        self.win.attributes("-transparentcolor", BG)
        self.win.geometry(
            f"{DOCK_W}x{self.dock_h}+{self._cur_x}+{self.dock_y}")
        self.win.bind("<Enter>", self._win_enter)
        self.win.bind("<Leave>", self._win_leave)

        # Acrylic blur-behind + rounded corners (Windows 10 1803+ / 11)
        self.win.update_idletasks()          # ensure HWND is ready
        apply_acrylic(self.win, ACRYLIC_TINT)
        apply_rounded_corners(self.win, DWMWCP_ROUNDSMALL)

        self.ctx = CtxMenu(self.win)
        # Drag-to-reorder state
        self._drag_idx    = None   # index of icon being dragged
        self._drag_ghost  = None   # canvas item id of ghost indicator
        self._drag_cv     = None   # canvas reference during drag
        self._draw()

    def _calc_geo(self):
        n = max(len(self.apps), 1)
        h = min(self.sh - 60, n * (ICON_SZ + 10) + 88)
        self.dock_h   = h
        self.dock_y   = (self.sh - h) // 2
        self.shown_x  = self.sw - DOCK_W
        self.hidden_x = self.sw + 2
        # Keep trigger strip aligned to dock height + vertical position
        if hasattr(self, "trig"):
            self.trig.geometry(
                f"{PEEK_W}x{self.dock_h}+{self.sw - PEEK_W}+{self.dock_y}")

    def _draw(self):
        self._calc_geo()
        self._photos = []
        self.win.geometry(
            f"{DOCK_W}x{self.dock_h}+{self._cur_x}+{self.dock_y}")

        for w in self.win.winfo_children():
            w.destroy()

        self.ctx = CtxMenu(self.win)

        # Canvas bg matches the transparent color-key so acrylic shows through
        cv = tk.Canvas(self.win, width=DOCK_W, height=self.dock_h,
                       bg=BG, highlightthickness=0)
        cv.pack(fill="both", expand=True)

        # Accent bar removed — fully transparent frosted glass look
        y = 10
        for idx, app in enumerate(self.apps):
            self._draw_icon(cv, idx, app, y)
            y += ICON_SZ + 10

        # Faint separator — visible but not heavy over glass
        cv.create_line(10, y + 2, DOCK_W - 6, y + 2, fill="#555566", width=1)
        self._draw_plus(cv, y + 12)

        # Re-apply acrylic + corners after every redraw (children are recreated)
        self.win.update_idletasks()
        apply_acrylic(self.win, ACRYLIC_TINT)
        apply_rounded_corners(self.win, DWMWCP_ROUNDSMALL)

    def _draw_icon(self, cv, idx, app, y):
        cx   = DOCK_W // 2
        half = ICON_SZ // 2
        photo = load_icon(app.get("ico", ""), ICON_SZ)

        hl = cv.create_rectangle(
            cx - half - 4, y - 3,
            cx + half + 4, y + ICON_SZ + 3,
            fill="", outline="", width=0)

        if photo:
            self._photos.append(photo)
            img_item = cv.create_image(cx, y + half,
                                       image=photo, anchor="center")
            items = (img_item,)
        else:
            tile = self._rrect(cv, cx - half, y,
                               cx + half, y + ICON_SZ,
                               9, fill="#333345", outline="#444460", width=1)
            lbl  = cv.create_text(cx, y + half,
                                  text=app["name"][:2].upper(),
                                  font=("Segoe UI", 13, "bold"),
                                  fill=TEXT, anchor="center")
            items = (tile, lbl)

        def on_enter(e):  cv.itemconfig(hl, fill="#3a3a50")
        def on_leave(e):  cv.itemconfig(hl, fill="")

        for it in items + (hl,):
            cv.tag_bind(it, "<Enter>",    on_enter)
            cv.tag_bind(it, "<Leave>",    on_leave)
            cv.tag_bind(it, "<Button-3>", lambda e, i=idx: self._show_ctx(e, i))
            cv.tag_bind(it, "<ButtonPress-1>",   lambda e, i=idx: self._drag_start(e, i))
            cv.tag_bind(it, "<B1-Motion>",       lambda e: self._drag_motion(e))
            cv.tag_bind(it, "<ButtonRelease-1>", lambda e, i=idx: self._drag_end(e, i))

        CanvasTooltip(cv, app["name"]).attach(*items, hl)

    def _draw_plus(self, cv, y):
        cx   = DOCK_W // 2
        half = ICON_SZ // 2

        tile = self._rrect(cv, cx - half, y,
                           cx + half, y + ICON_SZ,
                           9, fill="#2a2a3a", outline="#3d3d55", width=1)
        plus = cv.create_text(cx, y + half, text="+",
                              font=("Segoe UI", 22, "bold"),
                              fill="#aaaacc", anchor="center")

        def enter(e):
            cv.itemconfig(tile, fill="#3d3d55", outline=ACCENT2)
            cv.itemconfig(plus, fill=ACCENT2)
        def leave(e):
            cv.itemconfig(tile, fill="#2a2a3a", outline="#3d3d55")
            cv.itemconfig(plus, fill="#aaaacc")

        for it in (tile, plus):
            cv.tag_bind(it, "<Enter>",    enter)
            cv.tag_bind(it, "<Leave>",    leave)
            cv.tag_bind(it, "<Button-1>", lambda e: self._open_add())

        CanvasTooltip(cv, "Pin an app").attach(tile, plus)

    @staticmethod
    def _rrect(cv, x1, y1, x2, y2, r, **kw):
        p = [x1+r,y1, x2-r,y1, x2,y1, x2,y1+r,
             x2,y2-r, x2,y2, x2-r,y2, x1+r,y2,
             x1,y2, x1,y2-r, x1,y1+r, x1,y1, x1+r,y1]
        return cv.create_polygon(p, smooth=True, **kw)

    # ── Drag-to-reorder ──────────────────────────────────────────────────────
    def _drag_start(self, event, idx):
        """Record which icon is being dragged; wait for motion to confirm drag intent."""
        self._drag_idx   = idx
        self._drag_start_y = event.y
        self._drag_moved = False
        self._drag_cv    = event.widget   # the canvas

    def _drag_motion(self, event):
        if self._drag_idx is None:
            return
        cv = self._drag_cv
        dy = abs(event.y - self._drag_start_y)
        if dy < 6:          # small dead-zone — avoid triggering on accidental jitter
            return
        self._drag_moved = True
        self._cancel_hide()   # keep dock open while dragging

        # Compute which slot the cursor is hovering over
        target = self._y_to_idx(event.y)

        # Draw / move the insertion indicator line
        if self._drag_ghost is not None:
            cv.delete(self._drag_ghost)
        if target is not None:
            ins_y = 10 + target * (ICON_SZ + 10) - 4
            self._drag_ghost = cv.create_line(
                8, ins_y, DOCK_W - 8, ins_y,
                fill=ACCENT2, width=2, dash=(4, 2))
            cv.tag_raise(self._drag_ghost)

    def _drag_end(self, event, idx=None):
        if self._drag_idx is None:
            return
        cv = self._drag_cv
        if self._drag_ghost is not None:
            cv.delete(self._drag_ghost)
            self._drag_ghost = None

        was_drag = self._drag_moved
        src      = self._drag_idx

        self._drag_idx   = None
        self._drag_moved = False
        self._drag_cv    = None

        if was_drag:
            target = self._y_to_idx(event.y)
            if target is not None and target != src:
                # Insert the dragged item before the target slot
                item = self.apps.pop(src)
                # After pop, target may shift by one if src was before it
                insert_at = target if target <= src else target - 1
                insert_at = max(0, min(insert_at, len(self.apps)))
                self.apps.insert(insert_at, item)
                save_apps(self.apps)
                self._draw()
        else:
            # Plain click (no drag movement) — launch the app
            if idx is not None:
                self._launch(idx)

    def _y_to_idx(self, y):
        """Map a canvas y-coordinate to the insertion index (0 .. len(apps))."""
        n = len(self.apps)
        for i in range(n):
            slot_top = 10 + i * (ICON_SZ + 10)
            slot_mid = slot_top + (ICON_SZ + 10) // 2
            if y < slot_mid:
                return i
        return n   # after the last icon (but not into the + button area)

    def _trigger_enter(self, _=None):
        self._cancel_hide()
        if not self.visible:
            self._animate_to(self.shown_x)

    def _win_enter(self, _=None): self._cancel_hide()
    def _win_leave(self, _=None): self._schedule_hide()

    def _schedule_hide(self, _=None):
        self._cancel_hide()
        self._hide_id = self.win.after(
            HIDE_DELAY, lambda: self._animate_to(self.hidden_x))

    def _cancel_hide(self, _=None):
        if self._hide_id:
            self.win.after_cancel(self._hide_id)
            self._hide_id = None

    def _animate_to(self, target):
        if self._anim_id:
            self.win.after_cancel(self._anim_id)
            self._anim_id = None

        def step():
            diff = target - self._cur_x
            if abs(diff) <= SLIDE_STEP:
                self._cur_x = target
                self.win.geometry(
                    f"{DOCK_W}x{self.dock_h}+{self._cur_x}+{self.dock_y}")
                self.visible = (target == self.shown_x)
            else:
                self._cur_x += SLIDE_STEP if diff > 0 else -SLIDE_STEP
                self.win.geometry(
                    f"{DOCK_W}x{self.dock_h}+{self._cur_x}+{self.dock_y}")
                self._anim_id = self.win.after(SLIDE_MS, step)
        step()

    def _launch(self, idx):
        app  = self.apps[idx]
        path = os.path.expandvars(app.get("path", "").strip())
        args = app.get("args", "").strip()
        if not path:
            messagebox.showinfo("No path set",
                f'No path set for "{app["name"]}".\nRight-click → Edit.',
                parent=self.win); return
        try:
            if args:
                subprocess.Popen([path, args])
            elif path.startswith("ms-") or (":" in path and len(path) < 30):
                os.startfile(path)
            else:
                subprocess.Popen([path])
        except Exception as ex:
            messagebox.showerror("Launch failed", str(ex), parent=self.win)

    def _show_ctx(self, event, idx):
        app = self.apps[idx]
        n   = len(self.apps)
        m   = self.ctx
        m.clear()
        m.add(f"▶   Open  {app['name']}",  lambda i=idx: self._launch(i))
        m.add("✏️   Edit app",              lambda i=idx: self._edit(i),       sep_before=True)
        m.add("🖼️   Change icon",           lambda i=idx: self._change_icon(i))
        if idx > 0:
            m.add("⬆️   Move up",           lambda i=idx: self._move(i, -1),   sep_before=True)
        if idx < n - 1:
            m.add("⬇️   Move down",         lambda i=idx: self._move(i, +1),   sep_before=(idx == 0))
        m.add("🗑️   Delete from dock",      lambda i=idx: self._delete(i),     sep_before=True, color=DANGER)
        m.popup(event.x_root, event.y_root)

    def _edit(self, idx):
        app      = self.apps[idx]
        existing = {a["name"] for a in self.apps} - {app["name"]}
        dlg = AppDialog(self.win, existing, mode="edit", app=app)
        self.win.wait_window(dlg)
        if dlg.result:
            old = self.apps[idx].get("ico", "")
            _photo_cache.pop((old, ICON_SZ), None)
            self.apps[idx] = dlg.result
            save_apps(self.apps)
            self._draw()

    def _change_icon(self, idx):
        p = filedialog.askopenfilename(
            parent=self.win, title="Choose icon file",
            filetypes=[("Icon / image", "*.ico *.png *.jpg *.jpeg"),
                       ("All files", "*.*")])
        if p:
            old = self.apps[idx].get("ico", "")
            _photo_cache.pop((old, ICON_SZ), None)
            self.apps[idx]["ico"] = copy_ico(p, self.apps[idx]["name"])
            save_apps(self.apps)
            self._draw()

    def _move(self, idx, direction):
        """Swap app at idx with the one above (-1) or below (+1)."""
        new_idx = idx + direction
        if 0 <= new_idx < len(self.apps):
            self.apps[idx], self.apps[new_idx] = self.apps[new_idx], self.apps[idx]
            save_apps(self.apps)
            self._draw()

    def _delete(self, idx):
        name = self.apps[idx]["name"]
        if messagebox.askyesno("Delete",
                f'Remove "{name}" from the dock?', parent=self.win):
            self.apps.pop(idx)
            save_apps(self.apps)
            self._draw()

    def _open_add(self):
        existing = {a["name"] for a in self.apps}
        dlg = AppDialog(self.win, existing, mode="add")
        self.win.wait_window(dlg)
        if dlg.result:
            self.apps.append(dlg.result)
            save_apps(self.apps)
            self._draw()

# ══════════════════════════════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════════════════════════════
def main():
    try:
        root = tk.Tk()
        root.withdraw()
        root.title("RightDock")
        root.protocol("WM_DELETE_WINDOW", root.quit)
        Dock(root)
        root.mainloop()
    except Exception:
        log = os.path.join(os.path.expanduser("~"), "rightdock_error.txt")
        with open(log, "w") as f:
            traceback.print_exc(file=f)
        messagebox.showerror("RightDock crashed",
            f"Error log saved to:\n{log}")

if __name__ == "__main__":
    main()