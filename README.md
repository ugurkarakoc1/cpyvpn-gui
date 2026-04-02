# cpyvpn-gui

Linux için **Checkpoint VPN** grafik arayüzü.  
Check Point'in SNX protokolünü Python ile uygulayan [cpyvpn](https://gitlab.com/cpvpn/cpyvpn) üzerine inşa edilmiştir.

---

## Gereksinimler

| | |
|---|---|
| **Python** | 3.10 veya üstü |
| **tkinter** | Python'ın standart GUI kütüphanesi |
| **pip** | Python paket yöneticisi |
| **NetworkManager** | Varsayılan VNA modu için |

---

## Kurulum

### 1. Repoyu İndir

```bash
git clone https://github.com/KULLANICI/cpyvpn-gui.git
cd cpyvpn-gui
```

veya zip olarak indirdiyseniz:

```bash
unzip cpyvpn-gui.zip
cd cpyvpn-gui
```

---

### 2. Sanal Ortam Oluştur

cpyvpn'nin sistem Python'una karışmaması ve bağımlılık çakışmalarını önlemek için **sanal ortam (venv) kullanımı önerilir.**

```bash
python3 -m venv .venv
```

Sanal ortamı etkinleştir:

```bash
source .venv/bin/activate
```

> Etkinleştirme başarılıysa terminal başında `(.venv)` görünür:
> ```
> (.venv) kullanici@bilgisayar:~/cpyvpn-gui$
> ```

---

### 3. cpyvpn Modülünü Kur

Sanal ortam aktifken cpyvpn'yi yükle:

```bash
pip install cpyvpn
```

Kurulumu doğrula:

```bash
python -c "import cpyvpn; print('cpyvpn OK')"
```

---

### 4. Kurulum Script'ini Çalıştır

```bash
bash install.sh
```

Script şunları otomatik yapar:
- Python sürümünü kontrol eder
- tkinter'ı kurar (sisteme göre `apt` / `dnf` / `pacman`)
- cpyvpn'nin kurulu olup olmadığını doğrular
- Kullanıcıyı `plugdev` grubuna ekler (NetworkManager modu için)
- `cpyvpn-gui.pyz` dosyasını oluşturur

---

### 5. Uygulamayı Başlat

```bash
python3 cpyvpn-gui.pyz
```

> **Not:** `cpyvpn-gui.pyz`'yi her çalıştırmadan önce sanal ortamın aktif olmasına gerek yoktur.  
> `.pyz` dosyası bağımsız çalışır; cpyvpn sanal ortamdan değil doğrudan sistem üzerinden çağrılır.

---

## Adım Adım Özet

```bash
# 1. İndir
git clone https://github.com/KULLANICI/cpyvpn-gui.git
cd cpyvpn-gui

# 2. Sanal ortam oluştur ve etkinleştir
python3 -m venv .venv
source .venv/bin/activate

# 3. cpyvpn kur
pip install cpyvpn

# 4. Kurulum scriptini çalıştır
bash install.sh

# 5. Başlat
python3 cpyvpn-gui.pyz
```

---

## Kullanım

1. **Gateway** alanına kurumsal VPN sunucu adresini girin
2. **Kullanıcı adı** ve **Şifre** girin
3. **Bağlan** butonuna tıklayın
4. Sunucu birden fazla kimlik doğrulama yöntemi sunuyorsa **Oturum** sekmesinde realm seçim ekranı açılır
5. OTP / SecurID kodu gerekiyorsa **Oturum** sekmesinde giriş alanı belirir

### --nocert

Gateway'iniz self-signed veya özel CA sertifikası kullanıyorsa **Seçenekler** sekmesinde `--nocert` seçeneğinin işaretli olduğundan emin olun.

### Realm

Hangi realm'i kullandığınızı önceden biliyorsanız **Realm** alanına index numarasını veya adını yazın.  
Boş bırakırsanız bağlantı sırasında seçim ekranı otomatik açılır.

---

## tkinter Kurulumu (Gerekirse)

`install.sh` tkinter'ı otomatik kurar. Elle kurmak isterseniz:

```bash
# Debian / Ubuntu / Linux Mint
sudo apt install python3-tk

# Fedora / RHEL / CentOS
sudo dnf install python3-tkinter

# Arch Linux / Manjaro
sudo pacman -S tk

# openSUSE
sudo zypper install python3-tk
```

---

## VNA Modları

| Mod | Açıklama | Root gerekir mi? |
|---|---|:---:|
| **NetworkManager** | Tünel aygıtını NM yönetir | ✗ |
| **vpnc-script** | Klasik vpnc-script entegrasyonu | ✓ |
| **ocproxy** | Kullanıcı modu proxy — SSH/RDP port yönlendirme | ✗ |
| **vpnns** | İzolasyonlu namespace modu | ✗ |

> **NetworkManager notu:** Yalnızca yerel grafik oturumda çalışır.  
> SSH bağlantısındaysanız `ocproxy` veya `vpnc-script` modunu tercih edin.

---

## Bilinen Sorunlar

**R81 gateway — ikinci bağlantı denemesi takılıyor**  
Seçenekler sekmesinde `--force_logout` seçeneğini etkinleştirin.

**DNS yapılandırması (vpnc-script modu)**  
`resolvconf.conf` dosyasına ekleyin:
```
interface_order="snx* lo* en*"
```

---

## Proje Yapısı

```
cpyvpn-gui/
├── cpyvpn_gui/
│   ├── __main__.py     # Bootstrap + splash ekranı
│   ├── app.py          # Ana pencere ve UI
│   ├── pty_driver.py   # PTY tabanlı subprocess yönetimi
│   ├── command.py      # Komut satırı oluşturucu
│   └── profiles.py     # Profil yönetimi
├── build_pyz.py        # .pyz paketleyici
├── install.sh          # Kurulum scripti
└── README.md
```

---

## Lisans

`cpyvpn_gui/` — MIT Lisansı  
`cpyvpn` (bağımlılık) — GPL-3.0, Nikolay A. Krylov — [gitlab.com/cpvpn/cpyvpn](https://gitlab.com/cpvpn/cpyvpn)
