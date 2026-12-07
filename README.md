# Colombina

Colombina es un script en Python (`viewer_extractor.py`) que recorre, página a página, libros digitales de visores web que solo permiten leerlos en pantalla, hace una captura de cada página y la transcribe a Markdown con Claude. Al final une todas las páginas en un único archivo `.md` por libro (y, si quieres, por capítulo), listo para abrirlo con Google Docs, que importa Markdown conservando títulos, negritas, listas y tablas.

Funciona con cualquier visor cuyas páginas tengan una URL propia con el número de página. Toda la configuración de la plataforma (direcciones del visor, enlace de acceso, cuenta) está en un archivo `.env`, fuera del código.

## Sobre el nombre

En este README, **Colombina es una editorial ficticia**: sus visores (`visor.colombina.example`, `cuenta.colombina.example`) y sus libros (`fundamentos-de-hardware`, `redes-locales`) son ejemplos inventados para explicar la configuración. El proyecto no está vinculado a ninguna editorial ni plataforma en concreto.

El nombre es un guiño a la **Biblioteca Colombina** de Sevilla, que tiene una historia que parece escrita para un proyecto como este. A principios del siglo XVI, Hernando Colón (1488-1539), hijo de Cristóbal Colón, se propuso reunir una biblioteca universal con todos los libros que pudiera encontrar, dentro y fuera de la cristiandad. Llegó a juntar más de 15.000 volúmenes, de los que hoy se conserva aproximadamente una cuarta parte en la Catedral de Sevilla.

Para no perderse entre tantos libros, Hernando montó un auténtico sistema de gestión del conocimiento. Una de sus piezas era el *Libro de los Epítomes*: un equipo de lectores resumía cada obra para que nadie tuviera que leerla entera para saber qué contenía. Es casi lo que hace este script, quinientos años antes. Ese manuscrito, de unas 2.000 páginas, se dio por perdido durante siglos, hasta que en 2019 apareció en la Colección Arnamagnæana de la Universidad de Copenhague.

Si te pica la curiosidad:

- [Institución Colombina](https://icolombina.es/): web oficial de la biblioteca, en la Catedral de Sevilla.
- [The Book of Books](https://bookofbooks.ku.dk/): proyecto de la Universidad de Copenhague que estudia el *Libro de los Epítomes* recuperado (en inglés).
- [500-year-old book details massive library curated by Christopher Columbus's son](https://amp.cbc.ca/radio/asithappens/as-it-happens-thursday-edition-1.5093895/500-year-old-book-details-massive-library-curated-by-christopher-columbus-s-son-1.5093897): entrevista de la CBC sobre el hallazgo del manuscrito (en inglés).
- [Hernando Colón en la Universidad de Cambridge](https://www.english.cam.ac.uk/research/hernandocolon): proyecto de investigación sobre la biblioteca de Hernando y sus catálogos (en inglés).
- *The Catalogue of Shipwrecked Books*, de Edward Wilson-Lee: biografía divulgativa de Hernando Colón y su biblioteca.

> **Aviso de uso.** Úsalo solo con libros a los que tengas acceso legítimo y para tu uso personal o docente, y respeta las condiciones de uso de cada plataforma. No compartas ni publiques las capturas ni las transcripciones: el `.gitignore` ya excluye la carpeta `books/`.

## Estado de las pruebas

> **Advertencia:** no todos los modos de funcionamiento se han probado en uso real. Úsalo con cautela, empieza siempre por unas pocas páginas y revisa el resultado antes de procesar libros enteros.

| Funcionalidad | Estado |
| --- | --- |
| Inicio de sesión manual con `--login` y un enlace de activación | ✅ Probado en uso real |
| Capturas y transcripción con Claude Code (modelo `sonnet`) de libros completos con `--start` y `--end` | ✅ Probado en uso real, con varios libros |
| Inicio de sesión automático con usuario y contraseña (`-u`) | ✅ Probado en uso real |
| Configuración con `.env` y plantillas de URL, y sesión recuperada de `session.json` | ✅ Probado en uso real |
| Archivo por capítulo (`--chapter`) | 🧪 Probado solo con un visor simulado |
| Varios libros en una misma ejecución | 🧪 Probado solo con un visor simulado |
| Transcripción con la API (`--engine api`) | ⚠️ Sin probar con la API real |
| Modelos distintos de `sonnet` (por ejemplo, `-m haiku`) | ⚠️ Sin probar en uso real |
| Exportación a Word (`--docx`) | ⚠️ Sin probar |
| Captura de un elemento concreto (`--selector`) | ⚠️ Sin probar con un visor real |
| Linux | ⚠️ Sin probar de principio a fin (el uso real ha sido en Windows) |

Las pruebas en uso real se han hecho en Windows. Si pruebas alguno de los modos pendientes, cuéntame cómo ha ido.

## Cómo funciona

### La URL de cada página

Colombina no pulsa los botones del visor: va directamente a la URL de cada página. Para construirla usa una **plantilla** con tres partes:

```
https://visor.colombina.example/viewer/fundamentos-de-hardware/62
└───────────── URL base ──────────────┘└─── id del libro ────┘ └┘ página
```

En el `.env` se escribe con dos huecos, `{book_id}` y `{page}`:

```
BOOK_URL_TEMPLATE=https://visor.colombina.example/viewer/{book_id}/{page}
```

- **URL base del visor:** la parte fija de la dirección.
- **Identificador del libro (`{book_id}`):** distingue cada libro, normalmente un *slug* legible. Es el que se indica con `-b` y el que da nombre a la carpeta de resultados.
- **Número de página (`{page}`):** el script lo va aumentando de uno en uno.

La plantilla admite otros formatos de URL, como `https://visor.colombina.example/libro?id={book_id}&p={page}`. De ella sale también cómo reconocer el identificador en una URL pegada con `-b` y cómo detectar el final del libro (cuando el visor redirige a otra página, o cuando una captura sale idéntica a la anterior).

### Qué hace cada ejecución

1. **Sesión.** Recupera la sesión guardada en `session.json` o, si se le indica, inicia sesión (`--login` o `-u`).
2. **Capturas.** Recorre las páginas del rango indicado en un navegador oculto y guarda una imagen por página. Las que ya existen se saltan.
3. **Transcripción.** Pasa a Markdown cada captura que aún no tenga su `.md`, con el modo elegido (`--engine`).
4. **Unión.** Genera el libro completo y, si se pide, el archivo del capítulo (`--chapter`) y los `.docx` (`--docx`).

Como cada paso se salta lo que ya está hecho, el mismo comando sirve para empezar, para continuar tras una interrupción o un límite de uso, y para regenerar los archivos finales.

### Resultado

Todo se guarda en una carpeta llamada `books` en la misma ubicación en la que ejecutes el script, con una subcarpeta por libro:

```
books/
└── fundamentos-de-hardware/
    ├── screenshots/                       # una imagen por página (p0001.png, p0002.png...)
    ├── markdown/                          # la transcripción de cada página (p0001.md, p0002.md...)
    ├── fundamentos-de-hardware.md         # el libro completo
    └── fundamentos-de-hardware-tema-3.md  # (opcional, con --chapter) solo las páginas de un tema
```

El archivo del libro reúne todas las páginas transcritas en orden, así que si lo procesas por temas o rangos de páginas, cada ejecución lo va completando. Si una página ha salido mal, basta con borrar su captura o su `.md` y ejecutar de nuevo.

## Requisitos e Instalación

El script funciona igual en Windows y en Linux. En cada paso se indican los comandos de los dos sistemas: PowerShell para Windows y bash para Linux.

### Resumen de requisitos

| Requisito | Para qué | Obligatorio |
| --- | --- | --- |
| Python 3.12 | Ejecutar el script | Sí |
| Google Chrome | Abrir el visor y hacer las capturas | Sí |
| Dependencias de `requirements.txt` | Playwright, lectura del `.env` y la librería de la API de Claude | Sí |
| Archivo `.env` configurado | Saber a qué visor conectarse | Sí |
| Claude Code con la sesión iniciada | Transcribir con tu plan de Claude (modo `claude-code`, el predeterminado) | Uno de los dos |
| Clave de la API de Claude | Transcribir con la API (modo `api`) | Uno de los dos |
| pandoc | Generar también un `.docx` (opción `--docx`) | No |

### 1. Python 3.12

**Windows.** Instálalo desde [python.org](https://www.python.org/downloads/) marcando la casilla *Add python.exe to PATH*, o desde PowerShell:
```powershell
winget install Python.Python.3.12
```

**Linux.** Suele venir instalado. En Debian/Ubuntu, instala también los módulos de entornos virtuales y pip:
```bash
sudo apt install python3 python3-venv python3-pip
```

Comprueba la versión en una terminal nueva con `python --version` (Windows) o `python3 --version` (Linux). En Linux, usa `python3` donde este README pone `python` si tu distribución no tiene el alias.

### 2. Google Chrome

El script usa tu Google Chrome, no los navegadores de Playwright, por lo que no hace falta ejecutar `playwright install`. **Chromium no sirve: tiene que ser Google Chrome.**

**Windows.** Si no lo tienes, instálalo desde [google.com/chrome](https://www.google.com/chrome/) o con:
```powershell
winget install Google.Chrome
```

**Linux.** Descarga el paquete desde [google.com/chrome](https://www.google.com/chrome/) o, una vez instaladas las dependencias del paso 3, usa el instalador de Playwright (pide permisos de administrador):
```bash
python -m playwright install chrome
```

### 3. Entorno virtual y dependencias

Puedes instalar las dependencias directamente en tu instalación de Python, pero se recomienda aislar el proyecto en un entorno virtual. Desde la carpeta del proyecto:

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Si PowerShell no te deja activar el entorno y te remite a la página de directivas de ejecución (`about_Execution_Policies`), permite los scripts locales para tu usuario una sola vez y vuelve a intentarlo:
```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```
También puedes activarlo desde CMD con `venv\Scripts\activate.bat`, o no activarlo y llamar directamente a `.\venv\Scripts\python.exe`.

**Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
```

Recuerda activar el entorno cada vez que abras una terminal nueva para usar el script.

En este README, pip y Playwright se llaman siempre como `python -m pip` y `python -m playwright`, y no con los comandos `pip` o `playwright` a secas. Así funcionan aunque Windows bloquee los ejecutables que crea el entorno virtual (ver [Solución de problemas](#solución-de-problemas)).

### 4. Configura el `.env`

Copia la plantilla de configuración y edítala con los datos de tu visor (ver [Configuración](#configuración-env)).

Windows (PowerShell):
```powershell
Copy-Item .env.example .env
```

Linux:
```bash
cp .env.example .env
```

### 5. Transcripción: elige un modo

El script puede transcribir de dos formas, que se eligen con `--engine`. **Solo necesitas configurar el modo que vayas a usar.**

- **`claude-code` (por defecto):** usa [Claude Code](https://code.claude.com) con la sesión de tu plan de Claude (Pro, Max...), sin coste adicional. Gasta de los mismos límites de uso que el chat de Claude, que se renuevan cada cinco horas y cada semana. Un libro largo puede no salir en una sola tanda, pero no pasa nada: cuando se alcanza el límite, el script se detiene y, al volver a lanzarlo, continúa donde lo dejó.
- **`api`:** usa la API de Claude con una clave propia. Es más rápido y no tiene esos límites, pero se factura aparte según el uso (la API no está incluida en las suscripciones Pro).

#### Modo `claude-code`

**a) Instala Claude Code.**

Windows (PowerShell):
```powershell
irm https://claude.ai/install.ps1 | iex
```

Linux:
```bash
curl -fsSL https://claude.ai/install.sh | bash
```

**b) Comprueba que el comando `claude` está en el PATH.** Abre **una terminal nueva** (las que ya estaban abiertas no ven los cambios) y ejecuta:
```bash
claude --version
```

Si no lo reconoce, el instalador no ha añadido su carpeta (`.local/bin`, dentro de tu carpeta de usuario) al PATH. Añádela de forma permanente y abre otra terminal nueva:

Windows (PowerShell):
```powershell
[Environment]::SetEnvironmentVariable("Path", [Environment]::GetEnvironmentVariable("Path", "User") + ";$env:USERPROFILE\.local\bin", "User")
```

Linux (o `~/.zshrc` si usas zsh):
```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
```

Aunque no esté en el PATH, el script busca Claude Code en esa carpeta. Si lo tienes en otra ubicación, indica la ruta con `--claude-path`.

**c) Inicia sesión una vez.** Ejecuta `claude`, inicia sesión con tu cuenta de Claude y sal con `/exit`. A partir de ahí, el script usará esa sesión.

Si tienes definida la variable `ANTHROPIC_API_KEY`, no pasa nada: en este modo el script no se la pasa a Claude Code, para que use siempre tu plan.

#### Modo `api`

**a) Crea una clave** en la [Consola de Claude](https://platform.claude.com). Necesita saldo en *Billing*; los planes Max, Ultra y Team incluyen créditos mensuales.

**b) Guárdala en la variable de entorno `ANTHROPIC_API_KEY`.**

Windows (PowerShell), para la terminal actual:
```powershell
$env:ANTHROPIC_API_KEY = "tu_clave"
```
O de forma permanente (después abre una terminal nueva):
```powershell
setx ANTHROPIC_API_KEY "tu_clave"
```

Linux, para la terminal actual:
```bash
export ANTHROPIC_API_KEY="tu_clave"
```
O de forma permanente (o en `~/.zshrc` si usas zsh; después abre una terminal nueva):
```bash
echo 'export ANTHROPIC_API_KEY="tu_clave"' >> ~/.bashrc
```

**c) Al ejecutar, indica el modo** con `--engine api`:
```bash
python viewer_extractor.py -b fundamentos-de-hardware --engine api
```

También puedes ponerla en tu `.env` (`ANTHROPIC_API_KEY=tu_clave`), que está excluido de git. No la guardes en el código ni en ningún archivo que se suba al repositorio: cualquiera que la tenga puede gastar tu saldo.

### 6. pandoc (opcional)

Solo si quieres generar también un `.docx` con `--docx`.

Windows:
```powershell
winget install JohnMacFarlane.Pandoc
```

Linux (Debian/Ubuntu):
```bash
sudo apt install pandoc
```

### Comprobación rápida

Con el entorno virtual activado, todo esto debería responder sin errores:
```bash
python --version          # 3.12.x  (python3 en Linux)
python -m pip show playwright   # Version: 1.62.0
claude --version          # solo modo claude-code
```

## Configuración (`.env`)

El archivo `.env` contiene todo lo que depende de la plataforma y de ti. Se crea copiando `.env.example` (paso 4 de la instalación), está excluido de git y **no debe compartirse**: puede contener tu enlace de acceso personal y tu email.

| Variable | Obligatoria | Para qué sirve |
| --- | --- | --- |
| `BOOK_URL_TEMPLATE` | Sí (salvo que solo uses `-u`) | Plantilla de URL de las páginas del visor principal, con `{book_id}` y `{page}`. Se usa por defecto y con `--login`. |
| `LOGIN_URL` | No | URL por la que accedes normalmente al visor, por ejemplo un enlace de activación personal. `--login` sin argumentos abre esta URL. |
| `ACCOUNT_BOOK_URL_TEMPLATE` | Solo con `-u` | Plantilla de URL del visor al que se llega iniciando sesión con usuario y contraseña. Puede ser distinta de la principal. |
| `ACCOUNT_USER` | No | Email de la cuenta, para usar `-u` sin escribirlo. |
| `LOGIN_PATH_MARKERS` | No | Fragmentos de ruta (separados por comas) que identifican las páginas de inicio de sesión o activación del visor. Sirven para saber cuándo se ha completado el inicio de sesión. Por defecto: `login,signin,activate`. |
| `LOGIN_VIEWPORT_HEIGHT` | No | Alto en píxeles de la ventana de inicio de sesión con `--login`. Bájalo si en tu pantalla no cabe el formulario de acceso. Por defecto: `800`. |
| `CLAUDE_CODE_MODEL` | No | Modelo por defecto en el modo `claude-code`. Claude Code usa alias: `sonnet`, `haiku`, `opus`. Por defecto: `sonnet`. |
| `API_MODEL` | No | Modelo por defecto en el modo `api`, con su nombre completo. Por defecto: `claude-sonnet-5-5`. |
| `ANTHROPIC_API_KEY` | Solo con `--engine api` | Clave de la API de Claude. |

Ejemplo:

```ini
BOOK_URL_TEMPLATE=https://visor.colombina.example/viewer/{book_id}/{page}
LOGIN_URL=https://visor.colombina.example/activar/<tu-codigo>
ACCOUNT_BOOK_URL_TEMPLATE=https://cuenta.colombina.example/viewer/{book_id}/{page}
ACCOUNT_USER=tu_email@ejemplo.com
LOGIN_PATH_MARKERS=login,signin,activar
LOGIN_VIEWPORT_HEIGHT=800
CLAUDE_CODE_MODEL=sonnet
API_MODEL=claude-sonnet-5-5
```

Las direcciones `*.colombina.example` son las de la editorial ficticia del ejemplo: el dominio `.example` está reservado para documentación y no apunta a ningún sitio real. Sustitúyelas por las de tu visor.

Las opcionales que no definas toman el valor por defecto indicado en la tabla. Las variables de entorno definidas en el sistema tienen prioridad sobre el `.env`, y algunas se pueden cambiar en cada ejecución: la plantilla con `--url-template` y el modelo con `-m`.

Los nombres de los modelos cambian con el tiempo. Si alguno deja de estar disponible, basta con actualizar `CLAUDE_CODE_MODEL` o `API_MODEL` en el `.env`, sin tocar el código.

El resto de ajustes (tiempos de espera internos, nombres de carpetas y archivos de trabajo) están fijos en el código a propósito: son márgenes de seguridad o afectan a la compatibilidad con lo ya descargado, y no hace falta cambiarlos.

## Uso y Ejecución

### Resumen de modos

| Aspecto | Opciones | Cómo se elige |
| --- | --- | --- |
| Acceso a los libros | Inicio de sesión manual en el navegador (cualquier método, también Google o enlaces de activación) · Usuario y contraseña automáticos | `--login` la primera vez · `-u` |
| Transcripción | Claude Code con tu plan · API de Claude · Ninguna (solo capturas) | `--engine claude-code` (por defecto) · `--engine api` · `--no-transcription` |
| Resultado | Libro completo · Capítulo o tema · Versión Word | Siempre · `--chapter "Nombre"` · `--docx` |

### 1. Iniciar sesión

El script usa un perfil de Chrome propio (carpeta `browser_profile`), distinto de tu Chrome habitual, y guarda la sesión en `session.json` para las siguientes ejecuciones. Las sesiones de los dos visores (principal y de cuenta) se guardan juntas, sin pisarse.

#### Inicio de sesión manual (`--login`)

Sirve para cualquier método de acceso: enlace de activación, Google, formulario... La primera vez, ejecuta:

```bash
python viewer_extractor.py --login
```

Se abre el navegador en `LOGIN_URL` (o en la URL que indiques: `--login "https://..."`; si no hay ninguna, en el visor principal). La ventana es más baja de lo normal (`LOGIN_VIEWPORT_HEIGHT`, 800 px por defecto) para que el formulario de acceso quepa en pantalla. Inicia sesión como lo haces siempre, **sin cerrar la ventana**. No hace falta pulsar nada en la terminal: en cuanto vuelves al visor con la sesión iniciada, el script lo detecta, guarda la sesión y continúa (si no has indicado ningún libro, cierra el navegador). Si en 10 minutos no se completa el inicio de sesión, se detiene.

Puedes combinarlo con `-b` para iniciar sesión y capturar en la misma ejecución. Si la sesión caduca, el script lo avisa: basta con repetir el `--login`.

Si el script no detecta que has terminado de iniciar sesión, revisa `LOGIN_PATH_MARKERS`: debe incluir algún fragmento de la ruta de las páginas de acceso o activación de tu visor.

#### Usuario y contraseña (`-u`)

Si tu cuenta tiene usuario y contraseña, el script puede iniciar sesión solo, sin abrir ninguna ventana. Usa el visor de `ACCOUNT_BOOK_URL_TEMPLATE`: abre el libro, y como no hay sesión, el visor lo lleva al formulario de acceso, donde rellena el email y la contraseña.

```bash
python viewer_extractor.py -u tu_email@ejemplo.com -b redes-locales
```

Si tienes `ACCOUNT_USER` en el `.env`, basta con `-u` sin email. Por motivos de seguridad, se recomienda no escribir la contraseña en el comando: si no la indicas con `-p`, el script te la pide de forma oculta por terminal, y solo cuando hace falta (si la sesión guardada sigue siendo válida, no la pide). Si el inicio de sesión falla, se detiene al cabo de un minuto; añade `--ui` para ver qué ocurre en el navegador. `-u` y `--login` no se pueden usar a la vez.

### 2. Primera prueba: solo capturas

Antes de procesar un libro entero, conviene capturar unas pocas páginas y revisarlas en `books/<id-del-libro>/screenshots/`. Tiene que verse una sola página, entera y legible:

```bash
python viewer_extractor.py -b fundamentos-de-hardware --start 91 --end 95 --no-transcription
```

Si están bien, lanza el mismo comando sin `--no-transcription`: no se repiten las capturas, solo se transcriben.

### 3. Ejemplos de uso

**Libro completo** (hasta detectar el final):
```bash
python viewer_extractor.py -b fundamentos-de-hardware
```

**Un tema, con su propio archivo** (se guarda como `fundamentos-de-hardware-tema-3.md` junto al libro completo). Usa `--start` y `--end` con los números de página que aparecen en la URL del visor:
```bash
python viewer_extractor.py -b fundamentos-de-hardware --start 91 --end 150 --chapter "Tema 3"
```

**Varios libros seguidos**, pasando identificadores o URLs del visor:
```bash
python viewer_extractor.py -b fundamentos-de-hardware https://visor.colombina.example/viewer/redes-locales/129
```

**Cuenta con usuario y contraseña, transcribiendo con la API y generando también el Word:**
```bash
python viewer_extractor.py -u -b redes-locales --engine api --docx
```

**Gastar menos cupo de tu plan** con un modelo más ligero (conviene revisar que mantiene bien el formato). Si te convence, ponlo como predeterminado con `CLAUDE_CODE_MODEL=haiku` en el `.env`:
```bash
python viewer_extractor.py -b fundamentos-de-hardware --start 91 --end 150 -m haiku
```

**Guardar un registro de logs:**
```bash
python viewer_extractor.py -b fundamentos-de-hardware > historial_extraccion.log
```

**Continuar tras una interrupción o un límite de uso** (modo `claude-code`): el script se detiene con un aviso; vuelve a lanzar exactamente el mismo comando cuando se renueve el límite.

**Rehacer páginas que han salido mal:** borra su captura (`screenshots/pNNNN.png`) o su transcripción (`markdown/pNNNN.md`) y vuelve a lanzar el comando. Para rehacer todo un rango, usa `--redo` con `--start` y `--end`.

### Ventana, resolución y vista de una o dos páginas

El navegador que abre el script no depende del tamaño de tu pantalla: la ventana (el *viewport*) tiene exactamente el tamaño indicado con `--width` y `--height`, también en modo oculto. Por defecto es vertical (1100 × 1500), lo que hace que muchos visores muestren una sola página en lugar de la vista a doble página. `--scale` multiplica la resolución de la captura sin cambiar lo que se ve (1.5 da capturas de 1650 × 2250 píxeles).

Si la captura incluye menús o barras del visor, indica con `--selector` el elemento que contiene la página y solo se capturará ese elemento.

### Opciones Disponibles

**Libros y páginas**

| Argumento | Corto | Descripción |
| --- | --- | --- |
| `--book` | `-b` | **(Obligatorio, salvo con `--login`)** Identificador del libro o URL del visor. Admite varios separados por espacios. |
| `--start` |  | (Opcional) Primera página a capturar. Por defecto es `1`. |
| `--end` |  | (Opcional) Última página a capturar. Si no se indica, sigue hasta detectar el final del libro. |

**Inicio de sesión y visor**

| Argumento | Corto | Descripción |
| --- | --- | --- |
| `--login` |  | (Opcional) Abre el navegador para iniciar sesión a mano y guarda la sesión en `session.json`. Abre la URL indicada o, si no se indica, `LOGIN_URL`. Se puede combinar con `-b`. |
| `--user` | `-u` | (Opcional) Inicia sesión automáticamente con usuario y contraseña en el visor de `ACCOUNT_BOOK_URL_TEMPLATE`. Admite el email; si no se indica, usa `ACCOUNT_USER`. No se puede combinar con `--login`. |
| `--password` | `-p` | (Opcional) Contraseña de la cuenta. Si no se incluye, el script la pedirá de forma segura (oculta) por terminal cuando haga falta. |
| `--url-template` |  | (Opcional) Plantilla de URL de las páginas, con `{book_id}` y `{page}`. Sustituye a la del `.env`. |

**Capturas**

| Argumento | Corto | Descripción |
| --- | --- | --- |
| `--selector` | `-s` | (Opcional) Selector CSS del elemento de la página. Si no se indica, se captura la ventana entera. |
| `--width` |  | (Opcional) Ancho de la ventana en píxeles. Por defecto es `1100`. |
| `--height` |  | (Opcional) Alto de la ventana en píxeles. Por defecto es `1500`. |
| `--scale` |  | (Opcional) Factor de resolución de las capturas. Por defecto es `1.5`. |
| `--wait` | `-w` | (Opcional) Segundos de espera tras cargar cada página, para que el visor la pinte. Por defecto es `2.5`. |

**Transcripción**

| Argumento | Corto | Descripción |
| --- | --- | --- |
| `--engine` |  | (Opcional) Cómo transcribir: `claude-code` (tu plan de Claude, por defecto) o `api` (clave de la API). |
| `--model` | `-m` | (Opcional) Modelo de Claude para esta ejecución. Por defecto, `CLAUDE_CODE_MODEL` o `API_MODEL` del `.env` según el modo (`sonnet` y `claude-sonnet-5-5` si no están definidos). Con `haiku` / `claude-haiku-5-5` cada página gasta menos. |
| `--claude-path` |  | (Opcional) Ruta al ejecutable de Claude Code, si no está en el PATH ni en `~/.local/bin`. |
| `--no-transcription` |  | (Opcional) Solo hace las capturas, sin transcribir ni unir. |

**Resultado**

| Argumento | Corto | Descripción |
| --- | --- | --- |
| `--chapter` | `-c` | (Opcional) Nombre de un capítulo o tema. Además del libro completo, genera un archivo solo con las páginas de `--start` a `--end`. |
| `--docx` |  | (Opcional) Genera también un `.docx` de cada archivo con [pandoc](https://pandoc.org), si está instalado (ver el paso 6 de la instalación). |
| `--output` | `-o` | (Opcional) Carpeta de salida. Por defecto es `./books`. |

**Control y depuración**

| Argumento | Corto | Descripción |
| --- | --- | --- |
| `--redo` |  | (Opcional) Vuelve a hacer las capturas y transcripciones que ya existen (en el rango indicado). |
| `--ui` |  | (Opcional) Muestra el navegador mientras hace las capturas. Útil para depurar. |

### Llevar el resultado a Google Docs

Sube el archivo `.md` del libro o del capítulo a Google Drive y ábrelo con Google Docs, o abre un documento nuevo y usa *Archivo > Abrir* para importarlo. Otra opción es generar el `.docx` con `--docx` y subir ese archivo.

## Solución de problemas

| Problema | Solución |
| --- | --- |
| "falta la plantilla de URL de los libros" | No hay `.env` o le falta `BOOK_URL_TEMPLATE` (o `ACCOUNT_BOOK_URL_TEMPLATE` si usas `-u`). Revisa el paso 4 de la instalación. |
| "La URL no coincide con ninguna plantilla" | La URL pegada con `-b` es de un visor que no está en el `.env`. Usa el identificador del libro o revisa las plantillas. |
| "Una directiva de Control de aplicaciones bloqueó este archivo" al ejecutar `pip` | Windows (Control inteligente de aplicaciones o una directiva del equipo) bloquea `pip.exe` del entorno virtual. Usa `python -m pip install -r requirements.txt`, que funciona igual sin ejecutar ese archivo. |
| PowerShell no deja activar el entorno virtual | Ejecuta `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned` una vez (paso 3 de la instalación). |
| "No se encuentra Claude Code" | Abre una terminal nueva; si sigue, añade `.local/bin` al PATH (paso 5 de la instalación) o usa `--claude-path`. |
| "No hay sesión iniciada en el visor" | Repite `--login`, o usa `-u` si tu cuenta tiene usuario y contraseña. |
| `--login` no termina aunque ya veo los libros | Añade a `LOGIN_PATH_MARKERS` solo los fragmentos de las páginas de acceso; si incluye algo que también aparece en las páginas del visor, nunca dará el inicio de sesión por terminado. Al revés, si continúa antes de tiempo, añade el fragmento de la página de acceso de tu visor. |
| No consigo ver el formulario de acceso entero con `--login` | Baja `LOGIN_VIEWPORT_HEIGHT` en el `.env` (por ejemplo, a `650`), o desplázate dentro de la página. |
| La transcripción falla porque el modelo no existe | Actualiza `CLAUDE_CODE_MODEL` o `API_MODEL` en el `.env` con un modelo vigente. |
| Falla el inicio de sesión con `-u` | Revisa el email y la contraseña, y repite con `--ui` para ver en qué pantalla se queda. |
| Las capturas salen a doble página, cortadas o con menús del visor | Ajusta `--width` y `--height`, o indica el elemento de la página con `--selector`. |
| Las capturas salen en blanco o a medio cargar | Aumenta la espera, por ejemplo `--wait 5`, y rehaz esas páginas. |
| "Se ha alcanzado el límite de uso" | Vuelve a lanzar el mismo comando cuando se renueve el límite de tu plan; continúa donde lo dejó. |
| Una página transcrita tiene errores de formato | Borra su `.md` de `markdown/` y vuelve a lanzar el comando para que se transcriba de nuevo. |

## Sugerencias y contribuciones

El script ha ido creciendo a base de ir resolviendo problemas sobre la marcha, así que seguro que tiene margen de mejora. Siéntete libre de compartirme sugerencias, ya sea por correo, abriendo una *issue* o mediante PR, y serán evaluadas a la mayor brevedad posible.

## Autoría y Licencia

**Autor:** Luis Mesa

**Contacto:** [luismesalas@gmail.com](mailto:luismesalas@gmail.com), [LinkedIn](https://www.linkedin.com/in/mesa)

[![Licencia CC BY-NC-SA 4.0](https://img.shields.io/badge/License-CC%20BY--NC--SA%204.0-lightgrey.svg)](https://creativecommons.org/licenses/by-nc-sa/4.0/)

Este proyecto se distribuye bajo una licencia [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.es). Tienes más información en el fichero [LICENSE.txt](LICENSE.txt)
