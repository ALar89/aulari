<p align="center"><img src="packaging/aulari-logo-1024.png" alt="Aulari logo: a folder with a download arrow" width="128"></p>

# Aulari

**Download and organize the material of your campus. Works with Moodle™.**

[Leer en español](README.es.md)

Aulari is a desktop app for students. It downloads the files of your courses from a Moodle site, puts them in tidy folders, keeps them up to date and exports your deadlines to a calendar file. It was built for the UAB Virtual Campus ("e-aules"), but it works with any Moodle site that has the mobile app service enabled.

> Aulari is an independent project. It is not affiliated with, endorsed by or supported by Moodle Pty Ltd or by any university. Moodle™ is a registered trademark of Moodle Pty Ltd.

## Features

- **Login with your university's single sign-on** (for example CAS): you log in in your own browser and, on Windows and Linux, the app receives the session by itself (on macOS you copy one address by hand for now, see below). No password is typed into the app, except on campuses that allow no browser login at all (such as Caronte): there the app asks for your username and password, sends them only to that campus over HTTPS and never stores them.
- **Tidy folders**: `<destination>/<academic year>/<course>/<NN - section>/`, with short course aliases (`Camps i Ones Electromagnètiques` → `CiOE`) that you can rename.
- **Fits the folders you already have**: rename each academic year folder (`2026-27` → `2n Curs`) and, if you like, keep the campus material in a subfolder of each course (`BD/Campus/`) next to your own notes. You can change both at any time; Aulari moves only what it downloaded.
- **Names with or without spaces**: keep them as they come (`01 - Tema 1/Tema 5.pdf`) or use `_` or `-` instead (`01_Tema_1/Tema_5.pdf`). Changing it later renames what was already downloaded, and changing back restores the original names.
- **Nothing is ever overwritten**: when a teacher uploads a new version, it is saved next to the old one as `Name (YYYY-MM-DD).ext`. Files removed from Moodle stay on your disk.
- **Files from resources, folders, pages and assignment statements**, plus external links as `.url` shortcuts. Programming activities (VPL, as on Caronte) get a `.url` shortcut to their page, where the statement is.
- **Calendar**: your deadlines in an `.ics` file you can import into any calendar app (tested with Proton Calendar, re-importing does not duplicate events).
- **Upcoming deadlines**, **new announcements**, **your submissions** (status, grade, teacher comments) and **your grades** inside the app.
- **`Novedades.txt`**: a log of what each sync added or updated.
- **Recover deleted files**, open course folders, several academic years.

## Requirements

- Windows 10 or 11, macOS on a Mac with Apple Silicon (M1 or later), or Linux on a 64-bit PC (x86_64).
- A Moodle site with the mobile app service enabled (most universities have it, because the official Moodle app needs it).
- To run from source: Python 3.14 (on macOS, the python.org installer, which includes Tk).

## Installation

### Windows

Download `Aulari-Setup-<version>.exe` from the [releases](https://github.com/ALar89/aulari/releases/latest) and run it. It installs Aulari for your Windows user only (no administrator rights) in `%LOCALAPPDATA%\Programs\Aulari`, adds it to the Start menu and can be removed from *Settings → Apps*.

The installer is not code-signed yet, so the first time Windows SmartScreen shows *Windows protected your PC*. Press **More info → Run anyway**.

Optionally, check the download first: the release includes its SHA-256 (`Get-FileHash Aulari-Setup-<version>.exe`) and a build provenance attestation (`gh attestation verify Aulari-Setup-<version>.exe --repo ALar89/aulari`).

**Updating:** when you open Aulari, it tells you (at most once a day) if there is a newer version and offers to open its download page. Run the new installer over the old one: your settings and session are kept, because they are stored outside the program folder. You can turn the notice off in the main window.

The release also has `Aulari-<version>-windows.zip`, the same program as a folder you unzip anywhere and run without installing.

### macOS

Download `Aulari-<version>-macos-arm64.dmg` from the [releases](https://github.com/ALar89/aulari/releases), open it and drag **Aulari** to **Applications**.

The app is **not signed or notarized by Apple** (that needs a paid Apple developer account), so the first time macOS blocks it with a message saying that Apple could not verify it. To open it:

1. Open Aulari once and close the message.
2. Go to **System Settings → Privacy & Security**, scroll down to *Security* and press **Open Anyway** next to the message about Aulari.
3. Confirm with your password or Touch ID. macOS will not ask again for this version.

Optionally, check the download first: the release includes its SHA-256 (`shasum -a 256 -c Aulari-<version>-macos-arm64.dmg.sha256`) and a build provenance attestation (`gh attestation verify Aulari-<version>-macos-arm64.dmg --repo ALar89/aulari`).

### Linux

**Ubuntu, Debian and derivatives:** download `Aulari-<version>-linux-amd64.deb` from the [releases](https://github.com/ALar89/aulari/releases) and open it (the App Center installs it), or install it from a terminal:

```bash
sudo apt install ./Aulari-<version>-linux-amd64.deb
```

It installs Aulari in `/opt/aulari` with a menu entry and the `aulari` command. To remove it, turn off automatic sync in the app first (otherwise its timer stays behind) and run `sudo apt remove aulari`.

**Other distributions:** download `Aulari-<version>-linux-x86_64.tar.gz`, the same program as a folder, extract it anywhere and run `Aulari` inside the folder:

```bash
mkdir -p ~/Applications
tar -xzf Aulari-<version>-linux-x86_64.tar.gz -C ~/Applications
~/Applications/Aulari/Aulari
```

It needs a 64-bit PC (x86_64) with glibc 2.39 or newer (Ubuntu 24.04, Debian 13, Fedora 40 or later) and:

- a keyring with the Secret Service interface, where the session is stored: GNOME Keyring (GNOME, Cinnamon, Xfce...) or KWallet 5.97 or later (KDE Plasma). Without one, Aulari cannot keep you logged in. If your computer logs in automatically without a password, the keyring cannot open by itself: the first time it asks you to choose a password for it, and later it asks for that password when Aulari needs the session;
- `xdg-mime` and `update-desktop-database` (packages `xdg-utils` and `desktop-file-utils`, installed by default on most desktops) for the automatic login;
- systemd for the automatic sync.

Optionally, check the download first: the release includes the SHA-256 of each file (`sha256sum -c Aulari-<version>-linux-amd64.deb.sha256`) and a build provenance attestation (`gh attestation verify Aulari-<version>-linux-amd64.deb --repo ALar89/aulari`).

**Updating:** install the new `.deb` over the old one, or extract the new `.tar.gz` over the old folder. Your settings and session are kept, because they are stored in your home folder.

### From source

Windows, in PowerShell:

```powershell
git clone https://github.com/ALar89/aulari.git
cd aulari
py -3.14 -m venv .venv
.venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements.txt
pip install --no-deps -e .
python -m aulari
```

macOS, in Terminal:

```bash
git clone https://github.com/ALar89/aulari.git
cd aulari
python3.14 -m venv .venv
source .venv/bin/activate
pip install --require-hashes -r requirements.txt
pip install --no-deps -e .
python -m aulari
```

Linux, with Python 3.14 and Tk (`requirements-linux.txt` adds the Secret Service packages that `keyring` needs on Linux):

```bash
git clone https://github.com/ALar89/aulari.git
cd aulari
python3.14 -m venv .venv
source .venv/bin/activate
pip install --require-hashes -r requirements-linux.txt
pip install --no-deps -e .
python -m aulari
```

## How to use it

1. **Log in**: press *Abrir navegador*, log in to your campus as usual and accept when the browser asks to open the app. The window continues by itself.
   On macOS, automatic login is not available yet. In Google Chrome or another Chromium-based browser, open a new tab with the developer tools recording (*Network* → *Preserve log*), press **Copy login address** in Aulari and paste it into that tab. After logging in, copy the `Location` header of the `launch.php` request (status 302, it starts with `moodlemobile://`) and paste it into the app. The login screen shows these steps. This also works when your campus session is still open in the browser, which redirects at once and leaves the tab blank.
2. **Choose your courses** with the checkboxes and a **destination folder**.
3. Press **Sincronizar**. The summary shows what is new; the calendar is exported to `<destination>/<academic year>/calendari.ics`.

The interface is available in Catalan, Spanish and English (selector at the bottom of the window; by default it follows the Windows language).

## Where your data is stored

| What | Where |
|---|---|
| Session token | Windows Credential Manager, macOS Keychain or the Secret Service keyring on Linux (through `keyring`), never in a file |
| Settings, registry of downloads, logs | Windows: `%LOCALAPPDATA%\aulari\`. macOS: `~/Library/Application Support/aulari/`. Linux: `~/.local/share/aulari/` |
| Downloaded material | The destination folder you choose |

On Windows and Linux, during login the app registers itself, **only for your user**, as the handler of `moodlemobile://` links, and removes that registration as soon as the login ends (on Linux, with a hidden menu entry `~/.local/share/applications/aulari-login.desktop`).

On Linux, automatic sync uses a systemd user timer: `~/.config/systemd/user/aulari-sync.timer` and `aulari-sync.service`, removed when you turn it off.

On macOS, automatic sync uses a launchd user agent: `~/Library/LaunchAgents/io.github.alar89.aulari.sync.plist`, removed when you turn it off. It runs when you log in and at fixed hours (a time missed while the Mac was asleep runs when it wakes up). macOS tells you that Aulari added an item that can run in the background; you can also turn it off in System Settings → General → Login Items & Extensions. Aulari must be in the Applications folder, and you should turn automatic sync off before deleting the app.

## Security and privacy

- Read-only access: the app only calls a fixed list of read functions of the Moodle web service. It never submits, posts or changes anything in your campus.
- The token travels only to your Moodle site, in the body of HTTPS requests, and it is removed from every log message.
- No telemetry: nothing is sent anywhere except to your Moodle site. The only exception is the new version notice: once a day, when the window opens, Aulari asks GitHub (`api.github.com`) for the latest version number, sending nothing about you, your campus or your session. You can turn it off.
- The app never opens or runs the files it downloads.
- Honest identification: requests carry the `Aulari/<version>` User-Agent; the app does not pretend to be the official Moodle app.
- Limits you should know: the system credential store (Windows Credential Manager, macOS Keychain, Secret Service keyring on Linux) protects the token from plain-text copies and backups, but not from malware running as your own user. On some sites (e-aules included) students cannot revoke the token from their profile; it expires by itself after a while.

## Personal use only

The material of your courses belongs to its authors and is for enrolled students. Aulari is meant to make **your own** copy easier to keep in order. Do not share or publish downloaded material.

## Limitations

- Windows, macOS (Apple Silicon) and Linux (x86_64) only.
- On Linux, downloaded files are not marked as coming from the internet and external links are saved as Windows `.url` shortcuts. The notice after an automatic sync needs the desktop to share its display with systemd, as GNOME and KDE Plasma do.
- On macOS, automatic login is not available yet, the app is not notarized, downloaded files are not marked as coming from the internet, and external links are saved as Windows `.url` shortcuts. After an update, macOS may ask again whether Aulari can use the Keychain.
- The HTML text of pages and videos from external platforms are not downloaded.
- One computer per destination folder (another computer can take over the folder).

## Development

```powershell
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
ruff format
ruff check
```

On macOS the same commands work in Terminal (`source .venv/bin/activate` instead of `Activate.ps1`); on Linux too, with `requirements-dev-linux.txt`. To build the app and the disk image on macOS:

```bash
pyinstaller --clean --noconfirm aulari.spec
packaging/make_dmg.sh Aulari-test.dmg
```

Design decisions, verified findings and risks are documented in [`docs/design.md`](docs/design.md) (in Spanish).

## License

MIT. See [`LICENSE`](LICENSE).
