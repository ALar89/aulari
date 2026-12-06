# Aulari: documento de diseño

Versión 2, revisada tras una auditoría crítica (viabilidad de la API, seguridad y legal, casos límite, instrucciones para Claude Code).

## 1. Decisiones pendientes

Claude Code no las toma por su cuenta. Cada una lleva la opción recomendada.

| ID | Decisión | Recomendación |
|---|---|---|
| D1 | Método de inicio de sesión | **ACEPTADA (2026-11-06): flujo de navegador** (`launch.php`, §4). El QR solo funciona si el cliente se hace pasar por la app oficial (comprobación de User-Agent `MoodleMobile`), lo que choca con la normativa TIC de la UAB. Se confirma en la Fase 1. **Ampliada con D9 (2026-12-02):** los sitios que solo admiten usuario y contraseña (`typeoflogin` 1) usan `login/token.php`. |
| D2 | Varios PCs con la misma carpeta sincronizada | **ACEPTADA (2026-11-06): un único equipo propietario en la v1** (§6). Dos registros independientes sobre una carpeta compartida generan duplicados y copias en conflicto. |
| D3 | Calendario | **ACEPTADA (2026-11-06): exportador propio** con `core_calendar_get_calendar_events` (§8). Más código, pero controlamos el formato y la ventana de fechas, y no hay que guardar un segundo secreto (el token de exportación). |
| D4 | Alias de asignatura | **ACEPTADA (2026-11-06): conservar los conectores "i"/"y" en minúscula** (`CiOE`, `SDiLDH`). |
| D6 | Curso académico de la carpeta (RF6) | **PARCIALMENTE ACEPTADA (2026-11-06):** en e-aules (UAB) se toma de la ruta de `wwwroot` (`2026-27`), porque cada curso es un sitio y `startdate` no es fiable (§10). **Pendiente:** estudiar cómo organizan los cursos otros Moodle antes de fijar la regla general (respaldo con `startdate`, o que el usuario confirme el curso al añadir el sitio). **Ampliada (2026-12-02):** un sitio sin año en la URL (Caronte) usa su host (`caronte.uab.cat`) como carpeta, etiqueta y clave del registro; no se usa el año de la fecha actual, para no empezar una carpeta nueva cada curso. La carpeta se puede renombrar como cualquier otra (RF20). |
| D7 | Sincronización automática | **ACEPTADA (2026-11-07):** tarea del Programador de tareas de Windows solo para el usuario (`Aulari.exe --background`), al iniciar sesión y cada 24 h por defecto (opciones: 12 h, 6 h; nunca menos de 6 h). Sin dependencias nuevas; aviso en una ventana pequeña propia solo si hay archivos o avisos nuevos, o si la sesión ha caducado. |
| D8 | Versión para macOS | **ACEPTADA (2026-11-10, PR #4 de wilantr0):** solo Apple Silicon (arm64); `.app` en un `.dmg`, compilado en GitHub con atestación y publicado en la misma versión que el `.exe`; sin firmar ni notarizar (requiere una cuenta de pago de Apple); identificador `io.github.alar89.aulari`, que no se cambia nunca (macOS le asocia el acceso al Llavero). Datos en `~/Library/Application Support/aulari`. Login manual con el botón «Copiar dirección de inicio» mientras no haya login automático. |
| D9 | Sitios sin inicio de sesión por navegador (Caronte, §10) | **ACEPTADA (2026-12-02): inicio de sesión con usuario y contraseña** mediante `login/token.php`, solo si la configuración pública dice `typeoflogin` 1; con cualquier otro valor, o si la configuración no responde, sigue el flujo de navegador (D1). Comprobado en el código de Moodle 3.11 y 4.5 que `login/token.php` no mira el User-Agent ni nada que haya que falsear. Condiciones: solo HTTPS, contraseña solo en el cuerpo POST, sin seguir redirecciones, el campo se vacía al leerlo y la contraseña no se guarda ni se registra (el filtro de logs censura `password=`); se descarta `privatetoken` y el token se valida con `site_info`. En contra: Aulari ve la contraseña, cosa que el flujo de navegador evita. Descartada la alternativa de abrir `launch.php` justo después de iniciar sesión en la web: Caronte responde igualmente `pluginnotenabledorconfigured` (probado por el usuario el 2026-12-02). Código propio, basado en el trabajo de la PR #8 de Araam07. |
| D10 | Actividades VPL (Caronte, §10) | **ACEPTADA (2026-12-02): opción (c)**, un `.url` a la página de cada actividad VPL visible, en la carpeta de su sección (allí están el enunciado y los archivos). No añade funciones a la lista blanca. Antes: Caronte tiene 76 actividades `vpl` en 3 asignaturas y Aulari no las descarga. Opciones: (a) no hacer nada (se ven en Caronte); (b) guardar el enunciado y los archivos que da el profesor, añadiendo a la lista blanca solo funciones de lectura de `mod_vpl` (por ejemplo `mod_vpl_info`), tras comprobar en el código del plugin que no hacen nada más; nunca las de guardar o evaluar entregas; (c) solo un enlace `.url` a cada actividad. Recomendado: (c) primero, que no necesita funciones nuevas, y (b) si el usuario echa en falta los enunciados. |
| D11 | Versión para Linux | **ACEPTADA (2026-12-03), desde la 0.8.0**, después de que el usuario la probara en Ubuntu (§10). Solo x86_64; carpeta de PyInstaller en un `Aulari-<versión>-linux-x86_64.tar.gz`, compilada en Ubuntu 24.04 (glibc 2.39 o posterior) con atestación y publicada en la misma versión. Datos en `$XDG_DATA_HOME/aulari` (`~/.local/share/aulari`, permisos 0700). Token en el llavero Secret Service (GNOME Keyring o KWallet) mediante `keyring`, que en Linux necesita **`secretstorage`** y sus dependencias `jeepney`, `cryptography`, `cffi` y `pycparser`: **dependencias aprobadas por el usuario el 2026-12-02** (van solo en `requirements-linux.txt` y `requirements-dev-linux.txt`; Windows y macOS no cambian). Inicio de sesión automático con una entrada `.desktop` oculta y `xdg-mime` mientras dura (§10). Sincronización automática con un temporizador de usuario de systemd (D7). **Desde la 0.8.1 (decidido por el usuario el 2026-12-03), también un paquete `.deb`** para Ubuntu, Debian y derivadas, como el instalador de Windows junto al `.zip`: programa en `/opt/aulari`, orden `aulari`, entrada de menú e icono; se crea con `dpkg-deb` (ya instalado en los ordenadores de GitHub, sin dependencias nuevas). Se sigue publicando el `.tar.gz` para las demás distribuciones. Descartado AppImage: necesita `appimagetool` y, en Ubuntu 24.04, instalar a mano `libfuse2t64`. |
| D12 | Interfaz nueva con Qt | **ACEPTADA (2026-12-03).** Especificación completa en §15 y plan en §13 (Fase 6). Dependencia aprobada: **PySide6**, en la práctica solo `PySide6-Essentials` (decidido el 2026-12-05) (LGPL-3.0; con PyInstaller `--onedir` las bibliotecas de Qt quedan como archivos aparte, lo que cumple la LGPL; sus licencias van a `THIRD_PARTY_LICENSES`; el ejecutable crece de forma notable). Migrar la interfaz de Tkinter a **PySide6 (Qt)**, que adopta el aspecto nativo y el modo claro u oscuro de cada sistema (estilo `windows11`, `macos`, Breeze en KDE). Rehacer la disposición a la vez que la migración, no por separado: ventana única con **barra lateral** (Asignaturas, Novedades, Entregas, Notas, Avisos, Calendario; abajo Ajustes y la cuenta con «Cerrar sesión»), páginas en lugar de ventanas sueltas, cabecera con el curso y el botón principal «Sincronizar», columna derecha con próximas entregas, carpeta de destino y sincronización automática, y barra de estado. Paleta preferida: **azul y dorado** (claro: acento `#1F3A8A`, texto sobre acento `#FFFFFF`, dorado `#C9A227` con texto `#3A2C00`; oscuro: acento `#8AB4F8` con texto `#0B1A33`, dorado `#E2C25A` con texto `#3A2C00`). El dorado se reserva para lo nuevo (etiqueta «Nuevo»), nunca para acciones. El núcleo no cambia; lo delicado es adaptar el inicio de sesión automático (socket local), la sincronización en segundo plano y el empaquetado. Diseño de referencia en el lienzo de claude.ai del usuario. |
| D13 | Asignaturas y «Otros espacios» | **ACEPTADA (2026-12-02).** La lista separa las asignaturas de los demás espacios del campus (coordinación, Consell d'Estudiants, VIU la UAB...). En la **primera conexión**, un diálogo «Organiza tus cursos» muestra una **propuesta automática** (por palabras clave del nombre o, si la API la da a los alumnos, por la categoría del curso: **por verificar**) y el usuario la corrige curso a curso («Asignatura» / «Otro espacio»), con «Continuar» o «Decidir más tarde». Se puede **cambiar después** desde Ajustes y desde la propia lista (menú contextual «Mover a Otros espacios» / «Marcar como asignatura»). La clasificación **solo ordena la lista**: lo que se sincroniza lo siguen decidiendo las casillas de cada curso, también en «Otros espacios». Se guarda por curso (ID de Moodle) en la configuración. Detalle en RF22. |
| D14 | macOS: inicio de sesión y sincronización automáticos | **ACEPTADA COMO INVESTIGACIÓN (2026-12-03); la implementación se decide después de verificar.** Hoy en macOS el inicio de sesión es manual (D8) y **no hay sincronización automática**. Además, la casilla se muestra igual y `scheduler.py` tomaría la rama de Windows (`schtasks`), que no existe en macOS: **ocultar la casilla en macOS** mientras no haya implementación (arreglo pequeño, válido ya en Tkinter). Vías a investigar: (a) **recibir `moodlemobile://`**: declarar el esquema en `CFBundleURLTypes` del `Info.plist` de la `.app` (opción `info_plist` del `.spec` de PyInstaller) y leer la dirección con el evento de apertura de Qt (`QEvent.FileOpen` con `url()`) en la `QApplication`, que es como macOS la entrega (no por la línea de órdenes); (b) **sincronización automática con `launchd`**: un LaunchAgent en `~/Library/LaunchAgents/io.github.alar89.aulari.sync.plist` con `StartInterval`, cargado con `launchctl bootstrap gui/<uid>` y borrado al desactivar o desinstalar. **Pruebas:** el usuario no tiene Mac y una máquina virtual de macOS en Hyper-V no es viable (la licencia de Apple solo permite virtualizar macOS en hardware de Apple). Plan: pruebas unitarias del `plist` y del registro del esquema; pruebas en los Mac de GitHub Actions (cargar y descargar el LaunchAgent; abrir `moodlemobile://` con `open` contra la `.app` compilada, **por verificar** si el ordenador de GitHub lo permite); y prueba manual de una persona con Mac antes de publicar: el usuario cree tener un portátil Mac (**modelo, procesador y versión de macOS por confirmar**; la `.app` publicada solo funciona en Apple Silicon) y, si no sirve, el autor de la PR #4. Nada de esto se publica como «probado» sin esa prueba manual. |
| D5 | Nombre del proyecto | "Moodle" es marca registrada. **Revisado el 2026-11-06:** la política de marcas de Moodle (moodle.com/trademarks) dice que no se puede usar "Moodle" en el nombre del software, sin distinguir "… for Moodle"; solo se permite describir la integración ("works with Moodle™"). Recomendado: nombre propio sin "Moodle" y la integración en la descripción; nunca el logotipo de Moodle ni de la UAB. **ACEPTADA (2026-11-06): «Aulari»** (libre en PyPI; en GitHub solo repositorios vacíos con nombres parecidos). Descripción: «Funciona con Moodle™». |

## 2. Resumen

- **Objetivo principal:** ahorrar el tiempo de descargar y ordenar a mano el material del campus.
- **Objetivo secundario:** compartirla como proyecto de código abierto y de portfolio.
- **Alcance:** cualquier Moodle con la app móvil activada; UAB por defecto.

## 3. Requisitos funcionales (v1)

| ID | Requisito |
|---|---|
| RF1 | URL del campus configurable, UAB por defecto. Si el sitio no permite el acceso, mensaje claro. |
| RF2 | Inicio de sesión según D1. **Cerrar sesión** pide antes confirmación en un diálogo («¿Cerrar sesión en <campus>?», con «Cancelar» como opción por defecto y «Cerrar sesión» como acción destructiva), tanto desde la barra lateral como desde Ajustes; avisa de que los archivos descargados no se borran y de que se detiene también la sincronización automática de ese campus. Al confirmar, borra el token del keyring y explica que el token sigue siendo válido hasta que caduque: en e-aules no hay forma de revocarlo desde el perfil (ver §10). |
| RF3 | Selección de asignaturas con casillas; se recuerda la última selección. **La primera vez no se marca ninguna** (decidido el 2026-11-06): en e-aules la clasificación `inprogress` incluye también los espacios que no son asignaturas, y el usuario puede no querer todas. Los cursos nuevos se proponen, no se descargan sin confirmar. |
| RF4 | Alias de carpeta por asignatura (§5), editable. Cambiarlo después mueve la carpeta y actualiza el registro en una sola transacción. |
| RF5 | Descarga de archivos (`resource`), carpetas (`folder`, conservando su `filepath`), archivos incrustados en páginas (`page`, sin su `index.html`; decidido el 2026-11-06) y adjuntos de tareas (`introattachments`; las imágenes incrustadas de `introfiles` se ignoran). Enlaces externos como `.url` seguro (§5). |
| RF6 | Estructura `<destino>/<curso académico>/<alias>/<NN - sección>/`. Sección 0 = `00 - General`. Con RF20, `<carpeta del curso>/<alias>/[<subcarpeta>/]<NN - sección>/`. |
| RF7 | Versiones nuevas como `Name (AAAA-MM-DD).ext`, fecha en hora de Europa/Madrid; si coincide, `AAAA-MM-DD HHMM` y después ` (2)`. Nunca se sobrescribe. |
| RF8 | "Volver a descargar": en la v1, botón «Recuperar borrados» que vuelve a descargar, en su sitio, los archivos de las asignaturas marcadas que el usuario borró (decidido el 2026-11-06; por archivo o sección, más adelante). |
| RF9 | Calendario según D3. |
| RF10 | Sincronización manual con progreso y cancelación (corte seguro entre archivos). Al terminar, resumen: nuevos, versiones nuevas, eliminados en Moodle, errores. |
| RF11 | Primera ejecución con material ya descargado a mano: si el archivo de destino existe con el mismo tamaño, se adopta en lugar de duplicarlo. |
| RF12 | Aviso en la primera ejecución: el material es de uso personal y no debe compartirse. |

**Ampliación acordada el 2026-11-06** (antes de publicar; en este orden):

| ID | Requisito |
|---|---|
| RF13 | Botón «Abrir carpeta» del destino en el Explorador (nunca abre archivos descargados). |
| RF14 | Archivo `Novedades.txt` en `<destino>/<curso académico>/` con lo nuevo y actualizado de cada sincronización (sustituye a la lista en la ventana, que no cabía). |
| RF15 | Próximas entregas y fechas en la ventana principal, a partir de los eventos del calendario. |
| RF16 | Aviso de anuncios nuevos del foro de avisos (`news`) de cada asignatura: título y asignatura, sin guardar los foros. |
| RF17 | Estado de las entregas propias de cada tarea (entregada o no, nota y comentarios del profesor). |
| RF18 | Botón «Calificaciones» que abre una tabla con todas las asignaturas y su nota. |
| RF19 | Varios cursos académicos (sitios) a la vez, según D6: selector «Curso» en la ventana, añadir y quitar cursos; cada sitio guarda su usuario, token y selección. Se sincroniza solo el curso activo. |

**Ampliación acordada el 2026-11-10** (para encajar Aulari en una estructura de carpetas que el usuario ya tiene):

| ID | Requisito |
|---|---|
| RF20 | **Nombre de la carpeta de cada curso académico** (`2025-26` → `2n Curs`), por sitio, y **subcarpeta opcional para el material del campus** dentro de cada asignatura (`BD/Campus/`), global. Los dos se pueden cambiar en cualquier momento: la app mueve las carpetas y actualiza el registro en una sola transacción, y deshace los movimientos si algo falla (detalles en §5). |
| RF21 | **Espacios en los nombres**: opción global «con espacios» (por defecto), «guion bajo» (`01_Tema_1/Tema_5.pdf`) o «guion» (`01-Tema-1/Tema-5.pdf`) para las carpetas y archivos que crea Aulari. Se puede cambiar en cualquier momento y renombra también lo ya descargado (detalles en §5). |
| RF22 | **Clasificación asignatura / otro espacio** (D13): diálogo en la primera conexión con propuesta automática editable; cambio posterior desde Ajustes y menú contextual de la lista; grupo «Otros espacios» al final de la lista de cursos; independiente de las casillas de sincronización; guardado por ID de curso. |

RF16–RF18 usan funciones de lectura nuevas (`mod_forum_*`, `mod_assign_get_submission_status`, `gradereport_*`): se comprueban antes en e-aules con un script de prueba. Descartados por ahora: guardar los foros completos. Más adelante: sincronización automática e idiomas catalán e inglés.

## 4. Autenticación

Verificado en el código fuente de Moodle 4.5 (ver §10):

- **QR** (`tool_mobile_get_tokens_for_qr_login`): exige User-Agent de la app oficial, HTTPS, clave de 10 minutos y, por defecto, la misma IP. Un cliente de terceros solo funciona falseando el User-Agent. **Descartado salvo que la Fase 1 demuestre lo contrario sin falsear nada.**
- **Flujo de navegador** (`admin/tool/mobile/launch.php?service=moodle_mobile_app&passport=<aleatorio>&urlscheme=<esquema>`): el usuario inicia sesión en su navegador (SSO incluido) y Moodle redirige a `<esquema>://token=<base64>`. No comprueba el User-Agent. Requiere que `typeoflogin` sea navegador, navegador integrado o haya OAuth2. En Windows, o se registra el esquema de URL o el usuario copia la URL final y el script la lee con `getpass`.
- **Usuario y contraseña** (`login/token.php`, D9): solo para sitios con `typeoflogin` 1. POST con `username`, `password` y `service=moodle_mobile_app`, solo por HTTPS y sin seguir redirecciones; se guarda solo `token`, validado con `core_webservice_get_site_info`. La contraseña no se guarda ni se registra. La interfaz lo decide al pulsar «Abrir navegador», leyendo `typeoflogin` de la configuración pública (`lib/ajax/service-nologin.php`, sin token).
- **"Claves de seguridad"** del perfil: **no sirve**, desde Moodle 4.3 no muestra el valor del token.
- El token caduca (por defecto 12 semanas; no verificado en e-aules). En e-aules, Preferencias no tiene «Claves de seguridad»: el estudiante no puede revocar el token por su cuenta. Ante `invalidtoken`, parar la sincronización limpiamente y pedir iniciar sesión de nuevo.
- Se descarta y nunca se guarda `privatetoken`.

## 5. Nombres y rutas

**Alias de asignatura:** iniciales de las palabras significativas. Ignorar artículos y preposiciones ("de", "del", "la", "el", "l'", "d'", con apóstrofo recto o tipográfico), quitar acentos, mantener números y romanos (`Càlcul II` → `C2`), conectores según D4. El alias debe ser único dentro del curso académico; si choca, se pide al usuario.

**Curso académico:** a partir de `startdate`, con corte el 1 de septiembre (`2026-27`). Se fija al crear la carpeta y no se recalcula. `startdate = 0` → carpeta `Sin curso`.

**`sanitize_filename()`**, para todo nombre que venga de Moodle (archivo, carpeta, sección, `filepath`):
- Sustituir `<>:"/\|?*` y caracteres de control; rechazar `..`.
- Quitar puntos y espacios finales.
- Evitar nombres reservados (`CON`, `PRN`, `AUX`, `NUL`, `COM1-9`, `LPT1-9`), también con extensión.
- Normalizar a NFC.
- Limitar sección a 60 caracteres, archivo a 100 y ruta total a 240, truncando con un hash corto.
- Colisiones (sin distinguir mayúsculas): ` (2)`, ` (3)`… deterministas; el nombre final se guarda en el registro.
- Comprobar con `Path.resolve()` que la ruta final queda dentro del destino.

**Carpeta del curso y subcarpeta del campus (RF20, 2026-11-10):**
- La carpeta del curso académico se llama como el curso (`2026-27`) salvo que el usuario le dé otro nombre. Se guarda en `config.json` con cada sitio; el registro guarda la ruta completa de cada asignatura (`2n Curs/BD/Campus`) y el alias en su propia columna, que es la fuente del alias (no el final de la ruta).
- Renombrarla mueve toda la carpeta, con el calendario, `Novedades.txt` y lo que el usuario tenga dentro. Si la carpeta antigua aún no existe y la nueva sí (por ejemplo, la que el usuario ya tenía), se usa la nueva tal cual. Si existen las dos, se rechaza sin mover nada. No puede coincidir con la de otro curso académico.
- La subcarpeta del campus es global. Al activarla, cambiarla o quitarla solo se mueven las carpetas de sección que creó Aulari (tabla de secciones del registro), de todos los cursos académicos registrados, también los de un curso cuya sesión se cerró. Las carpetas del usuario (`Apunts`, `Entregues`…) se quedan donde están. Una subcarpeta antigua que queda vacía se borra; si tiene algo, se deja. Se rechaza un nombre igual al de una sección, o si en el destino ya existe una sección con ese nombre.
- «Abrir» de una asignatura abre `<carpeta del curso>/<alias>`, por encima de la subcarpeta, y cambiar el alias mueve esa carpeta entera.
- Los dos nombres pasan por `sanitize_filename()` y las rutas se comprueban dentro del destino. Todo se hace con el bloqueo de sincronización.

**Espacios en los nombres (RF21, 2026-11-10):**
- Se aplica a lo que viene de Moodle: carpetas de sección, subcarpetas de recursos, archivos y `.url`, también a las versiones (`Tema_5_(2026-11-10).pdf`) y a los duplicados (`Tema_5_(2).pdf`). ` - ` se convierte en un solo separador y los separadores repetidos se juntan. No se aplica a lo que escribe el usuario (carpeta del curso, alias, subcarpeta del campus).
- El registro guarda el **nombre original** (con espacios) de cada sección y de cada archivo dentro de la carpeta de la asignatura (esquema 4); el nombre en disco es siempre el original con el estilo aplicado. Así el cambio es reversible y sin pérdidas: `P1_enunciat.pdf` de Moodle conserva su `_` al volver a «con espacios». La comprobación de colisiones (` (2)`, versiones) se hace con el nombre ya estilizado, que es el del disco.
- Al cambiar el estilo se renombra todo lo registrado de todos los cursos académicos: primero las carpetas de fuera hacia dentro y después los archivos, con el bloqueo de sincronización. Nunca se sobrescribe: si un nombre nuevo ya existe, se deshace todo lo movido y no cambia nada. Los archivos que el usuario borró solo cambian en el registro (al recuperarlos, salen con el nombre nuevo). La interfaz pide confirmación antes.

**Archivos `.url`:** solo esquemas `http`/`https`; rechazar URLs con `\r` o `\n`; contenido exacto `[InternetShortcut]` + `URL=`. Si la URL cambia en Moodle, se crea un `.url` nuevo como versión.

**Mark-of-the-Web:** las descargas llevan `Zone.Identifier` para que Office las abra en vista protegida.

## 6. Registro local (SQLite)

- **Ubicación:** carpeta de datos de la app (`%LOCALAPPDATA%\aulari\`), **nunca** dentro del destino sincronizado. Un SQLite en una carpeta de nube se corrompe.
- **Clave de un archivo:** `(site_url, user_id, cmid, filearea, filepath, filename)`. Ni `fileurl` (cambia con `revision`) ni el ID del archivo (cambia al volver a subirlo) son estables, y la API no devuelve `contenthash`.
- **Versión nueva:** cambia `timemodified` **o** `filesize`. Si tras descargar a temporal el SHA-256 coincide con el anterior, no se crea versión: solo se actualiza la fecha.
- **Campos:** ruta **relativa al destino**, `timemodified`, `filesize`, `sha256`, estado (`present`, `missing`, `removed_in_moodle`).
- **Secciones:** tabla `section_id → nombre de carpeta`, fijado al crearla (con RF21 se guarda también el nombre original y solo cambia el estilo de los espacios). Si el profesor renombra o reordena secciones, o mueve un archivo de sección, no se mueve nada en el disco.
- **Versión nueva de un archivo que el usuario movió o borró:** siempre se descarga; va junto a la ruta registrada si existe y, si no, a la carpeta de su sección. Se destaca en el resumen.
- **Eliminado u oculto en Moodle:** nunca se borra en local; estado `removed_in_moodle`.
- **Atomicidad:** descargar a `<destino>\.aulari-tmp\` (mismo volumen), comprobar tamaño, mover con creación exclusiva y después confirmar en el registro. Al arrancar, un archivo en la ruta esperada sin registro y con el mismo tamaño se adopta.
- **Archivos solo en la nube** (placeholders de Proton u OneDrive): la app solo comprueba si existen; nunca lee su contenido.
- **Bloqueo:** un archivo de bloqueo impide dos instancias a la vez. Guarda el PID: si ese proceso ya no existe (bloqueo abandonado, por ejemplo al apagar el equipo en mitad de una sincronización automática; pasó el 2026-11-26 y paró las sincronizaciones durante días), se borra y se continúa. Ante la duda (sin permiso para ver el proceso, contenido ilegible) se respeta. La sincronización automática avisa también si un sitio no se ha podido sincronizar (D7); un archivo suelto que falla no abre aviso. Un archivo abierto por otro programa es un error de ese archivo y se reintenta en la próxima sincronización.
- **Equipo propietario (D2):** `<destino>\.aulari\owner.json` con el ID de la máquina. Otra instancia que lo encuentre se niega a sincronizar y ofrece "tomar el relevo".

## 7. API de Moodle

- **Lista blanca** de funciones de lectura: `core_webservice_get_site_info`, `tool_mobile_get_public_config`, `core_enrol_get_users_courses`, `core_course_get_contents`, `mod_assign_get_assignments`, `core_calendar_get_calendar_events`.
- **Contenido visible:** `contents` solo llega si `uservisible`. Los `introattachments` pueden no aparecer fuera de plazo si el profesor lo configura así.
- **Descarga:** `fileurl` por `webservice/pluginfile.php`, añadiendo el token.
- **Calendario (D3):** `core_calendar_get_calendar_events` con **todos los `courseids` seleccionados** y un rango `timestart`/`timeend`. Si no se pasan cursos, no devuelve los eventos de curso.
- Comprobar en la Fase 1 si la URL de e-aules cambia por curso académico; en ese caso, el sitio se guarda por curso.

## 8. Calendario

- **Exportador propio (D3, aceptada):** `core_calendar_get_calendar_events` (§7). `UID = moodle-<eventid>@<curso académico>.<host>` (el curso evita choques de id entre los sitios de cada año, D6), horas en UTC, `DTSTAMP` y `SEQUENCE`, ventana de hoy −30 días a +1 año.
- **Eventos sin duración** (decidido el 2026-11-06): **sin `DTEND`**. RFC 5545 exige que `DTEND` sea posterior a `DTSTART`; un `VEVENT` con `DTSTART` de fecha y hora y sin `DTEND` dura cero, que es lo que se quería con `DTEND = DTSTART`.
- **`SEQUENCE`:** tabla `calendar_events` del registro; sube cuando cambia el `timemodified` del evento.
- **Archivo** (decidido el 2026-11-06): `<destino>/<curso académico>/calendari.ics`, uno por curso (cada curso es un sitio). Con RF20 va en la carpeta del curso con el nombre que le haya dado el usuario; los `UID` y el nombre del calendario siguen usando el curso académico, para que reimportar no duplique eventos. Lo genera la app, así que se reemplaza en cada exportación, de forma atómica.
- **Limitación documentada:** importar no es sincronizar. Según el calendario, reimportar puede duplicar eventos, y los eventos borrados en Moodle no desaparecen. Hay que comprobar el comportamiento de Proton Calendar.

## 9. Requisitos no funcionales

- **Plataformas:** Windows; macOS (Apple Silicon) desde la 0.4.0 (D8), todavía con enlaces `.url` en lugar de `.webloc`; Linux (x86_64) desde la 0.8.0 (D11), también con enlaces `.url`.
- **Idiomas:** interfaz en catalán, castellano e inglés (`strings/ca.json`, `es.json`, `en.json`); por defecto sigue el idioma de Windows y se puede cambiar desde la ventana (hecho el 2026-11-07).
- **Sin IA en el núcleo.**
- **Robustez:** un fallo en un archivo o curso no detiene la sincronización.
- **Logs:** pueden contener IDs y nombres de archivo; nunca el token, el nombre o el correo del usuario, ni respuestas completas. Rotación en la carpeta de datos de la app.
- **Privacidad:** sin telemetría; los datos solo se guardan en el equipo. **Aviso de versiones nuevas** (2026-12-02, `updates.py`): al abrir la ventana, como mucho una vez al día, se pide a `api.github.com` la última versión publicada (sin datos del usuario, el campus ni el token; User-Agent honesto) y, si es más nueva, se ofrece abrir su página. La app no descarga ni ejecuta nada. Se puede desactivar en la ventana, y el README lo explica.
- **Seguridad de `keyring`:** protege contra el texto plano y las copias de seguridad, no contra malware del mismo usuario. Documentarlo en el README.

## 10. Hallazgos verificados

Código fuente de Moodle, rama `MOODLE_405_STABLE`:
- QR y User-Agent: `admin/tool/mobile/classes/external.php`, `admin/tool/mobile/classes/api.php`, `lib/classes/useragent.php`.
- Flujo de navegador: `admin/tool/mobile/launch.php`.
- Caducidad del token: `lib/external/classes/util.php`, `admin/settings/security.php`.
- Calendario: `calendar/externallib.php`, `calendar/classes/external/export/token.php`.
- `fileurl` con `revision`: `mod/resource/lib.php`, `mod/folder/lib.php`.

### Fase 1: e-aules (verificado el 2026-11-06)

`tool_mobile_get_public_config` (`poc/public_config.py`, sin sesión, vía `lib/ajax/service-nologin.php`):
- `wwwroot` = `https://e-aules.uab.cat/2026-27`, HTTPS. **El curso académico forma parte de la URL**: cada curso es un sitio distinto (riesgo de §12 confirmado en la práctica; falta comprobar si el sitio del curso anterior sigue accesible).
- `typeoflogin` = 2 (navegador del sistema), `launchurl` = `.../admin/tool/mobile/launch.php`, proveedor de identidad: CAS.
- `release`, `version` y `qrcodetype` no aparecen en la configuración pública.

Flujo de navegador (`poc/browser_login.py`):
- **Funciona** con `service=moodle_mobile_app` y `urlscheme=moodlemobile`, sin tocar el User-Agent. El usuario copia la cabecera `Location` (`moodlemobile://token=...`) desde las DevTools y el script la lee con `getpass`.
- La firma `md5(wwwroot + passport)` se verifica correctamente. Token de 32 caracteres.
- `keyring` en Windows usa `WinVaultKeyring` (Administrador de credenciales).
- `core_webservice_get_site_info`: Moodle **4.5.10+** (Build 20260320), versión `2024100710.05`; coincide con la rama analizada.
- Usuario del keyring: `<host><ruta>|<userid>` (p. ej. `e-aules.uab.cat/2026-27|<id>`) en lugar de `<host>|<userid>`, porque cada curso académico es un sitio distinto.

Cursos y contenidos (`poc/explore_api.py`, 2026-11-06):
- `core_enrol_get_users_courses`: 10 cursos. 5 asignaturas del curso y 5 espacios que no son asignaturas (coordinación, información), con `enddate = 0`.
- **`startdate` no sirve para deducir el curso académico**: en el sitio 2026-27 hay asignaturas con `startdate` 2026-07-20, 2026-08-31 e incluso 2023-07-11. Con la regla de §5 (corte el 1 de septiembre) irían a carpetas de cursos anteriores. Ver decisión D6.
- `shortname` y `fullname` son iguales y llevan ruido: código `[MO86824]`, sufijos `(2026-27)` o `- Grau ... 26-27`. El generador de alias debe quitarlo.
- `core_course_get_contents` (una asignatura): 6 secciones, 49 módulos (`resource`, `folder`, `assign`, `forum`, `label`, `page`, `groupselect`), 12 con `uservisible = false`, 27 archivos (45 MB). **Todos los `fileurl` usan `webservice/pluginfile.php`**, como espera §7. En esta asignatura no hay módulos `url`.

Calendario (D3):
- `core_calendar_get_calendar_export_token` funciona: token de 40 caracteres. No se usará: D3 se decidió por el exportador propio.

Sitio por curso académico:
- `https://e-aules.uab.cat/2025-26` sigue activo con la misma configuración (`typeoflogin` 2, CAS). Cada curso es un sitio distinto, con su propio token. No se ha comprobado qué cursos tiene el usuario en el sitio anterior.

Calendario y tareas (`poc/explore_assign_calendar.py`, 2026-11-06):
- `core_calendar_get_calendar_events` con los 10 `courseids` y la ventana de §8: 6 eventos (5 `due` de `assign`, 1 `close` de `quiz`), sin avisos. **Todos con `timeduration = 0`**: la regla `DTEND = DTSTART` de §8 se aplica a todos.
- `mod_assign_get_assignments` (una asignatura): 5 tareas, 4 con `introattachments`, 8 archivos (8,6 MB), todos por `webservice/pluginfile.php`. No hay `introfiles`.
- `core_course_get_contents` muestra 9 módulos `assign` en esa asignatura, pero `mod_assign_get_assignments` devuelve 5 tareas y 4 avisos. Los 4 avisos son `item: module`, `warningcode: 1`, "No access rights in module context": son las 4 tareas a las que el usuario no tiene acceso (probablemente las ocultas o restringidas, `uservisible = false`; no se ha cruzado con la grabación de contenidos). **Consecuencia:** un aviso de este tipo es normal, no un error; la sincronización lo registra y sigue (RNF de robustez, §9).

### Fase 2: descarga de archivos (verificado el 2026-11-06)

- `webservice/pluginfile.php` **acepta el token en el cuerpo POST** (`token=`), sin ponerlo en la URL: `poc/download_one.py` descargó un archivo de 640 bytes con el mismo tamaño que declara Moodle.
- Los módulos `page` listan un `index.html` generado con `filesize = 0`: no son comparables por tamaño y quedan fuera de la v1 (§14). La sincronización debe ignorarlos.
- **Sincronización real de una asignatura** (`poc/sync_one_course.py`, núcleo completo): primera ejecución, 33 archivos nuevos y 0 errores; segunda ejecución, 33 sin cambios y 0 descargas. Cuadrado con las grabaciones: 25 archivos de `resource`/`folder` + 8 adjuntos de tareas = 33, sin claves duplicadas. Los 2 que faltan para 35 son del único módulo `page`: su `index.html` (`filesize = 0`) y **un PDF de 0,9 MB incrustado en la página**, que hoy se ignora porque los `page` quedan fuera de la v1. **Decidido (2026-11-06):** se descargan los archivos incrustados en páginas, en una subcarpeta con el nombre de la página, sin el `index.html`. Verificado: la tercera ejecución descargó 1 archivo nuevo (el PDF) y dejó 33 sin cambios; total 34 = 35 menos el `index.html`.

### Fase 3: calendario (verificado el 2026-11-06)

- `poc/export_calendar.py` con los 10 cursos: 6 eventos (`SO` 3, `SDiLDH` 1, `EC` 2), ninguno con `DTEND`.
- **Proton Calendar** importa el archivo en un calendario de prueba: hora local correcta (23:59), título `[SO] …` con acentos correctos y duración cero mostrada como «23:59 – 23:59».
- **Reimportar el mismo archivo no duplica eventos** (UID estables): el riesgo de §12 queda resuelto para Proton. Falta ver qué pasa cuando un evento cambia (`SEQUENCE` 1) o desaparece de Moodle.

### Fase 4: captura del token en Windows (verificado el 2026-11-06)

- Sin las DevTools, el navegador no muestra la redirección `moodlemobile://token=…`: Windows no tiene programa para ese esquema y el navegador no hace nada. Pedir al usuario que la copie no es viable sin F12.
- `launch.php` con `urlscheme=campussync` redirige igualmente a **`moodlemobile://`**: e-aules **fuerza el esquema** (`tool_mobile_forcedurlscheme`). Un esquema propio no sirve.
- **Decidido e implementado (2026-11-06):** al pulsar «Abrir navegador» la app registra `moodlemobile://` en `HKCU\Software\Classes` (sin administrador), guarda y luego restaura cualquier manejador anterior, y abre un socket local (`127.0.0.1`, puerto aleatorio, clave de un solo uso en `login_handoff.json`, nunca el token). Windows lanza `--login-callback <url>`, que pasa la URL a la ventana y termina. Al acabar, fallar, agotar 10 minutos o cerrar, se quita el registro. Queda una opción manual (F12) como respaldo.
- **Barra final añadida:** al pasar la URL al programa, llega `moodlemobile://token=<base64>/` (longitud del base64 no múltiplo de 4, «Excess data after padding»). Como Moodle siempre rellena el base64 a múltiplos de 4, se quita una sola `/` final cuando rompe esa longitud. Diagnosticado con `auth.redirect_shape()`, que nunca muestra el token.
- **Verificado de punta a punta:** con la barra corregida, «Abrir navegador» → login CAS → «Open Python» deja la sesión iniciada sin copiar nada; al terminar, `moodlemobile://` vuelve a no tener manejador y no queda `login_handoff.json`. Cerrar y reabrir la app mantiene la sesión. En desarrollo el navegador muestra «Open Python»; con el ejecutable (fase 5) mostrará el nombre de la app.
- **Riesgo aceptado:** el token viaja en la línea de órdenes del proceso de callback, visible para programas del mismo usuario; esos programas ya podrían leer el keyring (§9).

### Fase 4: selección de cursos y primera sincronización desde la interfaz (2026-11-06)

- `core_course_get_enrolled_courses_by_timeline_classification` (`inprogress`) devolvió los **10** cursos como en curso, incluidos los 4 espacios sin fecha de fin (información, coordinación). No sirve para preseleccionar: se elimina su uso y la primera lista sale sin marcar (RF3).
- Sincronización de una asignatura desde la ventana: 34 nuevos, 0 errores, calendario con 3 eventos en `<destino>/2026-27/calendari.ics`. La carpeta de una sección sin archivos no se crea.

### Fase 4: funciones extra (verificado el 2026-11-06)

- Aviso de uso personal en la primera ejecución (RF12): se muestra una vez.
- Cambio de alias (RF4): `SO` → `SO-Renombrada` mueve la carpeta y la siguiente sincronización la encuentra.
- «Recuperar borrados» (RF8): con un archivo borrado a mano, resumen con 1 recuperado y 33 sin cambios.

### Ampliación: avisos, entregas y notas (verificado el 2026-11-06, `poc/explore_extras.py`)

Todas las funciones responden a un estudiante en e-aules:
- `mod_forum_get_forums_by_courses`: 15 foros visibles, 9 de tipo `news` (uno por asignatura). `mod_forum_get_forum_discussions`: devuelve `id`, `name`/`subject`, `message` (HTML), `timemodified`, `created`, `pinned`, `numunread`, `userfullname`… (RF16).
- `mod_assign_get_submission_status` (por `assignid`, no `cmid`): `lastattempt.submission.status` (`submitted`…), `feedback.gradefordisplay` cuando hay nota; sin `feedback` si aún no está corregida (RF17).
- `gradereport_overview_get_course_grades`: 8 cursos con `courseid`, `grade`, `rawgrade`; 3 con nota (RF18).
- `gradereport_user_get_grade_items` (una asignatura): 23 ítems con `itemname`, `gradeformatted`, `rangeformatted`, `percentageformatted`, `feedback`, `gradeishidden`… (RF18).
- Las respuestas contienen datos personales (notas, nombres): solo se guardan en local y nunca se registran en el log.
- **RF19 verificado (2026-11-07):** añadir `e-aules.uab.cat/2025-26`, iniciar sesión y volver a 2026-27 con el selector conserva la sesión y la selección de cada curso.

### Fase 4: cerrar sesión (verificado el 2026-11-06)

- En e-aules, Preferencias solo muestra perfil, idioma, foro, editor, calendario, banco de contenidos, mensajes, notificaciones e insignias: **no hay «Claves de seguridad»**. El texto de «Cerrar sesión» dice que el token sigue válido hasta que caduca y que, si se ha filtrado, hay que avisar al soporte del campus.

### Fase 5: ejecutable (verificado el 2026-11-07)

- `pyinstaller --clean --noconfirm aulari.spec` genera `dist/Aulari/Aulari.exe` (`--onedir`, sin consola, 31 MB) con los textos, `tzdata`, Tk y los backends de `keyring`.
- Probado por el usuario: la ventana abre sin consola, la sesión guardada en el keyring sigue válida, el inicio de sesión muestra «Open Aulari?» gracias al recurso de versión (`packaging/version_info.txt`) y la sincronización funciona.
- Dependencias fijadas con hashes (`requirements*.txt` generados con pip-tools); un entorno limpio instala con `--require-hashes`.

### Fase 5: primera versión pública (2026-11-07)

- Repositorio público: https://github.com/ALar89/aulari. Etiqueta `v0.1.0` → flujo Release en verde (≈2 min): `Aulari-v0.1.0-windows.zip` (18 MB) y su `.sha256` (`a9ca1071…a24d3a`), con atestación de procedencia comprobada en la API de GitHub.
- Dependabot propuso subir `actions/checkout` y `actions/setup-python` a v7 y `attest-build-provenance` a v4; aceptadas. Las tres tocaban `ci.yml` y `release.yml`, así que tras la primera hubo que pedir `@dependabot rebase`. La atestación con v4 se comprobará en la próxima versión.
- Firma de código con SignPath Foundation: preparada el 2026-12-06. Los dos README tienen la sección «Code signing policy» que pide el formulario (frase obligatoria, papeles del equipo, privacidad). La solicitud la envía el usuario en https://signpath.org/apply (datos personales, condiciones y reCAPTCHA). Riesgo: el formulario pide pruebas de «reputación» y Aulari es reciente (50 descargas, 0 estrellas el 2026-12-06). Una vez aceptada, la firma se añade al trabajo de Windows de `release.yml`.

### Versión 0.2.0 (verificado el 2026-11-07)

- «Sincronizar todos los cursos»: sincroniza cada curso académico guardado y vuelve al activo; los cursos sin asignaturas o sin sesión se saltan con aviso; no marca como vistas las asignaturas nuevas.
- Interfaz en catalán, castellano e inglés, según el idioma de Windows o el selector de la ventana.
- Probado por el usuario: en catalán, con 2025-26 sin asignaturas (saltado) y 2026-27 (89 sin cambios, calendario con 5 eventos).
- Publicada el 2026-11-07: `Aulari-v0.2.0-windows.zip` (18 MB, `d21386d3…a668d8`) con atestación, ya con `attest-build-provenance@v4`: la comprobación pendiente de la 0.1.0 queda hecha.

### Sincronización automática (verificado el 2026-11-07)

- La tarea `Aulari\Sync` se crea sin administrador, aparece en el Programador de tareas con dos desencadenadores y se ejecuta con la app cerrada (resultado 0).
- **Error encontrado en la prueba real:** la hora de la última ejecución se guardaba en `config.json`, y cualquier guardado desde la ventana (por ejemplo, marcar la casilla) la ponía a 0. Reproducido con dos instancias de `CampusApp`; ahora se guarda en `background_state.json`, que la ventana no toca.
- El log de diagnóstico confirmó que, tras una ejecución, las siguientes en pocos segundos se saltan (`due False`).
- Publicada como versión 0.3.0 el 2026-11-07: `Aulari-v0.3.0-windows.zip` (18 MB, `f0230bf8…708113`) con atestación de procedencia comprobada en la API de GitHub.

### Versión 0.3.1 (2026-11-07)

- Logo (`packaging/aulari-logo-1024.png`) e icono `.ico` de 16 a 256 px, generado con `packaging/make_icon.py` (solo biblioteca estándar): en el ejecutable, las ventanas, el aviso de la sincronización automática y los README.
- Publicada el 2026-11-07: `Aulari-v0.3.1-windows.zip` (18 MB, `10daa504…15d9d3`) con atestación de procedencia comprobada en la API de GitHub.

### macOS (verificado por wilantr0 el 2026-11-07 y 2026-11-08, PR #4)

- MacBook Air M4, macOS 27.3, Python 3.14.5 de python.org y Tcl/Tk 9.0.3. Suite completa en verde (5 pruebas solo de Windows se saltan); en el CI de la PR pasaron `test` y `test-macos`.
- Dos pruebas de `test_login_handoff` fallaban en macOS por una carrera del propio test: la conexión local recién cerrada tarda un instante en verse lista con `select(…, 0)`. Se arregló en el test (`poll_with_retries()`), sin cambiar la app.
- Las partes de Windows no rompen la app: el login automático cae al manual y la sincronización automática (`schtasks`) da un error controlado.
- Login manual en e-aules con Chrome: funciona. Con Safari no (el inspector no conserva el registro).
- **Problema encontrado:** con la sesión de la UAB ya abierta en el navegador, `launch.php` redirige al instante a `moodlemobile://`, la pestaña queda en `about:blank` y el inspector, abierto después, llega tarde. Solución: el botón «Copiar dirección de inicio», para pegar la URL en una pestaña que ya tiene el inspector grabando. Verificado en Arc.
- `Aulari.app`: arm64, 35 MB, firma ad-hoc válida; `.dmg` de 17 MB. Con el atributo de cuarentena, Gatekeeper la rechaza, como se espera de una app sin notarizar (el README explica cómo abrirla).
- `THIRD_PARTY_LICENSES` sirve también para la `.app`: los textos de Python y Tcl/Tk del Python de Mac son idénticos.
- **Pendiente en macOS:** login automático, sincronización automática con launchd, equivalente a Mark-of-the-Web (§5: atributo de cuarentena en las descargas), enlaces `.webloc`, textos de error que todavía nombran Windows y ocultar la casilla de sincronización automática. *(2026-12-06: todo hecho en la rama `macos-0.10`, ver «Versión 0.9.1: macOS con Qt»; los textos de error ya no nombran Windows.)*

### Versión 0.4.0 (2026-11-10)

- Primera versión para macOS (D8, PR #4). Los dos trabajos del flujo Release en verde: `build` (Windows) y `build-macos`, que añade el `.dmg` a la versión creada por el primero.
- Publicada el 2026-11-10: `Aulari-v0.4.0-windows.zip` (18 MB, `38219c32…06a1d3`) y `Aulari-v0.4.0-macos-arm64.dmg` (18 MB, `e4711821…bfc5fcb`), cada uno con su `.sha256` y su atestación de procedencia, comprobadas en la API de GitHub.

### Versión 0.5.0 (2026-11-10)

- RF20 (nombre de la carpeta de cada curso académico y subcarpeta del campus) y RF21 (espacios en los nombres). Probado por el usuario el 2026-11-10 con su propia estructura de carpetas (carpeta de curso renombrada, subcarpeta `Campus`, guion bajo): funciona.
- El registro pasa al esquema 4 (nombres originales); se migra solo al abrirlo.
- Publicada el 2026-11-10: `Aulari-v0.5.0-windows.zip` (18 MB, `d34191b5…4243c65fe`) y `Aulari-v0.5.0-macos-arm64.dmg` (19 MB, `6beb38c9…6094e89e`), cada uno con su `.sha256` y su atestación de procedencia, comprobadas en la API de GitHub.

### Versión 0.6.0 (2026-12-02)

- Caronte como segundo sitio: inicio de sesión con contraseña (D9), carpeta con el nombre del host (D6) y un `.url` a cada actividad VPL (D10, probado por el usuario: abre el ejercicio en el navegador). Código propio basado en la PR #8 de Araam07, que figura como coautor.
- Un `sync.lock` abandonado se borra solo, y la sincronización automática avisa si un sitio no se ha podido sincronizar.
- La lista de asignaturas se recarga después de sincronizar (botones de carpeta en la primera sincronización).
- Publicada el 2026-12-02: `Aulari-v0.6.0-windows.zip` (18 MB, `185d3ac1…29f2407d`) y `Aulari-v0.6.0-macos-arm64.dmg` (19 MB, `fc00e1fe…c4ccc8d`), cada uno con su `.sha256` y su atestación de procedencia, comprobadas en la API de GitHub.

### Versión 0.7.1 (2026-12-02)

- Instalador de Windows (`Aulari-Setup-v0.7.1.exe`, Inno Setup) además del `.zip`. Probado por el usuario el 2026-12-02 con una compilación local: instala sin administrador, cierra Aulari al instalar encima, y al desinstalar y reinstalar se conservan sesiones, configuración y archivos, y la tarea de sincronización automática se vuelve a crear.
- Aviso de versión nueva al abrir la ventana (Windows y macOS), como mucho una vez al día, desactivable.
- `ruff` 0.17.6 y `pip-tools` 7.7.0; los pasos de Windows del CI y de la publicación se ejecutan con bash.
- Se publica como 0.7.1: los dos intentos de publicar la 0.7.0 (etiqueta `v0.7.0`, 2026-12-02) fallaron sin publicar nada al generar `THIRD_PARTY_LICENSES`, porque el Python 3.14.10 de GitHub no trae la licencia de Tk. Corregido guardando ese texto en `packaging/licenses/`. La etiqueta `v0.7.0` se deja en GitHub, sin versión.
- Publicada el 2026-12-02: `Aulari-Setup-v0.7.1.exe` (16 MB, `ab09e444…22cc3b1e`), `Aulari-v0.7.1-windows.zip` (18 MB, `bafd62d2…c2f04`) y `Aulari-v0.7.1-macos-arm64.dmg` (19 MB, `5e300659…dce3d0b4`), cada uno con su `.sha256` y su atestación de procedencia, comprobadas en la API de GitHub.

### Versión 0.8.0 (2026-12-03)

- Primera versión para Linux (D11): `Aulari-v0.8.0-linux-x86_64.tar.gz`, compilado en Ubuntu 24.04, con su `.sha256` y su atestación. Inicio de sesión automático, llavero Secret Service y sincronización automática con systemd, probados por el usuario desde el código fuente (§10, Linux). El ejecutable empaquetado se compila por primera vez en esta publicación.
- Textos de error del llavero y de la sincronización automática sin nombrar Windows.
- Publicada el 2026-12-03: `Aulari-Setup-v0.8.0.exe` (16 MB, `e6464400…3a6e0597`), `Aulari-v0.8.0-windows.zip` (18 MB, `ca620551…72d56d32`), `Aulari-v0.8.0-macos-arm64.dmg` (19 MB, `c20d8e49…a206b3`) y `Aulari-v0.8.0-linux-x86_64.tar.gz` (40 MB, `e02484ac…23e414`), cada uno con su `.sha256` y su atestación de procedencia, comprobadas en la API de GitHub. Los seis trabajos (CI y publicación) en verde, incluida la comprobación de que el ejecutable de Linux lleva `secretstorage` y arranca. El `.tar.gz` pesa más porque incluye bibliotecas del sistema (Tk, X11...); pendiente: probar el ejecutable empaquetado en Ubuntu y revisar las licencias de esas bibliotecas.

### Versión 0.8.1 (2026-12-03)

- Paquete `.deb` para Ubuntu, Debian y derivadas (`packaging/make_deb.sh`, `packaging/linux/aulari.desktop`): programa en `/opt/aulari`, orden `aulari`, entrada de menú con icono (`/usr/share/pixmaps/aulari.png` hasta la 0.9.2; desde la 0.9.3, en el tema `hicolor` a 48, 128, 256 y 512 px, porque GNOME mira allí antes y un `aulari.png` sobrante en `hicolor` tapaba el icono nuevo en Ubuntu). El trabajo de publicación lo instala en el ordenador de GitHub y comprueba el programa, el enlace de la orden y la entrada de menú (`desktop-file-validate`). Probada la estructura del paquete en Windows con un `dpkg-deb` simulado; el paquete real solo se crea en GitHub.
- Las ventanas tienen la clase `Aulari` (antes `Tk`), que coincide con `StartupWMClass` de la entrada de menú, para que el dock de Linux muestre el icono de Aulari.
- Desinstalar el `.deb` no borra el temporizador de systemd del usuario (`dpkg` funciona como administrador, no en la sesión del usuario): el README pide desactivar antes la sincronización automática.
- Publicada el 2026-12-03: `Aulari-Setup-v0.8.1.exe` (16 MB, `6247a14d…0efa307`), `Aulari-v0.8.1-windows.zip` (18 MB, `0ba0f5fe…1438b2`), `Aulari-v0.8.1-macos-arm64.dmg` (19 MB, `41a7cf70…7beab7`), `Aulari-v0.8.1-linux-amd64.deb` (32 MB, `f9bd2212…a4d50c`) y `Aulari-v0.8.1-linux-x86_64.tar.gz` (40 MB, `2d494f2c…6eaa72`), cada uno con su `.sha256` y su atestación de procedencia, comprobadas en la API de GitHub. Los seis trabajos en verde, incluida la instalación del `.deb` en el ordenador de GitHub. Probado por el usuario el mismo día en la máquina virtual de Ubuntu: se instala desde el Centro de aplicaciones (con el aviso «Potentially unsafe» de cualquier `.deb` de fuera), Aulari sale en el menú y en el dock con su logotipo y conserva la sesión y la configuración. Antes de instalar, el Centro de aplicaciones muestra un icono genérico y «Unknown publisher»: con un `.deb` descargado solo lee lo que da PackageKit, y eso solo cambiaría con un repositorio apt propio con metadatos DEP-11; se deja así.

### Versión 0.9.1: macOS con Qt (2026-12-06, rama `macos-0.10`)

- **Publicada como 0.9.1 y no como 0.10** (decidido por el usuario el 2026-12-06): todo se une a `main` y `build-macos` vuelve a `release.yml`, aunque nadie lo ha probado aún en un Mac (solo los tests y las compilaciones en los Mac de GitHub, Apple Silicon e Intel). El README lo avisa y remite a la 0.8.1; si algo falla, se corrige en la siguiente versión.
- **Prácticas VPL en Entregas** (pedido por el usuario el 2026-12-06, tras ver que las de P3 de Caronte salían como «Evento»). Verificado en el código de mod_vpl: cada actividad pone su fecha en el calendario con `modulename` `vpl`, `eventtype` `duedate` e `instance` = id de la actividad. Sus funciones web (`mod_vpl_info`, `mod_vpl_open`…) están en un servicio propio, `mod_vpl_edit`, desactivado por defecto y que mezcla lectura con escritura (`mod_vpl_save`, `mod_vpl_evaluate`), no en el de la app móvil: Aulari no puede saber si se ha entregado. Como los cuestionarios: salen del calendario (estado «Práctica VPL»), solo se marcan a mano (esquema 9: `done_vpls`, solo ids) y en el calendario cuentan como entrega, verde si están marcadas y roja si pasó la fecha sin marcar. Sin funciones nuevas en la lista blanca. De paso, una tarea marcada ya no se confunde con un cuestionario del mismo id al pedir su estado.
- **Prueba manual en un Mac** (2026-12-06, Intel, macOS Sequoia, versión 0.9.3): el usuario la prueba en macOS, Windows y Linux y todo funciona. Se quita de los README el aviso «sin probar en un Mac».
- **0.9.3: cuestionarios en Entregas y colores en el calendario** (pedido y decidido por el usuario el 2026-12-06). Las actividades del calendario guardan su `instance` (verificado en el código de Moodle 3.11 y 4.5: `core_calendar_get_calendar_events` devuelve `instance`, `modulename` y `eventtype`; `due` para tareas, `open`/`close` para cuestionarios). Entregas muestra también los cuestionarios con alguna actividad en el calendario (fecha = cierre); **no se leen los intentos** (opción B del usuario: con varios intentos, un «hecho» automático engañaría), así que solo cuentan como hechos si el usuario los marca (esquema 8: `done_quizzes`, solo ids, aparte de `done_assignments`). En el calendario, una tarea entregada en Moodle o marcada, o un cuestionario marcado, sale en verde claro; una fecha de entrega o de cierre pasada sin eso, en rojo claro (`app.event_state`); leyenda en «Mostrar». Sin funciones nuevas en la lista blanca; el calendario hace una petición `mod_assign_get_submission_status` por tarea no marcada.
- **0.9.2** (2026-12-06): la 0.9.1 salió sin Linux, porque el paso nuevo de licencias tomó por bibliotecas de Ubuntu los enlaces simbólicos a las de Qt (`libQt6*`, ICU, shiboken6, que viven en `PySide6/` y `shiboken6/`). `add_system_licenses.py` ya los salta; comprobado en GitHub con una rama temporal: 82 paquetes de Ubuntu con su licencia.

- Se portan a Qt las PR de wilantr0 (abiertas sobre la 0.8.1 con Tkinter), con su crédito como coautor en cada commit.
- **Intel y Apple Silicon** (decidido por el usuario el 2026-12-06): la versión para Mac publica dos `.dmg`, `macos-arm64` y `macos-x86_64` (`macos-15-intel` en GitHub Actions). El Mac de pruebas del usuario es un Intel Core i5 con macOS Sequoia 15.8.3.
- **Botón principal gris en macOS** (decidido por el usuario el 2026-12-06): el estilo nativo de macOS no usa la paleta para pintar los botones, así que «Continuar» y los demás botones principales salen grises en lugar de azules. Se deja así: colorearlos con una hoja de estilo solo en macOS cambiaría su forma nativa.
- **Enlaces `.webloc` y cuarentena** (2026-12-06): en macOS los enlaces nuevos se guardan como `.webloc` (lista de propiedades XML con `URL`, mismas comprobaciones que el `.url`). Un enlace ya guardado como `.url` cuenta como sin cambios si su URL coincide en cualquiera de los dos formatos, así que no se duplica, y «Recuperar borrados» lo vuelve a escribir como `.url`. Cada descarga (y cada enlace) recibe el atributo `com.apple.quarantine` con el valor `0081;<hora en hexadecimal>;Aulari;`, sin UUID porque Aulari no escribe en la base de datos QuarantineEvents del sistema; se pone con `setxattr` del sistema mediante `ctypes`, porque `os.setxattr` solo existe en Linux. **Por probar en un Mac:** que el Finder avise al abrir un archivo descargado (Safari usa `0083`; si `0081` no basta, se cambia) y que los `.webloc` se abran en el navegador.
- **Idioma:** una app abierta desde el Finder o desde launchd no recibe `LANG`, así que en macOS el idioma se toma de Qt (`QLocale.system().uiLanguages()`, `qt/language.py`), también en la sincronización en segundo plano.
- **#10, sincronización automática:** agente de launchd del usuario (`~/Library/LaunchAgents/io.github.alar89.aulari.sync.plist`, `RunAtLoad` y `StartCalendarInterval` a las mismas horas fijas que en Linux, `launchctl bootstrap/bootout gui/<uid>`). Si la app se ejecuta desde la imagen de disco (`/Volumes/`) o desde App Translocation se rechaza con `AppLocationError` y un diálogo que pide moverla a Aplicaciones. La casilla ya no se oculta en macOS.
- **#9, inicio de sesión automático:** la `.app` declara `moodlemobile` en `CFBundleURLTypes`; nunca cambia la app por defecto del esquema y, si no es Aulari (o se ejecuta desde el código), el inicio de sesión sigue siendo manual. **Verificado en el código de Qt** (`qcocoaapplicationdelegate.mm`, rama dev): `moodlemobile://token=<base64>` no es un `QUrl` válido (el «host» lleva base64), así que Qt lo entrega **tal cual** en `QFileOpenEvent.file()`, no en `url()`; `qt/url_receiver.py` lo lee de ahí. La dirección solo se acepta con un intento en curso (su *passport*) y en la pantalla de inicio de sesión. **Por probar en un Mac** (el usuario tiene uno).
- **#11, ventana del `.dmg`:** `dmgbuild` (con `ds-store` y `mac-alias`, solo para compilar, aprobados por el usuario el 2026-12-06) coloca Aulari.app y el acceso a Aplicaciones sobre un fondo dibujado con la biblioteca estándar (`packaging/make_dmg_background.py`), recoloreado del verde azulado de la PR al azul `#1F3A8A` y el dorado `#C9A227` de la interfaz.

### Versión 0.9.0 (en preparación, 2026-12-06)

- Primera versión con la interfaz Qt (Fase 6.1–6.5, confirmadas por el usuario en Windows y en Ubuntu). La interfaz Tkinter se retiró antes de publicar (6.7, decidido por el usuario el 2026-12-06): `src/aulari/ui/` y `--tk` borrados, los cuatro módulos que usa Qt (`summary`, `messages`, `url_handler`, `login_handoff`) pasan a `src/aulari/`, y el ejecutable ya no lleva Tcl/Tk (carpeta de Windows: 73 MB, antes 82; arranque, retorno del navegador y modo en segundo plano comprobados).
- **Solo Windows y Linux** (decidido por el usuario el 2026-12-06): el trabajo `build-macos` de `release.yml` está desactivado (`if: false`) porque la interfaz Qt no se ha probado en un Mac (D14). Vuelve en la 0.10. Los tests siguen pasando en macOS en `ci.yml`. Los README remiten a la 0.8.1 para Mac.

### Fase 6.5: empaquetado con Qt (2026-12-05)

- **Paquete de Qt:** `PySide6-Essentials` (decidido por el usuario el 2026-12-05), no el `PySide6` completo, que añade Addons, Pdf y WebEngine. Aulari solo usa QtCore, QtGui, QtWidgets y QtSvg, todos en Essentials. Los 391 tests pasan con solo Essentials instalado. Desinstalar `PySide6` encima de Essentials borra archivos compartidos de la carpeta `PySide6`: hay que reinstalar Essentials con `--force-reinstall`.
- **Licencias:** las ruedas de Qt declaran `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`, pero solo traen el texto de la licencia comercial. `packaging/licenses/` guarda la nota de uso bajo LGPL-3.0 con los textos de LGPL-3.0 y GPL-3.0 (copiados de licencias ya instaladas en el equipo, con el MD5 de los textos oficiales), y `make_third_party_licenses.py` prefiere esa copia.
- **Tamaño de la carpeta en Windows:** 35 MB sin Qt; 116 MB con Qt tal cual; **82 MB** quitando `opengl32sw.dll` (20 MB, OpenGL por software que los widgets no usan), las traducciones de Qt salvo `qtbase_ca/es/en.qm` y `PySide6.QtNetwork` con sus complementos TLS y su copia de OpenSSL.
- **Traducciones de Qt:** sin `qtbase_<idioma>.qm`, los botones estándar de Qt salen en inglés («&Yes» en lugar de «&Sí»). `qt/run.py` carga la del idioma activo y la cambia con el idioma.
- **Arranque comprobado en Windows** (ejecutable de `pyinstaller`, carpeta de datos vacía): la interfaz Qt sigue abierta a los 15 s sin errores en el registro, `--login-callback` sin ventana esperando muestra el aviso con Qt, `--background` termina sin nada que hacer y `--tk` abre la interfaz Tkinter.
- **Linux:** el complemento X11 de Qt necesita bibliotecas del sistema que PyInstaller no garantiza (entre ellas `libxcb-cursor0`, obligatoria desde Qt 6.5). El `.deb` las declara en `Depends` y el trabajo de publicación las instala antes de la prueba con `xvfb`. Pendiente de la prueba del usuario en Ubuntu.

### Caronte (caronte.uab.cat, verificado el 2026-12-02)

- **Configuración pública** (`poc/public_config.py`, respuesta grabada fuera del repositorio): `wwwroot` `https://caronte.uab.cat` (HTTPS, sin año en la ruta), `enablewebservices` y `enablemobilewebservice` 1, `typeoflogin` 1, sin proveedores de identidad, `tool_mobile_disabledfeatures` vacío, `guestlogin` 1, `registerauth` `email` (permite crear cuentas). No devuelve `release`, `version` ni `tool_mobile_qrcodetype`, lo que encaja con Moodle 3.11 (en 3.11 `get_public_config` no los incluye; la PR #8 lo confirma por el enlace de ayuda).
- **Código de Moodle** (3.11 y 4.5): `launch.php` lanza `pluginnotenabledorconfigured` con `typeoflogin` 1 antes de `require_login()`, salvo que la sesión tenga `justloggedin` (y, en 4.5, OAuth2 activo). `login/token.php` no comprueba User-Agent ni `typeoflogin`; devuelve `token` y `privatetoken` (solo con HTTPS y si no es administrador).
- **Prueba del flujo de navegador después de iniciar sesión** (usuario, ventana privada, `poc/browser_login.py`): «El connector no està habilitat o configurat», con la sesión ya iniciada. Descartado.
- **Decisión:** D9, inicio de sesión con contraseña. Carpeta con el nombre del host (D6).
- **Primera sincronización real** (usuario, 2026-12-02): inicio de sesión con contraseña, «Programació 3» con 93 archivos nuevos y 0 errores, calendario con 24 eventos; después «Base de Dades», sin errores.
- **Funciones** (`poc/check_site.py`, usuario, 2026-12-02): `release` 3.11.5+ (Build 20220121). Las diez funciones de la lista blanca que usan token se ofrecen al estudiante y responden, salvo `gradereport_user_get_grade_items` en el primer curso probado: `nopermissiontoviewgrades` (el profesor no deja ver el informe de notas de ese curso; Aulari muestra el error en esa ventana y sigue). `gradereport_overview_get_course_grades` sí responde.
- **Tipos de módulo** en 3 asignaturas (292 módulos): `resource` 95, `page` 9, `url` 11 y `assign` 2 se descargan; no se descargan `label` 85 (texto de la página del curso), `forum` 5 (los avisos se leen aparte, RF16), `groupselect` 9 (elección de grupo, sin archivos) y **`vpl` 76** (Virtual Programming Lab: prácticas de programación con corrección automática). VPL es la actividad principal de Caronte; ver D10.
- **Dos sitios a la vez** (revisión del código, 2026-12-02): cada sitio tiene su usuario, selección y carpeta en `config.json`, su fila en el registro (`site_url`, `user_id`) y su entrada en el llavero (`caronte.uab.cat|<userid>` frente a `e-aules.uab.cat/2026-27|<userid>`), así que no se mezclan. «Sincronizar todos los cursos» los recorre uno a uno y en cada uno solo sincroniza las asignaturas marcadas (un sitio sin ninguna se salta). El calendario y `Novedades.txt` van en la carpeta de cada sitio, y los `UID` del calendario llevan el sitio, así que no chocan. Comparten el destino, el equipo propietario, el bloqueo, la subcarpeta del campus y el estilo de los espacios (globales). Limitaciones: la sincronización automática usa el ejecutable publicado, que no admite Caronte hasta la próxima versión; «Añadir curso…» con Caronte activo propone la misma dirección (sin año que restar) y la rechaza como repetida; sin la comprobación del año, una dirección mal escrita se acepta y falla al iniciar sesión.

### Linux (2026-12-02 y 2026-12-03, probado por el usuario en Ubuntu)

- **Qué se ha comprobado:** pruebas unitarias con `sys.platform` simulado (`tests/test_linux.py`: carpetas XDG, registro de `moodlemobile://`, temporizador de systemd, `LD_LIBRARY_PATH`), con `xdg-mime` y `systemctl` falsos; suite completa (306) y `ruff` en Windows. Los dos archivos de dependencias de Linux se compilan en Windows con `pip-compile`; `pip download --require-hashes --only-binary=:all:` para `manylinux` x86_64 y Python 3.14 encontró una rueda de cada paquete y comprobó todos los hashes (`cryptography` 51.0.0 pide glibc 2.34).
- **Sin WSL ni Linux en el equipo de desarrollo:** el primer trabajo `test-linux` del CI y el primer `build-linux` se verán al subir la rama. El trabajo de publicación comprueba que `secretstorage` y `jeepney` van dentro del ejecutable y que la app sigue abierta a los 20 segundos (una importación que falte la cerraría al momento).
- **Inicio de sesión automático:** `~/.local/share/applications/aulari-login.desktop` (`NoDisplay=true`, `MimeType=x-scheme-handler/moodlemobile;`, `Exec` con cada argumento entre comillas y `%u`) y `xdg-mime default`. Se guarda el programa anterior en `url_handler_backup.json` y se le devuelve al terminar; sin programa anterior, `mimeapps.list` sigue nombrando la entrada borrada, que el escritorio ignora. Una ruta del programa con `"`, `` ` ``, `$`, `\`, `%` o salto de línea no se escapa: se rechaza y queda el inicio manual.
- **Sincronización automática:** `~/.config/systemd/user/aulari-sync.service` (`Type=oneshot`, una hora como máximo) y `aulari-sync.timer` (`OnStartupSec=2min`, horas fijas del día con `OnCalendar`, `Persistent=true` para recuperar una hora perdida con el equipo apagado o en reposo, y hasta 15 minutos de retraso aleatorio para repartir las peticiones al servidor). Con temporizadores monótonos (`OnUnitActiveSec`) el tiempo en reposo no cuenta y un portátil casi no sincronizaría. `background.py` ya evita dos ejecuciones seguidas.
- **`LD_LIBRARY_PATH`:** el arranque de PyInstaller apunta a las bibliotecas incluidas; la app recupera el valor original (`LD_LIBRARY_PATH_ORIG`) para que el navegador, `xdg-mime` y `systemctl` usen las del sistema.
- **Probado por el usuario (2026-12-03,** Ubuntu en una máquina virtual de Hyper-V, código fuente de la rama, Google Chrome): el inicio de sesión automático fallaba con «No Apps Available». Causa: el diálogo «Abrir con» de GNOME, que usa el navegador, solo ofrece los programas listados en `mimeinfo.cache`, y `gio mime` decía «No registered applications» aunque `xdg-mime` ya tenía Aulari por defecto. Con `update-desktop-database ~/.local/share/applications` apareció Aulari, el inicio de sesión terminó solo y la lista de cursos se cargó. Ahora la app lo ejecuta al crear y al borrar la entrada (si falta, solo lo registra en el log). La primera vez GNOME Keyring pidió una contraseña para crear el llavero «Default»: la máquina entra sin contraseña (confirmado por el usuario), así que no hay llavero «login» que se abra al iniciar sesión. Con inicio de sesión con contraseña no se pide nada. Explicado en el README.
- **Arreglo comprobado por el usuario (2026-12-03):** con la rama actualizada, «Abrir navegador» terminó el inicio de sesión solo, sin ningún paso a mano.
- **Sincronización automática comprobada por el usuario (2026-12-03):** al activarla, `systemctl --user list-timers` muestra `aulari-sync.timer` con la siguiente ejecución a las 00:11 (medianoche más el retraso aleatorio); la primera ejecución fue inmediata y `aulari-sync.service` terminó con `status=0/SUCCESS` en 3 segundos.
- **Sincronización manual comprobada por el usuario (2026-12-03):** con carpeta de destino y asignaturas marcadas, funciona.
- **Reinicio comprobado por el usuario (2026-12-03):** con entrada sin contraseña, al abrir Aulari GNOME Keyring pide la contraseña del llavero y la sesión, la configuración y lo descargado se conservan.
- **Pendiente de probar con una persona:** inicio de sesión automático en Firefox (también el de Snap de Ubuntu); leer el token al volver a abrir la app con GNOME Keyring y con KWallet; el temporizador y el aviso (necesita `DISPLAY` o `WAYLAND_DISPLAY` en el entorno de systemd, que GNOME y KDE Plasma exportan); el aspecto de la ventana con Tk en X11 y Wayland (XWayland); abrir la carpeta de destino.
- **Bibliotecas del sistema en el paquete de Linux** (revisadas el 2026-12-06 en el `.tar.gz` de la 0.9.0): PyInstaller copia unas 90 bibliotecas de Ubuntu que piden Qt y Python (GLib, GTK 3 con Pango, Cairo y ATK por el tema `gtk3` de Qt, X11 y xcb, fontconfig, freetype, OpenSSL, SQLite, Kerberos, libstdc++...). Casi todas son MIT, BSD o LGPL, que basta con acompañar de su licencia (en una carpeta, así que se pueden sustituir). La excepción era **GNU Readline (GPL-3.0)**, que solo sirve para la consola interactiva de Python: el `.spec` excluye `readline` y la publicación comprueba que no está. Ninguna llevaba su licencia: desde la 0.10, `packaging/add_system_licenses.py` añade al `THIRD_PARTY_LICENSES` de la compilación de Linux el archivo `copyright` del paquete de Ubuntu de cada una (con `dpkg -S`), y la publicación falla si una no tiene paquete. **Pendiente de verificar** en la primera compilación de la 0.10. La licencia de Python sale de la carpeta de la biblioteca estándar, donde la instala la compilación de Linux.
- **Igual que en macOS:** los archivos descargados no se marcan (Linux no tiene un equivalente de Mark-of-the-Web) y los enlaces externos se guardan como `.url`.

## 11. Legal y distribución

- **Normativa TIC de la UAB** (https://uab.cat/doc/TR_normativa_TIC): cuentas personales e intransferibles (art. 46.4), no dejar el acceso desprotegido (art. 47.1.b), no saltarse restricciones (art. 47.1.d), material solo para matriculados (art. 38). Consecuencias: nunca modo multiusuario ni credenciales ajenas, el token no se exporta y nunca se falsea el User-Agent.
- **Derechos de autor:** precedente de CEDRO contra la UAB (2013) por material del Campus Virtual. El README y la primera ejecución avisan del uso personal; las capturas y los issues nunca muestran material ni nombres reales.
- **Licencia:** MIT, con `THIRD_PARTY_LICENSES` en el ejecutable. Desde la 0.7.0 la publicación de Windows lo genera con el Python que compila (el texto de Python cambia entre versiones) en lugar de compararlo con la copia del repositorio; esa comparación nunca llegó a funcionar porque PowerShell ocultaba el fallo del script. La licencia de Tcl/Tk se guarda en `packaging/licenses/tcl-tk.txt`, porque el Python 3.14.10 de GitHub no la trae. La `.app` sigue usando la copia del repositorio. Dependencias fijadas con hashes (`pip-compile --generate-hashes`) y Dependabot.
- **Ejecutable:** compilado en GitHub Actions (no en un PC personal), PyInstaller `--onedir`, SHA-256 y atestación de procedencia publicados. **Instalador de Windows** (decidido el 2026-12-02 en lugar de `--onefile`, que da más falsos positivos de antivirus y arranca más lento): Inno Setup (`packaging/aulari.iss`, preinstalado en los ordenadores de GitHub Actions) empaqueta `dist/Aulari` en `Aulari-Setup-<versión>.exe`; instalación por usuario sin administrador en `%LOCALAPPDATA%\Programs\Aulari`, menú Inicio, desinstalador (que borra la tarea de sincronización automática) y actualización instalando encima (`AppId` fijo). Se sigue publicando el `.zip`. Si la app pasa a ejecutarse desde otro sitio (del zip al instalado), o si falta la tarea de D7 con la opción activada (por ejemplo, tras desinstalar y reinstalar), la vuelve a crear al abrirse. Desinstalar no borra la configuración, el registro ni las sesiones del llavero. Firma gratuita: solicitar SignPath Foundation (la firma de Azure no acepta particulares de España). Comprobar `keyring.get_keyring()` dentro del ejecutable.
- **Donaciones:** consultar a un gestor antes de activarlas; no ofrecer nada a cambio.
- **Nombre:** ver D5.

## 12. Riesgos

| Riesgo | Plan |
|---|---|
| El flujo de navegador no está habilitado en e-aules | Consultar `typeoflogin` en la Fase 1; si no hay vía legítima, el proyecto se replantea |
| La URL de e-aules cambia cada curso | Guardar el sitio por curso académico; nuevo inicio de sesión al cambiar de curso |
| Proton Calendar duplica eventos al reimportar | **Comprobado (2026-11-06): no duplica** gracias a los UID estables. Pendiente: eventos modificados o borrados en Moodle |
| Cambios en Moodle rompen la app | Pruebas con respuestas grabadas; código abierto |
| Antivirus o SmartScreen bloquean el ejecutable | `--onedir`, compilación en CI, SignPath |
| Qt hace el ejecutable mucho más grande | Medido en la 6.5: la carpeta de Windows pasa de 35 a 82 MB con `PySide6-Essentials` y quitando lo que no se usa en el `.spec` (§10) |
| No hay Mac para probar (D14) | Pruebas automáticas en GitHub Actions y prueba manual de una persona con Mac antes de publicar |

## 13. Plan por fases

1. **Prueba de concepto de autenticación** (ver `CLAUDE.md` §7).
2. **Núcleo sin interfaz:** cliente, registro, saneado de nombres, descarga atómica, versiones.
3. **Calendario** según D3.
4. **Interfaz Tkinter.**
5. **Empaquetado y publicación.**
6. **Migración a Qt (D12, §15).** En la rama `migracion-qt`, por subfases; cada una se termina, la prueba el usuario y la confirma antes de la siguiente. La interfaz Tkinter sigue funcionando hasta que la de Qt la cubra entera.
    1. **Esqueleto:** `QApplication`, ventana principal con barra lateral y páginas vacías, tema (Sistema / Claro / Oscuro) y paleta azul y dorado (§15.3). El núcleo no cambia.
    2. **Inicio de sesión en dos pasos con tutorial** (§15.4), reutilizando el flujo actual (`login_handoff`, `url_handler`) en Windows y Linux, y la contraseña de D9.
    3. **Páginas conectadas al núcleo:** Asignaturas (con D13), Novedades, Entregas, Notas, Avisos, Calendario y Ajustes (§15.5).
    4. **Diálogos:** primera conexión (D13), resumen de la sincronización, confirmación del cierre de sesión (RF2), sincronización en curso con cancelación.
    5. **Empaquetado en los tres sistemas:** `.spec`, instalador de Windows, `.dmg`, `.deb` y `.tar.gz`; `THIRD_PARTY_LICENSES` con Qt; comprobar tamaño y arranque.
    6. **macOS (D14):** investigación y, si se decide, implementación con las pruebas descritas.

    Las subfases 1 a 5 se hacen y se prueban en **Windows y Linux**. En macOS, mientras tanto, solo se exige que la compilación y los tests de GitHub Actions sigan en verde.
    7. **Retirar Tkinter** cuando el usuario confirme que la versión Qt lo cubre todo. **Hecho el 2026-12-06**, antes de la 0.9.0; queda la 6.6 (macOS) para la 0.10.

## 14. Fuera de alcance v1

El HTML de las páginas (sí sus archivos incrustados) y vídeos, varios equipos sincronizando a la vez, servicio web con credenciales ajenas, clasificación con IA, ejecución en Raspberry Pi.

## 15. Interfaz nueva con Qt (D12): especificación

Diseño de referencia: lienzo de diseño del usuario en claude.ai (no se enlaza aquí porque el repositorio es público; el usuario pasa el enlace si hace falta). Este apartado es la fuente para implementar: si el lienzo y este texto difieren, manda este texto y se avisa al usuario.

### 15.1 Principios

- **Aspecto nativo:** Qt dibuja con el estilo del sistema (`windows11` en Windows, `macos` en macOS, Breeze en KDE; en GNOME, Fusion). No se imita un sistema en otro. Solo se fijan la paleta (§15.3), la estructura y los textos.
- **Una ventana**, con barra lateral y páginas. Nada de ventanas sueltas salvo diálogos.
- **El núcleo no cambia:** la interfaz llama a las mismas funciones que la de Tkinter. La red va en un hilo de trabajo y la interfaz solo se actualiza desde el hilo principal mediante señales.
- **Textos en `strings/*.json`** (castellano, catalán e inglés), como ahora. Los textos de este apartado son los de castellano.
- **Accesible:** todos los botones solo con icono llevan nombre accesible; el orden de tabulación sigue el visual; los colores cumplen contraste 4,5:1 en texto.

### 15.2 Estructura de la ventana

- **Barra lateral** (unos 236 px): logo y «Aulari»; **selector de campus** («e-aules · Curso 2026-27», cambia entre los sitios de RF19 y Caronte); secciones **Asignaturas, Novedades, Entregas, Notas, Avisos, Calendario**; abajo **Ajustes** y la cuenta («Mi cuenta», campus, botón «Cerrar sesión»).
- **Contadores:** «Nuevo» en dorado junto a Novedades si hay archivos nuevos; número de pendientes junto a Entregas y de no leídos junto a Avisos.
- **Sección seleccionada:** la marca el estilo del sistema (barrita de acento en Windows, icono en acento en macOS, fila rellena en KDE).
- **Cabecera de cada página:** título, subtítulo con el resumen (por ejemplo, «Curso 2026-27 · 4 de 11 seleccionadas») y acciones de la página a la derecha.
- **Barra de estado:** última sincronización o progreso de la sincronización en curso, y estado de la sincronización automática.

### 15.3 Paleta y tema

- **Tema:** selector «Sistema / Claro / Oscuro» en Ajustes (nuevo). «Sistema» sigue el modo del sistema y cambia en caliente.
- **Paleta azul y dorado:**

| Uso | Claro | Oscuro |
|---|---|---|
| Acento (botón principal, casillas marcadas, selección) | `#1F3A8A`, texto `#FFFFFF` | `#8AB4F8`, texto `#0B1A33` |
| Dorado (solo «Nuevo» y «Vence pronto») | `#C9A227`, texto `#3A2C00` | `#E2C25A`, texto `#3A2C00` |
| Peligro (solo «Cerrar sesión» al confirmar) | `#B42318`, texto `#FFFFFF` | `#F97066`, texto `#2B0A07` |
| Logo | `#1F3A8A` | `#8AB4F8` |

- **Reglas:** el dorado nunca se usa para acciones; un solo botón principal por pantalla; el resto, botones normales del sistema. Los fondos, bordes y textos secundarios son los del estilo nativo.

### 15.4 Inicio de sesión en dos pasos

1. **Paso 1, dirección del campus:** campo «Dirección del campus» (cualquier Moodle), sugerencias rápidas «e-aules (UAB) · <curso>» y «Caronte (Escola d'Enginyeria)», botón «Continuar» y enlace «¿Dónde encuentro la dirección?».
2. **Detección:** al continuar, `tool_mobile_get_public_config` decide el método (D1 navegador; D9 usuario y contraseña si `typeoflogin` es 1). Si el sitio no permite ninguno, mensaje claro (RF1). No hay código específico por campus: las sugerencias solo rellenan el campo.
3. **Paso 2:** arriba, el campus detectado (nombre del sitio y dirección) con «Cambiar»; debajo, «Iniciar sesión en el navegador» (con «¿No funciona? Pega la dirección a mano») o los campos de usuario y contraseña con la nota de que la contraseña no se guarda.
4. **Tutorial** (diálogo desde el enlace del paso 1), tres pasos: abrir el campus e iniciar sesión; copiar la dirección de la barra del navegador, hasta el curso académico si lo incluye (`e-aules.uab.cat/2026-27`) o solo el principio si no (`caronte.uab.cat`), con una barra de direcciones dibujada que resalta la parte a copiar; pegarla y continuar. **Sin capturas reales** del campus (datos personales y marca de la UAB).
5. Pie de la pantalla: «Funciona con Moodle™. No es una herramienta oficial de la UAB.»

### 15.5 Páginas

| Página | Contenido | Acciones |
|---|---|---|
| Asignaturas | Lista con casilla (sincronizar o no), nombre, código, abreviatura de la carpeta (D4) y botón para abrirla; grupo «Otros espacios» al final (D13); columna derecha con próximas entregas (RF15), carpeta de destino (RF13) y sincronización automática (D7) | «Sincronizar todos los cursos», «Sincronizar» (principal); durante la sincronización, «Cancelar» y la asignatura en curso resaltada |
| Novedades | Archivos nuevos y versiones nuevas agrupados por día (Hoy, Ayer, Esta semana), con asignatura, sección, hora y botón de carpeta | Filtro «Todo / Archivos nuevos / Versiones nuevas», «Abrir Novedades.txt» (RF14), «Marcar todo como visto» |
| Entregas | Tabla: tarea, asignatura, fecha límite, estado («Vence en N días» en dorado, «Pendiente», «Entregada»), nota (RF17) | Filtro «Pendientes / Todas» |
| Notas | Por asignatura seleccionada: nota actual, elementos calificados con barra de progreso (RF18) | Abrir el detalle de una asignatura |
| Avisos | Títulos con punto de no leído, asignatura y fecha; nunca el texto (RF16) | «Abrir en el campus», filtro «Todos / Sin leer» |
| Calendario | Vista de mes con entregas, cuestionarios y eventos del profesor | Mes anterior / siguiente, «Hoy», filtros por tipo, «Exportar calendario» (.ics, D3) |
| Ajustes | Campus y cursos (sitios con su estado y «Cerrar sesión» o «Volver a entrar», «Añadir campus o curso…»); carpetas y nombres (destino, carpeta del curso RF20, subcarpeta del campus, espacios en los nombres RF21); sincronización (D7, avisar de versiones nuevas); cursos («Asignaturas y otros espacios…» D13, «Recuperar archivos borrados…» RF8); apariencia e idioma; «Acerca de» | — |

### 15.6 Diálogos

- **Primera conexión (D13):** «Organiza tus cursos», propuesta automática curso a curso con «Asignatura / Otro espacio», recuento, «Decidir más tarde» y «Continuar».
- **Resumen de la sincronización:** archivos nuevos, versiones nuevas y errores; lista de lo nuevo; «Abrir carpeta», «Ver novedades», «Cerrar».
- **Cerrar sesión (RF2):** «¿Cerrar sesión en <campus>?»; avisa de que se detiene también la sincronización automática de ese campus, de que los archivos no se borran y de que en e-aules el acceso sigue siendo válido en el servidor hasta que caduque; «Cancelar» (por defecto) y «Cerrar sesión» (color de peligro).

### 15.7 Por sistema

- **Windows y Linux:** inicio de sesión automático con `moodlemobile://` como ahora; sincronización automática con el Programador de tareas o systemd.
- **macOS:** hasta que se resuelva D14, inicio de sesión manual y **sin** la opción de sincronización automática (oculta, no desactivada).
- Las capturas que se hagan para el README o para revisar el diseño no muestran nombres, notas ni material reales.
