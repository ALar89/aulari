<p align="center"><img src="packaging/aulari-logo-1024.png" alt="Logo de Aulari: una carpeta con una flecha de descarga" width="128"></p>

# Aulari

**Descarga y ordena el material de tu campus. Funciona con Moodle™.**

[Read in English](README.md)

Aulari es una aplicación de escritorio para estudiantes. Descarga los archivos de tus asignaturas de un sitio Moodle, los coloca en carpetas ordenadas, los mantiene al día y exporta tus entregas a un archivo de calendario. Está pensada para el Campus Virtual de la UAB («e-aules»), pero funciona con cualquier Moodle que tenga activado el servicio de la app móvil.

<p align="center"><img src="docs/screenshots/es/courses.png" alt="La página Asignaturas de Aulari, con las asignaturas de un campus inventado"></p>

> Aulari es un proyecto independiente. No está afiliado ni respaldado por Moodle Pty Ltd ni por ninguna universidad. Moodle™ es una marca registrada de Moodle Pty Ltd.

## Funciones

- **Una ventana con barra lateral**: Asignaturas, Novedades, Entregas, Notas, Avisos y Calendario, además de Ajustes. Tema claro u oscuro, o el de tu sistema.
- **Inicio de sesión con el sistema de acceso de tu universidad** (por ejemplo, CAS): inicias sesión en tu propio navegador y la aplicación recibe la sesión sola. No se escribe ninguna contraseña en la aplicación, salvo en los campus que no permiten iniciar sesión con el navegador (como Caronte): allí la aplicación pide tu usuario y contraseña, los envía solo a ese campus por HTTPS y nunca los guarda.
- **Carpetas ordenadas**: `<destino>/<curso académico>/<asignatura>/<NN - sección>/`, con alias cortos de asignatura (`Camps i Ones Electromagnètiques` → `CiOE`) que puedes cambiar.
- **Se adapta a las carpetas que ya tienes**: cambia el nombre de la carpeta de cada curso académico (`2026-27` → `2n Curs`) y, si quieres, guarda el material del campus en una subcarpeta de cada asignatura (`BD/Campus/`), al lado de tus apuntes. Puedes cambiar las dos cosas cuando quieras; Aulari solo mueve lo que descargó.
- **Nombres con o sin espacios**: tal como vienen (`01 - Tema 1/Tema 5.pdf`) o con `_` o `-` en su lugar (`01_Tema_1/Tema_5.pdf`). Cambiarlo después renombra lo ya descargado, y volver atrás recupera los nombres originales.
- **Nunca se sobrescribe nada**: cuando un profesor sube una versión nueva, se guarda al lado de la antigua como `Nombre (AAAA-MM-DD).ext`. Los archivos eliminados del campus se quedan en tu disco.
- **Archivos de recursos, carpetas, páginas y enunciados de tareas**, y los enlaces externos como accesos directos `.url` (`.webloc` en un Mac). Las actividades de programación (VPL, como en Caronte) tienen un enlace a su página, donde está el enunciado.
- **Calendario**: vista de mes con tus entregas, cuestionarios y otros eventos, donde un clic en un día los muestra completos; lo que has entregado o marcado como hecho sale en verde claro, y lo que se te ha pasado en rojo claro. Puede mostrar varios campus a la vez. Tus entregas también van a un archivo `.ics` que puedes importar en cualquier calendario (probado con Proton Calendar; al volver a importar no se duplican los eventos).
- **Próximas entregas**, **avisos**, **tus entregas** (estado, nota y comentarios del profesor) y **tus calificaciones** con el detalle de cada elemento calificado, dentro de la aplicación. Los cuestionarios con fecha salen junto a las entregas y solo cuentan como hechos si los marcas tú (puedes volver a intentarlos para mejorar la nota). Puedes marcar avisos como leídos, entregas hechas en papel y cuestionarios como hechos y archivos como vistos o no vistos: estas marcas se quedan en Aulari y no se envía nada a Moodle.
- **Otros espacios**: los cursos que no son asignaturas (coordinación, tutorías, espacios del estudiante…) salen aparte, y puedes mover cualquiera.
- **`Novedades.txt`**: un registro de lo que ha añadido o actualizado cada sincronización.
- **Recuperar archivos borrados**, abrir la carpeta de cada asignatura y varios cursos académicos.

## Requisitos

- Windows 10 u 11, Linux en un PC de 64 bits (x86_64) o un Mac con Apple Silicon o Intel (ver [macOS](#macos)).
- Un sitio Moodle con el servicio de la app móvil activado (la mayoría de universidades lo tienen, porque la app oficial de Moodle lo necesita).
- Para ejecutarla desde el código fuente: Python 3.14.

## Instalación

### Windows

Descarga `Aulari-Setup-<versión>.exe` de las [versiones](https://github.com/ALar89/aulari/releases/latest) y ejecútalo. Instala Aulari solo para tu usuario de Windows (sin permisos de administrador) en `%LOCALAPPDATA%\Programs\Aulari`, lo añade al menú Inicio y se puede quitar desde *Configuración → Aplicaciones*.

El instalador todavía no está firmado, así que la primera vez Windows SmartScreen muestra *Windows protegió su PC*. Pulsa **Más información → Ejecutar de todas formas**.

Si quieres, comprueba antes la descarga: la versión incluye su SHA-256 (`Get-FileHash Aulari-Setup-<versión>.exe`) y una atestación de procedencia (`gh attestation verify Aulari-Setup-<versión>.exe --repo ALar89/aulari`).

**Actualizar:** al abrir Aulari, te avisa (como mucho una vez al día) si hay una versión nueva y te ofrece abrir su página de descarga. Ejecuta el instalador nuevo encima del anterior: la configuración y la sesión se conservan, porque se guardan fuera de la carpeta del programa. Puedes desactivar el aviso en *Ajustes*.

La versión incluye también `Aulari-<versión>-windows.zip`, el mismo programa en una carpeta que descomprimes donde quieras y ejecutas sin instalar.

### macOS

> **Todavía sin probar en un Mac.** La ventana nueva llega al Mac en la 0.9.1, junto con el inicio de sesión y la sincronización automáticos, compilada y probada automáticamente en los Mac de GitHub, pero aún no la ha probado una persona. Si algo no funciona, [abre una incidencia](https://github.com/ALar89/aulari/issues); la [versión 0.8.1](https://github.com/ALar89/aulari/releases/tag/v0.8.1), con la ventana anterior, sigue disponible.

Descarga el `.dmg` de tu Mac de las [versiones](https://github.com/ALar89/aulari/releases/latest): `Aulari-<versión>-macos-arm64.dmg` para Apple Silicon (M1 o posterior) o `Aulari-<versión>-macos-x86_64.dmg` para Intel (*menú Apple → Acerca de este Mac* te dice cuál tienes). Ábrelo y arrastra **Aulari** a **Aplicaciones**; ábrelo desde allí, no desde la imagen de disco, o no se podrá activar la sincronización automática.

La aplicación **no está firmada ni notarizada por Apple** (hace falta una cuenta de desarrollador de pago), así que la primera vez macOS la bloquea con un mensaje que dice que Apple no ha podido verificarla. Para abrirla:

1. Abre Aulari una vez y cierra el mensaje.
2. Ve a **Ajustes del Sistema → Privacidad y seguridad**, baja hasta *Seguridad* y pulsa **Abrir igualmente** junto al mensaje sobre Aulari.
3. Confirma con tu contraseña o Touch ID. macOS no volverá a preguntar para esta versión.

La primera vez que Aulari guarda tu sesión, macOS pregunta si puede usar el llavero: pulsa **Permitir siempre**.

Si quieres, comprueba antes la descarga: la versión incluye su SHA-256 (`shasum -a 256 -c Aulari-<versión>-macos-arm64.dmg.sha256`) y una atestación de procedencia (`gh attestation verify Aulari-<versión>-macos-arm64.dmg --repo ALar89/aulari`).

### Linux

**Ubuntu, Debian y derivadas:** descarga `Aulari-<versión>-linux-amd64.deb` de las [versiones](https://github.com/ALar89/aulari/releases) y ábrelo (lo instala el Centro de aplicaciones), o instálalo desde un terminal:

```bash
sudo apt install ./Aulari-<versión>-linux-amd64.deb
```

Instala Aulari en `/opt/aulari` con una entrada en el menú y la orden `aulari`. Para quitarlo, desactiva antes la sincronización automática en la aplicación (si no, su temporizador se queda) y ejecuta `sudo apt remove aulari`.

**Otras distribuciones:** descarga `Aulari-<versión>-linux-x86_64.tar.gz`, el mismo programa en una carpeta, descomprímelo donde quieras y ejecuta `Aulari` dentro de la carpeta:

```bash
mkdir -p ~/Applications
tar -xzf Aulari-<versión>-linux-x86_64.tar.gz -C ~/Applications
~/Applications/Aulari/Aulari
```

Necesita un PC de 64 bits (x86_64) con glibc 2.39 o posterior (Ubuntu 24.04, Debian 13, Fedora 40 o posteriores) y:

- un llavero con la interfaz Secret Service, donde se guarda la sesión: GNOME Keyring (GNOME, Cinnamon, Xfce...) o KWallet 5.97 o posterior (KDE Plasma). Sin él, Aulari no puede mantener la sesión iniciada. Si el equipo entra solo, sin contraseña, el llavero no se puede abrir por sí mismo: la primera vez pide elegir una contraseña para él, y después la pide cuando Aulari necesita la sesión;
- `xdg-mime` y `update-desktop-database` (paquetes `xdg-utils` y `desktop-file-utils`, instalados por defecto en la mayoría de escritorios) para el inicio de sesión automático;
- las bibliotecas del sistema que usa Qt para dibujar la ventana: EGL/OpenGL, fontconfig, xkbcommon y las de xcb (entre ellas `libxcb-cursor0`). La mayoría de escritorios ya las tienen; si Aulari no se abre, instálalas con el gestor de paquetes (el `.deb` las instala solo);
- systemd para la sincronización automática.

Si quieres, comprueba antes la descarga: la versión incluye el SHA-256 de cada archivo (`sha256sum -c Aulari-<versión>-linux-amd64.deb.sha256`) y una atestación de procedencia (`gh attestation verify Aulari-<versión>-linux-amd64.deb --repo ALar89/aulari`).

**Actualizar:** instala el `.deb` nuevo encima del anterior, o descomprime el `.tar.gz` nuevo encima de la carpeta anterior. La configuración y la sesión se conservan, porque se guardan en tu carpeta personal.

### Desde el código fuente

Windows, en PowerShell:

```powershell
git clone https://github.com/ALar89/aulari.git
cd aulari
py -3.14 -m venv .venv
.venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements.txt
pip install --no-deps -e .
python -m aulari
```

macOS, en Terminal:

```bash
git clone https://github.com/ALar89/aulari.git
cd aulari
python3.14 -m venv .venv
source .venv/bin/activate
pip install --require-hashes -r requirements.txt
pip install --no-deps -e .
python -m aulari
```

Linux, con Python 3.14 (`requirements-linux.txt` añade los paquetes de Secret Service que `keyring` necesita en Linux):

```bash
git clone https://github.com/ALar89/aulari.git
cd aulari
python3.14 -m venv .venv
source .venv/bin/activate
pip install --require-hashes -r requirements-linux.txt
pip install --no-deps -e .
python -m aulari
```

## Cómo se usa

Las capturas muestran un campus inventado (`campus.example.edu`); lo que explica cada una está enmarcado en dorado.

1. **Inicia sesión**: escribe la dirección de tu campus (o elige una sugerencia; *¿Dónde encuentro la dirección?* lo explica) y pulsa **Continuar**. Después pulsa **Iniciar sesión en el navegador**, entra en tu campus como siempre y acepta cuando el navegador pregunte si quieres abrir la aplicación. La ventana continúa sola. En los campus sin inicio de sesión en el navegador (como Caronte), escribe tu usuario y contraseña.

   <p><img src="docs/screenshots/es/login.png" alt="Paso 1 del inicio de sesión: la dirección del campus" width="49%"> <img src="docs/screenshots/es/login-browser.png" alt="Paso 2 del inicio de sesión: Iniciar sesión en el navegador" width="49%"></p>

2. La primera vez, Aulari propone qué cursos son **otros espacios** (coordinación, tutorías...); cámbialo si hace falta. Lo puedes cambiar después en *Ajustes*.

   <img src="docs/screenshots/es/organize.png" alt="Aulari propone qué cursos son otros espacios">

3. **Elige tus asignaturas** con las casillas y una **carpeta de destino**, y pulsa **Sincronizar**.

4. El **resumen** muestra lo nuevo; **Ver novedades** abre la página Novedades, donde los archivos que aún no has visto están en negrita. El calendario se exporta a `<destino>/<curso académico>/calendari.ics`.

   <p><img src="docs/screenshots/es/summary.png" alt="Resumen de una sincronización con los archivos nuevos" width="49%"> <img src="docs/screenshots/es/news.png" alt="La página Novedades" width="49%"></p>

La interfaz está en catalán, castellano e inglés, con tema claro u oscuro (*Ajustes → Apariencia e idioma*; por defecto siguen tu sistema).

### Más de la ventana

<table>
<tr><td width="50%"><img src="docs/screenshots/es/submissions.png" alt="La página Entregas"><br><b>Entregas</b>: tareas y cuestionarios, primero los pendientes, con los días que faltan en dorado.</td><td width="50%"><img src="docs/screenshots/es/grades.png" alt="El detalle de notas de una asignatura"><br><b>Notas</b>: <i>Ver detalle</i> muestra cada elemento calificado.</td></tr>
<tr><td width="50%"><img src="docs/screenshots/es/announcements.png" alt="La página Avisos"><br><b>Avisos</b>: los no leídos en negrita; las marcas de leído se quedan en Aulari.</td><td width="50%"><img src="docs/screenshots/es/calendar.png" alt="La página Calendario con un día elegido"><br><b>Calendario</b>: lo hecho en verde y lo que se te ha pasado en rojo; pulsa un día para verlo completo.</td></tr>
<tr><td width="50%"><img src="docs/screenshots/es/settings.png" alt="La página Ajustes"><br><b>Ajustes</b>: carpetas y nombres que encajan con los que ya tienes.</td><td width="50%"><img src="docs/screenshots/es/dark.png" alt="La página Asignaturas con el tema oscuro"><br><b>Tema oscuro</b>, o el de tu sistema.</td></tr>
</table>

## Dónde se guardan tus datos

| Qué | Dónde |
|---|---|
| Token de sesión | Administrador de credenciales de Windows, Llavero de macOS o el llavero Secret Service en Linux (mediante `keyring`), nunca en un archivo |
| Configuración, registro de descargas, logs | Windows: `%LOCALAPPDATA%\aulari\`. macOS: `~/Library/Application Support/aulari/`. Linux: `~/.local/share/aulari/` |
| Material descargado | La carpeta de destino que elijas |

En Windows y Linux, durante el inicio de sesión, la aplicación se registra, **solo para tu usuario**, como programa para los enlaces `moodlemobile://`, y quita ese registro en cuanto termina (en Linux, con una entrada de menú oculta `~/.local/share/applications/aulari-login.desktop`). En un Mac la aplicación declara ella misma el esquema `moodlemobile`; si otra aplicación (como la app oficial de Moodle) es la predeterminada, Aulari nunca lo cambia y el inicio de sesión pasa a pegar la dirección a mano.

En Linux, la sincronización automática usa un temporizador de usuario de systemd: `~/.config/systemd/user/aulari-sync.timer` y `aulari-sync.service`, que se borran al desactivarla. En un Mac usa un agente de launchd, `~/Library/LaunchAgents/io.github.alar89.aulari.sync.plist`, que también se borra al desactivarla.

## Seguridad y privacidad

- Solo lectura: la aplicación solo llama a una lista fija de funciones de lectura del servicio web de Moodle. Nunca entrega, publica ni cambia nada en tu campus.
- El token solo viaja a tu sitio Moodle, dentro de peticiones HTTPS, y se elimina de cualquier mensaje del log.
- Sin telemetría: no se envía nada a ningún sitio salvo a tu Moodle. La única excepción es el aviso de versiones nuevas: una vez al día, al abrir la ventana, Aulari pregunta a GitHub (`api.github.com`) cuál es la última versión, sin enviar nada sobre ti, tu campus ni tu sesión. Se puede desactivar.
- La aplicación nunca abre ni ejecuta los archivos que descarga.
- Identificación honesta: las peticiones llevan el User-Agent `Aulari/<versión>`; la aplicación no se hace pasar por la app oficial de Moodle.
- Límites que conviene conocer: el almacén de credenciales del sistema (Administrador de credenciales de Windows, Llavero de macOS, llavero Secret Service en Linux) protege el token de copias en texto plano y de las copias de seguridad, pero no de un programa malicioso que se ejecute con tu propio usuario. En algunos sitios (e-aules incluido) los estudiantes no pueden revocar el token desde su perfil; caduca solo al cabo de un tiempo.

## Política de firma de código (Code signing policy)

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

Aulari ha solicitado entrar en el programa de SignPath Foundation; hasta que lo acepten, las versiones no van firmadas.

- Autores y revisores: [ALar89](https://github.com/ALar89). Los cambios de otras personas llegan como *pull requests* y se revisan antes de incorporarlos.
- Aprobación: [ALar89](https://github.com/ALar89), que aprueba cada petición de firma.
- Cada versión se compila en GitHub Actions a partir del código de su etiqueta (`.github/workflows/release.yml`), nunca en un ordenador personal, y se publica con su SHA-256 y una atestación de procedencia.
- Privacidad: Aulari solo se conecta al sitio Moodle en el que inicias sesión y, una vez al día, a GitHub para ver si hay una versión nueva, cosa que se puede desactivar. No envía telemetría. Ver [Seguridad y privacidad](#seguridad-y-privacidad).

## Solo para uso personal

El material de las asignaturas pertenece a sus autores y es para los estudiantes matriculados. Aulari sirve para tener **tu propia** copia ordenada. No compartas ni publiques el material descargado.

## Limitaciones

- La versión para Mac aún no la ha probado una persona (ver [macOS](#macos)).
- En Linux, los archivos descargados no se marcan como procedentes de internet y los enlaces externos se guardan como accesos directos `.url` de Windows. El aviso después de una sincronización automática necesita que el escritorio comparta su pantalla con systemd, como hacen GNOME y KDE Plasma.
- No se descargan el texto HTML de las páginas ni los vídeos de plataformas externas.
- Un solo equipo por carpeta de destino (otro equipo puede tomar el relevo).

## Desarrollo

```powershell
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
ruff format
ruff check
```

En macOS los mismos comandos funcionan en Terminal (`source .venv/bin/activate` en lugar de `Activate.ps1`); en Linux también, con `requirements-dev-linux.txt`. Para compilar en macOS la aplicación y la imagen de disco:

```bash
pyinstaller --clean --noconfirm aulari.spec
packaging/make_dmg.sh Aulari-prueba.dmg
```

La disposición de la ventana de la imagen de disco está en `packaging/dmg_layout.py` (la escribe [dmgbuild](https://pypi.org/project/dmgbuild/)); su fondo se vuelve a dibujar con `python packaging/make_dmg_background.py`.

Las capturas de este README salen de la ventana real con un campus inventado: `python packaging/make_screenshots.py` las vuelve a hacer (Windows, tema claro, en inglés y castellano).

Las decisiones de diseño, lo verificado y los riesgos están en [`docs/design.md`](docs/design.md).

## Licencia

MIT. Consulta [`LICENSE`](LICENSE). El texto oficial de la licencia está en inglés.
