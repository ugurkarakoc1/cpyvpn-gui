"""
cpyvpn_gui/pty_driver.py

cpyvpn'yi PTY (pseudo-terminal) üzerinde çalıştırır.

SORUN:
    cpyvpn'nin TUI sınıfı:
      - ask_str()  → input()        → stdout'a yazar, stdin'den okur
      - ask_pwd()  → getpass()      → /dev/tty'ye yazar, /dev/tty'den okur
      - ask_sel()  → print()+input()
    
    Normal subprocess.PIPE ile getpass() /dev/tty'ye doğrudan erişir,
    stdout/stdin pipe'ından geçmez → yakalayamazsınız.

ÇÖZÜM:
    pty.openpty() ile master/slave PTY çifti açılır.
    Süreç slave PTY üzerinde çalışır; hem input() hem getpass() PTY'ye yazar.
    Ana süreç master PTY'yi okur → tüm prompt'lar yakalanır.
    Yazmak için de master PTY'ye yazılır.
"""

import os
import pty
import re
import select
import signal
import threading
import queue
from typing import Callable


# ── Tanınan prompt kalıpları ─────────────────────────────────────────────────
# (regex, olay_adı)
PATTERNS = [
    (re.compile(r"^\s*(\d+)\s+(\S.*)$", re.M),            "realm_item"),
    (re.compile(r"Index\s*\[1-(\d+)\]:\s*$"),              "realm_ask"),
    (re.compile(r"(User\s*name|Username)\s*:\s*$", re.I),  "ask_user"),
    (re.compile(r"Password\s*:\s*$", re.I),                "ask_password"),
    (re.compile(r"Passcode\s*:\s*$", re.I),                "ask_passcode"),
    (re.compile(r"PIN\s*:\s*$", re.I),                     "ask_pin"),
    (re.compile(r"Tokencode\s*:\s*$", re.I),               "ask_tokencode"),
    (re.compile(r"(SecurID|OTP|one.time|Challenge)\s*:\s*$", re.I), "ask_otp"),
    (re.compile(r"Please enter.*OTP", re.I),               "ask_otp"),
    (re.compile(r"IP:\s+\d+\.\d+\.\d+\.\d+"),             "connected"),
    (re.compile(r"Press Ctrl-C", re.I),                    "connected"),
    (re.compile(r"Configuring vna", re.I),                 "connected"),
]


class PTYDriver:
    """
    cpyvpn'yi PTY üzerinde çalıştırır; çıktıyı parse eder ve
    olayları callback queue'ya koyar.

    Mesaj formatı: (olay: str, veri: str | list)
      ("line",      raw_line)          — log satırı
      ("realm_ask", [(idx, name), …])  — realm seç
      ("ask_user",  "User name: ")     — kullanıcı adı iste
      ("ask_password", "Password: ")   — şifre iste
      ("ask_otp",   "SecurID OTP: ")   — OTP iste
      ("ask_pin",   "PIN: ")
      ("ask_tokencode", "Tokencode: ")
      ("connected", "")
      ("exit",      return_code)
      ("fatal",     error_message)
    """

    def __init__(self, cmd: list[str], event_cb: Callable):
        self._cmd = cmd
        self._cb  = event_cb        # thread-safe; mesajları ana thread'e iletir
        self._master_fd: int = -1
        self._pid: int = -1
        self._alive = False
        self._realm_items: list[tuple[str, str]] = []
        self._buf = ""              # satır tamponu

    # ── Başlat ───────────────────────────────────────────────────────────────
    def start(self):
        master_fd, slave_fd = pty.openpty()
        self._master_fd = master_fd

        pid = os.fork()
        if pid == 0:
            # ── çocuk süreç ──
            os.close(master_fd)
            # slave PTY'yi stdin/stdout/stderr yap
            os.setsid()
            import fcntl, termios
            fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)
            os.dup2(slave_fd, 0)
            os.dup2(slave_fd, 1)
            os.dup2(slave_fd, 2)
            if slave_fd > 2:
                os.close(slave_fd)
            # pyz içindeki cpyvpn'yi subprocess'e tanıt
            from cpyvpn_gui.command import get_env
            env = get_env()
            os.execvpe(self._cmd[0], self._cmd, env)
            os._exit(1)             # execvp başarısız olursa

        # ── ana süreç ──
        self._pid = pid
        self._alive = True
        os.close(slave_fd)
        threading.Thread(target=self._read_loop, daemon=True).start()

    # ── Çıktı okuma döngüsü ───────────────────────────────────────────────────
    def _read_loop(self):
        try:
            while self._alive:
                r, _, _ = select.select([self._master_fd], [], [], 0.1)
                if not r:
                    # Çocuk süreç bitti mi kontrol et
                    try:
                        wpid, status = os.waitpid(self._pid, os.WNOHANG)
                        if wpid == self._pid:
                            rc = os.waitstatus_to_exitcode(status)
                            self._alive = False
                            self._cb("exit", rc)
                            return
                    except ChildProcessError:
                        self._alive = False
                        self._cb("exit", 0)
                        return
                    continue

                try:
                    data = os.read(self._master_fd, 4096)
                except OSError:
                    # PTY kapandı
                    break

                if not data:
                    break

                # ANSI escape kodlarını temizle
                text = data.decode(errors="replace")
                text = re.sub(r"\x1b\[[0-9;]*[mABCDHJKs]", "", text)
                text = text.replace("\r\n", "\n").replace("\r", "\n")

                self._buf += text
                self._process_buf()

        except Exception as ex:
            self._cb("fatal", str(ex))
        finally:
            self._alive = False
            try:
                os.close(self._master_fd)
            except OSError:
                pass
            # Bekleyen çocuk süreci topla
            try:
                _, status = os.waitpid(self._pid, 0)
                rc = os.waitstatus_to_exitcode(status)
                self._cb("exit", rc)
            except Exception:
                pass

    # ── Tampon işleme ─────────────────────────────────────────────────────────
    def _process_buf(self):
        """
        Tampon içindeki satırları ve prompt'ları işler.
        Prompt'lar \n ile bitmeyebilir (getpass gibi), bu yüzden
        hem satır bazlı hem de suffix bazlı kontrol yapılır.
        """
        while True:
            nl = self._buf.find("\n")
            if nl >= 0:
                line = self._buf[:nl].rstrip("\r")
                self._buf = self._buf[nl+1:]
                if line.strip():
                    self._dispatch_line(line)
            else:
                # Satır sonu yok — prompt olabilir, suffix kontrolü yap
                stripped = self._buf.strip()
                if stripped:
                    matched = self._check_prompt_suffix(self._buf)
                    if matched:
                        self._buf = ""
                break

    def _check_prompt_suffix(self, text: str) -> bool:
        """Henüz \\n gelmemiş ama bilinen bir prompt ile biten metin."""
        for pattern, event in PATTERNS:
            m = pattern.search(text)
            if m:
                if event == "realm_item":
                    # Tek satır prompt değil, devam et
                    return False
                self._emit_event(event, text.strip())
                return True
        return False

    def _dispatch_line(self, line: str):
        """Tam satırı parse et."""
        self._cb("line", line)

        for pattern, event in PATTERNS:
            m = pattern.search(line)
            if not m:
                continue

            if event == "realm_item":
                self._realm_items.append((m.group(1), m.group(2).strip()))
                return

            if event == "realm_ask":
                items = list(self._realm_items)
                self._realm_items = []
                self._cb("realm_ask", items)
                return

            if event in ("connected",):
                self._cb(event, line)
                return

            if event in ("ask_user","ask_password","ask_passcode",
                         "ask_pin","ask_tokencode","ask_otp"):
                self._cb(event, line.strip())
                return

    def _emit_event(self, event: str, text: str):
        if event == "realm_ask":
            items = list(self._realm_items)
            self._realm_items = []
            self._cb(event, items)
        else:
            self._cb(event, text)

    # ── Yazma ────────────────────────────────────────────────────────────────
    def write(self, text: str):
        """PTY'ye metin gönder (cevap)."""
        if self._alive and self._master_fd >= 0:
            try:
                os.write(self._master_fd, (text + "\n").encode())
            except OSError:
                pass

    # ── Durdur ───────────────────────────────────────────────────────────────
    def stop(self):
        self._alive = False
        if self._pid > 0:
            try:
                os.kill(self._pid, signal.SIGINT)
            except ProcessLookupError:
                pass
        if self._master_fd >= 0:
            try:
                os.close(self._master_fd)
            except OSError:
                pass
            self._master_fd = -1
