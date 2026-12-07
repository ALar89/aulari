# CLAUDE.md — Aulari

App de escritorio en Python que descarga el material de un Moodle (por defecto, el Campus Virtual de la UAB, "e-aules"), lo ordena en carpetas y exporta el calendario.

**Antes de implementar cualquier funcionalidad, leer la sección correspondiente de `docs/design.md`** (requisitos, modelo de datos, ADR, riesgos). Este archivo solo contiene las reglas de trabajo.

## 1. Estado

- **Fase 1 terminada** (confirmada por el usuario el 2026-11-06). Resultados en `docs/design.md` §10; scripts en `poc/`.
- **Fase 2 terminada** (confirmada por el usuario el 2026-11-06): núcleo sin interfaz en `src/aulari/`, verificado con una sincronización real de una asignatura (`poc/sync_one_course.py`).
- **Fase 3 terminada** (confirmada por el usuario el 2026-11-06): `calendar_export.py`, verificado con Proton Calendar (sin duplicados al reimportar).
- **Fase 4 terminada** (confirmada por el usuario el 2026-11-06): interfaz Tkinter en `src/aulari/ui/` (`python -m aulari`), login automático con `moodlemobile://`, sincronización con calendario, alias, «Recuperar borrados».
- **Fase 5 cerrada** (confirmada por el usuario el 2026-11-07): nombre «Aulari» (D5), ampliación RF13–RF19, README en inglés y castellano, licencia MIT, dependencias con hashes, ejecutable PyInstaller verificado, CI en verde y flujo de versiones en GitHub Actions. Repositorio: https://github.com/ALar89/aulari.
- **Versión 0.9.6** (publicada el 2026-12-07; la 0.9.5 salió con la raya también en macOS y Linux): barra lateral con el recuadro redondeado en todos los sistemas; Windows 11 conserva sus filas con la raya de acento. Se probó la raya también en macOS y Linux, pero el usuario prefirió la selección azul suave, que se mantiene allí.
- **Versión 0.9.4** (publicada el 2026-12-06): prácticas VPL en Entregas y en los colores del calendario, solo marcadas a mano (esquema 9, `docs/design.md` §10).
- **Probada en un Mac** por el usuario (Intel, 2026-12-06) con la 0.9.3, junto con Windows y Linux: todo funciona; los README ya no avisan de que el Mac está sin probar.
- **Versión 0.9.3** (publicada el 2026-12-06): botones de elegir que no se vuelven azules en el Mac, icono del `.deb` en `hicolor`, cuestionarios en Entregas (solo marcados a mano, esquema 8) y colores verde/rojo en el calendario (`docs/design.md` §10).
- **Versión 0.9.2** (la 0.9.1 salió sin Linux por un fallo del paso de licencias, ya arreglado). **Versión 0.9.1** (decidido por el usuario el 2026-12-06): la rama `macos-0.10` se une a `main` y se publica como 0.9.1, con macOS (Apple Silicon e Intel) **antes de la prueba manual en un Mac**; el README lo avisa. Si algo falla en el Mac, se arregla en una versión siguiente.
- **Versiones publicadas:** v0.9.0 (Qt, Windows y Linux) y v0.8.1 (última con Tkinter, también para Mac). Ya hechos: sincronización automática en Windows y Linux (D7) e idiomas catalán e inglés. Pendiente aparte: el usuario envía la solicitud de firma a SignPath (README ya preparados, `docs/design.md` §10).
- **Siguiente paso: Fase 6, migración de la interfaz a Qt (D12, aceptada el 2026-12-03)**, en la rama `migracion-qt`, por subfases: plan en `docs/design.md` §13 y especificación en §15. Reglas de trabajo en la sección 9 de este archivo.
  - **Subfase 6.1 (esqueleto) terminada** (confirmada por el usuario el 2026-12-03, probada en Windows y en Ubuntu con GNOME, donde Qt usa el estilo Fusion). En Windows, Aulari pone el color de la barra de título tras cada cambio de tema, porque Qt 6.12.1 no la vuelve a oscurecer. 
  - **Subfase 6.2 (inicio de sesión en dos pasos) terminada** (confirmada por el usuario el 2026-12-03: inicia sesión en Windows y en Ubuntu). `qt/login/`: paso 1 (dirección, sugerencias, tutorial), paso 2 (navegador con `moodlemobile://` o contraseña de D9), con el diseño del lienzo del usuario. Decidido por el usuario: icono y logo en azul (`#1F3A8A`); en el paso 2 solo la dirección, sin el nombre del sitio; «la cuenta de tu campus» en lugar de «UAB». **Subfase 6.3** (páginas conectadas al núcleo) partida en tres (decidido el 2026-12-03): **6.3a terminada** (confirmada por el usuario el 2026-12-05 en Windows y en Ubuntu; en Linux la barra de título la dibuja el escritorio y sigue su estilo, no el tema de Aulari) (barra lateral con selector de campus, `session.py` con la cola del worker, páginas Asignaturas, Entregas, Notas y Ajustes sin tocar el núcleo; la barra de progreso de Notas, de momento no); **6.3b terminada** (confirmada por el usuario el 2026-12-05) (añadidos de solo lectura al núcleo: código de asignatura sacado del nombre, Novedades desde el registro con «Marcar todo como visto», Avisos pedidos a Moodle al abrir la página con marca de leído local —solo los ids, esquema 5—, tipo de evento y «Exportar calendario» que regenera el `calendari.ics` del curso; páginas Novedades, Avisos y Calendario. Después, a petición del usuario: calendario como en el lienzo y siempre desde el lunes; Avisos se marcan como leídos sin abrirlos; Entregas se marcan como hechas solo en Aulari —esquema 6, solo ids, nada va a Moodle—; en Novedades, archivos sueltos se marcan como vistos o no vistos —esquema 7—); **6.3c terminada** (confirmada por el usuario el 2026-12-06 en Windows y en Ubuntu) (D13: el núcleo propone «Otros espacios» por palabras clave del nombre —lista aceptada por el usuario, sin mirar la categoría— y la elección del usuario se guarda por sitio en `classified_courses` y `other_spaces`; en Asignaturas van al final bajo «Otros espacios», con menú contextual para moverlos, y en Ajustes, «Asignaturas y otros espacios…» abre `qt/organize_dialog.py`, que la 6.4 reutiliza tras la primera conexión). **6.4 terminada** (confirmada el 2026-12-06) (`qt/dialogs.py`: resumen de la sincronización con lo nuevo, «Abrir carpeta» y «Ver novedades»; «Cerrar sesión» con «Cancelar» por defecto y botón de peligro; «Organiza tus cursos» la primera vez que llegan los cursos de un campus —«Decidir más tarde» guarda la propuesta, que se cambia en Ajustes—; al arrancar, aviso de uso personal RF12, tarea de sincronización automática D7 y versión nueva; `qt/notice.py` con el aviso de la sincronización en segundo plano, que `__main__` usará en la 6.5 al pasar Qt a ser la interfaz por defecto). **6.5 terminada** (confirmada el 2026-12-06) (`PySide6-Essentials` en `requirements.in`, decidido por el usuario el 2026-12-05; Qt es la interfaz por defecto; el aviso de segundo plano y el del retorno del navegador ya usan Qt; `aulari.spec` incluye Qt y quita lo que no se usa (82 MB en Windows); licencias LGPL de Qt en `packaging/licenses/`; dependencias de Qt en el `.deb`; resultados en `docs/design.md` §10). Después, a petición del usuario (2026-12-06): en el calendario, panel del día elegido con cada actividad completa y «Abrir en el campus»; calendario de varios campus a la vez (ajuste `calendar_sites`, el activo siempre se muestra; «Exportar» sigue siendo del campus activo); «eines de suport» como frase de «Otros espacios»; en Notas, botón «Ver detalle» en cada fila y «Abrir en el campus» en el detalle. Paquete `src/aulari/qt/` (`python -m aulari`; antes de la 6.5, con `--qt`): ventana con barra lateral y páginas vacías, tema Sistema / Claro / Oscuro (ajuste `theme`) y paleta azul y dorado. Desde la 6.5, `PySide6-Essentials` va en `requirements.in` y en el ejecutable. **6.7 (retirar Tkinter) hecha el 2026-12-06** a petición del usuario, antes de la 0.9.0: borrados `src/aulari/ui/`, `--tk` y sus tests; `summary.py`, `messages.py`, `url_handler.py` y `login_handoff.py` pasan a `src/aulari/`; sin Tcl/Tk en el ejecutable (73 MB en Windows), en `THIRD_PARTY_LICENSES` ni en CI. **De la Fase 6 solo queda la 6.6 (macOS, D14), para la 0.10.** **6.6 empezada el 2026-12-06** en la rama `macos-0.10`, portando a Qt las PR de wilantr0 (con su crédito como coautor): #10 (sincronización automática con un agente de launchd, `AppLocationError` si la app no está en Aplicaciones) y #9 (inicio de sesión automático: `CFBundleURLTypes`, la dirección llega en `QFileOpenEvent.file()`, `qt/url_receiver.py`) y #11 (ventana del `.dmg` con `dmgbuild`, fondo recoloreado en azul y dorado) hechas, más enlaces `.webloc` y atributo de cuarentena en las descargas (2026-12-06),, sin probar aún en un Mac. El usuario tiene un Mac para probarla. Los README se actualizan al preparar la 0.10.
- **macOS (D14, investigación aceptada el 2026-12-03):** sin inicio de sesión ni sincronización automáticos. Arreglo inmediato: ocultar la casilla de sincronización automática en macOS. Pruebas: automáticas en GitHub Actions y manuales en un portátil Mac que el usuario cree tener (modelo por confirmar). **Las subfases 6.1–6.5 avanzan en Windows y Linux**; en macOS solo se exige que CI siga en verde.
- **Caronte** (sección 8, terminada). Pasos 1 a 7 hechos el 2026-12-02: **D9 decidida** (inicio de sesión con contraseña) y resultados en `docs/design.md` §10. **D10** decidida el mismo día: un `.url` a cada actividad VPL.
- **Versión para Linux (D11, aceptada el 2026-12-03):** probada por el usuario en Ubuntu (máquina virtual de Hyper-V) y publicada desde la 0.8.0 (`docs/design.md` §10).
- Hay **decisiones pendientes** en `docs/design.md` §1. Claude no las toma por su cuenta: las plantea al usuario.
- No empezar una fase hasta que la anterior funcione y el usuario lo confirme.

## 2. Reglas de trabajo con el usuario

- Responder **en el idioma del usuario** (catalán o castellano), de forma concisa.
- **Verificar antes de cambiar.** Al depurar: reproducir, aislar y confirmar la causa antes de proponer un arreglo.
- No dar por hecho que el usuario ha hecho un paso que no ha confirmado.
- Si hay una alternativa mejor, decirlo brevemente y argumentado.
- Cambio grande (más de un archivo o más de ~50 líneas): explicar el plan y esperar confirmación.
- Si algo no funciona como dice el diseño: **parar, informar con lo verificado y esperar**. No probar alternativas por cuenta propia.
- No hacer commit ni push sin que el usuario lo pida.

## 3. Estilo de código (obligatorio)

Programación estructurada clásica, código didáctico:

- **Un único `return`, como última sentencia.** Las funciones sin valor (incluidos los slots de Qt) no llevan `return`.
- **Prohibidos `break`, `continue` y `for...else`.** `for` solo para recorrer todos los elementos; si puede haber salida anticipada, `while` con índice y variable booleana de control en la condición.
- **Excepciones:** `raise` está permitido para errores reales y no cuenta como salida extra. Cada función documenta en su docstring qué lanza (`Raises:`). Nunca `return` dentro de `try`, `except` o `finally`: asignar `result` y devolverlo después. Capturar excepciones concretas, nunca `except:` genérico. Nunca usarlas como control de flujo normal.
- **`with` obligatorio** para archivos, SQLite y respuestas HTTP.
- **Comprensiones:** solo con un `for` y como máximo un `if` simple. Prohibidas las anidadas o con `if/else`. Prohibidos `yield` y lambdas encadenadas salvo aprobación del usuario.
- **Recursión** permitida (árbol de carpetas), con caso base explícito.
- Variables inicializadas al principio de la función, con nombres descriptivos. Anotaciones de tipo en las firmas.
- Funciones pequeñas: una tarea, con docstring.
- Código, comentarios y docstrings **en inglés**. README en inglés (`README.md`) y en castellano (`README.es.md`), con el mismo contenido. Rutas con `pathlib`.
- Qt: la red va en un hilo de trabajo (`QThread` o `threading.Thread`) y la interfaz solo se toca desde el hilo principal mediante señales. Las mismas reglas de estilo valen para los métodos de Qt (un único `return`, sin `break`).
- El núcleo nunca importa `tkinter` ni `PySide6`.

```python
def find_course_by_id(courses: list[dict], course_id: int) -> dict | None:
    """Return the course with the given id, or None if it is not found."""
    result = None
    found = False
    index = 0
    while index < len(courses) and not found:
        if courses[index]["id"] == course_id:
            result = courses[index]
            found = True
        index = index + 1
    return result


def read_config(path: Path) -> dict:
    """Return the parsed config, or an empty dict if the file is missing.

    Raises: json.JSONDecodeError if the file is corrupt.
    """
    result = {}
    try:
        with path.open(encoding="utf-8") as config_file:
            result = json.load(config_file)
    except FileNotFoundError:
        logger.info("Config file not found, using defaults")
    return result
```

## 4. Seguridad (obligatorio)

- **El usuario nunca pega en el chat su token, la URL del QR ni la URL de inicio de sesión. Claude nunca los pide.** Los scripts los leen en local con `getpass.getpass()`.
- El token se guarda **solo con `keyring`**, también en la PoC (servicio `aulari`, usuario `<host><ruta>|<userid>`, ver D6). Nunca en texto plano, configuración, logs, tracebacks ni `print`. Para comprobarlo, mostrar solo `len(token)`.
- **Filtro de logging obligatorio** que censura `token=`, `wstoken=`, `privatetoken`, `userprivateaccesskey` y las rutas `/tokenpluginfile.php/<clave>/`. Los mensajes de excepción pasan por él. `urllib3` en nivel WARNING. Una prueba unitaria lo verifica.
- Las llamadas a la API envían `wstoken` en el cuerpo POST.
- **Nunca falsear el User-Agent** ni saltarse restricciones del servidor. User-Agent honesto: `Aulari/<versión> (+<URL de GitHub>)`.
- El cliente solo llama a una **lista blanca de funciones de lectura** escrita en el código. Fuera de ella solo hay dos peticiones, las dos para iniciar sesión: la configuración pública (sin token) y `login/token.php` para los sitios con `typeoflogin` 1 (D9: solo HTTPS, sin seguir redirecciones, la contraseña nunca se guarda ni se registra).
- **Claude no ejecuta nada contra un campus real.** Escribe el script y lo ejecuta el usuario, salvo que este lo pida explícitamente en ese mensaje.
- Las respuestas reales grabadas van **fuera del repositorio**, en `%LOCALAPPDATA%\aulari\recordings\`. Claude no lee ese directorio sin permiso. En `tests/fixtures/` solo van versiones anonimizadas.
- Todo nombre que venga de Moodle pasa por `sanitize_filename()` y toda ruta final se comprueba con `resolve()` para que quede dentro del destino (reglas en `docs/design.md` §5).
- La app **nunca abre ni ejecuta** lo que descarga.
- Trato al servidor: descargas secuenciales, timeouts y espera creciente ante 429/503.

## 5. Entorno y comandos (Windows, PowerShell)

- Python 3.14. Entorno: `py -3.14 -m venv .venv`, `.venv\Scripts\Activate.ps1`, `pip install -r requirements-dev.txt` y `pip install -e .` (paquete editable: `aulari` se importa sin tocar `sys.path`).
- Dependencias declaradas en `requirements.in` y `requirements-dev.in`, y fijadas con hashes en `requirements.txt` y `requirements-dev.txt` (`pip-compile --generate-hashes --strip-extras --allow-unsafe`). Aprobadas: `requests`, `keyring`, `tzdata` (zonas horarias en Windows), `ruff`, `pyinstaller` y `pip-tools` (solo para compilar, aprobados el 2026-11-07), `macholib` (solo para compilar en macOS, la pide PyInstaller; aprobado el 2026-11-10), Inno Setup (solo para crear el instalador de Windows en GitHub Actions, donde ya viene instalado; aprobado el 2026-12-02), `secretstorage` con `jeepney`, `cryptography`, `cffi` y `pycparser` (solo en Linux, el llavero Secret Service de `keyring`; en `requirements-linux.txt` y `requirements-dev-linux.txt`; aprobados el 2026-12-02), `dmgbuild` con `ds-store` y `mac-alias` (solo para crear el `.dmg` en macOS, PR #11; aprobados el 2026-12-06), `setuptools` solo como backend de compilación (fijado en `pyproject.toml`) y **`PySide6`** para la interfaz Qt (aprobado el 2026-12-03, D12; se usa solo `PySide6-Essentials`, con `shiboken6`, decidido el 2026-12-05; licencia LGPL-3.0, sus licencias van a `THIRD_PARTY_LICENSES`; se recompilan los `requirements*.txt` con hashes). **Cualquier otra se pide antes de instalarla.**
- Tests: `python -m unittest discover -s tests -v`, antes de cada commit.
- Formato y lint: `ruff format` y `ruff check`. En `pyproject.toml` se desactivan las reglas que contradicen el estilo: `RET501`–`RET505`, `SIM110`, `SIM111`, `PLR1714` y `C4`.
- Comandos de PowerShell: rutas con `\`, `Remove-Item` en lugar de `rm -rf`.
- Git: `main` estable y una rama por fase (`fase-1-poc`). Commits pequeños, en inglés e imperativo. `git status` antes de cada commit.

## 6. Repositorio


```
aulari/
├── CLAUDE.md
├── .gitattributes
├── README.md
├── LICENSE
├── THIRD_PARTY_LICENSES
├── pyproject.toml
├── requirements.txt / requirements-dev.txt
├── .gitignore
├── docs/design.md
├── poc/                    # proof of concept code only, no outputs
├── src/aulari/
│   ├── auth.py             # login flow, token in keyring
│   ├── moodle_client.py    # whitelisted Moodle web service calls
│   ├── sync.py             # orchestrates a sync run
│   ├── organizer.py        # folders, sanitized names, versions
│   ├── registry.py         # SQLite: what was downloaded
│   ├── calendar_export.py  # calendar
│   ├── config.py           # user settings (JSON, no secrets)
│   ├── log_filter.py       # secret redaction
│   ├── paths.py            # app data and log folders
│   ├── tasks.py            # errors of worker-thread tasks
│   ├── summary.py          # texts of sync results, tables and notices
│   ├── messages.py         # error messages for the user
│   ├── url_handler.py      # moodlemobile:// handler (Windows, Linux)
│   ├── login_handoff.py    # hands the login URL to the open window
│   ├── strings/*.json      # UI texts (ca, es, en)
│   └── qt/                 # Qt interface (D12): window, theme, worker, pages, dialogs
└── tests/
    ├── fixtures/           # anonymized API responses only
    └── test_*.py
```

El `.gitignore` ya existe: ampliarlo **antes** de crear cualquier archivo nuevo que no deba subirse. El `.spec` de PyInstaller sí se sube.


## 7. Fase 1: prueba de concepto de autenticación

Objetivo: saber cómo se obtiene un token legítimamente en e-aules. Script de consola en `poc/`.

1. Llamar a `tool_mobile_get_public_config` (no requiere sesión) y anotar `typeoflogin`, `qrcodetype`, `launchurl`, versión del sitio y si es HTTPS.
2. Según el resultado, plantear al usuario el método (decisión D1 en `docs/design.md`). **No falsear el User-Agent para el QR.**
3. Con el token obtenido: `core_webservice_get_site_info`, `core_enrol_get_users_courses` y `core_course_get_contents` de un curso. Comprobar si la URL de e-aules cambia por curso académico.
4. Comprobar si el sitio permite la exportación nativa del calendario (`core_calendar_get_calendar_export_token`), para la decisión D3.
5. Grabar las respuestas en `%LOCALAPPDATA%\aulari\recordings\`.
6. Escribir en `docs/design.md` §10 lo verificado y lo descartado.

## 8. Investigación: Caronte (D9 y D10, decididas)

**Contexto.** `https://caronte.uab.cat` es una plataforma de la Escola d'Enginyeria de la UAB. Es un **Moodle**: el perfil muestra el QR de la app móvil. Se entra con un **formulario propio de usuario y contraseña** (no parece el inicio de sesión centralizado de la UAB) y permite crear cuentas nuevas. Objetivo: decidir si Aulari puede admitirlo como **segundo sitio**, cumpliendo todas las reglas de la sección 4.

**Pasos.** Uno cada vez; después de cada uno, informar al usuario con lo verificado y esperar.

1. **Configuración pública.** El usuario ejecuta `py -3.14 poc\public_config.py https://caronte.uab.cat` y pega el resumen. Analizar `typeoflogin`, `qrcodetype`, `launchurl`, `release`/`version`, `httpswwwroot` y `tool_mobile_disabledfeatures`.
2. **Si `typeoflogin` es 2 o 3 (navegador):** el usuario prueba el inicio de sesión actual de Aulari con la URL de Caronte. Comprobar que `wwwroot` coincide con la URL usada, porque la firma `md5(wwwroot + passport)` depende de ella.
3. **Si `typeoflogin` es 1 (dentro de la app):** el flujo `launch.php` probablemente falla. **No escribir código.** Plantear al usuario la decisión D9: un segundo modo de inicio de sesión con `login/token.php` (`service=moodle_mobile_app`, usuario y contraseña por POST), con estas condiciones:
    - Verificar antes en el código fuente de Moodle (`login/token.php`, versión del sitio) que no comprueba el User-Agent ni exige nada que haya que falsear.
    - La contraseña se pide en un campo oculto, vive solo en memoria durante esa petición y **nunca** se guarda, se registra en logs ni se muestra.
    - Añadir `password=` al filtro de logging, con prueba unitaria.
    - Exponer al usuario los pros y los contras (Aulari ve la contraseña frente a un flujo de navegador que no la ve) y esperar su decisión.
4. **Si la única vía exige falsear el User-Agent o saltarse una restricción del servidor:** descartar Caronte y documentarlo. La normativa TIC de la UAB (`docs/design.md` §11) se aplica igual.
5. **Con un token válido** (scripts de `poc/`, ejecutados por el usuario):
    - `core_webservice_get_site_info`: comprobar que las funciones de la lista blanca están disponibles.
    - Listar cursos y contenidos de uno.
    - Anotar los tipos de módulo (`modname`) que Aulari no admite, en especial los propios de entregas o de corrección automática. **No añadir soporte** para ninguno sin decisión del usuario.
    - Grabar las respuestas en `%LOCALAPPDATA%\aulari\recordings\caronte\`.
6. **Dos sitios a la vez.** Revisar si la configuración, el registro SQLite, la clave del keyring (D6) y la interfaz ya admiten más de un sitio en paralelo (e-aules y Caronte). Si no, describir qué cambiaría y plantearlo; no implementarlo.
7. **Documentar.** Subsección «Caronte» en `docs/design.md` §10 con lo verificado y lo descartado, y fila D9 en §1 con la opción recomendada.

## 9. Fase 6: migración a Qt (D12)

**Objetivo.** Sustituir la interfaz Tkinter por una de Qt (PySide6) con la estructura, la paleta y los textos de `docs/design.md` §15, sin cambiar el núcleo.

**Reglas.**

- Rama `migracion-qt`. Una subfase cada vez (§13, Fase 6); al acabar cada una: tests en verde, `ruff`, resumen de lo hecho y esperar a que el usuario la pruebe y la confirme.
- **Antes de la primera subfase:** plantear al usuario el plan de archivos (qué módulos nuevos en `src/aulari/`, cómo convive con la interfaz Tkinter durante la migración, cómo se elige cuál arranca) y esperar confirmación.
- La interfaz Tkinter siguió funcionando hasta la subfase 7, que la retiró (2026-12-06).
- Si algo de §15 no encaja con lo que el núcleo ofrece (por ejemplo, datos que la API no da), **parar y preguntar**; no inventar datos ni pantallas.
- Los textos nuevos van a `strings/*.json` en los tres idiomas.
- **macOS (D14):** primero investigar y documentar en `docs/design.md` §10; implementar solo cuando el usuario lo decida. Nada se anuncia como probado en macOS sin la prueba manual de una persona con Mac.
- Al terminar cada subfase, actualizar la sección 1 de este archivo y, si cambia algo visible, los dos README.
