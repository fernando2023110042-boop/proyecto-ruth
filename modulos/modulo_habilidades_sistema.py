import os
import re
import time
import shutil
import ctypes
import subprocess
import unicodedata
from ctypes import wintypes
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Union

from utils.voz import hablar, escuchar

# =========================================
# Opcional: COM para controlar la misma ventana de Explorer
# =========================================
try:
    import win32com.client  # pywin32
    HAVE_WIN32COM = True
except Exception:
    HAVE_WIN32COM = False

# =========================================
# Win32 helpers (ctypes)
# =========================================
user32 = ctypes.windll.user32
shell32 = ctypes.windll.shell32

GetForegroundWindow = user32.GetForegroundWindow
GetClassNameW = user32.GetClassNameW
SetForegroundWindow = user32.SetForegroundWindow
ShowWindow = user32.ShowWindow

SW_RESTORE = 9

# Recycle bin helpers
FO_DELETE = 3
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040

SHERB_NOCONFIRMATION = 0x00000001
SHERB_NOPROGRESSUI = 0x00000002
SHERB_NOSOUND = 0x00000004

# Wallpaper helpers
SPI_SETDESKWALLPAPER = 20
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDWININICHANGE = 0x02

# =========================================
# Utilidades base
# =========================================

def nombre_unico(destino_path: str) -> str:
    p = Path(destino_path)
    if not p.exists():
        return str(p)
    stem = p.stem
    suf = p.suffix
    parent = p.parent
    candidato = parent / f"{stem}_copia{suf}"
    n = 2
    while candidato.exists():
        candidato = parent / f"{stem}_copia({n}){suf}"
        n += 1
    return str(candidato)

# =========================================
# Helpers internos
# =========================================

def _normalize(s: str) -> str:
    """Normaliza texto para comandos de voz y comparaciones."""
    s = s or ""
    s = s.lower().strip()
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    s = re.sub(r"\s+", " ", s)
    reemplazos = {
        # Verbos y confusiones comunes
        "sierra": "cierra", "cierre": "cierra", "tierra": "cierra", "si era": "cierra",
        "habre": "abre", "abre ": "abre ", "abra ": "abre ",
        "renombrada": "renombrar", "renombrarlo": "renombrar", "rename": "renombrar",
        # Explorer
        "pladur": "explorador", "explorer": "explorador", "explorer.exe": "explorador",
        # Carpetas comunes
        "descargarse": "descargas", "descarga": "descargas", "downloads": "descargas",
        "archivo": "archivo", "archivos": "archivos",
        "musica": "música", "imagenes": "imágenes", "imagen": "imágenes", "galerias": "imágenes",
        "galerias": "imágenes", "galeria": "imágenes", "fotos": "imágenes", "pictures": "imágenes",
        "document": "documentos", "docs": "documentos", "documents": "documentos",
        "music": "música", "audio": "música", "audios": "música",
        "video": "videos", "peliculas": "videos", "peliculas": "videos", "movies": "videos",
        "desktop": "escritorio",
        "one drive": "onedrive",
        # Discos
        "disco local": "c", "unidad c": "c", "c:": "c", "ssd": "c",
        "disco de respaldo": "d", "unidad d": "d", "d:": "d", "hdd": "d",
        # Preguntas típicas
        "que hay aqui": "qué hay aquí", "que hay aqui?": "qué hay aquí",
        # Listados
        "listar carpeta": "listar carpetas", "listar archivo": "listar archivos",
        # Pegar
        "pegar aqui": "pegar aquí",
    }
    for k, v in reemplazos.items():
        s = s.replace(k, v)
    return s


def _palabra_a_numero(pal: str) -> Optional[int]:
    pal = _normalize(pal)
    mapa = {
        "uno": 1, "una": 1, "primer": 1, "primero": 1, "primera": 1,
        "dos": 2, "segundo": 2, "segunda": 2,
        "tres": 3, "tercero": 3, "tercera": 3,
        "cuatro": 4, "cuarto": 4, "cuarta": 4,
        "cinco": 5, "quinto": 5, "quinta": 5,
        "seis": 6, "sexto": 6, "sexta": 6,
        "siete": 7, "septimo": 7, "séptimo": 7, "septima": 7, "séptima": 7,
        "ocho": 8, "octavo": 8, "octava": 8,
        "nueve": 9, "noveno": 9, "novena": 9,
        "diez": 10, "decimo": 10, "décimo": 10, "decima": 10, "décima": 10,
        "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15,
        "dieciseis": 16, "dieciséis": 16, "diecisiete": 17,
        "dieciocho": 18, "diecinueve": 19, "veinte": 20,
        "veintiuno": 21, "veintidos": 22, "veintitres": 23, "veintitrés": 23,
        "veinticuatro": 24, "veinticinco": 25, "veintiseis": 26, "veintiséis": 26,
        "veintisiete": 27, "veintiocho": 28, "veintinueve": 29, "treinta": 30,
    }
    if pal.isdigit():
        v = int(pal)
        return v if v >= 0 else None
    return mapa.get(pal)


def _is_explorer_hwnd(hwnd: int) -> bool:
    if not hwnd:
        return False
    buf = ctypes.create_unicode_buffer(256)
    GetClassNameW(hwnd, buf, 256)
    return buf.value in ("CabinetWClass", "ExploreWClass")


def _get_foreground_window_class() -> Tuple[Optional[int], str]:
    hwnd = GetForegroundWindow()
    if not hwnd:
        return None, ""
    buf = ctypes.create_unicode_buffer(256)
    GetClassNameW(hwnd, buf, 256)
    return hwnd, buf.value


def _focus_hwnd(hwnd: int, maximizar: bool = False) -> bool:
    try:
        if maximizar:
            ShowWindow(hwnd, 3)  # SW_MAXIMIZE
        else:
            ShowWindow(hwnd, SW_RESTORE)
        SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def _send_to_recycle_bin(path: str) -> bool:
    """Envía archivos/carpetas a la Papelera usando SHFileOperationW (sin confirmación)."""
    p_from = (path + "\0").replace("/", "\\")

    class SHFILEOPSTRUCT(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", wintypes.USHORT),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", wintypes.LPVOID),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    op = SHFILEOPSTRUCT()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = p_from + "\0"
    op.pTo = None
    op.fFlags = FOF_NOCONFIRMATION | FOF_ALLOWUNDO
    return shell32.SHFileOperationW(ctypes.byref(op)) == 0


def _empty_recycle_bin() -> bool:
    return shell32.SHEmptyRecycleBinW(
        None, None, SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
    ) == 0


def _set_wallpaper(image_path: str) -> bool:
    image_path = str(Path(image_path).resolve())
    return user32.SystemParametersInfoW(
        SPI_SETDESKWALLPAPER, 0, image_path, SPIF_UPDATEINIFILE | SPIF_SENDWININICHANGE
    ) != 0

# =========================================
# Shell (COM) helpers
# =========================================

def _shell_windows() -> List[Dict[str, Union[int, object]]]:
    wins = []
    if not HAVE_WIN32COM:
        return wins
    try:
        shell = win32com.client.Dispatch("Shell.Application")
        sw = shell.Windows()
        for i in range(sw.Count):
            try:
                w = sw.Item(i)
                hwnd = int(w.HWND)
                wins.append({"hwnd": hwnd, "com": w})
            except Exception:
                pass
    except Exception:
        pass
    return wins


def _shell_find_by_hwnd(hwnd: int):
    if not HAVE_WIN32COM:
        return None
    for w in _shell_windows():
        if w["hwnd"] == hwnd:
            return w["com"]
    return None


def _shell_navigate_hwnd(hwnd: int, target: Union[Path, str]) -> bool:
    if not HAVE_WIN32COM:
        return False
    com = _shell_find_by_hwnd(hwnd)
    if not com:
        return False
    try:
        uri = target.resolve().as_uri() if isinstance(target, Path) else target
        com.Navigate(uri)
        return True
    except Exception:
        return False


def _open_new_explorer(target: Union[Path, str]):
    try:
        if isinstance(target, Path):
            os.startfile(str(target))
        else:
            subprocess.Popen(["explorer", target], shell=False)
    except Exception as e:
        hablar(f"No pude abrir el Explorador: {e}")


def _ensure_new_explorer_and_get_hwnd(previous_hwnds: List[int], timeout_s: float = 2.0) -> Optional[int]:
    if not HAVE_WIN32COM:
        return None
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        after = [w["hwnd"] for w in _shell_windows()]
        new = [h for h in after if h not in previous_hwnds]
        if new:
            return new[-1]
        time.sleep(0.1)
    return None

# =========================================
# Carpetas conocidas y resolución de rutas
# =========================================

def _known_folders() -> Dict[str, Union[Path, str]]:
    home = Path.home()
    mapping: Dict[str, Union[Path, str]] = {
        # Usuario
        "descargas": home / "Downloads", "descarga": home / "Downloads", "downloads": home / "Downloads",
        "documentos": home / "Documents", "documents": home / "Documents", "docs": home / "Documents",
        "imagenes": home / "Pictures", "imagen": home / "Pictures", "imágenes": home / "Pictures",
        "fotos": home / "Pictures", "pictures": home / "Pictures",
        "musica": home / "Music", "música": home / "Music", "music": home / "Music",
        "videos": home / "Videos", "video": home / "Videos", "movies": home / "Videos",
        "escritorio": home / "Desktop", "desktop": home / "Desktop",
        "onedrive": home / "OneDrive", "nube": home / "OneDrive",
        # Discos
        "disco local": Path("C:/"), "unidad c": Path("C:/"), "c:": Path("C:/"), "c": Path("C:/"), "ssd": Path("C:/"),
        "disco de respaldo": Path("D:/"), "unidad d": Path("D:/"), "d:": Path("D:/"), "d": Path("D:/"), "hdd": Path("D:/"),
        # Shell
        "este equipo": "shell:MyComputerFolder", "mi pc": "shell:MyComputerFolder", "equipo": "shell:MyComputerFolder",
        "red": "shell:NetworkPlacesFolder", "la red": "shell:NetworkPlacesFolder",
    }
    # OneDrive alternativo común
    if not Path(mapping["onedrive"]).exists():
        cand = home / "OneDrive - Personal"
        if cand.exists():
            mapping["onedrive"] = cand

    # Claves normalizadas extra
    extra: Dict[str, Union[Path, str]] = {}
    for k, v in list(mapping.items()):
        nk = _normalize(k)
        if nk not in mapping:
            extra[nk] = v
    mapping.update(extra)
    return mapping


def _resolver_ruta(alias_o_ruta: str, base: Optional[Path] = None) -> Union[Path, str]:
    alias = _normalize(alias_o_ruta)
    kf = _known_folders()
    if alias in kf:
        return kf[alias]
    p = Path(alias_o_ruta).expanduser()
    if not p.is_absolute() and base:
        p = (base / p).resolve()
    return p

# =========================================
# Tipos de archivo
# =========================================
EXTS = {
    "imagenes": {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tiff", ".webp"},
    "documentos": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md", ".rtf"},
    "videos": {".mp4", ".mkv", ".avi", ".mov", ".wmv"},
    "musica": {".mp3", ".wav", ".flac", ".aac", ".wma", ".m4a"},
    "comprimidos": {".zip", ".rar", ".7z"},
    "ejecutables": {".exe", ".msi", ".bat", ".cmd", ".ps1"},
}


def _match_tipo(nombre: str, tipo: str) -> bool:
    if tipo not in EXTS:
        return True
    return Path(nombre).suffix.lower() in EXTS[tipo]


# =========================================
# Pequeño wrapper para "escuchar" tolerante a firma (con o sin model)
# =========================================

def _escuchar(model=None) -> str:
    try:
        return escuchar(model)
    except TypeError:
        return escuchar()


# =========================================
# Clase principal
# =========================================
class ModuloHabilidadesSistema:
    def __init__(self):
        # Estado lógico
        self.carpeta_actual: Path = Path.home()
        self.historial: List[Path] = [self.carpeta_actual]
        self._hist_idx: int = 0
        self._ultimo_listado: List[Path] = []
        self._ultimo_tipo: Optional[str] = None
        # Portapapeles lógico
        self.portapapeles: List[Path] = []
        # Ventanas Explorer (si COM disponible)
        self.exploradores: Dict[int, int] = {}
        self.explorador_activo: Optional[int] = None
        self._refrescar_exploradores_inicial()
        # Diagnóstico
        self.modo_diagnostico: bool = False
        # Contexto de selección guiada (reemplaza _pending_action)
        self._seleccion_ctx: Dict[str, str] = {}
        
    def obtener_ruta_por_indice(self, indice: int) -> Optional[Path]:
        """
        Recupera la ruta física (Path) de un archivo o carpeta basándose 
        en el índice numérico del último listado generado.
        """
        # Verificamos que exista un listado previo y que el índice sea válido
        if not self._ultimo_listado:
            return None
            
        # El usuario dice "uno" (índice 1), pero la lista en Python empieza en 0
        idx_ajustado = indice - 1
        
        if 0 <= idx_ajustado < len(self._ultimo_listado):
            return self._ultimo_listado[idx_ajustado]
            
        return None

    # ---------- Menú interactivo ----------
    def ofrecer_accion_sobre_resultado(self, model=None):
        """Ofrece acciones sobre el último listado de archivos/carpetas (voz-only)."""
        if not self._ultimo_listado:
            hablar("No hay resultados para seleccionar.")
            return

        intentos_fallidos = 0
        while True:
            hablar("¿Qué archivo o carpeta quieres seleccionar? Di el número, el nombre, 'navegar' o 'salir'.")
            try:
                seleccion = _escuchar(model)
            except Exception:
                intentos_fallidos += 1
                if intentos_fallidos >= 2:
                    hablar("No te entendí, cancelo la selección.")
                    return
                hablar("No te entendí, repito la pregunta.")
                continue
            seleccion = _normalize(seleccion)

            # --- salir ---
            if seleccion in ("salir", "exit", "0"):
                hablar("Saliendo de la selección.")
                return

            # --- navegar a otra carpeta ---
            if seleccion in ("navegar", "volver", "cambiar carpeta"):
                hablar("Muy bien, dime a qué carpeta quieres ir.")
                try:
                    destino = _escuchar(model)
                except Exception:
                    hablar("No te entendí, cancelo la navegación.")
                    return
                destino = _normalize(destino)
                if destino:
                    self.abrir_carpeta(destino)
                return

            # --- resolver selección ---
            elegido = None
            try:
                idx = int(seleccion) - 1
                if 0 <= idx < len(self._ultimo_listado):
                    elegido = self._ultimo_listado[idx]
            except ValueError:
                num = _palabra_a_numero(seleccion)
                if num is not None and 1 <= num <= len(self._ultimo_listado):
                    elegido = self._ultimo_listado[num - 1]
                else:
                    elegido = self._resolver_seleccion(seleccion)

            if not elegido:
                hablar("No encontré ese elemento.")
                continue

            # --- pedir acción ---
            intentos_accion = 0
            while True:
                hablar("¿Qué quieres hacer? Puedes decir abrir, copiar, pegar, mover, duplicar, renombrar, eliminar o fondo.")
                try:
                    accion = _escuchar(model)
                except Exception:
                    intentos_accion += 1
                    if intentos_accion >= 2:
                        hablar("No te entendí, cancelo la acción.")
                        return
                    hablar("No te entendí, repito la pregunta.")
                    continue
                accion = _normalize(accion)

                # --- ejecutar acción ---
                if "abr" in accion:
                    try:
                        if elegido.is_dir():
                            self.entrar(elegido.name)
                        else:
                            os.startfile(str(elegido))
                        hablar("Abierto.")
                    except Exception as ex:
                        hablar(f"No pude abrirlo: {ex}")
                    return
                elif "copi" in accion:
                    self.copiar_a_portapapeles(elegido.name)
                    return
                elif "pega" in accion:
                    self.pegar_portapapeles()
                    return
                elif "muev" in accion:
                    hablar("¿A qué carpeta lo quieres mover?")
                    try:
                        destino = _escuchar(model)
                    except Exception:
                        hablar("No te entendí, cancelo el movimiento.")
                        return
                    destino = _normalize(destino)
                    self.mover(elegido.name, destino)
                    return
                elif "duplic" in accion:
                    self.duplicar(elegido.name)
                    return
                elif "renombr" in accion:
                    hablar("Dime el nuevo nombre")
                    try:
                        nuevo = _escuchar(model)
                    except Exception:
                        hablar("No te entendí, cancelo el renombrado.")
                        return
                    self.renombrar(elegido.name, nuevo)
                    return
                elif "elim" in accion or "borr" in accion:
                    self.eliminar(elegido.name)
                    return
                elif "fondo" in accion and elegido.is_file():
                    self.poner_como_fondo(elegido.name)
                    return
                else:
                    hablar("No entendí la acción.")

    # ---------- Exploradores (COM) ----------
    def _refrescar_exploradores_inicial(self):
        if not HAVE_WIN32COM:
            return
        for i, w in enumerate(_shell_windows(), 1):
            self.exploradores[i] = w["hwnd"]
        fg, cls = _get_foreground_window_class()
        if _is_explorer_hwnd(fg or 0):
            for i, hwnd in self.exploradores.items():
                if hwnd == fg:
                    self.explorador_activo = i

    def _actualizar_carpeta_desde_explorador(self):
        """Actualiza self.carpeta_actual leyendo la ruta real del explorador activo (si COM está disponible)."""
        if not HAVE_WIN32COM or not self.explorador_activo:
            return
        hwnd = self.exploradores.get(self.explorador_activo)
        com = _shell_find_by_hwnd(hwnd)
        if not com:
            return
        try:
            folder = com.Document.Folder.Self.Path
            if folder:
                self.carpeta_actual = Path(folder)
        except Exception:
            pass

    def _asignar_id_a_hwnd(self, hwnd: int) -> int:
        # Limpia ventanas muertas
        vivos = {}
        for i, h in self.exploradores.items():
            if user32.IsWindow(h):
                vivos[i] = h
        self.exploradores = vivos
        # Si ya existe, devolver su id
        for i, h in self.exploradores.items():
            if h == hwnd:
                return i
        # Siguiente id libre
        new_id = 1
        while new_id in self.exploradores:
            new_id += 1
        self.exploradores[new_id] = hwnd
        return new_id

    def _hwnd_para_id(self, idx: int) -> Optional[int]:
        hwnd = self.exploradores.get(idx)
        if hwnd and user32.IsWindow(hwnd):
            return hwnd
        if idx in self.exploradores:
            del self.exploradores[idx]
        return None

    def _abrir_nuevo_explorador(self, target: Union[Path, str]) -> Optional[int]:
        prev = [w["hwnd"] for w in _shell_windows()] if HAVE_WIN32COM else []
        _open_new_explorer(target)
        hwnd_new = _ensure_new_explorer_and_get_hwnd(prev) if HAVE_WIN32COM else None
        if hwnd_new:
            new_id = self._asignar_id_a_hwnd(hwnd_new)
            self.explorador_activo = new_id
            _focus_hwnd(hwnd_new, maximizar=True)
            if isinstance(target, Path):
                self._set_carpeta(target, anunciar=False)
            hablar(f"Explorador {new_id} abierto en {target}.")
            return hwnd_new
        else:
            # Sin COM, no podemos identificar el hwnd. Igual damos feedback.
            if isinstance(target, Path):
                self._set_carpeta(target, anunciar=False)
            hablar("Explorador abierto.")
            return None

    def _navegar_en_explorador(self, hwnd: int, target: Union[Path, str]) -> bool:
        if _shell_navigate_hwnd(hwnd, target):
            if isinstance(target, Path):
                self._set_carpeta(target, anunciar=False)
            return True
        # Fallback: abrir otro explorer
        _open_new_explorer(target)
        if isinstance(target, Path):
            self._set_carpeta(target, anunciar=False)
        return False

    def _abrir_o_navegar(self, target: Union[Path, str], explorador_objetivo: Optional[int] = None):
        if explorador_objetivo is not None:
            hwnd = self._hwnd_para_id(explorador_objetivo)
            if hwnd:
                _focus_hwnd(hwnd)
                self._navegar_en_explorador(hwnd, target)
                self.explorador_activo = explorador_objetivo
                return
            else:
                self._abrir_nuevo_explorador(target)
                return
        fg, cls = _get_foreground_window_class()
        if _is_explorer_hwnd(fg or 0):
            self._navegar_en_explorador(fg, target)
            eid = self._asignar_id_a_hwnd(fg)
            self.explorador_activo = eid
            return
        self._abrir_nuevo_explorador(target)

    def _cerrar_explorador_id(self, idx: int):
        hwnd = self._hwnd_para_id(idx)
        if hwnd and user32.IsWindow(hwnd):
            user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
            hablar(f"Explorador {idx} cerrado.")
            if idx in self.exploradores:
                del self.exploradores[idx]
            if self.explorador_activo == idx:
                self.explorador_activo = None
        else:
            hablar(f"No se pudo cerrar el explorador {idx} (no existe o ya está cerrado).")

    def _cerrar_explorador_actual(self):
        if self.explorador_activo:
            self._cerrar_explorador_id(self.explorador_activo)
            return
        fg, _ = _get_foreground_window_class()
        if _is_explorer_hwnd(fg or 0):
            # Buscar su id mapeado
            for idx, hwnd in list(self.exploradores.items()):
                if hwnd == fg:
                    self._cerrar_explorador_id(idx)
                    return
            # Si no está mapeado, cerrar igual
            user32.PostMessageW(fg, 0x0010, 0, 0)
            hablar("Explorador actual cerrado.")
        else:
            hablar("No hay explorador activo para cerrar.")

    # ---------- Carpeta actual e historial ----------
    def _set_carpeta(self, nueva: Path, anunciar: bool = True) -> bool:
        if not isinstance(nueva, Path):
            return True  # 'shell:...' no cambia carpeta_actual
        if not nueva.exists() and not str(nueva).endswith(":/"):
            hablar(f"No encuentro la carpeta o unidad: {nueva}")
            return False
        self.carpeta_actual = nueva.resolve() if nueva.exists() else nueva
        if self._hist_idx < len(self.historial) - 1:
            self.historial = self.historial[: self._hist_idx + 1]
        self.historial.append(self.carpeta_actual)
        self._hist_idx += 1
        if anunciar:
            hablar(f"Carpeta actual: {self.carpeta_actual}")
        return True

    def abrir_carpeta(self, alias_o_ruta: str, explorador_obj: Optional[int] = None):
        target = _resolver_ruta(alias_o_ruta, base=self.carpeta_actual)

        if isinstance(target, Path) and target.exists() and target.is_dir():
            self._abrir_o_navegar(target, explorador_obj)
            return

        # --- Fallback si no encuentra: listar subcarpetas actuales y preparar selección ---
        try:
            subcarpetas = [e for e in self.carpeta_actual.iterdir() if e.is_dir()]
        except Exception:
            subcarpetas = []
        if not subcarpetas:
            hablar("No encontré esa carpeta y aquí no hay subcarpetas.")
            return

        self._ultimo_listado = sorted(subcarpetas, key=lambda p: p.name.lower())
        self._seleccion_ctx = {"accion": "abrir_carpeta"}
        hablar("No encontré esa carpeta, pero estas son las disponibles. Dime el número de la lista.")
        for i, c in enumerate(self._ultimo_listado[:10], 1):
            hablar(f"{i}. {c.name}")

    def entrar(self, subcarpeta: str, explorador_obj: Optional[int] = None):
        destino = (self.carpeta_actual / subcarpeta).resolve()
        self._abrir_o_navegar(destino, explorador_obj)

    def arriba(self):
        parent = self.carpeta_actual.parent
        self._abrir_o_navegar(parent)

    def atras(self):
        fg, _ = _get_foreground_window_class()
        if _is_explorer_hwnd(fg or 0) and HAVE_WIN32COM:
            w = _shell_find_by_hwnd(fg)
            if w:
                try:
                    w.GoBack()
                    return
                except Exception:
                    pass
        if self._hist_idx > 0:
            self._hist_idx -= 1
            destino = self.historial[self._hist_idx]
            self._abrir_o_navegar(destino)
        else:
            hablar("No hay historial hacia atrás.")

    def adelante(self):
        fg, _ = _get_foreground_window_class()
        if _is_explorer_hwnd(fg or 0) and HAVE_WIN32COM:
            w = _shell_find_by_hwnd(fg)
            if w:
                try:
                    w.GoForward()
                    return
                except Exception:
                    pass
        if self._hist_idx < len(self.historial) - 1:
            self._hist_idx += 1
            destino = self.historial[self._hist_idx]
            self._abrir_o_navegar(destino)
        else:
            hablar("No hay historial hacia adelante.")

    # ---------- Selección / acciones ----------
    def _resolver_seleccion(self, nombre_o_indice: str) -> Optional[Path]:
        """
        Primero intenta encontrar el archivo/carpeta directamente en la carpeta_actual.
        Si no lo encuentra:
          - Lista automáticamente el contenido
          - Pide al usuario que seleccione por número/nombre en un segundo comando
        """
        s = _normalize(nombre_o_indice)

        # --- Caso: número directo (palabra o dígito) respecto al último listado ---
        num = _palabra_a_numero(s)
        if num is not None and self._ultimo_listado:
            idx = num - 1
            if 0 <= idx < len(self._ultimo_listado):
                return self._ultimo_listado[idx]

        # --- Buscar por nombre directo en carpeta_actual ---
        candidato = self.carpeta_actual / nombre_o_indice
        if candidato.exists():
            return candidato

        try:
            for e in self.carpeta_actual.iterdir():
                if _normalize(e.name) == s or _normalize(e.name).startswith(s):
                    return e
        except Exception:
            pass

        # --- Si no encuentra nada: listar y avisar ---
        try:
            items = list(self.carpeta_actual.iterdir())
        except Exception:
            items = []
        if not items:
            hablar("No encontré elementos en la carpeta actual.")
            return None

        self._ultimo_listado = sorted(items, key=lambda p: p.name.lower())
        hablar("No encontré ese archivo, pero estos son los elementos disponibles. Dime el número que deseas.")
        for i, p in enumerate(self._ultimo_listado[:10], 1):
            tipo = "carpeta" if p.is_dir() else "archivo"
            hablar(f"{i}. {p.name} ({tipo})")
        return None

    def copiar_a_portapapeles(self, nombre_o_indice: str):
        p = self._resolver_seleccion(nombre_o_indice)
        if not p:
            hablar("No pude identificar el elemento a copiar.")
            return
        self.portapapeles = [p]
        hablar(f"{p.name} copiado al portapapeles.")

    def pegar_portapapeles(self, destino_alias: Optional[str] = None):
        if not self.portapapeles:
            hablar("El portapapeles está vacío.")
            return
        destino = self.carpeta_actual if not destino_alias else _resolver_ruta(destino_alias, base=self.carpeta_actual)
        if not isinstance(destino, Path):
            hablar("El destino no es una carpeta válida.")
            return
        destino.mkdir(parents=True, exist_ok=True)
        for p in self.portapapeles:
            nuevo = nombre_unico(str(destino / p.name))
            try:
                if p.is_dir():
                    shutil.copytree(str(p), nuevo)
                else:
                    shutil.copy2(str(p), nuevo)
                hablar(f"Pegado {p.name} en {destino.name}.")
            except Exception as ex:
                hablar(f"No pude pegar {p.name}: {ex}")

    def duplicar(self, nombre_o_indice: str):
        p = self._resolver_seleccion(nombre_o_indice)
        if not p:
            hablar("No pude identificar el elemento a duplicar.")
            return
        nuevo = nombre_unico(str(p.parent / p.name))
        try:
            if p.is_dir():
                shutil.copytree(str(p), nuevo)
            else:
                shutil.copy2(str(p), nuevo)
            hablar(f"Duplicado {p.name} como {Path(nuevo).name}.")
        except Exception as ex:
            hablar(f"No pude duplicar {p.name}: {ex}")

    def mover(self, element_name: str, destination_folder: str):
        destino = _resolver_ruta(destination_folder, base=self.carpeta_actual)
        if not isinstance(destino, Path):
            hablar("El destino no es una carpeta válida.")
            return
        destino.mkdir(parents=True, exist_ok=True)

        src = self._resolver_seleccion(element_name)
        if not src:
            hablar("No pude identificar el archivo/carpeta a mover.")
            return

        try:
            nuevo = nombre_unico(str(destino / src.name))
            shutil.move(str(src), nuevo)
            hablar(f"Movido {src.name} a {destino.name}.")
        except Exception as ex:
            hablar(f"No pude mover {src.name}: {ex}")

    def abrir(self, nombre_o_indice: str):
        """
        Abre un elemento (archivo o carpeta) por nombre exacto / prefijo / índice del último listado.
        - Si es carpeta: navega a esa carpeta en el Explorer activo (o abre uno nuevo).
        - Si es archivo: lo abre con la app predeterminada.
        """
        elegido = self._resolver_seleccion(nombre_o_indice)
        if not elegido:
            # fallback: intentar ruta directa relativa a carpeta_actual
            candidato = self.carpeta_actual / nombre_o_indice
            if candidato.exists():
                elegido = candidato

        if not elegido:
            hablar("No pude identificar el elemento a abrir.")
            return

        try:
            if elegido.is_dir():
                self.entrar(elegido.name)
            else:
                os.startfile(str(elegido))
                hablar(f"Abierto {elegido.name}.")
        except Exception as ex:
            hablar(f"No pude abrirlo: {ex}")

    def renombrar(self, old_name: str, new_name: str):
        src = self._resolver_seleccion(old_name)
        if not src:
            hablar("No pude identificar el archivo/carpeta a renombrar.")
            return
        try:
            dst = src.with_name(new_name)
            src.rename(dst)
            hablar(f"Renombrado {src.name} a {dst.name}.")
        except Exception as ex:
            hablar(f"No pude renombrar {old_name}: {ex}")

    def eliminar(self, element_name: str):
        src = self._resolver_seleccion(element_name)
        if not src:
            hablar("No pude identificar el elemento a eliminar.")
            return
        if _send_to_recycle_bin(str(src)):
            hablar(f"Enviado a la papelera: {src.name}.")
        else:
            hablar("No pude enviar a la papelera.")

    def vaciar_papelera(self):
        if _empty_recycle_bin():
            hablar("Papelera vaciada.")
        else:
            hablar("No pude vaciar la papelera.")

    def poner_como_fondo(self, nombre_o_indice: str):
        src = self._resolver_seleccion(nombre_o_indice)
        if not src or not src.is_file():
            hablar("No pude identificar la imagen.")
            return
        if src.suffix.lower() not in EXTS["imagenes"]:
            hablar("Ese archivo no parece ser una imagen compatible.")
            return
        if _set_wallpaper(str(src)):
            hablar(f"Fondo de escritorio actualizado: {src.name}.")
        else:
            hablar("No pude cambiar el fondo.")

    # ---------- Procesador de comandos de voz ----------
    def _extraer_explorador_indicado(self, c: str) -> Optional[int]:
        c = _normalize(c)
        m = re.search(r"explorador\s+(\d+)", c)
        if m:
            return int(m.group(1))
        palabras = {"uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5}
        for w, num in palabras.items():
            if re.search(rf"explorador\s+{w}\b", c):
                return num
        return None

    def _intenta_resolver_seleccion_ctx(self, c: str) -> bool:
        """Si hay una selección pendiente (p.ej. abrir_carpeta) e ingresan un número/nombre, ejecútala."""
        if not self._seleccion_ctx or not self._ultimo_listado:
            return False
        # Número (palabra o dígito)
        num = _palabra_a_numero(c)
        elegido: Optional[Path] = None
        if num is not None:
            idx = num - 1
            if 0 <= idx < len(self._ultimo_listado):
                elegido = self._ultimo_listado[idx]
        if not elegido:
            # nombre
            elegido = self._resolver_seleccion(c)
        if not elegido:
            return False
        accion = self._seleccion_ctx.get("accion")
        self._seleccion_ctx = {}
        if accion == "abrir_carpeta" and elegido.is_dir():
            self.entrar(elegido.name)
            hablar("Abierto.")
            return True
        return False

    def procesar_comando(self, comando: str, model=None):
        c = _normalize(comando)
        if self.modo_diagnostico:
            print(f"[DIAG] Comando normalizado: {c}")

        # --- 0. Si hay selección pendiente, intenta resolver con este comando ---
        if self._intenta_resolver_seleccion_ctx(c):
            if self.modo_diagnostico:
                print("[DIAG] Rama: selección pendiente resuelta")
            return

        # --- 1. Explorador: cerrar/abrir/cambiar foco ---
        if any(tok in c for tok in ("cierra explorador", "cerrar explorador", "si era explorador", "tierra explorador")):
            idx = self._extraer_explorador_indicado(c)
            if idx:
                self._cerrar_explorador_id(idx)
            else:
                self._cerrar_explorador_actual()
            if self.modo_diagnostico:
                print("[DIAG] Rama: cerrar explorador")
            return
        if re.search(r"^abre\s+explorador(\s+(\d+|uno|dos|tres|cuatro|cinco))?$", c):
            idx = self._extraer_explorador_indicado(c)
            if idx:
                hwnd = self._hwnd_para_id(idx)
                if hwnd and _focus_hwnd(hwnd):
                    self.explorador_activo = idx
                    hablar(f"Explorador activo cambiado a {idx}.")
                else:
                    hablar(f"No existe el explorador {idx}.")
            else:
                self._abrir_nuevo_explorador(Path.home())
            if self.modo_diagnostico:
                print("[DIAG] Rama: abrir/cambiar explorador")
            return

        # --- 2. Navegación directa ---
        if any(tok in c for tok in ("atras", "atrás")):
            self.atras();
            if self.modo_diagnostico:
                print("[DIAG] Rama: atrás")
            return
        if "adelante" in c:
            self.adelante();
            if self.modo_diagnostico:
                print("[DIAG] Rama: adelante")
            return
        if any(tok in c for tok in ("arriba", "sube")):
            self.arriba();
            if self.modo_diagnostico:
                print("[DIAG] Rama: arriba")
            return

        # --- 3. Acciones directas (copiar/mover/duplicar/renombrar/eliminar/fondo) ---
        # Copiar por tipo
        m = re.search(r"copia\s+(todas|todos)\s+las?\s+(imagenes|imágenes|documentos|videos|musica|música)\s+de\s+(.+)\s+a\s+(.+)", c)
        if m:
            tipo = _normalize(m.group(2))
            self.copiar_archivos(tipo, m.group(3).strip(), m.group(4).strip())
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: copiar por tipo, tipo={tipo}")
            return
        # Copiar archivo específico
        m = re.search(r"^copia\s+(.+?)\s+de\s+(.+?)\s+a\s+(.+)$", c)
        if m:
            self.copiar_archivo_especifico(m.group(1).strip(), m.group(2).strip(), m.group(3).strip())
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: copiar archivo específico")
            return
        # Copiar simple: "copia X a Y"
        m = re.search(r"^copia\s+(.+?)\s+a\s+(.+)$", c)
        if m:
            self.copiar_elemento_simple(m.group(1).strip(), m.group(2).strip())
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: copiar simple")
            return
        # Mover
        m = re.search(r"^(mueve|mover)\s+(.+?)\s+a\s+(.+)$", c)
        if m:
            self.mover(m.group(2).strip(), m.group(3).strip())
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: mover")
            return
        # Duplicar
        m = re.search(r"^duplica(r)?\s+(.+)$", c)
        if m:
            self.duplicar(m.group(2).strip())
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: duplicar")
            return
        # Renombrar (soporta "renombrar", "renombrada", "rename")
        m = re.search(r"^(renombra(r)?|renombrar|renombrada|rename)\s+(.+?)\s+a\s+(.+)$", c)
        if m:
            self.renombrar(m.group(3).strip(), m.group(4).strip())
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: renombrar")
            return
        # Eliminar / papelera
        m = re.search(r"^(elimina|borra)\s+(.+)$", c)
        if m:
            self.eliminar(m.group(2).strip())
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: eliminar")
            return
        if any(tok in c for tok in ("vacia la papelera", "vacía la papelera")):
            self.vaciar_papelera()
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: vaciar papelera")
            return
        # Fondo de pantalla
        m = re.search(r"(pon|poner)\s+(la\s+)?imagen\s+(.+)\s+(como\s+)?fondo", c)
        if m:
            self.poner_como_fondo(m.group(3).strip())
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: fondo de pantalla")
            return

        # --- 4. Abrir archivo/carpeta ---
        m = re.search(r"abre(r)?\s+(archivo|carpeta)?\s*(.+)", c)
        if m:
            tipo = m.group(2)
            target = m.group(3).strip()
            if tipo == "carpeta":
                self.abrir_carpeta(target)
                if self.modo_diagnostico:
                    print(f"[DIAG] Rama: abrir carpeta, target={target}")
                return
            elif tipo == "archivo":
                elegido = self._resolver_seleccion(target)
                if elegido and elegido.is_file():
                    os.startfile(str(elegido))
                    hablar(f"Abierto {elegido.name}.")
                else:
                    hablar("No encontré el archivo solicitado.")
                if self.modo_diagnostico:
                    print(f"[DIAG] Rama: abrir archivo, target={target}")
                return
            else:
                elegido = self._resolver_seleccion(target)
                if elegido:
                    if elegido.is_dir():
                        self.abrir_carpeta(elegido.name)
                        if self.modo_diagnostico:
                            print(f"[DIAG] Rama: abrir carpeta (auto), target={target}")
                    else:
                        os.startfile(str(elegido))
                        hablar(f"Abierto {elegido.name}.")
                        if self.modo_diagnostico:
                            print(f"[DIAG] Rama: abrir archivo (auto), target={target}")
                else:
                    hablar("No encontré el elemento solicitado.")
                return

        # --- 5. Listados (archivos/carpetas/"qué hay aquí") ---
        if any(tok in c for tok in ("listar carpetas", "lista carpetas", "ver carpetas", "muestra carpetas", "mostrar carpetas", "que carpetas hay", "qué carpetas hay")):
            self.listar_carpetas()
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: listar carpetas")
            return
        if any(tok in c for tok in ("listar archivos", "lista archivos", "ver archivos", "muestra archivos", "mostrar archivos")):
            self.listar_archivos()
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: listar archivos")
            return
        if any(tok in c for tok in ("qué hay aquí", "que hay aqui", "qué hay aqui", "que hay aquí")):
            # Prioriza archivos, pero lee ambos
            self.listar_archivos()
            self.listar_carpetas()
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: que hay aqui")
            return

        # --- 6. Búsqueda ---
        m = re.search(r"busca(r)?\s+(.+?)(\s+en\s+subcarpetas|\s+recursivo)?$", c)
        if m:
            texto = m.group(2).strip()
            rec = bool(m.group(3))
            self.buscar(texto, en_subcarpetas=rec)
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: buscar, texto={texto}, recursivo={rec}")
            return

        # --- 7. Selección guiada (si estamos en flujo de listado) ---
        if any(tok in c for tok in ("seleccion de archivos", "selección de archivos")):
            self.listar_archivos()
            self.ofrecer_accion_sobre_resultado(model)
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: selección archivos")
            return
        if any(tok in c for tok in ("seleccion de carpetas", "selección de carpetas")):
            self.listar_carpetas()
            self.ofrecer_accion_sobre_resultado(model)
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: selección carpetas")
            return

        # --- 8. Alias de carpetas / unidades / shell ---
        kf = _known_folders()
        if c in kf:
            self._abrir_o_navegar(kf[c], self._extraer_explorador_indicado(c))
            if self.modo_diagnostico:
                print(f"[DIAG] Rama: alias carpeta/unidad, target={c}")
            return
        for alias in kf.keys():
            if _normalize(alias) in c:
                self._abrir_o_navegar(kf[alias], self._extraer_explorador_indicado(c))
                if self.modo_diagnostico:
                    print(f"[DIAG] Rama: alias parcial, alias={alias}")
                return

        # --- 9. Fallback ---
        hablar("No entendí ese comando de carpetas/archivos. Puedes decir 'lista archivos', 'abre carpeta descargas', 'copia archivo X a escritorio', etc.")
        if self.modo_diagnostico:
            print(f"[DIAG] Rama: fallback")

    # ---------- Listado / búsqueda ----------
    def listar_archivos(self, tipo: Optional[str] = None, carpeta_alias: Optional[str] = None, max_items: int = 50):
        self._actualizar_carpeta_desde_explorador()
        base_raw = self.carpeta_actual if not carpeta_alias else _resolver_ruta(carpeta_alias, base=self.carpeta_actual)
        if not isinstance(base_raw, Path):
            hablar("La ubicación indicada no es una carpeta del sistema de archivos.")
            return []
        base = base_raw
        if not base.exists():
            hablar(f"No encuentro la carpeta: {base}")
            return []
        try:
            items = [e for e in base.iterdir() if e.is_file() and (not tipo or _match_tipo(e.name, tipo))]
        except Exception:
            items = []
        items.sort(key=lambda p: p.name.lower())
        self._ultimo_listado = items[:max_items]
        self._ultimo_tipo = tipo
        if not items:
            hablar("No encontré archivos que coincidan.")
            return []
        hablar(f"Encontré {len(items)} archivo(s). Te digo hasta 10:")
        for i, p in enumerate(self._ultimo_listado[:10], 1):
            hablar(f"{i}. {p.name}")
        return self._ultimo_listado

    def listar_carpetas(self, carpeta_alias: Optional[str] = None, max_items: int = 50):
        self._actualizar_carpeta_desde_explorador()
        base_raw = self.carpeta_actual if not carpeta_alias else _resolver_ruta(carpeta_alias, base=self.carpeta_actual)
        if not isinstance(base_raw, Path):
            hablar("La ubicación indicada no es una carpeta del sistema de archivos.")
            return []
        base = base_raw
        if not base.exists():
            hablar(f"No encuentro la carpeta: {base}")
            return []
        try:
            folders = [e for e in base.iterdir() if e.is_dir()]
        except Exception:
            folders = []
        folders.sort(key=lambda p: p.name.lower())
        self._ultimo_listado = folders[:max_items]
        self._ultimo_tipo = "carpetas"
        if not folders:
            hablar("No hay subcarpetas aquí.")
            return []
        hablar("Subcarpetas (hasta 10):")
        for i, p in enumerate(self._ultimo_listado[:10], 1):
            hablar(f"{i}. {p.name}")
        return self._ultimo_listado

    def buscar(self, texto: str, en_subcarpetas: bool = False, max_items: int = 50):
        base = self.carpeta_actual
        if not isinstance(base, Path) or not base.exists():
            hablar("No puedo buscar en una ubicación no válida.")
            return []
        resultados: List[Path] = []
        pat = _normalize(texto)
        if en_subcarpetas:
            for root, dirs, files in os.walk(base):
                for f in files:
                    if pat in _normalize(f):
                        resultados.append(Path(root) / f)
                        if len(resultados) >= max_items:
                            break
                if len(resultados) >= max_items:
                    break
        else:
            try:
                for e in base.iterdir():
                    if e.is_file() and pat in _normalize(e.name):
                        resultados.append(e)
                        if len(resultados) >= max_items:
                            break
            except Exception:
                resultados = []
        self._ultimo_listado = resultados
        self._ultimo_tipo = "busqueda"
        if not resultados:
            hablar("No encontré coincidencias.")
            return []
        hablar("Coincidencias (hasta 10):")
        for i, p in enumerate(resultados[:10], 1):
            hablar(f"{i}. {p.name}")
        return resultados

    # ---------- Copiar / mover / renombrar de alto nivel ----------
    def copiar_elemento_simple(self, nombre_o_indice: str, destino_alias: str):
        """
        Copia un único elemento (por nombre/índice) desde la carpeta_actual hacia destino_alias.
        Equivalente a: 'copia X a Y' (sin 'de ORIGEN').
        """
        destino = _resolver_ruta(destino_alias, base=self.carpeta_actual)
        if not isinstance(destino, Path):
            hablar("El destino no es una carpeta válida.")
            return
        destino.mkdir(parents=True, exist_ok=True)

        # Asegurar listado si está vacío (para resolver por índice/alias)
        if not self._ultimo_listado:
            try:
                self._ultimo_listado = list(self.carpeta_actual.iterdir())
            except Exception:
                self._ultimo_listado = []

        src = self._resolver_seleccion(nombre_o_indice)
        if not src:
            # fallback: nombre literal dentro de la carpeta actual
            cand = self.carpeta_actual / nombre_o_indice
            if cand.exists():
                src = cand

        if not src:
            hablar("No pude identificar el archivo/carpeta a copiar.")
            return

        try:
            nuevo = nombre_unico(str(destino / src.name))
            if src.is_dir():
                shutil.copytree(str(src), nuevo)
            else:
                shutil.copy2(str(src), nuevo)
            hablar(f"Copiado {src.name} a {destino.name}.")
        except Exception as ex:
            hablar(f"No pude copiar {src.name}: {ex}")

    def copiar_archivos(self, tipo: str, origen_alias: str, destino_alias: str):
        origen = _resolver_ruta(origen_alias, base=self.carpeta_actual)
        destino = _resolver_ruta(destino_alias, base=self.carpeta_actual)
        if not isinstance(origen, Path) or not origen.exists():
            hablar(f"No encontré la carpeta de origen: {origen}")
            return
        if not isinstance(destino, Path):
            hablar("El destino no es una carpeta válida del sistema de archivos.")
            return
        destino.mkdir(parents=True, exist_ok=True)
        count = 0
        try:
            for e in origen.iterdir():
                if e.is_file() and _match_tipo(e.name, tipo):
                    try:
                        nuevo = nombre_unico(str(destino / e.name))
                        shutil.copy2(str(e), nuevo)
                        count += 1
                    except Exception as ex:
                        hablar(f"No pude copiar {e.name}: {ex}")
        except Exception as ex:
            hablar(f"No pude listar la carpeta de origen: {ex}")
        hablar(f"Copiados {count} archivo(s) de {getattr(origen, 'name', origen)} a {getattr(destino, 'name', destino)}.")

    def copiar_archivo_especifico(self, file_name: str, source_folder: str, destination_folder: str):
        origen = _resolver_ruta(source_folder, base=self.carpeta_actual)
        destino = _resolver_ruta(destination_folder, base=self.carpeta_actual)
        if not isinstance(destino, Path):
            hablar("El destino no es una carpeta válida.")
            return
        destino.mkdir(parents=True, exist_ok=True)

        if isinstance(origen, Path) and origen.exists():
            try:
                self._ultimo_listado = [e for e in origen.iterdir() if e.is_file()]
            except Exception:
                self._ultimo_listado = []

        src = self._resolver_seleccion(file_name)
        if not src:
            hablar("No pude identificar el archivo a copiar.")
            return
        try:
            nuevo = nombre_unico(str(destino / src.name))
            shutil.copy2(str(src), nuevo)
            hablar(f"Copiado {src.name} de {getattr(origen, 'name', origen)} a {getattr(destino, 'name', destino)}.")
        except Exception as ex:
            hablar(f"No pude copiar {file_name}: {ex}")
