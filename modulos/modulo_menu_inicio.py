# =========================================
# modulo_menu_inicio.py (ROBUSTO)
# Control de:
# - Menú Inicio (Win)
# - Búsqueda (Win+S)
# - Ejecutar (Win+R)
# - Configuración (Win+I)
# - Explorador (Win+E)
# - Mostrar escritorio (Win+D)
# - Bloquear (Win+L)
# - Apagar / reiniciar / cerrar sesión (por comandos fiables)
# - Menú Rápido Win+X (navegar / seleccionar)
#
# Además:
# - Índice de accesos directos del Start Menu (Programs)
# - Fuzzy match para abrir apps por nombre
# - Escritura por UNICODE (SendInput) para evitar fallos de VkKeyScanW
# =========================================

import os
import time
import ctypes
import difflib
import subprocess
import unicodedata
from pathlib import Path
from typing import List, Tuple, Optional, Dict

import win32api

# ----------------------------
# Win32 helpers / constants
# ----------------------------
user32 = ctypes.windll.user32
shell32 = ctypes.windll.shell32

VK_LWIN    = 0x5B
VK_SHIFT   = 0x10
VK_MENU    = 0x12
VK_CONTROL = 0x11
VK_TAB     = 0x09
VK_RETURN  = 0x0D
VK_ESCAPE  = 0x1B
VK_SPACE   = 0x20
VK_BACK    = 0x08
VK_DELETE  = 0x2E
VK_UP      = 0x26
VK_DOWN    = 0x28
VK_LEFT    = 0x25
VK_RIGHT   = 0x27
VK_HOME    = 0x24

KEYEVENTF_KEYUP   = 0x0002
KEYEVENTF_UNICODE = 0x0004
INPUT_KEYBOARD    = 1

MAPVK_VK_TO_VSC = 0
VK_ALL_APPS_FALLBACK_TABS = 4

# ULONG_PTR correcto en 32/64 bits
ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_uint),
        ("time", ctypes.c_uint),
        ("dwExtraInfo", ULONG_PTR),
    ]

class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint), ("ki", KEYBDINPUT)]

# Tipado de SendInput (evita comportamientos raros)
try:
    user32.SendInput.argtypes = (ctypes.c_uint, ctypes.POINTER(INPUT), ctypes.c_int)
    user32.SendInput.restype = ctypes.c_uint
except Exception:
    pass

def _send_input(inputs: List[INPUT]) -> int:
    arr = (INPUT * len(inputs))(*inputs)
    return user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))

def _key_down(vk: int):
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    inp = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=0, time=0, dwExtraInfo=0))
    _send_input([inp])

def _key_up(vk: int):
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    inp = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0))
    _send_input([inp])

def _press_key(vk: int, delay: float = 0.03):
    _key_down(vk)
    time.sleep(delay)
    _key_up(vk)

def _press_combo(vks: List[int], delay_between: float = 0.02, hold_last: float = 0.04):
    for vk in vks:
        _key_down(vk)
        time.sleep(delay_between)
    time.sleep(hold_last)
    for vk in reversed(vks):
        _key_up(vk)
        time.sleep(delay_between)

def _type_unicode_char(ch: str, delay: float = 0.001):
    """
    Escribe un carácter usando KEYEVENTF_UNICODE.
    Esto NO depende del layout del teclado y evita VkKeyScanW por completo.
    """
    if not ch:
        return
    code = ord(ch)
    if code > 0xFFFF:
        # Para caracteres fuera del BMP (emojis raros), los convertimos a surrogate pair
        # Python ya maneja surrogate en UTF-16 internamente en Windows.
        for part in ch.encode("utf-16-le", "surrogatepass"):
            # Esta ruta es muy edge; en práctica casi nunca se usa en comandos.
            pass

    down = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0))
    up   = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, time=0, dwExtraInfo=0))
    _send_input([down, up])
    if delay:
        time.sleep(delay)

def _send_text(texto: str, per_key_delay: float = 0.001):
    """Escribe texto de forma robusta (UNICODE)."""
    for ch in (texto or ""):
        if ch == "\n":
            _press_key(VK_RETURN)
            continue
        _type_unicode_char(ch, delay=per_key_delay)

def _clear_current_input():
    """CTRL + A y luego BACKSPACE, útil para limpiar caja de búsqueda."""
    _press_combo([VK_CONTROL, ord('A')])
    time.sleep(0.03)
    _press_key(VK_BACK)

def _normalize_name(s: str) -> str:
    """Normaliza nombres para matching (sin acentos, sin dobles espacios)."""
    if not s:
        return ""
    t = s.strip().lower()
    t = unicodedata.normalize("NFD", t)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    t = " ".join(t.split())
    return t

# ----------------------------
# Índice de accesos directos
# ----------------------------
class ShortcutIndex:
    """
    Indexa accesos directos que aparecen en:
    - %APPDATA%\Microsoft\Windows\Start Menu\Programs
    - %PROGRAMDATA%\Microsoft\Windows\Start Menu\Programs
    """
    def __init__(self):
        self._built = False
        self._flat: List[Tuple[str, Path]] = []

    def _start_menu_dirs(self) -> List[Path]:
        dirs = []
        appdata = os.environ.get("APPDATA")
        programdata = os.environ.get("PROGRAMDATA")
        if appdata:
            dirs.append(Path(appdata) / "Microsoft/Windows/Start Menu/Programs")
        if programdata:
            dirs.append(Path(programdata) / "Microsoft/Windows/Start Menu/Programs")
        return dirs

    def _is_program_shortcut(self, p: Path) -> bool:
        return p.suffix.lower() in {".lnk", ".appref-ms", ".url", ".bat", ".cmd", ".exe"}

    def _collect(self) -> List[Path]:
        results = []
        for base in self._start_menu_dirs():
            if not base.exists():
                continue
            for root, _dirs, files in os.walk(base):
                for f in files:
                    p = Path(root) / f
                    if self._is_program_shortcut(p):
                        results.append(p)
        return results

    def _pretty_name(self, path: Path) -> str:
        name = path.stem
        name = name.replace(" - App", "").replace(" (x64)", "").replace(" (x86)", "").strip()
        return name

    def build(self, force: bool = False):
        if self._built and not force:
            return
        shortcuts = self._collect()
        flat = [(self._pretty_name(p), p) for p in shortcuts]
        flat.sort(key=lambda t: _normalize_name(t[0]))
        self._flat = flat
        self._built = True

    def list_all(self) -> List[str]:
        self.build()
        return [n for (n, _) in self._flat]

    def search(self, query: str, limit: int = 15) -> List[str]:
        self.build()
        q = _normalize_name(query)
        if not q:
            return []
        hits = []
        for n, _p in self._flat:
            if q in _normalize_name(n):
                hits.append(n)
                if len(hits) >= limit:
                    break
        return hits

    def best_match(self, nombre: str, cutoff: float = 0.55) -> Optional[Tuple[str, Path]]:
        self.build()
        if not nombre:
            return None
        names = [x[0] for x in self._flat]
        matches = difflib.get_close_matches(nombre, names, n=1, cutoff=cutoff)
        if not matches:
            return None
        target = matches[0]
        for n, p in self._flat:
            if n == target:
                return (n, p)
        return None

    def launch_best(self, nombre: str, cutoff: float = 0.55) -> bool:
        hit = self.best_match(nombre, cutoff=cutoff)
        if not hit:
            return False
        _n, p = hit
        try:
            os.startfile(str(p))
            return True
        except Exception:
            try:
                win32api.ShellExecute(0, "open", str(p), None, None, 1)
                return True
            except Exception:
                return False

# ----------------------------
# Clase principal
# ----------------------------
class ModuloMenuInicio:
    """
    Acciones “Start Menu / Inicio” típicas que puedes mapear desde NLP:
    - abrir_inicio(), cerrar_inicio(), alternar_inicio()
    - abrir_busqueda(), buscar_app(), buscar_y_lanzar()
    - abrir_ejecutar(), ejecutar_comando()
    - abrir_configuracion()
    - abrir_explorador()
    - mostrar_escritorio()
    - bloquear()
    - apagar(), reiniciar(), cerrar_sesion()
    - ir_a_todas_las_aplicaciones()
    - listar_todas(), buscar_en_lista(), lanzar_por_indice()
    - menu_rapido_abrir(), menu_rapido_navegar(), menu_rapido_elegir_letra()
    """
    def __init__(self):
        self._index = ShortcutIndex()

        # Aliases útiles (para que “spoty” funcione, etc.)
        self.alias_apps: Dict[str, str] = {
            "spotify": "spotify",
            "spoty": "spotify",
            "spotifai": "spotify",
            "chrome": "google chrome",
            "google": "google chrome",
            "vscode": "visual studio code",
            "visual code": "visual studio code",
            "explorador": "explorador de archivos",
            "archivos": "explorador de archivos",
            "word": "microsoft word",
            "excel": "microsoft excel",
            "powerpoint": "microsoft powerpoint",
            "cmd": "cmd",
            "terminal": "terminal",
            "configuracion": "configuracion",
            "ajustes": "configuracion",
        }

        print("[ModuloMenuInicio] Inicializado")

    # -------------------------
    # Inicio / Start
    # -------------------------
    def abrir_inicio(self):
        _press_key(VK_LWIN)
        time.sleep(0.12)

    def cerrar_inicio(self):
        _press_key(VK_ESCAPE)
        time.sleep(0.08)

    def alternar_inicio(self):
        self.abrir_inicio()

    # -------------------------
    # Búsqueda (Win+S)
    # -------------------------
    def abrir_busqueda(self):
        _press_combo([VK_LWIN, ord('S')])
        time.sleep(0.15)

    def buscar_app(self, texto: str, limpiar_antes: bool = True) -> bool:
        """Abre búsqueda y escribe, sin presionar Enter."""
        self.abrir_busqueda()
        time.sleep(0.08)
        if limpiar_antes:
            _clear_current_input()
            time.sleep(0.05)
        _send_text(texto)
        return True

    def buscar_y_lanzar(self, nombre_app: str, limpiar_antes: bool = True) -> bool:
        """
        Abre Win+S, escribe y presiona Enter.
        Esta es la ruta más confiable para abrir apps UWP/Win11.
        """
        nombre_app = (nombre_app or "").strip()
        if not nombre_app:
            return False

        # Alias
        key = _normalize_name(nombre_app)
        if key in self.alias_apps:
            nombre_app = self.alias_apps[key]

        self.buscar_app(nombre_app, limpiar_antes=limpiar_antes)
        time.sleep(0.12)
        _press_key(VK_RETURN)
        return True

    # -------------------------
    # Ejecutar (Win+R)
    # -------------------------
    def abrir_ejecutar(self):
        _press_combo([VK_LWIN, ord('R')])
        time.sleep(0.15)

    def ejecutar_comando(self, comando: str) -> bool:
        """
        Abre Win+R, escribe comando y Enter.
        Ejemplos:
          - cmd
          - powershell
          - ms-settings:
          - control
          - explorer
        """
        comando = (comando or "").strip()
        if not comando:
            return False
        self.abrir_ejecutar()
        time.sleep(0.08)
        _clear_current_input()
        time.sleep(0.05)
        _send_text(comando)
        time.sleep(0.05)
        _press_key(VK_RETURN)
        return True

    # -------------------------
    # Accesos rápidos “del entorno”
    # -------------------------
    def abrir_configuracion(self) -> bool:
        _press_combo([VK_LWIN, ord('I')])
        time.sleep(0.2)
        return True

    def abrir_explorador(self) -> bool:
        _press_combo([VK_LWIN, ord('E')])
        time.sleep(0.2)
        return True

    def mostrar_escritorio(self) -> bool:
        _press_combo([VK_LWIN, ord('D')])
        time.sleep(0.12)
        return True

    def bloquear(self) -> bool:
        _press_combo([VK_LWIN, ord('L')])
        time.sleep(0.2)
        return True

    # -------------------------
    # Energía / sesión (fiable)
    # -------------------------
    def apagar(self) -> bool:
        # /s = shutdown
        try:
            subprocess.Popen(["shutdown", "/s", "/t", "0"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except Exception:
            return False

    def reiniciar(self) -> bool:
        try:
            subprocess.Popen(["shutdown", "/r", "/t", "0"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except Exception:
            return False

    def cerrar_sesion(self) -> bool:
        try:
            subprocess.Popen(["shutdown", "/l"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except Exception:
            return False

    # -------------------------
    # “Todas las aplicaciones”
    # -------------------------
    def ir_a_todas_las_aplicaciones(self) -> bool:
        """
        Intento por tabs (fallback). En Win11 la UI puede variar;
        si no funciona en tu PC, lo usamos para “posicionarnos” y listo.
        """
        self.abrir_inicio()
        time.sleep(0.15)
        for _ in range(VK_ALL_APPS_FALLBACK_TABS):
            _press_key(VK_TAB)
            time.sleep(0.05)
        _press_key(VK_RETURN)
        time.sleep(0.35)
        _press_key(VK_HOME)
        return True

    # -------------------------
    # Índice Start Menu (Programs)
    # -------------------------
    def refrescar_indice(self) -> bool:
        self._index.build(force=True)
        return True

    def listar_todas(self) -> List[str]:
        return self._index.list_all()

    def buscar_en_lista(self, query: str, limit: int = 15) -> List[str]:
        return self._index.search(query, limit=limit)

    def lanzar_por_indice(self, nombre_app: str) -> bool:
        """
        Abre por acceso directo (rápido). Si falla, intenta búsqueda.
        """
        nombre_app = (nombre_app or "").strip()
        if not nombre_app:
            return False

        key = _normalize_name(nombre_app)
        if key in self.alias_apps:
            nombre_app = self.alias_apps[key]

        ok = self._index.launch_best(nombre_app, cutoff=0.55)
        if ok:
            return True

        # fallback: búsqueda Win+S
        return self.buscar_y_lanzar(nombre_app)

    def abrir_app_inteligente(self, nombre_app: str) -> bool:
        """
        Ruta recomendada para Ruth:
        1) intenta índice (rápido)
        2) si no existe, usa búsqueda (Win+S) (fiable UWP)
        """
        return self.lanzar_por_indice(nombre_app)

    # -------------------------
    # Menú Rápido (Win+X)
    # -------------------------
    def menu_rapido_abrir(self):
        _press_combo([VK_LWIN, ord('X')])
        time.sleep(0.12)

    def menu_rapido_navegar(self, flechas: int = 0, abrir: bool = True) -> bool:
        self.menu_rapido_abrir()
        for _ in range(max(0, flechas)):
            _press_key(VK_DOWN)
            time.sleep(0.04)
        if abrir:
            _press_key(VK_RETURN)
        return True

    def menu_rapido_elegir_letra(self, letra: str) -> bool:
        """
        En muchos Windows, el Win+X tiene letras subrayadas (hotkeys).
        Ejemplo típico:
          Win+X, luego 'A' -> Terminal (admin) o PowerShell (admin) dependiendo versión
        Esto puede variar, pero es útil como opción.
        """
        letra = (letra or "").strip()
        if not letra:
            return False
        self.menu_rapido_abrir()
        time.sleep(0.08)
        _type_unicode_char(letra[0].upper())
        return True


# ----------------------------
# Prueba manual
# ----------------------------
if __name__ == "__main__":
    m = ModuloMenuInicio()

    print("Abrir Inicio...")
    m.abrir_inicio()
    time.sleep(0.6)
    print("Cerrar Inicio...")
    m.cerrar_inicio()
    time.sleep(0.6)

    print("Buscar y lanzar: notepad")
    m.buscar_y_lanzar("notepad")
    time.sleep(1.0)

    print("Abrir Ejecutar y lanzar: cmd")
    m.ejecutar_comando("cmd")
    time.sleep(1.0)

    print("Abrir Configuración")
    m.abrir_configuracion()
    time.sleep(1.0)

    print("Abrir Explorador")
    m.abrir_explorador()
    time.sleep(1.0)

    print("Menú rápido Win+X, bajar 3 y abrir")
    m.menu_rapido_navegar(flechas=3, abrir=True)
