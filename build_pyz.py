#!/usr/bin/env python3
"""
build_pyz.py  —  cpyvpn-gui tek dosya paketi oluşturucu

Çıktı: dist/cpyvpn-gui.pyz  (≈ 220 KB)

Kullanım:
    python3 build_pyz.py                          # cpyvpn'yi otomatik bulur
    python3 build_pyz.py /yol/cpyvpn-1.5.2/cpyvpn

Gereksinim: Python 3.10+, pip, internet bağlantısı (ilk derlemede)
"""

import os, sys, shutil, zipapp, stat, tempfile, subprocess, argparse
from pathlib import Path

GUI_SRC = Path(__file__).parent / "cpyvpn_gui"


# ── cpyvpn kaynağını bul / indir ─────────────────────────────────────────────
def find_or_download_cpyvpn(tmp: Path) -> Path:
    # 1) Zaten kuruluysa
    try:
        import cpyvpn
        src = Path(cpyvpn.__file__).parent
        print(f"[cpyvpn] Kurulu sürüm bulundu: {src}")
        return src
    except ImportError:
        pass

    # 2) pip download ile kaynak al
    print("[cpyvpn] Kurulu değil — pip download ile indiriliyor...")
    dl_dir = tmp / "cpyvpn_dl"
    dl_dir.mkdir()
    r = subprocess.run(
        [sys.executable, "-m", "pip", "download", "--no-deps",
         "--no-binary", ":all:", "-d", str(dl_dir), "cpyvpn"],
        capture_output=True, text=True
    )
    if r.returncode != 0:
        print("HATA: cpyvpn indirilemedi:")
        print(r.stderr or r.stdout)
        sys.exit(1)

    # tar.gz'yi çıkart
    import tarfile, glob
    tarballs = glob.glob(str(dl_dir / "cpyvpn-*.tar.gz"))
    if not tarballs:
        print("HATA: indirilen arşiv bulunamadı")
        sys.exit(1)
    with tarfile.open(tarballs[0]) as tf:
        tf.extractall(dl_dir)

    # cpyvpn/ klasörünü bul
    matches = list(dl_dir.glob("cpyvpn-*/cpyvpn"))
    if not matches:
        print("HATA: çıkartılan arşivde cpyvpn/ paketi bulunamadı")
        sys.exit(1)
    print(f"[cpyvpn] İndirildi: {tarballs[0]}")
    return matches[0]


# ── Pyz oluştur ───────────────────────────────────────────────────────────────
def build(cpyvpn_src: Path, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="cpyvpn_gui_stage_") as _stage:
        stage = Path(_stage)

        # 1) cpyvpn kaynak kodunu göm
        print(f"[1/3] cpyvpn kopyalanıyor  ←  {cpyvpn_src}")
        shutil.copytree(cpyvpn_src, stage / "cpyvpn")

        # 2) GUI modüllerini kopyala
        print(f"[2/3] cpyvpn_gui kopyalanıyor  ←  {GUI_SRC}")
        shutil.copytree(GUI_SRC, stage / "cpyvpn_gui")

        # 3) Root __main__.py:
        #    cpyvpn_gui/__main__.py'deki bootstrap'ı doğrudan çağır.
        #    Bu dosya: tkinter splash gösterir → pip ile cpyvpn kurar (eğer
        #    pyz içindeki gömülü cpyvpn import edilemezse) → VPNApp açar.
        #    Ama pyz içinde cpyvpn zaten var, dolayısıyla kurulum hiç
        #    gerekmez — _cpyvpn_ok() ilk denemede True döner.
        print("[3/3] __main__.py yazılıyor...")
        (stage / "__main__.py").write_text(
            "# cpyvpn-gui giriş noktası\n"
            "from cpyvpn_gui.__main__ import main\n"
            "main()\n",
            encoding="utf-8",
        )

        # .pyc / __pycache__ temizle
        for pyc in stage.rglob("*.pyc"):
            pyc.unlink(missing_ok=True)
        for d in stage.rglob("__pycache__"):
            shutil.rmtree(d, ignore_errors=True)

        # Pyz oluştur
        pyz = out_dir / "cpyvpn-gui.pyz"
        zipapp.create_archive(
            str(stage),
            target=str(pyz),
            interpreter="/usr/bin/env python3",
        )

    pyz.chmod(pyz.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    kb = pyz.stat().st_size // 1024
    print(f"\n✓  {pyz}  ({kb} KB)")
    print(f"   Çalıştır : python3 cpyvpn-gui.pyz")
    print(f"   ya da    : ./cpyvpn-gui.pyz")


# ── CLI ───────────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser(description="cpyvpn-gui .pyz derleyici")
    ap.add_argument("cpyvpn_src", nargs="?",
                    help="cpyvpn kaynak dizini (örn. cpyvpn-1.5.2/cpyvpn). "
                         "Belirtilmezse otomatik bulunur / indirilir.")
    ap.add_argument("-o", "--out", default="dist", help="Çıktı dizini (varsayılan: dist)")
    args = ap.parse_args()

    if args.cpyvpn_src:
        src = Path(args.cpyvpn_src)
        if not (src / "__init__.py").exists():
            print(f"HATA: '{src}' geçerli bir cpyvpn paketi değil.")
            sys.exit(1)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            src = find_or_download_cpyvpn(Path(tmp))
            # tmp silinmeden önce stage'e kopyalanması gerekiyor — build() içinde olacak
            build(src, Path(args.out))
            return

    build(src, Path(args.out))


if __name__ == "__main__":
    main()
