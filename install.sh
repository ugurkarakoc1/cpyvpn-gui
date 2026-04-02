#!/usr/bin/env bash
# install.sh — cpyvpn-gui kurulum scripti
#
# Ne yapar:
#   1. Python 3.10+ kontrolü
#   2. tkinter kurulumu (GUI kütüphanesi)
#   3. cpyvpn kurulumu (VPN motoru — pip ile)
#   4. plugdev grubuna ekleme (NetworkManager modu için)
#   5. cpyvpn-gui.pyz dosyasını oluşturur

set -e

RED='\033[0;31m'
GRN='\033[0;32m'
YLW='\033[1;33m'
BLD='\033[1m'
RST='\033[0m'

ok()   { echo -e "  ${GRN}✓${RST}  $*"; }
warn() { echo -e "  ${YLW}!${RST}  $*"; }
err()  { echo -e "  ${RED}✗${RST}  $*"; }
hdr()  { echo -e "\n${BLD}── $* ${RST}"; }

# Script'in bulunduğu dizin (nereden çalıştırılırsa çalıştırılsın)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Başlık ────────────────────────────────────────────────────────────────────
echo ""
echo -e "${BLD}  ⬡  Checkpoint VPN GUI — Kurulum${RST}"
echo    "  ────────────────────────────────────────"

# ── 1. Python 3.10+ ───────────────────────────────────────────────────────────
hdr "1/5  Python"

PYTHON=""
for cmd in python3 python; do
    if command -v "$cmd" &>/dev/null; then
        ver=$("$cmd" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
        major=$(echo "$ver" | cut -d. -f1)
        minor=$(echo "$ver" | cut -d. -f2)
        if [ "$major" -ge 3 ] && [ "$minor" -ge 10 ]; then
            PYTHON="$cmd"
            ok "Python $ver ($cmd)"
            break
        else
            warn "Python $ver çok eski (3.10+ gerekli): $cmd"
        fi
    fi
done

if [ -z "$PYTHON" ]; then
    err "Python 3.10+ bulunamadı."
    echo ""
    echo "  Kurulum:"
    echo "    Ubuntu / Debian : sudo apt install python3"
    echo "    Fedora          : sudo dnf install python3"
    echo "    Arch            : sudo pacman -S python"
    exit 1
fi

# ── 2. tkinter ───────────────────────────────────────────────────────────────
hdr "2/5  tkinter  (GUI kütüphanesi)"

if $PYTHON -c "import tkinter" &>/dev/null 2>&1; then
    ok "tkinter zaten kurulu"
else
    warn "tkinter bulunamadı — kuruluyor..."

    if   command -v apt-get &>/dev/null; then
        sudo apt-get install -y python3-tk
    elif command -v dnf &>/dev/null; then
        sudo dnf install -y python3-tkinter
    elif command -v pacman &>/dev/null; then
        sudo pacman -S --noconfirm tk
    elif command -v zypper &>/dev/null; then
        sudo zypper install -y python3-tk
    elif command -v yum &>/dev/null; then
        sudo yum install -y python3-tkinter
    else
        err "Paket yöneticisi tanınamadı. tkinter'ı elle kurun:"
        echo ""
        echo "    Ubuntu / Debian : sudo apt install python3-tk"
        echo "    Fedora          : sudo dnf install python3-tkinter"
        echo "    Arch            : sudo pacman -S tk"
        exit 1
    fi

    if $PYTHON -c "import tkinter" &>/dev/null 2>&1; then
        ok "tkinter kuruldu"
    else
        err "tkinter kurulumu başarısız. Lütfen elle kurun."
        exit 1
    fi
fi

# ── 3. cpyvpn ────────────────────────────────────────────────────────────────
hdr "3/5  cpyvpn  (VPN motoru)"

if $PYTHON -c "import cpyvpn" &>/dev/null 2>&1; then
    ver=$($PYTHON -c "from cpyvpn import __version__; print(__version__.VERSION)" 2>/dev/null || echo "?")
    ok "cpyvpn $ver zaten kurulu"
else
    warn "cpyvpn bulunamadı — pip ile kuruluyor..."

    if $PYTHON -m pip install --quiet cpyvpn 2>/dev/null; then
        ok "cpyvpn kuruldu"
    elif $PYTHON -m pip install --quiet --user cpyvpn 2>/dev/null; then
        ok "cpyvpn kuruldu (--user)"
        warn "Kullanıcı dizinine kuruldu. PATH ayarı gerekebilir:"
        warn "  export PATH=\"\$HOME/.local/bin:\$PATH\""
    else
        err "cpyvpn kurulamadı."
        echo ""
        echo "  Elle kurmayı deneyin:"
        echo "    $PYTHON -m pip install cpyvpn"
        echo "    $PYTHON -m pip install --user cpyvpn"
        exit 1
    fi

    if $PYTHON -c "import cpyvpn" &>/dev/null 2>&1; then
        ok "cpyvpn import testi başarılı"
    else
        err "cpyvpn kuruldu ama import edilemiyor."
        exit 1
    fi
fi

# ── 4. plugdev grubu ─────────────────────────────────────────────────────────
hdr "4/5  NetworkManager  (plugdev grubu)"

if groups "$USER" | grep -qw plugdev; then
    ok "$USER zaten plugdev grubunda"
else
    warn "$USER plugdev grubunda değil — ekleniyor..."
    if sudo usermod -aG plugdev "$USER" 2>/dev/null; then
        ok "Eklendi"
        NEED_RELOGIN=1
    else
        warn "plugdev grubu eklenemedi (bazı sistemlerde bu grup bulunmayabilir)."
        warn "NetworkManager modu yerine 'vpnc-script' veya 'ocproxy' kullanabilirsiniz."
    fi
fi

# ── 5. cpyvpn-gui.pyz oluştur ────────────────────────────────────────────────
hdr "5/5  cpyvpn-gui.pyz  (uygulama paketi)"

BUILD_SCRIPT="$SCRIPT_DIR/build_pyz.py"
PYZ_OUT="$SCRIPT_DIR/cpyvpn-gui.pyz"

if [ ! -f "$BUILD_SCRIPT" ]; then
    err "build_pyz.py bulunamadı: $BUILD_SCRIPT"
    exit 1
fi

warn "Paket oluşturuluyor..."
if $PYTHON "$BUILD_SCRIPT" -o "$SCRIPT_DIR" 2>&1 | grep -v "^$"; then
    :
fi

if [ -f "$PYZ_OUT" ]; then
    size=$(du -h "$PYZ_OUT" | cut -f1)
    ok "cpyvpn-gui.pyz oluşturuldu  ($size)"
else
    err "cpyvpn-gui.pyz oluşturulamadı."
    echo "  Elle deneyin: $PYTHON build_pyz.py"
    exit 1
fi

# ── Özet ─────────────────────────────────────────────────────────────────────
echo ""
echo -e "  ────────────────────────────────────────"
echo -e "${GRN}${BLD}  Hazır!${RST}"
echo ""
echo -e "  Başlatmak için:"
echo -e "${BLD}      python3 cpyvpn-gui.pyz${RST}"
echo ""

if [ -n "${NEED_RELOGIN:-}" ]; then
    echo -e "  ${YLW}!${RST}  plugdev grubunun aktif olması için"
    echo -e "       ${BLD}oturumu kapatıp yeniden açın.${RST}"
    echo ""
fi
