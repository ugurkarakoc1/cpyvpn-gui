"""
cpyvpn_gui/command.py
cpyvpn için komut satırı argümanları oluşturur.

sys.executable kullanır — pyz içinden çalışırken de doğru Python'u bulur.
PYTHONPATH ile pyz'nin kendisini subprocess'e aktarır, böylece
pyz içindeki cpyvpn paketi subprocess tarafından da görülür.
"""

from __future__ import annotations
import sys


def build_command(cfg: dict) -> list[str]:
    """
    Döner: [sys.executable, "-m", "cpyvpn.client", ...argümanlar..., host]
    sys.executable: her zaman mevcut Python yorumlayıcısı (python3 değil)
    """
    # sys.executable: pyz ile çalışırken bile doğru python3 yolunu verir
    cmd = [sys.executable, "-m", "cpyvpn.client"]

    host = cfg.get("host", "").strip()
    if not host:
        raise ValueError("Gateway adresi boş olamaz.")

    if cfg.get("user"):
        cmd += ["-u", cfg["user"]]

    if cfg.get("realm"):
        cmd += ["-r", cfg["realm"]]

    vna = cfg.get("vna", "nm")
    if vna == "vpnc":
        script = cfg.get("vpnc_script", "/usr/share/vpnc-scripts/vpnc-script")
        cmd += ["-s", script]
    elif vna == "proxy":
        proxy_args = cfg.get("proxy_args", "").strip()
        if proxy_args:
            cmd += ["-S", f"ocproxy {proxy_args}"]
    elif vna == "vpnns":
        cmd += ["-S", "vpnns"]

    if cfg.get("force_logout"):
        cmd.append("--force_logout")

    if cfg.get("debug"):
        cmd.append("-d")

    if cfg.get("nocert", True):
        cmd.append("--nocert")

    cmd.append(host)
    return cmd


def get_env() -> dict:
    """
    Subprocess için ortam değişkenleri.
    pyz içinden çalışırken PYTHONPATH'e pyz dosyasını ekler,
    böylece subprocess da pyz içindeki cpyvpn'yi import edebilir.
    """
    import os
    env = os.environ.copy()

    # sys.path[0]: pyz olarak çalışırken pyz dosyasının kendisi olur
    pyz_path = sys.path[0] if sys.path else ""
    if pyz_path and pyz_path.endswith(".pyz"):
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = pyz_path + (":" + existing if existing else "")

    return env
