#!/usr/bin/env python3
"""
cpyvpn_gui/app.py
Checkpoint VPN — tkinter GUI

Desteklenen akış:
  python -m cpyvpn.client vpn.example.com --nocert
    1. Realm seçimi  (Radius_MFA / Standard / …)
    2. Kullanıcı adı + Şifre
    3. OTP / SecurID kodu
"""

import queue
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
from pathlib import Path
from datetime import datetime

from .profiles   import ProfileStore
from .command    import build_command
from .pty_driver import PTYDriver

# ── Tema ─────────────────────────────────────────────────────────────────────
BG      = "#151515"
BG2     = "#1e1e1e"
BG3     = "#272727"
FG      = "#e0e0e0"
FG2     = "#888888"
FG3     = "#3a3a3a"
ACC     = "#1a9e6a"
ACC_RED = "#c0392b"
ACC_AMB = "#d4820a"
BORDER  = "#2e2e2e"


def mono(size=10, bold=False):
    return ("Menlo", size, "bold" if bold else "normal")


class VPNApp(tk.Tk):

    def __init__(self):
        super().__init__()
        self.title("Checkpoint VPN")
        self.configure(bg=BG)
        self.resizable(False, False)

        self._store  = ProfileStore()
        self._driver: PTYDriver | None = None
        self._connected = False
        self._timer_start = 0.0
        self._timer_id    = None
        self._q: queue.Queue = queue.Queue()

        self._build_ui()
        self._refresh_profiles()
        self._poll_queue()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ══════════════════════════════════════════════════════════════════════════
    # UI KURULUMU
    # ══════════════════════════════════════════════════════════════════════════
    def _build_ui(self):
        hdr = tk.Frame(self, bg="#0f0f0f", pady=10)
        hdr.pack(fill="x")
        tk.Label(hdr, text="⬡  Checkpoint VPN",
                 font=mono(14, bold=True), bg="#0f0f0f", fg=FG).pack(side="left", padx=16)
        self._lbl_status = tk.Label(hdr, text="● Bağlı Değil",
                                     font=mono(10), bg="#0f0f0f", fg=FG2)
        self._lbl_status.pack(side="right", padx=16)

        self._nb = ttk.Notebook(self)
        self._nb.pack(fill="both", expand=True)
        self._style_nb()

        t_conn = tk.Frame(self._nb, bg=BG)
        t_auth = tk.Frame(self._nb, bg=BG)
        t_opts = tk.Frame(self._nb, bg=BG)
        t_log  = tk.Frame(self._nb, bg=BG)

        self._nb.add(t_conn, text="  Bağlan  ")
        self._nb.add(t_auth, text="  Oturum  ")
        self._nb.add(t_opts, text="  Seçenekler  ")
        self._nb.add(t_log,  text="  Log  ")

        self._build_connect(t_conn)
        self._build_auth(t_auth)
        self._build_options(t_opts)
        self._build_log(t_log)

        bot = tk.Frame(self, bg="#0f0f0f", pady=5)
        bot.pack(fill="x", side="bottom")
        self._lbl_timer = tk.Label(bot, text="", font=mono(10),
                                    bg="#0f0f0f", fg=FG3)
        self._lbl_timer.pack(side="right", padx=16)

    def _style_nb(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("TNotebook", background=BG, borderwidth=0, tabmargins=[0,0,0,0])
        s.configure("TNotebook.Tab", background=BG2, foreground=FG2,
                    padding=[12, 6], font=mono(10))
        s.map("TNotebook.Tab",
              background=[("selected", BG)],
              foreground=[("selected", FG)])

    # ── Widget yardımcıları ───────────────────────────────────────────────────
    def _lf(self, p, title):
        return tk.LabelFrame(p, text=f"  {title}  ", font=mono(9),
                              bg=BG, fg=FG2, bd=1, relief="groove",
                              padx=10, pady=8)

    def _lbl(self, p, text, small=False):
        return tk.Label(p, text=text, font=mono(9 if small else 10),
                        bg=BG, fg=FG2)

    def _entry(self, p, show=None, width=30):
        return tk.Entry(p, font=mono(10), bg=BG3, fg=FG,
                        insertbackground=FG, relief="flat",
                        highlightbackground=BORDER, highlightthickness=1,
                        show=show, width=width)

    def _combo(self, p, values, width=28):
        s = ttk.Style()
        s.configure("VPN.TCombobox", fieldbackground=BG3, background=BG3,
                    foreground=FG, arrowcolor=FG2,
                    selectbackground=BG3, selectforeground=FG)
        return ttk.Combobox(p, values=values, state="readonly",
                            font=mono(10), style="VPN.TCombobox", width=width)

    def _btn(self, p, text, cmd, bg=BG3, fg=FG2, **kw):
        return tk.Button(p, text=text, command=cmd, font=mono(10),
                         bg=bg, fg=fg, activebackground=bg, activeforeground=fg,
                         relief="flat", padx=10, pady=4, cursor="hand2", **kw)

    def _chk(self, p, text, var):
        return tk.Checkbutton(p, text=text, variable=var, font=mono(10),
                               bg=BG, fg=FG, selectcolor=BG3,
                               activebackground=BG, activeforeground=FG)

    # ══════════════════════════════════════════════════════════════════════════
    # SEKME: BAĞLAN
    # ══════════════════════════════════════════════════════════════════════════
    def _build_connect(self, p):
        pf = self._lf(p, "Kayıtlı Profiller")
        pf.pack(fill="x", padx=12, pady=(12, 4))
        row = tk.Frame(pf, bg=BG); row.pack(fill="x")
        self._cmb_prof = self._combo(row, [], width=24)
        self._cmb_prof.pack(side="left", fill="x", expand=True)
        self._cmb_prof.bind("<<ComboboxSelected>>", self._load_profile)
        for label, cmd in [("Yükle", self._load_profile),
                            ("Kaydet", self._save_profile),
                            ("Sil", self._delete_profile)]:
            fg = ACC_RED if label == "Sil" else FG2
            self._btn(row, label, cmd, fg=fg).pack(side="left", padx=(4,0))

        sf = self._lf(p, "Sunucu")
        sf.pack(fill="x", padx=12, pady=4)
        self._lbl(sf, "Gateway").grid(row=0, column=0, sticky="w", pady=3)
        self._ent_host = self._entry(sf, width=32)
        self._ent_host.insert(0, "vpn.example.com")
        self._ent_host.grid(row=0, column=1, sticky="ew", padx=(8,0))
        sf.columnconfigure(1, weight=1)

        cf = self._lf(p, "Kimlik Bilgileri")
        cf.pack(fill="x", padx=12, pady=4)
        self._lbl(cf, "Kullanıcı adı").grid(row=0, column=0, sticky="w", pady=3)
        self._ent_user = self._entry(cf)
        self._ent_user.grid(row=0, column=1, sticky="ew", padx=(8,0))
        self._lbl(cf, "Şifre").grid(row=1, column=0, sticky="w", pady=3)
        self._ent_pass = self._entry(cf, show="•")
        self._ent_pass.grid(row=1, column=1, sticky="ew", padx=(8,0))
        cf.columnconfigure(1, weight=1)

        rh = self._lf(p, "Realm (opsiyonel)")
        rh.pack(fill="x", padx=12, pady=4)
        self._lbl(rh, "Boş bırakırsanız bağlantı sırasında seçim ekranı açılır.",
                   small=True).pack(anchor="w")
        row2 = tk.Frame(rh, bg=BG); row2.pack(fill="x", pady=(4,0))
        self._lbl(row2, "Realm index / adı").pack(side="left")
        self._ent_realm = self._entry(row2, width=16)
        self._ent_realm.pack(side="left", padx=(8,0))
        self._lbl(row2, "(örn. 1 veya Radius_MFA)", small=True).pack(side="left", padx=6)

        br = tk.Frame(p, bg=BG); br.pack(fill="x", padx=12, pady=(10,14))
        self._btn_connect = tk.Button(
            br, text="   Bağlan   ", command=self._toggle_connect,
            font=mono(12, bold=True), bg=ACC, fg="#fff",
            activebackground=ACC, activeforeground="#fff",
            relief="flat", padx=20, pady=9, cursor="hand2")
        self._btn_connect.pack(side="left")
        self._btn(br, "Komutu Kopyala", self._copy_cmd).pack(side="right")

    # ══════════════════════════════════════════════════════════════════════════
    # SEKME: OTURUM
    # ══════════════════════════════════════════════════════════════════════════
    def _build_auth(self, p):
        self._lbl(p, "Bağlantı sırasında gereken adımlar burada gösterilir.",
                   small=True).pack(anchor="w", padx=12, pady=(12,4))

        # Realm seçici
        self._realm_frame = self._lf(p, "Realm Seçimi")
        self._lbl(self._realm_frame,
                   "Sunucu birden fazla kimlik doğrulama yöntemi sunuyor:").pack(anchor="w")
        self._realm_radio_frame = tk.Frame(self._realm_frame, bg=BG)
        self._realm_radio_frame.pack(fill="x", pady=6)
        self._realm_var = tk.StringVar()
        self._btn_realm_ok = self._btn(
            self._realm_frame, "  Seç ve Devam Et  →",
            self._submit_realm, bg=ACC, fg="#fff")
        self._btn_realm_ok.pack(anchor="e")
        self._realm_frame.pack_forget()

        # OTP paneli
        self._otp_frame = self._lf(p, "OTP / SecurID Kodu")
        self._lbl_otp_desc = self._lbl(self._otp_frame, "")
        self._lbl_otp_desc.pack(anchor="w", pady=(0,4))
        otp_row = tk.Frame(self._otp_frame, bg=BG); otp_row.pack(fill="x")
        self._ent_otp = self._entry(otp_row, width=20)
        self._ent_otp.pack(side="left")
        self._ent_otp.bind("<Return>", lambda _: self._submit_otp())
        self._btn(otp_row, "  Gönder  →", self._submit_otp,
                  bg=ACC, fg="#fff").pack(side="left", padx=(8,0))
        self._otp_frame.pack_forget()

        # Genel prompt (PIN, Tokencode, vb.)
        self._prompt_frame = self._lf(p, "Sunucu İsteği")
        self._lbl_prompt = self._lbl(self._prompt_frame, "")
        self._lbl_prompt.pack(anchor="w", pady=(0,4))
        prompt_row = tk.Frame(self._prompt_frame, bg=BG); prompt_row.pack(fill="x")
        self._ent_prompt = self._entry(prompt_row, width=20)
        self._ent_prompt.pack(side="left")
        self._ent_prompt.bind("<Return>", lambda _: self._submit_prompt())
        self._btn(prompt_row, "  Gönder  →", self._submit_prompt,
                  bg=BG3, fg=FG).pack(side="left", padx=(8,0))
        self._prompt_frame.pack_forget()

    # ══════════════════════════════════════════════════════════════════════════
    # SEKME: SEÇENEKLER
    # ══════════════════════════════════════════════════════════════════════════
    def _build_options(self, p):
        sf = self._lf(p, "SSL"); sf.pack(fill="x", padx=12, pady=(12,4))
        self._var_nocert = tk.BooleanVar(value=True)
        self._chk(sf, "--nocert  (self-signed / özel CA sertifikalarını kabul et)",
                   self._var_nocert).pack(anchor="w")

        vf = self._lf(p, "VNA Modu"); vf.pack(fill="x", padx=12, pady=4)
        self._lbl(vf, "Adaptör").grid(row=0, column=0, sticky="w")
        self._cmb_vna = self._combo(vf, [
            "NetworkManager (önerilen, root gerekmez)",
            "vpnc-script (root gerektirir)",
            "ocproxy (kullanıcı modu proxy)",
            "vpnns"], width=36)
        self._cmb_vna.current(0)
        self._cmb_vna.grid(row=0, column=1, sticky="ew", padx=(8,0))
        vf.columnconfigure(1, weight=1)
        self._cmb_vna.bind("<<ComboboxSelected>>", self._on_vna_change)

        self._proxy_frame = self._lf(p, "ocproxy Argümanları")
        self._ent_proxy = self._entry(self._proxy_frame, width=42)
        self._ent_proxy.insert(0, "-L 2222:192.168.1.10:22")
        self._ent_proxy.pack(fill="x")
        self._lbl(self._proxy_frame,
                   "Örnek: -L 2222:<ip>:22  sonra: ssh -p2222 localhost",
                   small=True).pack(anchor="w", pady=(2,0))
        self._proxy_frame.pack_forget()

        of = self._lf(p, "Ek Seçenekler"); of.pack(fill="x", padx=12, pady=4)
        self._var_fl     = tk.BooleanVar()
        self._var_debug  = tk.BooleanVar()
        self._var_savepw = tk.BooleanVar()
        for var, text in [
            (self._var_fl,    "--force_logout  (R81 bug — tünelden sonra oturumu kapat)"),
            (self._var_debug, "-d  (debug log)"),
            (self._var_savepw,"Şifreyi profile kaydet  ⚠ düz metin"),
        ]:
            self._chk(of, text, var).pack(anchor="w", pady=2)

    def _on_vna_change(self, _=None):
        if self._cmb_vna.current() == 2:
            self._proxy_frame.pack(fill="x", padx=12, pady=4)
        else:
            self._proxy_frame.pack_forget()

    # ══════════════════════════════════════════════════════════════════════════
    # SEKME: LOG
    # ══════════════════════════════════════════════════════════════════════════
    def _build_log(self, p):
        self._log = scrolledtext.ScrolledText(
            p, font=mono(9), bg="#0a0a0a", fg="#aaaaaa",
            insertbackground="#aaaaaa", relief="flat", wrap="word",
            state="disabled")
        self._log.pack(fill="both", expand=True, padx=8, pady=(8,4))
        for tag, color in [
            ("ok",   "#1a9e6a"), ("err",  "#c0392b"),
            ("warn", "#d4820a"), ("ts",   "#333333"),
            ("cmd",  "#4a8cc4"), ("info", "#888888"),
            ("otp",  "#d4a017"),
        ]:
            self._log.tag_config(tag, foreground=color)

        br = tk.Frame(p, bg=BG); br.pack(fill="x", padx=8, pady=(0,8))
        self._btn(br, "Logu Temizle", self._clear_log).pack(side="left")
        self._btn(br, "Log Kaydet…",  self._save_log ).pack(side="left", padx=(6,0))

    # ══════════════════════════════════════════════════════════════════════════
    # QUEUE POLLING
    # ══════════════════════════════════════════════════════════════════════════
    def _poll_queue(self):
        try:
            while True:
                event, data = self._q.get_nowait()
                self._handle_event(event, data)
        except queue.Empty:
            pass
        self.after(50, self._poll_queue)

    def _handle_event(self, event: str, data):
        if event == "line":
            self._on_line(data)

        elif event == "realm_ask":
            self._show_realm(data)

        elif event == "ask_user":
            user = self._ent_user.get().strip()
            if user:
                self._log_msg(f"Kullanıcı adı gönderiliyor: {user}", "info")
                self._send(user)
            else:
                self._show_prompt("Kullanıcı adı:", secret=False)

        elif event == "ask_password":
            pw = self._ent_pass.get()
            if pw:
                self._log_msg("Şifre gönderiliyor…", "info")
                self._send(pw)
            else:
                self._show_prompt("Şifre:", secret=True)

        elif event in ("ask_otp", "ask_passcode"):
            self._show_otp(data or "OTP / SecurID kodu:")

        elif event == "ask_pin":
            self._show_prompt(data or "PIN:", secret=True)

        elif event == "ask_tokencode":
            self._show_prompt(data or "Tokencode:", secret=False)

        elif event == "connected":
            if not self._connected:
                self._connected = True
                host = self._ent_host.get().strip()
                self._set_status("connected", f"Bağlı: {host}")
                self._btn_connect.config(
                    text="  Bağlantıyı Kes  ",
                    bg=ACC_RED, activebackground=ACC_RED)
                self._start_timer()
                self._hide_auth_panels()
                self._nb.select(3)

        elif event == "exit":
            rc = data
            self._log_msg(f"Süreç sonlandı (kod: {rc}).",
                           "ok" if rc in (0, -2) else "err")
            self._reset_ui()

        elif event == "fatal":
            self._log_msg(f"HATA: {data}", "err")
            self._reset_ui()

    def _on_line(self, line: str):
        ll = line.lower()
        tag = "info"
        if any(k in ll for k in ("error", "exception", "traceback", "failed")):
            tag = "err"
        elif "warn" in ll:
            tag = "warn"
        elif any(k in ll for k in ("ip:", "dns:", "tunnel", "connected",
                                    "timeout:", "configuring")):
            tag = "ok"
        self._log_msg(line, tag)

    # ══════════════════════════════════════════════════════════════════════════
    # BAĞLANTI
    # ══════════════════════════════════════════════════════════════════════════
    def _get_cfg(self) -> dict:
        vna_map = {0:"nm", 1:"vpnc", 2:"proxy", 3:"vpnns"}
        return {
            "host":         self._ent_host.get().strip(),
            "user":         self._ent_user.get().strip(),
            "realm":        self._ent_realm.get().strip(),
            "nocert":       self._var_nocert.get(),
            "vna":          vna_map.get(self._cmb_vna.current(), "nm"),
            "proxy_args":   self._ent_proxy.get().strip() if hasattr(self, "_ent_proxy") else "",
            "force_logout": self._var_fl.get(),
            "debug":        self._var_debug.get(),
        }

    def _toggle_connect(self):
        if self._connected or self._driver:
            self._disconnect()
        else:
            self._connect()

    def _connect(self):
        cfg = self._get_cfg()
        if not cfg["host"]:
            messagebox.showerror("Hata", "Gateway adresi boş!")
            return

        cmd = build_command(cfg)
        self._last_cmd = " ".join(cmd)
        self._log_msg(f"$ {self._last_cmd}", "cmd")
        self._set_status("connecting", "Bağlanıyor…")
        self._btn_connect.config(text="   İptal   ",
                                  bg=ACC_RED, activebackground=ACC_RED)

        def cb(event, data):
            self._q.put((event, data))

        self._driver = PTYDriver(cmd, cb)
        self._driver.start()

    def _disconnect(self):
        self._log_msg("Bağlantı kesiliyor…", "warn")
        if self._driver:
            self._driver.stop()
            self._driver = None
        self._reset_ui()

    def _reset_ui(self):
        self._connected = False
        self._driver = None
        self._stop_timer()
        self._set_status("disconnected", "Bağlı Değil")
        self._btn_connect.config(text="   Bağlan   ",
                                  bg=ACC, activebackground=ACC)
        self._hide_auth_panels()

    def _send(self, text: str):
        if self._driver:
            self._driver.write(text)

    # ══════════════════════════════════════════════════════════════════════════
    # İNTERAKTİF PANELLER
    # ══════════════════════════════════════════════════════════════════════════
    def _show_realm(self, items: list):
        if not items:
            return
        for w in self._realm_radio_frame.winfo_children():
            w.destroy()
        self._realm_var.set(items[0][0])
        for idx, name in items:
            tk.Radiobutton(
                self._realm_radio_frame,
                text=f"  {idx}  —  {name}",
                variable=self._realm_var, value=idx,
                font=mono(11), bg=BG, fg=FG,
                selectcolor=BG3, activebackground=BG,
            ).pack(anchor="w", pady=3)
        self._realm_frame.pack(fill="x", padx=12, pady=4)
        self._nb.select(1)
        self._log_msg("Realm seçimi bekleniyor…", "warn")

    def _submit_realm(self):
        val = self._realm_var.get()
        if not val:
            return
        self._log_msg(f"Realm seçildi: {val}", "info")
        self._send(val)
        self._realm_frame.pack_forget()

    def _show_otp(self, prompt: str):
        self._lbl_otp_desc.config(text=prompt)
        self._ent_otp.delete(0, "end")
        self._otp_frame.pack(fill="x", padx=12, pady=4)
        self._nb.select(1)
        self._ent_otp.focus_set()
        self._log_msg(f"OTP bekleniyor: {prompt}", "otp")

    def _submit_otp(self):
        val = self._ent_otp.get().strip()
        if not val:
            return
        self._log_msg("OTP gönderiliyor…", "otp")
        self._send(val)
        self._otp_frame.pack_forget()
        self._ent_otp.delete(0, "end")

    def _show_prompt(self, label: str, secret: bool = False):
        self._lbl_prompt.config(text=label)
        self._ent_prompt.config(show="•" if secret else "")
        self._ent_prompt.delete(0, "end")
        self._prompt_frame.pack(fill="x", padx=12, pady=4)
        self._nb.select(1)
        self._ent_prompt.focus_set()

    def _submit_prompt(self):
        val = self._ent_prompt.get()
        self._send(val)
        self._prompt_frame.pack_forget()

    def _hide_auth_panels(self):
        for w in [self._realm_frame, self._otp_frame, self._prompt_frame]:
            try:
                w.pack_forget()
            except Exception:
                pass

    # ══════════════════════════════════════════════════════════════════════════
    # LOG
    # ══════════════════════════════════════════════════════════════════════════
    def _log_msg(self, text: str, tag: str = "info"):
        ts = datetime.now().strftime("%H:%M:%S")
        self._log.config(state="normal")
        self._log.insert("end", f"[{ts}] ", "ts")
        self._log.insert("end", text + "\n", tag)
        self._log.see("end")
        self._log.config(state="disabled")

    def _clear_log(self):
        self._log.config(state="normal")
        self._log.delete("1.0", "end")
        self._log.config(state="disabled")

    def _save_log(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Metin", "*.txt"), ("Tümü", "*")])
        if path:
            Path(path).write_text(self._log.get("1.0", "end"))
            self._log_msg(f"Log kaydedildi: {path}", "ok")

    def _set_status(self, state: str, text: str):
        colors = {"disconnected": FG3, "connecting": ACC_AMB,
                  "connected": ACC, "error": ACC_RED}
        self._lbl_status.config(text=f"● {text}", fg=colors.get(state, FG2))

    # ══════════════════════════════════════════════════════════════════════════
    # ZAMANLAYICI
    # ══════════════════════════════════════════════════════════════════════════
    def _start_timer(self):
        self._timer_start = time.time()
        self._tick()

    def _tick(self):
        if not self._connected:
            return
        e = int(time.time() - self._timer_start)
        h, r = divmod(e, 3600)
        m, s = divmod(r, 60)
        self._lbl_timer.config(text=f"{h:02d}:{m:02d}:{s:02d}", fg=ACC)
        self._timer_id = self.after(1000, self._tick)

    def _stop_timer(self):
        if self._timer_id:
            self.after_cancel(self._timer_id)
            self._timer_id = None
        self._lbl_timer.config(text="", fg=FG3)

    # ══════════════════════════════════════════════════════════════════════════
    # PROFİL YÖNETİMİ
    # ══════════════════════════════════════════════════════════════════════════
    def _refresh_profiles(self):
        names = self._store.list()
        self._cmb_prof["values"] = names
        if names:
            self._cmb_prof.current(0)

    def _load_profile(self, _=None):
        name = self._cmb_prof.get()
        p = self._store.get(name)
        if not p:
            return
        for attr, key in [("_ent_host","host"),("_ent_user","user"),("_ent_realm","realm")]:
            e = getattr(self, attr)
            e.delete(0,"end"); e.insert(0, p.get(key,""))
        self._var_nocert.set(p.get("nocert", True))
        self._var_fl.set(p.get("force_logout", False))
        self._var_debug.set(p.get("debug", False))
        vna_r = {"nm":0,"vpnc":1,"proxy":2,"vpnns":3}
        self._cmb_vna.current(vna_r.get(p.get("vna","nm"), 0))
        if p.get("password") and self._var_savepw.get():
            self._ent_pass.delete(0,"end")
            self._ent_pass.insert(0, p["password"])
        self._log_msg(f"Profil yüklendi: {name}", "ok")

    def _save_profile(self):
        name = self._cmb_prof.get() or self._ent_host.get().strip() or "profil"
        cfg = self._get_cfg()
        if self._var_savepw.get():
            cfg["password"] = self._ent_pass.get()
        self._store.save(name, cfg)
        self._refresh_profiles()
        self._log_msg(f"Profil kaydedildi: {name}", "ok")

    def _delete_profile(self):
        name = self._cmb_prof.get()
        if name and messagebox.askyesno("Profil Sil", f"'{name}' silinsin mi?"):
            self._store.delete(name)
            self._refresh_profiles()
            self._log_msg(f"Profil silindi: {name}", "warn")

    def _copy_cmd(self):
        cfg = self._get_cfg()
        if cfg["host"]:
            cmd = " ".join(build_command(cfg))
            self.clipboard_clear()
            self.clipboard_append(cmd)
            self._log_msg("Komut panoya kopyalandı.", "ok")

    def _on_close(self):
        if self._connected or self._driver:
            if not messagebox.askyesno("Çıkış", "VPN bağlantısı aktif. Çıkmak istiyor musunuz?"):
                return
        self._disconnect()
        self.destroy()
