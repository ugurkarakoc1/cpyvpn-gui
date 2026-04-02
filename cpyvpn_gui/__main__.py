#!/usr/bin/env python3
"""
cpyvpn_gui/__main__.py

Her açılışta bir splash ekranı gösterilir:
  - cpyvpn pyz içinde / sistemde mevcutsa: kısa "Hazırlanıyor…" animasyonu
  - cpyvpn yoksa: arka planda pip install, bitince ana pencere açılır
"""

import sys
import subprocess
import importlib
import threading
import tkinter as tk
from tkinter import messagebox

MIN_PYTHON = (3, 10)
REQUIRED   = "cpyvpn"

# ── Kontrol ───────────────────────────────────────────────────────────────────

def _python_ok() -> bool:
    return sys.version_info >= MIN_PYTHON

def _cpyvpn_ok() -> bool:
    try:
        importlib.import_module("cpyvpn")
        return True
    except ImportError:
        return False

def _install_cpyvpn() -> tuple[bool, str]:
    def _run(extra):
        r = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--quiet", REQUIRED] + extra,
            capture_output=True, text=True, timeout=120,
        )
        return r.returncode, (r.stderr.strip() or r.stdout.strip())
    try:
        rc, err = _run([])
        if rc == 0:
            return True, ""
        if "externally-managed" in err or "externally managed" in err:
            rc2, err2 = _run(["--user"])
            if rc2 == 0:
                import site
                u = site.getusersitepackages()
                if u not in sys.path:
                    sys.path.insert(0, u)
                return True, ""
            return False, err2
        return False, err
    except subprocess.TimeoutExpired:
        return False, "Kurulum zaman aşımına uğradı (120 saniye)."
    except Exception as ex:
        return False, str(ex)

# ── Splash ────────────────────────────────────────────────────────────────────

class Splash(tk.Tk):
    BG   = "#151515"
    FG   = "#e0e0e0"
    FG2  = "#888888"
    FG3  = "#3a3a3a"
    ACC  = "#1a9e6a"

    # needs_install=True  → pip install modu (uzun)
    # needs_install=False → hazırlanıyor modu (kısa, ~1.2s)
    def __init__(self, needs_install: bool):
        super().__init__()
        self._needs_install = needs_install
        self._ok   = not needs_install   # kurulum gerekmiyorsa zaten OK
        self._err  = ""
        self._frame = 0
        self._done  = False

        self.title("")
        self.configure(bg=self.BG)
        self.resizable(False, False)
        self.overrideredirect(True)      # başlık çubuğu gizle — tam splash görünümü

        W, H = 360, 180
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{W}x{H}+{(sw-W)//2}+{(sh-H)//2}")

        # ── Logo ──
        tk.Label(self, text="⬡",
                 font=("Menlo", 28), bg=self.BG, fg=self.ACC
                 ).pack(pady=(28, 0))
        tk.Label(self, text="Checkpoint VPN",
                 font=("Menlo", 13, "bold"), bg=self.BG, fg=self.FG
                 ).pack()

        # ── Durum etiketi ──
        msg = "Hazırlanıyor…" if not needs_install else "İlk kurulum yapılıyor…"
        self._lbl = tk.Label(self, text=msg,
                              font=("Menlo", 9), bg=self.BG, fg=self.FG2)
        self._lbl.pack(pady=(10, 0))

        # ── İlerleme çubuğu ──
        self._canvas = tk.Canvas(self, width=280, height=3,
                                  bg="#252525", highlightthickness=0)
        self._canvas.pack(pady=(10, 0))
        self._bar = self._canvas.create_rectangle(0, 0, 0, 3,
                                                   fill=self.ACC, outline="")

        # ── Alt not ──
        note = "pip install cpyvpn" if needs_install else "cpyvpn " + self._cpyvpn_ver()
        self._lbl2 = tk.Label(self, text=note,
                               font=("Menlo", 8), bg=self.BG, fg=self.FG3)
        self._lbl2.pack(pady=(6, 0))

        # ── Başlat ──
        if needs_install:
            t = threading.Thread(target=self._run_install, daemon=True)
            t.start()
            self._animate_indeterminate()
        else:
            self._animate_fill()

    def _cpyvpn_ver(self) -> str:
        try:
            from cpyvpn import __version__
            return __version__.VERSION
        except Exception:
            return ""

    # Belirsiz kayan şerit (kurulum sırasında)
    def _animate_indeterminate(self):
        if self._done:
            return
        W = 280
        self._frame = (self._frame + 1) % 60
        t = self._frame / 60
        # sinüs ile yumuşak hareket
        import math
        cx = int((math.sin(t * math.pi * 2) + 1) / 2 * (W + 80)) - 40
        x1, x2 = max(0, cx - 60), min(W, cx + 60)
        self._canvas.coords(self._bar, x1, 0, x2, 3)
        dots = "." * (self._frame % 4)
        self._lbl.config(text=f"Kurulum yapılıyor{dots:<3}")
        self.after(30, self._animate_indeterminate)

    # Dolum animasyonu (hazırlanıyor, ~1.2s)
    def _animate_fill(self):
        W   = 280
        DUR = 900   # ms
        STP = 30    # ms adım

        steps = DUR // STP
        step  = [0]

        def tick():
            step[0] += 1
            pct = step[0] / steps
            # ease-out: yavaşlayarak dolar
            import math
            eased = math.sin(pct * math.pi / 2)
            w = int(eased * W)
            self._canvas.coords(self._bar, 0, 0, w, 3)
            if step[0] < steps:
                self.after(STP, tick)
            else:
                # Dolunca 200ms bekle, kapat
                self.after(200, self._finish)

        self.after(STP, tick)

    def _run_install(self):
        ok, err = _install_cpyvpn()
        self._ok  = ok
        self._err = err
        self.after(0, self._finish)

    def _finish(self):
        self._done = True
        self.destroy()


# ── Giriş ────────────────────────────────────────────────────────────────────

def main():
    # Python sürüm kontrolü
    if not _python_ok():
        needed  = ".".join(str(x) for x in MIN_PYTHON)
        current = ".".join(str(x) for x in sys.version_info[:3])
        try:
            root = tk.Tk(); root.withdraw()
            messagebox.showerror("Python sürümü yetersiz",
                                  f"Python {needed}+ gerekli.\nMevcut: {current}")
            root.destroy()
        except Exception:
            print(f"HATA: Python {needed}+ gerekli. Mevcut: {current}")
        sys.exit(1)

    needs_install = not _cpyvpn_ok()

    # Splash her zaman açılır
    splash = Splash(needs_install)
    splash.mainloop()

    # Kurulum başarısız
    if not splash._ok:
        err = splash._err or "Bilinmeyen hata"
        try:
            root = tk.Tk(); root.withdraw()
            messagebox.showerror(
                "Kurulum başarısız",
                f"cpyvpn kurulamadı:\n\n{err}\n\n"
                "İnternet bağlantınızı kontrol edin veya\n"
                "'pip install cpyvpn' komutunu elle çalıştırın.")
            root.destroy()
        except Exception:
            print(f"HATA: cpyvpn kurulamadı: {err}")
        sys.exit(1)

    if needs_install:
        importlib.invalidate_caches()

    from cpyvpn_gui.app import VPNApp
    VPNApp().mainloop()


if __name__ == "__main__":
    main()
