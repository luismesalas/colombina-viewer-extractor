import argparse
import base64
import getpass
import hashlib
import json
import logging
import os
import random
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from urllib.parse import urlparse

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

# Platform settings (viewer URLs, access link, account email) live in a .env file next to this script
ENV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")

# Defaults for the optional settings that can be overridden in the .env
DEFAULT_LOGIN_PATH_MARKERS = "login,signin,activate"
DEFAULT_LOGIN_VIEWPORT_HEIGHT = 800
DEFAULT_CLAUDE_CODE_MODEL = "sonnet"
DEFAULT_API_MODEL = "claude-sonnet-5-5"

# Internal settings
PROFILE_DIR = "./browser_profile"
SESSION_FILE = "./session.json"
LOGIN_TIMEOUT_S = 600
CREDENTIALS_LOGIN_TIMEOUT_S = 60
LOGIN_POLL_S = 2
SCREENSHOTS_DIR = "screenshots"
MARKDOWN_DIR = "markdown"
BLANK_PAGE_MARK = "[PÁGINA EN BLANCO]"
CLAUDE_CODE_TIMEOUT_S = 300


class UsageLimitReached(Exception):
    pass


# The prompt stays in Spanish because the books (and the expected output) are in Spanish
TRANSCRIPTION_PROMPT = f"""Transcribe a Markdown el texto de la página del libro de texto que aparece en esta imagen.

Reglas:
- Transcribe el texto completo y literal. No resumas, no corrijas y no añadas nada.
- Ignora los elementos de la interfaz del visor (menús, botones, barra de zoom) y los trozos
  cortados de otras páginas que asomen por los bordes.
- Usa #, ## y ### para los títulos, según su jerarquía visual (capítulo, apartado, subapartado).
- Conserva negritas (**texto**), cursivas (*texto*) y listas numeradas o con viñetas.
- Los recuadros destacados (TOMA NOTA, EJEMPLO, ACTIVIDADES, RECUERDA...) van como cita:
  una primera línea "> **TÍTULO DEL RECUADRO**" y el contenido del recuadro citado debajo.
- Las tablas, como tablas Markdown.
- Comandos, código o salidas de terminal, en bloques de código con ```.
- Omite los encabezados y pies de página que se repiten (título del capítulo o del libro)
  y los números de página.
- Para imágenes, diagramas o fotos escribe una línea: > [Figura X.Y: descripción breve]
  y, si la figura tiene pie, transcríbelo a continuación en cursiva.
- Si una frase queda cortada al final de la página, déjala cortada tal cual.
- Si la página está en blanco o no tiene texto, responde solo: {BLANK_PAGE_MARK}

Responde únicamente con el Markdown, sin explicaciones y sin ``` alrededor."""


def configure_logger():
    logger = logging.getLogger("Colombina")
    logger.setLevel(logging.INFO)

    log_format = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', datefmt='%Y-%m-%d %H:%M:%S')

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(log_format)
    logger.addHandler(console_handler)

    return logger


def generate_slug(text):
    text = unicodedata.normalize('NFKD', text).encode('ASCII', 'ignore').decode('utf-8')
    text = re.sub(r'[^\w\s-]', '', text).strip().lower()
    return re.sub(r'[-\s]+', '-', text)


# ------------------------------------------------------------------ book URLs
# A book page URL is built from a template with two placeholders: the viewer's base URL, then the
# resource id of the book ({book_id}, usually a slug) and the page number ({page}), e.g.
#   https://visor.colombina.example/viewer/{book_id}/{page}

def validate_template(template):
    return template.count("{book_id}") == 1 and template.count("{page}") == 1


def template_regex(template):
    # Turns the template into a regular expression that captures the book id and the page number
    parts = re.split(r"(\{book_id\}|\{page\})", template)
    pattern = "".join(
        r"(?P<book_id>[^/?#&]+)" if part == "{book_id}" else
        r"(?P<page>\d+)" if part == "{page}" else
        re.escape(part)
        for part in parts
    )
    return re.compile(pattern)


def book_id_regex(template):
    # Only the part of the template up to the book id, to recognise URLs pasted without a page number
    prefix = template.split("{book_id}")[0]
    return re.compile(re.escape(prefix) + r"(?P<book_id>[^/?#&]+)")


def extract_book_id(book, templates):
    # Accepts either the book id or a viewer URL (with or without page number) from any configured viewer
    if not re.match(r"https?://", book):
        return book.strip("/")
    for template in templates:
        match = book_id_regex(template).search(book)
        if match:
            return match.group("book_id")
    raise Exception(f"La URL '{book}' no coincide con ninguna plantilla de URL configurada en el .env.")


def book_url(args, book_id, page):
    return args.url_template.format(book_id=book_id, page=page)


def viewer_home(args):
    url = urlparse(book_url(args, "x", 1))
    return f"{url.scheme}://{url.netloc}/"


def page_number_in_url(args, url):
    match = template_regex(args.url_template).search(url)
    return int(match.group("page")) if match else None


def is_logged_in(args, page):
    # Without a session, the viewer redirects away from the book page (usually to the sign-in screen)
    return template_regex(args.url_template).search(page.url) is not None


# ------------------------------------------------------------- browser & login

def open_browser(p, args, headless):
    # Dedicated persistent profile, separate from the user's everyday Chrome
    return p.chromium.launch_persistent_context(
        user_data_dir=os.path.abspath(PROFILE_DIR),
        channel="chrome",
        headless=headless,
        viewport={"width": args.width, "height": args.height},
        device_scale_factor=args.scale,
    )


def restore_session(context, logger):
    # Session cookies are discarded when the browser closes, so the login keeps a copy of them
    if not os.path.exists(SESSION_FILE):
        return
    with open(SESSION_FILE, encoding="utf-8") as f:
        state = json.load(f)
    context.add_cookies(state.get("cookies", []))
    logger.info("Sesión guardada restaurada.")


def wait_for_login(page, args, timeout_s=LOGIN_TIMEOUT_S):
    # Logged in = back on the viewer's host, outside the sign-in and activation pages, for two polls in a
    # row (an unauthenticated viewer page redirects to the sign-in page within a moment)
    viewer_netloc = urlparse(viewer_home(args)).netloc
    deadline = time.time() + timeout_s
    stable_polls = 0

    while time.time() < deadline:
        # wait_for_timeout (unlike time.sleep) lets Playwright keep processing the page's navigation events
        try:
            page.wait_for_timeout(LOGIN_POLL_S * 1000)
        except Exception:
            pass
        if page.is_closed():
            raise Exception("Se ha cerrado la ventana del navegador antes de terminar el inicio de sesión.")
        url = urlparse(page.url)
        on_viewer = (url.netloc == viewer_netloc
                     and not any(marker in url.path.lower() for marker in args.login_markers))
        stable_polls = stable_polls + 1 if on_viewer else 0
        if stable_polls >= 2:
            return

    raise Exception(f"No se ha completado el inicio de sesión en {timeout_s} segundos.")


def login_with_credentials(context, page, args, books, logger):
    # Opening a book without a session redirects to the platform's sign-in form, which then hands the
    # session over to the viewer
    start_url = book_url(args, books[0], args.start) if books else viewer_home(args)
    page.goto(start_url, wait_until="load")
    if is_logged_in(args, page):
        return

    # The password is only asked for when there is no valid saved session
    password = args.password or getpass.getpass(prompt=f"Introduce la contraseña de '{args.user}': ")
    logger.info(f"Iniciando sesión como '{args.user}'...")
    page.wait_for_selector("input[type='email']", timeout=30000)
    page.fill("input[type='email']", args.user)
    page.fill("input[type='password']", password)
    # Enter instead of clicking the button, so that a cookie banner over the form doesn't get in the way
    page.press("input[type='password']", "Enter")

    try:
        wait_for_login(page, args, timeout_s=CREDENTIALS_LOGIN_TIMEOUT_S)
    except Exception:
        raise Exception("No se ha podido iniciar sesión con ese usuario y contraseña. Revisa las credenciales "
                        "o ejecuta con --ui para ver qué ocurre en el navegador.") from None

    context.storage_state(path=SESSION_FILE)
    logger.info(f"Sesión iniciada y guardada en {SESSION_FILE}.")


def login(context, page, args, books, logger):
    # The access link (LOGIN_URL or the one given to --login) takes precedence over the book or the viewer home
    if args.login:
        url = args.login
    elif books:
        url = book_url(args, books[0], args.start)
    else:
        url = viewer_home(args)

    # Shorter viewport while logging in, so that the whole sign-in form fits on screen
    page.set_viewport_size({"width": args.width, "height": args.login_viewport_height})
    logger.info("Abriendo el navegador para iniciar sesión...")
    page.goto(url, wait_until="load")

    logger.info("Inicia sesión en la ventana del navegador como lo haces normalmente, sin cerrarla. "
                "El script continuará solo cuando vuelvas al visor con la sesión iniciada.")
    wait_for_login(page, args)

    context.storage_state(path=SESSION_FILE)
    page.set_viewport_size({"width": args.width, "height": args.height})
    logger.info(f"Sesión guardada en {SESSION_FILE}.")


# --------------------------------------------------------------------- capture

def capture_book(book_id, page, args, logger):
    screenshots_dir = os.path.join(args.output, book_id, SCREENSHOTS_DIR)
    os.makedirs(screenshots_dir, exist_ok=True)

    logger.info(f"[{book_id}] Abriendo el visor en la página {args.start}...")
    page.goto(book_url(args, book_id, args.start), wait_until="load")

    if not is_logged_in(args, page):
        raise Exception("No hay sesión iniciada en el visor. Ejecuta el script con --login "
                        "(o con -u si accedes con usuario y contraseña).")

    previous_hash = None
    current_page = args.start
    captured = 0

    while args.end is None or current_page <= args.end:
        screenshot_path = os.path.join(screenshots_dir, f"p{current_page:04d}.png")

        # Skip existing screenshots (allows resuming)
        if os.path.exists(screenshot_path) and not args.redo:
            previous_hash = None
            current_page += 1
            continue

        url = book_url(args, book_id, current_page)
        for attempt in range(1, 4):
            try:
                page.goto(url, wait_until="load", timeout=60000)
                if args.selector:
                    page.wait_for_selector(args.selector, state="visible", timeout=30000)
                break
            except PlaywrightTimeout:
                logger.warning(f"[{book_id}] La página {current_page} no termina de cargar (intento {attempt}/3)")
        else:
            raise Exception(f"No se ha podido cargar la página {current_page}. "
                            f"Vuelve a lanzar el script más tarde con --start {current_page}.")

        if not is_logged_in(args, page):
            raise Exception("Se ha perdido la sesión del visor. Vuelve a ejecutar el script con --login "
                            "(o con -u si accedes con usuario y contraseña).")

        # If the viewer redirects to a different page number, the book is over
        real_page = page_number_in_url(args, page.url)
        if real_page is not None and real_page != current_page:
            logger.info(f"[{book_id}] El visor redirige de la página {current_page} a la {real_page}: fin del libro.")
            break

        # Give the viewer time to render the page, with some jitter between pages
        page.wait_for_timeout((args.wait + random.uniform(0, args.wait / 2)) * 1000)

        target = page.locator(args.selector).first if args.selector else page
        image = target.screenshot()
        image_hash = hashlib.sha256(image).hexdigest()

        if image_hash == previous_hash:
            # Same as the previous one: it may not have rendered yet, so wait and retry once
            page.wait_for_timeout(3000)
            image = target.screenshot()
            image_hash = hashlib.sha256(image).hexdigest()
            if image_hash == previous_hash:
                logger.info(f"[{book_id}] La página {current_page} es idéntica a la anterior: fin del libro.")
                break

        with open(screenshot_path, "wb") as f:
            f.write(image)
        previous_hash = image_hash
        captured += 1
        logger.info(f"[{book_id}] Página {current_page} capturada.")
        current_page += 1

    logger.info(f"[{book_id}] Capturas nuevas: {captured}. Guardadas en {screenshots_dir}")


# --------------------------------------------------------------- transcription

def find_claude(args):
    # Explicit path first, then PATH, then the usual install locations (a terminal opened before installing
    # Claude Code does not see the updated PATH yet)
    if args.claude_path:
        return args.claude_path if os.path.isfile(args.claude_path) else None
    found = shutil.which("claude")
    if found:
        return found
    home = os.path.expanduser("~")
    candidates = [
        os.path.join(home, ".local", "bin", "claude.exe"),
        os.path.join(home, ".local", "bin", "claude"),
        os.path.join(os.environ.get("APPDATA", ""), "npm", "claude.cmd"),
        "/usr/local/bin/claude",
    ]
    return next((c for c in candidates if os.path.isfile(c)), None)


def clean_transcription(text):
    text = text.strip()
    # In case the model wraps the answer in ``` despite the instructions
    return re.sub(r"^```(?:markdown|md)?\s*\n(.*)\n```$", r"\1", text, flags=re.S)


def transcribe_with_api(client, screenshot_path, model):
    import anthropic

    with open(screenshot_path, "rb") as f:
        image_b64 = base64.standard_b64encode(f.read()).decode()

    try:
        response = client.messages.create(
            model=model,
            max_tokens=8000,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image",
                     "source": {"type": "base64", "media_type": "image/png", "data": image_b64}},
                    {"type": "text", "text": TRANSCRIPTION_PROMPT},
                ],
            }],
        )
    except anthropic.RateLimitError as e:
        raise UsageLimitReached(str(e))
    except anthropic.APIError as e:
        return None, str(e)

    text = "".join(block.text for block in response.content if block.type == "text")
    warning = "la respuesta se ha cortado, conviene revisarla" if response.stop_reason == "max_tokens" else None
    return clean_transcription(text), warning


def transcribe_with_claude_code(claude_path, screenshot_path, model):
    # The image is read by Claude Code's Read tool, running from the screenshots folder
    prompt = (f"Lee con la herramienta Read el archivo de imagen \"{os.path.basename(screenshot_path)}\" "
              f"de la carpeta actual y transcríbelo siguiendo estas instrucciones.\n\n{TRANSCRIPTION_PROMPT}")

    # Without ANTHROPIC_API_KEY, Claude Code uses the Claude plan login instead of API billing
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}

    try:
        completed = subprocess.run(
            [claude_path, "-p", "Sigue las instrucciones recibidas por la entrada estándar.",
             "--model", model, "--allowedTools", "Read", "--output-format", "json"],
            input=prompt, capture_output=True, text=True, encoding="utf-8",
            cwd=os.path.dirname(os.path.abspath(screenshot_path)), env=env, timeout=CLAUDE_CODE_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return None, f"Claude Code no ha respondido en {CLAUDE_CODE_TIMEOUT_S} segundos"

    try:
        output = json.loads(completed.stdout)
        result = output.get("result", "") or ""
        failed = completed.returncode != 0 or output.get("is_error", False)
    except json.JSONDecodeError:
        result = completed.stdout.strip() or completed.stderr.strip()
        failed = True

    if failed:
        if re.search(r"limit", result, re.I):
            raise UsageLimitReached(result)
        return None, result or f"Claude Code ha terminado con código {completed.returncode}"

    return clean_transcription(result), None


def transcribe_book(book_id, args, logger):
    screenshots_dir = os.path.join(args.output, book_id, SCREENSHOTS_DIR)
    markdown_dir = os.path.join(args.output, book_id, MARKDOWN_DIR)
    os.makedirs(markdown_dir, exist_ok=True)

    screenshots = sorted(f for f in os.listdir(screenshots_dir) if re.fullmatch(r"p\d{4}\.png", f))
    if not screenshots:
        logger.warning(f"[{book_id}] No hay capturas que transcribir.")
        return

    pending = [s for s in screenshots
               if args.redo or not os.path.exists(os.path.join(markdown_dir, s.replace(".png", ".md")))]
    if not pending:
        logger.info(f"[{book_id}] Todas las páginas están ya transcritas.")
        return

    model = args.model
    if args.engine == "api":
        import anthropic
        client = anthropic.Anthropic(max_retries=5)
    else:
        claude_path = find_claude(args)

    logger.info(f"[{book_id}] Transcribiendo {len(pending)} páginas con {args.engine} (modelo: {model})...")
    consecutive_errors = 0

    for index, screenshot in enumerate(pending, start=1):
        screenshot_path = os.path.join(screenshots_dir, screenshot)
        markdown_path = os.path.join(markdown_dir, screenshot.replace(".png", ".md"))

        if args.engine == "api" and os.path.getsize(screenshot_path) > 4_500_000:
            logger.warning(f"[{book_id}] {screenshot} pesa más de 4,5 MB y la API podría rechazarla. "
                           f"Baja --scale o el tamaño de la ventana.")

        if args.engine == "api":
            text, message = transcribe_with_api(client, screenshot_path, model)
        else:
            text, message = transcribe_with_claude_code(claude_path, screenshot_path, model)

        if text is None:
            consecutive_errors += 1
            logger.error(f"[{book_id}] [{index}/{len(pending)}] Error al transcribir {screenshot}: {message}")
            if consecutive_errors >= 2:
                raise Exception("Dos errores seguidos al transcribir; se detiene la transcripción. "
                                "Revisa el mensaje anterior y vuelve a ejecutar el script.")
            continue

        consecutive_errors = 0
        if message:
            logger.warning(f"[{book_id}] {screenshot}: {message}")

        with open(markdown_path, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        logger.info(f"[{book_id}] [{index}/{len(pending)}] {screenshot} transcrita.")


# ------------------------------------------------------------------- joining

def join_pages(markdown_dir, page_files):
    result = ""
    for page_file in page_files:
        with open(os.path.join(markdown_dir, page_file), encoding="utf-8") as f:
            text = f.read().strip()
        if not text or text == BLANK_PAGE_MARK:
            continue
        # If a paragraph continues on the next page, join both parts with a space
        if result and result[-1] not in ".:;!?)»\"|`*" and text[0].islower():
            result += " " + text
        elif result:
            result += "\n\n" + text
        else:
            result = text
    return result


def write_markdown(path, text, args, logger, label):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    logger.info(f"{label} en {path}")

    if args.docx:
        if shutil.which("pandoc"):
            docx_path = path[:-3] + ".docx"
            subprocess.run(["pandoc", path, "-o", docx_path], check=True)
            logger.info(f"{label} (Word) en {docx_path}")
        else:
            logger.warning("No se encuentra pandoc instalado; se omite el .docx.")


def join_book(book_id, args, logger):
    markdown_dir = os.path.join(args.output, book_id, MARKDOWN_DIR)
    pages = sorted(f for f in os.listdir(markdown_dir) if re.fullmatch(r"p\d{4}\.md", f)) \
        if os.path.isdir(markdown_dir) else []
    if not pages:
        logger.warning(f"[{book_id}] No hay páginas transcritas que unir.")
        return

    # The whole book: every page transcribed so far, in order
    book_path = os.path.join(args.output, book_id, f"{book_id}.md")
    write_markdown(book_path, join_pages(markdown_dir, pages), args, logger,
                   f"[{book_id}] Libro completo ({len(pages)} páginas transcritas)")

    # Optionally, a separate file with only the pages of this run's range (e.g. a chapter)
    if args.chapter:
        last = args.end if args.end is not None else float("inf")
        chapter_pages = [f for f in pages if args.start <= int(f[1:5]) <= last]
        if not chapter_pages:
            logger.warning(f"[{book_id}] No hay páginas transcritas en el rango del capítulo '{args.chapter}'.")
            return
        chapter_path = os.path.join(args.output, book_id, f"{book_id}-{generate_slug(args.chapter)}.md")
        write_markdown(chapter_path, join_pages(markdown_dir, chapter_pages), args, logger,
                       f"[{book_id}] Capítulo '{args.chapter}' ({len(chapter_pages)} páginas)")


# ------------------------------------------------------------------ main flow

def process_books(args, logger):
    books = [extract_book_id(book, args.known_templates) for book in (args.book or [])]

    if books and not args.no_transcription:
        if args.engine == "api" and not os.environ.get("ANTHROPIC_API_KEY"):
            raise Exception("Falta la variable de entorno ANTHROPIC_API_KEY. Configúrala, usa --engine claude-code "
                            "o usa --no-transcription para hacer solo las capturas.")
        if args.engine == "claude-code" and not find_claude(args):
            raise Exception("No se encuentra Claude Code (el comando 'claude'). Si lo acabas de instalar, abre una "
                            "terminal nueva; si no, instálalo e inicia sesión con tu plan. También puedes indicar su "
                            "ruta con --claude-path, o usar --no-transcription para hacer solo las capturas.")

    total_books = len(books)
    captured_books = []

    # Screenshots of every book in a single browser session (with the login first, if requested)
    with sync_playwright() as p:
        context = open_browser(p, args, headless=not (args.ui or args.login is not None))
        try:
            page = context.pages[0] if context.pages else context.new_page()
            restore_session(context, logger)

            if args.login is not None:
                login(context, page, args, books, logger)
            elif args.user:
                login_with_credentials(context, page, args, books, logger)

            for current_book, book_id in enumerate(books, start=1):
                logger.info(f"[{current_book}/{total_books}] Capturando el libro '{book_id}'...")
                try:
                    capture_book(book_id, page, args, logger)
                    captured_books.append(book_id)
                except Exception as e:
                    logger.error(f"[{current_book}/{total_books}] Error al capturar '{book_id}': {e}")

            # Keep the saved session up to date, in case the viewer has renewed it
            if captured_books and os.path.exists(SESSION_FILE):
                context.storage_state(path=SESSION_FILE)
        finally:
            context.close()

    # Transcription and joining, once the browser is closed
    if not args.no_transcription:
        for current_book, book_id in enumerate(captured_books, start=1):
            logger.info(f"[{current_book}/{len(captured_books)}] Transcribiendo el libro '{book_id}'...")
            try:
                transcribe_book(book_id, args, logger)
                join_book(book_id, args, logger)
            except UsageLimitReached as e:
                logger.error(f"[{current_book}/{len(captured_books)}] Se ha alcanzado el límite de uso: {e}")
                logger.error("Vuelve a lanzar el mismo comando cuando se renueve el límite; "
                             "continuará donde lo ha dejado.")
                break
            except Exception as e:
                logger.error(f"[{current_book}/{len(captured_books)}] Error al transcribir '{book_id}': {e}")

    logger.info("Extracción finalizada.")


def resolve_settings(args, parser):
    # Combines the command line options with the .env settings
    account_mode = args.user is not None

    if account_mode:
        args.user = args.user or os.environ.get("ACCOUNT_USER", "").strip()
        if not args.user:
            parser.error("indica el email de la cuenta con -u tu_email, o defínelo en ACCOUNT_USER en el .env")

    env_name = "ACCOUNT_BOOK_URL_TEMPLATE" if account_mode else "BOOK_URL_TEMPLATE"
    args.url_template = (args.url_template or os.environ.get(env_name, "")).strip()
    if not args.url_template:
        parser.error(f"falta la plantilla de URL de los libros: define {env_name} en el .env "
                     f"(copia .env.example a .env) o indícala con --url-template")
    if not validate_template(args.url_template):
        parser.error("la plantilla de URL debe contener una vez {book_id} y una vez {page}, "
                     "p. ej. https://visor.colombina.example/viewer/{book_id}/{page}")

    # Every configured template, to recognise book URLs pasted from any of the viewers
    args.known_templates = [args.url_template] + [
        t.strip() for t in (os.environ.get("BOOK_URL_TEMPLATE", ""), os.environ.get("ACCOUNT_BOOK_URL_TEMPLATE", ""))
        if t.strip() and validate_template(t.strip())
    ]

    if args.login == "":
        args.login = os.environ.get("LOGIN_URL", "").strip()

    markers = os.environ.get("LOGIN_PATH_MARKERS", DEFAULT_LOGIN_PATH_MARKERS)
    args.login_markers = [m.strip().lower() for m in markers.split(",") if m.strip()]

    height = os.environ.get("LOGIN_VIEWPORT_HEIGHT", "").strip() or str(DEFAULT_LOGIN_VIEWPORT_HEIGHT)
    if not height.isdigit() or int(height) < 300:
        parser.error("LOGIN_VIEWPORT_HEIGHT debe ser un número de píxeles (300 o más)")
    args.login_viewport_height = int(height)

    # Model: -m first, then the .env default for the chosen engine, then the built-in default
    if not args.model:
        if args.engine == "api":
            args.model = os.environ.get("API_MODEL", "").strip() or DEFAULT_API_MODEL
        else:
            args.model = os.environ.get("CLAUDE_CODE_MODEL", "").strip() or DEFAULT_CLAUDE_CODE_MODEL


if __name__ == "__main__":
    load_dotenv(ENV_FILE)

    parser = argparse.ArgumentParser(
        description="Colombina: extracción a Markdown de libros de visores web con páginas numeradas.")

    parser.add_argument("-b", "--book", nargs="+",
                        help="Identificador del libro (su slug en la URL) o URL del visor. "
                             "Admite varios separados por espacios")
    parser.add_argument("--login", nargs="?", const="", metavar="URL_DE_ACCESO",
                        help="Abre el navegador para iniciar sesión a mano y guarda la sesión (hazlo la primera vez). "
                             "Usa la URL indicada o, si no se indica, LOGIN_URL del .env. Se puede combinar con -b "
                             "para capturar a continuación")
    parser.add_argument("-u", "--user", nargs="?", const="", metavar="EMAIL",
                        help="Inicia sesión automáticamente con usuario y contraseña, usando el visor de "
                             "ACCOUNT_BOOK_URL_TEMPLATE. Si no se indica el email, se usa ACCOUNT_USER del .env")
    parser.add_argument("-p", "--password",
                        help="Contraseña de la cuenta (si no se indica, se pedirá de forma oculta)")
    parser.add_argument("--url-template",
                        help="Plantilla de URL de las páginas, con {book_id} y {page}. Sustituye a la del .env")
    parser.add_argument("--start", type=int, default=1, help="Primera página a capturar (defecto: 1)")
    parser.add_argument("--end", type=int,
                        help="Última página a capturar (si no se indica, hasta detectar el final del libro)")
    parser.add_argument("-c", "--chapter",
                        help="Nombre de un capítulo o tema: además del libro completo, genera un archivo solo con "
                             "las páginas de --start a --end (p. ej. --chapter \"Tema 3\")")
    parser.add_argument("-s", "--selector",
                        help="Selector CSS del elemento de la página. Si no se indica, se captura la ventana entera")
    parser.add_argument("--width", type=int, default=1100, help="Ancho de la ventana en píxeles (defecto: 1100)")
    parser.add_argument("--height", type=int, default=1500, help="Alto de la ventana en píxeles (defecto: 1500)")
    parser.add_argument("--scale", type=float, default=1.5,
                        help="Factor de resolución de las capturas (defecto: 1.5)")
    parser.add_argument("-w", "--wait", type=float, default=2.5,
                        help="Segundos de espera tras cargar cada página (defecto: 2.5)")
    parser.add_argument("--engine", choices=["claude-code", "api"], default="claude-code",
                        help="Cómo transcribir: 'claude-code' usa tu plan de Claude a través de Claude Code; "
                             "'api' usa la API con ANTHROPIC_API_KEY (defecto: claude-code)")
    parser.add_argument("--claude-path",
                        help="Ruta al ejecutable de Claude Code, si no está en el PATH")
    parser.add_argument("-m", "--model",
                        help="Modelo de Claude para transcribir (defecto: CLAUDE_CODE_MODEL o API_MODEL del .env; "
                             f"si no, '{DEFAULT_CLAUDE_CODE_MODEL}' con claude-code y '{DEFAULT_API_MODEL}' con api)")
    parser.add_argument("-o", "--output", default="./books", help="Carpeta de salida (defecto: ./books)")
    parser.add_argument("--no-transcription", action="store_true",
                        help="Solo hace las capturas, sin transcribir ni unir")
    parser.add_argument("--docx", action="store_true", help="Genera también un .docx con pandoc")
    parser.add_argument("--redo", action="store_true",
                        help="Vuelve a hacer las capturas y transcripciones que ya existen")
    parser.add_argument("--ui", action="store_true",
                        help="Muestra el navegador mientras hace las capturas (útil para depurar)")

    args = parser.parse_args()

    if args.login is None and not args.book:
        parser.error("indica al menos un libro con -b/--book (o usa --login para iniciar sesión)")
    if args.login is not None and args.user is not None:
        parser.error("usa --login o --user, no los dos a la vez")

    resolve_settings(args, parser)

    configured_logger = configure_logger()

    process_books(args, configured_logger)
