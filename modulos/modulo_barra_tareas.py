# =========================================
# modulo_barra_tareas.py
# Módulo para gestión de ventanas, barra de tareas y menú inicio en Windows
# Sprint 2 (gestión básica real de ventanas) + Start Menu / Apps A-Z
# =========================================

import os
import time
import ctypes
import difflib   # NUEVO: para fuzzy matching
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import win32process
import psutil

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

SW_MINIMIZE = 6
SW_MAXIMIZE = 3
SW_RESTORE = 9

# Teclas virtuales
VK_LWIN   = 0x5B
VK_TAB    = 0x09
VK_RETURN = 0x0D
VK_ESCAPE = 0x1B
VK_SPACE  = 0x20
VK_ALL_APPS_FALLBACK_TABS = 3  # n° de TABs a probar antes de ENTER para "Todas las aplicaciones"

KEYEVENTF_KEYUP = 0x0002

def _key_down(vk: int):
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)

def _key_up(vk: int):
    ctypes.windll.user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)

def _press_key(vk: int, delay: float = 0.05):
    _key_down(vk)
    time.sleep(delay)
    _key_up(vk)

class ModuloBarraTareas:
    def __init__(self):
        print("[ModuloBarraTareas] Inicializado")
        # Índices de apps por letra. Se construyen al primer uso.
        self._apps_index_built = False
        self._apps_by_letter: Dict[str, List[Tuple[str, Path]]] = {}
        self._apps_flat: List[Tuple[str, Path]] = []

    # =========================================================
    # Helpers internos (ventanas)
    # =========================================================
    def _get_window_text(self, hwnd):
        """Obtiene el título de una ventana dada por su handle"""
        length = user32.GetWindowTextLengthW(hwnd)
        buff = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buff, length + 1)
        return buff.value

    def _is_real_window(self, hwnd):
        """Filtra solo ventanas visibles y 'reales' (evita ocultas, tooltips, etc.)"""
        if not user32.IsWindowVisible(hwnd):
            return False
        if self._get_window_text(hwnd) == "":
            return False
        return True

    def _find_window_by_name(self, app_name: str):
        """
        Busca una ventana cuyo título contenga el nombre dado.
        Incluye coincidencia exacta, subcadena y fuzzy matching.
        """
        hwnds = self._get_all_windows()
        if not hwnds:
            return None, None

        app_name = (app_name or "").strip().lower()
        if not app_name:
            return None, None

        # 1) Exacto
        for hwnd, title in hwnds.items():
            if app_name == title.lower():
                return hwnd, title

        # 2) Subcadena
        for hwnd, title in hwnds.items():
            if app_name in title.lower():
                return hwnd, title

        # 3) Fuzzy matching (NUEVO)
        titles = list(hwnds.values())
        titles_lower = [t.lower() for t in titles]
        matches = difflib.get_close_matches(app_name, titles_lower, n=1, cutoff=0.5)
        if matches:
            best = matches[0]
            for hwnd, title in hwnds.items():
                if title.lower() == best:
                    return hwnd, title

        return None, None

    def _get_all_windows(self):
        """Devuelve un diccionario hwnd → título de todas las ventanas activas"""
        hwnds = {}

        def callback(hwnd, extra):
            if self._is_real_window(hwnd):
                hwnds[hwnd] = self._get_window_text(hwnd)
            return True

        EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.c_int)
        user32.EnumWindows(EnumWindowsProc(callback), 0)
        return hwnds

    # =========================================================
    # Helpers internos (apps del Start Menu)
    # =========================================================
    def _start_menu_dirs(self) -> List[Path]:
        # Rutas estándar del menú inicio (todos los usuarios y actual)
        dirs = [
            Path(os.environ.get("ProgramData", r"C:\ProgramData")) / r"Microsoft\Windows\Start Menu\Programs",
            Path(os.environ.get("APPDATA", str(Path.home() / r"AppData\Roaming"))) / r"Microsoft\Windows\Start Menu\Programs",
        ]
        return [d for d in dirs if d.exists()]

    def _is_program_shortcut(self, p: Path) -> bool:
        # Consideramos accesos y lanzadores comunes
        return p.suffix.lower() in {".lnk", ".appref-ms", ".url", ".bat", ".cmd", ".exe"}

    def _collect_shortcuts(self) -> List[Path]:
        results: List[Path] = []
        for base in self._start_menu_dirs():
            for root, dirs, files in os.walk(base):
                for f in files:
                    p = Path(root) / f
                    if self._is_program_shortcut(p):
                        results.append(p)
        return results

    def _normalize_app_name(self, path: Path) -> str:
        # Nombre presentable para el usuario (sin extensión)
        name = path.stem
        return name

    def _build_apps_index(self):
        print("[ModuloBarraTareas] Indexando aplicaciones del Menú Inicio…")
        shortcuts = self._collect_shortcuts()
        apps: List[Tuple[str, Path]] = []
        for p in shortcuts:
            name = self._normalize_app_name(p)
            if name.strip():
                apps.append((name, p))

        # Unificar duplicados por nombre
        dedup: Dict[str, Path] = {}
        for name, p in sorted(apps, key=lambda x: (x[0].casefold(), str(x[1]).casefold())):
            key = name.casefold()
            if key not in dedup:
                dedup[key] = p

        # Orden alfabético
        self._apps_flat = sorted([(n, dedup[n.casefold()]) for n in dedup.keys()], key=lambda x: x[0].casefold())

        # Por letra
        self._apps_by_letter = {}
        for name, p in self._apps_flat:
            first = name[0].upper()
            if not first.isalpha():
                first = "#"
            self._apps_by_letter.setdefault(first, []).append((name, p))

        self._apps_index_built = True
        print(f"[ModuloBarraTareas] Apps indexadas: {len(self._apps_flat)}")

    def _ensure_index(self):
        if not self._apps_index_built:
            self._build_apps_index()

    def _find_app_by_name_fuzzy(self, nombre: str) -> Optional[Tuple[str, Path]]:
        """Búsqueda sencilla por contiene (casefold), usando el índice."""
        self._ensure_index()
        q = nombre.casefold().strip()
        # 1) Match exacto
        for n, p in self._apps_flat:
            if n.casefold() == q:
                return (n, p)
        # 2) Contiene
        for n, p in self._apps_flat:
            if q in n.casefold():
                return (n, p)
        return None

    # =========================================================
    # Start / All apps (entrada por teclado)
    # =========================================================
    def abrir_menu_inicio(self):
        """Abre el Menú Inicio (tecla Windows)."""
        _press_key(VK_LWIN)
        print("[ModuloBarraTareas] Menú Inicio abierto")
        time.sleep(0.15)

    def cerrar_menu_inicio(self):
        """Cierra el Menú Inicio (Esc)."""
        _press_key(VK_ESCAPE)
        print("[ModuloBarraTareas] Menú Inicio cerrado")
        time.sleep(0.1)

    def abrir_todas_aplicaciones(self):
        """Intenta abrir 'Todas las aplicaciones' desde el Menú Inicio usando sólo teclado."""
        print("[ModuloBarraTareas] Intentando abrir 'Todas las aplicaciones'…")
        self.abrir_menu_inicio()
        for _ in range(VK_ALL_APPS_FALLBACK_TABS):
            _press_key(VK_TAB)
            time.sleep(0.05)
        _press_key(VK_RETURN)
        time.sleep(0.35)
        print("[ModuloBarraTareas] Se envió secuencia para 'Todas las aplicaciones'")

    def filtrar_por_letra(self, letra: str) -> List[str]:
        """Devuelve lista de apps para una letra (usando el índice)."""
        letra = (letra or "").strip().upper()[:1]
        if not letra or (not letra.isalpha() and letra != "#"):
            print("[ModuloBarraTareas] Letra inválida, usa A-Z (o #)")
            return []

        self._ensure_index()
        apps = [name for (name, _) in self._apps_by_letter.get(letra, [])]

        try:
            self.abrir_todas_aplicaciones()
            vk = ord(letra) if letra != "#" else None
            if vk:
                _press_key(vk)
                time.sleep(0.25)
                _press_key(VK_RETURN)
                time.sleep(0.25)
        except Exception as e:
            print(f"[ModuloBarraTareas] Aviso: no se pudo navegar a la letra en UI ({e}).")

        print(f"[ModuloBarraTareas] Apps con letra '{letra}': {len(apps)}")
        for a in apps[:50]:
            print(f"  - {a}")
        if len(apps) > 50:
            print(f"  … y {len(apps)-50} más")

        return apps

    def abrir_aplicacion_por_nombre(self, nombre: str) -> bool:
        """Abre una aplicación por nombre usando el índice real del Menú Inicio."""
        if not nombre or not nombre.strip():
            print("[ModuloBarraTareas] Nombre de aplicación vacío")
            return False

        match = self._find_app_by_name_fuzzy(nombre)
        if not match:
            print(f"[ModuloBarraTAreas] No se encontró app que coincida con: {nombre}")
            try:
                self.abrir_menu_inicio()
                for ch in nombre:
                    vk = ord(ch.upper())
                    if 0x30 <= vk <= 0x5A:
                        _press_key(vk, 0.01)
                    elif ch == " ":
                        _press_key(VK_SPACE, 0.01)
                    time.sleep(0.01)
                time.sleep(0.35)
                _press_key(VK_RETURN)
                print(f"[ModuloBarraTareas] Lanzamiento por búsqueda del Start: {nombre}")
                return True
            except Exception as e:
                print(f"[ModuloBarraTareas] Fallback Start-buscar falló: {e}")
                return False

        app_name, app_path = match
        try:
            os.startfile(str(app_path))
            print(f"[ModuloBarraTareas] Abriendo '{app_name}' -> {app_path}")
            return True
        except Exception as e:
            print(f"[ModuloBarraTareas] Error abriendo '{app_name}': {e}")
            return False

    # =========================================================
    # Métodos públicos (ventanas)
    # =========================================================
    def listar_ventanas(self):
        ventanas = self._get_all_windows()
        print("[ModuloBarraTareas] Ventanas abiertas:")
        for hwnd, title in ventanas.items():
            print(f" - {title} (HWND={hwnd})")
        return ventanas

    def traer_al_frente(self, app_name: str):
        hwnd, title = self._find_window_by_name(app_name)
        if hwnd:
            try:
                # NUEVO: habilitar foreground
                ctypes.windll.user32.AllowSetForegroundWindow(-1)

                # Restaurar y mostrar
                user32.ShowWindow(hwnd, SW_RESTORE)
                user32.ShowWindow(hwnd, 5)  # SW_SHOW
                user32.SetForegroundWindow(hwnd)

                # Fallback: minimizar y restaurar
                if user32.GetForegroundWindow() != hwnd:
                    user32.ShowWindow(hwnd, SW_MINIMIZE)
                    time.sleep(0.1)
                    user32.ShowWindow(hwnd, SW_RESTORE)
                    user32.SetForegroundWindow(hwnd)

                print(f"[ModuloBarraTareas] Ventana '{title}' traída al frente")
            except Exception as e:
                print(f"[ModuloBarraTareas] Error trayendo al frente: {e}")
        else:
            print(f"[ModuloBarraTareas] No se encontró ventana con nombre: {app_name}")

    def minimizar(self, app_name: str):
        hwnd, title = self._find_window_by_name(app_name)
        if hwnd:
            user32.ShowWindow(hwnd, SW_MINIMIZE)
            print(f"[ModuloBarraTareas] Ventana '{title}' minimizada")
        else:
            print(f"[ModuloBarraTareas] No se encontró ventana con nombre: {app_name}")

    def maximizar(self, app_name: str):
        hwnd, title = self._find_window_by_name(app_name)
        if hwnd:
            user32.ShowWindow(hwnd, SW_MAXIMIZE)
            print(f"[ModuloBarraTareas] Ventana '{title}' maximizada")
        else:
            print(f"[ModuloBarraTareas] No se encontró ventana con nombre: {app_name}")

    def cerrar_ventana(self, app_name: str):
        hwnd, title = self._find_window_by_name(app_name)
        if hwnd:
            user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
            print(f"[ModuloBarraTareas] Ventana '{title}' cerrada (WM_CLOSE)")
        else:
            print(f"[ModuloBarraTareas] No se encontró ventana con nombre: {app_name}")

    def forzar_cierre(self, app_name: str):
        hwnd, title = self._find_window_by_name(app_name)
        if hwnd:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            try:
                proc = psutil.Process(pid)
                proc.kill()
                print(f"[ModuloBarraTareas] Proceso '{title}' (PID={pid}) terminado a la fuerza")
            except Exception as e:
                print(f"[ModuloBarraTareas] Error al forzar cierre: {e}")
        else:
            print(f"[ModuloBarraTareas] No se encontró ventana con nombre: {app_name}")
