# ==================================================
# nlp/intent_recognizer.py
# ✅ LISTO PARA COPIAR Y PEGAR (sin perder funciones)
#
# [PATCHES INCLUIDOS]
# 1) "abre explorador" -> intent: abrir_explorador (ya NO cae en abrir_carpeta)
# 2) "abrir archivo 1/uno/tres" / "archivo tres" -> intent: seleccionar_archivo (ya NO cae en abrir_app)
# 3) "todas las aplicaciones" -> intent: inicio_todos (coincide con tu dispatcher)
# ==================================================

from dataclasses import dataclass
from typing import Optional
import re

try:
    import joblib
except Exception:
    joblib = None


@dataclass
class IntentResult:
    intent_name: str
    confidence: float
    raw: Optional[dict] = None


# ==================================================
# === Palabras clave útiles ===
# ==================================================

OPEN_FOLDER_KEYWORDS = [
    r"\babre\s+(?:la\s+)?carpeta\b",
    r"\bentra\s+(?:a\s+)?(?:la\s+)?carpeta\b",
    r"\baccede\s+(?:a\s+)?(?:la\s+)?carpeta\b",
    r"\babre\b\s+(descargas|documentos|imagenes|imágenes|musica|música|videos|escritorio|onedrive)\b",
    r"\b(descargas|documentos|imagenes|imágenes|musica|música|videos|escritorio|onedrive)\b",  # un solo alias
    # [PATCH] ❌ QUITADO: explorador NO debe caer aquí
    # r"\babre\s+explorador\b",
    # r"^\s*explorador\s*$",
]

# ==================================================
# [PATCH] Explorador: NO debe caer en abrir_carpeta
# ==================================================
OPEN_EXPLORER_KEYWORDS = [
    r"\babre\s+(?:el\s+)?explorador(?:\s+de\s+archivos)?\b",
    r"\babrir\s+(?:el\s+)?explorador(?:\s+de\s+archivos)?\b",
    r"^\s*explorador\s*$",
    r"^\s*explorador\s+de\s+archivos\s*$",
]

LIST_FILES_KEYWORDS = [
    r"\blistar\s+archivos\b", r"\blista\s+archivos\b",
    r"\blista\s+de\s+archivos\b",
    r"\bver\s+archivos\b", r"\bmuestra\s+archivos\b", r"\bmostrar\s+archivos\b",
    r"\bque\s+archivos\s+hay\b", r"\bqué\s+archivos\s+hay\b",
    r"\bqué\s+hay\s+aquí\b", r"\bque\s+hay\s+aqui\b", r"\bque\s+hay\s+aqu[ií]\b",
]

COPY_SIMPLE_KEYWORDS = [r"\bcopia\s+.+?\s+a\s+.+"]

LIST_FOLDERS_KEYWORDS = [
    r"\blistar\s+carpetas\b", r"\blista\s+carpetas\b",
    r"\bver\s+carpetas\b", r"\bmuestra\s+carpetas\b", r"\bmostrar\s+carpetas\b",
    r"\bque\s+carpetas\s+hay\b", r"\bqué\s+carpetas\s+hay\b",
]

SEARCH_KEYWORDS = [
    r"\bbusca(?:r)?\s+.+", r"\bbuscar\s+.+", r"\bbusca\s+.+",
]

NAV_BACK_KEYWORDS = [r"\batras\b", r"\batrás\b"]
NAV_FWD_KEYWORDS = [r"\badelante\b"]
NAV_UP_KEYWORDS = [r"\barriba\b", r"\bsube\b"]

# === ayuda/comandos ===
HELP_KEYWORDS = [
    r"\bayuda\b",
    r"\bcomandos\b",
    r"\bmuestra\s+comandos\b",
    r"\bqué\s+puedo\s+hacer\b",
    r"\bque\s+puedo\s+hacer\b"
]

patterns = {
    "renombrar_elemento": [
        r"\brenombrar\b",
        r"\bre nombrar\b",
        r"\bred nombrar\b",
    ],
    "abrir_carpeta": [
        r"\babrir carpeta\b",
        r"\bentra(r)? en (la )?carpeta\b",
    ],
    "abrir_elemento": [
        r"\babrir archivo\b",
        r"\babrir el archivo\b",
    ],
    "copiar_elemento_simple": [
        r"\bcopia(r)?\b",
        r"\bcopiar archivos?\b",
    ],
    # ...
}

CLOSE_EXPLORER_KEYWORDS = [
    r"\bcierra\s+explorador\b", r"\bcerrar\s+explorador\b",
    r"\bsierra\s+explorador\b", r"\bsi\s+la\s+explorador\b",
    r"\bsi\s+era\s+explorador\b", r"\btierra\s+explorador\b"
]

# Acciones sobre archivos
COPY_SPECIFIC_KEYWORDS = [r"\bcopia\s+.+?\s+de\s+.+?\s+a\s+.+"]  # copia X de Y a Z
MOVE_KEYWORDS = [
    r"\bmueve\s+.+?\s+a\s+.+",
    r"\bmueve\s+\S+\s+\S+$"
]
DUPLICATE_KEYWORDS = [r"\bduplica(?:r)?\s+.+"]  # duplicar X
RENAME_KEYWORDS = [r"\brenombra(?:r)?\s+.+?\s+a\s+.+"]  # renombra X a Y
DELETE_KEYWORDS = [r"\b(?:elimina|borra)\s+.+"]  # borra X
WALLPAPER_KEYWORDS = [r"(?:pon|poner)\s+(?:la\s+)?imagen\s+.+\s+(?:como\s+)?fondo"]

CLIP_COPY_KEYWORDS = [r"\bcopia(?:r)?\s+al\s+portapapeles\s+.+", r"\bcopiar\s+.+\s+al\s+portapapeles\b"]
CLIP_PASTE_KEYWORDS = [r"\bpega(?:r)?\b", r"\bpega(?:r)?\s+en\s+.+"]

EMPTY_BIN_KEYWORDS = [r"\bvac[ií]a\s+la\s+papelera\b", r"\bvac[ií]ar\s+la\s+papelera\b"]

EMAIL_DELETE_KEYWORDS = [r"\bborra\s+mis\s+correos\b", r"\beliminar\s+correos\b"]

# ==================================================
# [PATCH] Abrir archivo por índice: "abrir archivo 1", "archivo tres"
# (Debe evaluarse ANTES de OPEN_APP_KEYWORDS)
# ==================================================
OPEN_FILE_NUMBER_KEYWORDS = [
    r"\babrir\s+(?:el\s+)?archivo\s+(?P<num>\d+|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)\b",
    r"\babre\s+(?:el\s+)?archivo\s+(?P<num>\d+|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)\b",
    r"^\s*archivo\s+(?P<num>\d+|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)\s*$",
]

# Selección por número (solo "uno", "dos", "3", etc.)
NUMBER_KEYWORDS = [
    r"^\s*(uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|\d+)\s*$"
]

# === abrir carpeta N ===
OPEN_FOLDER_NUMBER_KEYWORDS = [
    r"\babrir\s+carpeta\s+(?P<num>\d+|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)\b",
    r"^\s*carpeta\s+(?P<num>\d+|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)\s*$"
]

# === Intents de gestión de ventanas (coinciden con dispatcher) ===
WINDOW_INTENTS = {
    "listar ventanas": "listar_ventanas",
    "trae al frente": "traer_al_frente",
    "minimiza": "minimizar",
    "maximiza": "maximizar",
    "cierra": "cerrar",
    "forzar cierre": "forzar_cierre",
}

# === Menú Inicio / Win+X ===
OPEN_START_KEYWORDS = [
    r"\babrir inicio\b", r"\babre inicio\b",
    r"\babre el (men[uú]|inicio) de windows\b",
    r"\bmen[uú]\s+inicio\b"
]

ALL_APPS_KEYWORDS = [
    r"\btodas las aplicaciones\b", r"\btodas las apps\b",
    r"\bmu[eé]strame todas\b", r"\bver todas las aplicaciones\b"
]

OPEN_APP_KEYWORDS = [
    r"\babre\s+\S+", r"\babrir\s+\S+", r"\blanza\s+\S+"
]

MENU_RAPIDO_KEYWORDS = [
    r"\bmen[uú]\s+r[aá]pido\b",
    r"\bwin\s*[\+xX]\b", r"\babrir win\s*x\b"
]

# === Intents CIT (dictado inteligente de texto) ===
WRITE_NOTEPAD_KEYWORDS = [
    r"\bescribir\b.*bloc\s+de\s+notas",
    r"\babre\b.*bloc\s+de\s+notas\s+y\s+escribe",
    r"\banota\b.+",
    r"\bescribe\b.+\s+en\s+bloc\s+de\s+notas",
]

EXECUTE_CLI_KEYWORDS = [
    r"\bejecuta\b.+\b(cmd|terminal|consola|powershell)\b",
    r"\bejecuta\b.+",
    r"\bcorrer\b.+\bcomando\b",
    r"\babrir\b\s+(cmd|terminal|powershell)\b",
]


def _match_any(patterns_list, text: str) -> bool:
    return any(re.search(p, text, flags=re.IGNORECASE) for p in patterns_list)


def get_intent(text: str) -> IntentResult:
    t = (text or "").strip()

    # ==================================================
    # [PATCH] 0) Explorador primero (antes que carpetas/apps)
    # ==================================================
    if _match_any(OPEN_EXPLORER_KEYWORDS, t):
        return IntentResult("abrir_explorador", 0.95, {"via": "rules"})

    # 0) Selección directa por número (solo "uno", "dos", "3", etc.)
    if _match_any(NUMBER_KEYWORDS, t):
        return IntentResult("seleccionar_archivo", 0.95, {"via": "rules"})

    # abrir carpeta N
    for pat in OPEN_FOLDER_NUMBER_KEYWORDS:
        m = re.search(pat, t, flags=re.IGNORECASE)
        if m:
            num = m.group("num")
            return IntentResult("seleccionar_carpeta", 0.95, {"via": "rules", "folder_number": num})

    # 1) ACCIONES COMPUESTAS
    if _match_any(MOVE_KEYWORDS, t):
        return IntentResult("mover_elemento", 0.92, {"via": "rules"})
    if _match_any(RENAME_KEYWORDS, t):
        return IntentResult("renombrar_elemento", 0.92, {"via": "rules"})
    if _match_any(DELETE_KEYWORDS, t):
        return IntentResult("eliminar_elemento", 0.90, {"via": "rules"})
    if _match_any(COPY_SIMPLE_KEYWORDS, t):
        return IntentResult("copiar_elemento_simple", 0.88, {"via": "rules"})
    if _match_any(COPY_SPECIFIC_KEYWORDS, t):
        return IntentResult("copiar_archivo_especifico", 0.88, {"via": "rules"})
    if _match_any(DUPLICATE_KEYWORDS, t):
        return IntentResult("duplicar_elemento", 0.86, {"via": "rules"})
    if _match_any(WALLPAPER_KEYWORDS, t):
        return IntentResult("poner_como_fondo", 0.90, {"via": "rules"})

    # 2) Cerrar explorador
    if _match_any(CLOSE_EXPLORER_KEYWORDS, t):
        return IntentResult("cerrar_explorador", 0.90, {"via": "rules"})

    # 3) Navegación
    if _match_any(NAV_BACK_KEYWORDS, t):
        return IntentResult("navegar_atras", 0.90, {"via": "rules"})
    if _match_any(NAV_FWD_KEYWORDS, t):
        return IntentResult("navegar_adelante", 0.90, {"via": "rules"})
    if _match_any(NAV_UP_KEYWORDS, t):
        return IntentResult("navegar_arriba", 0.90, {"via": "rules"})

    # 4) Buscar
    if _match_any(SEARCH_KEYWORDS, t):
        return IntentResult("buscar_elemento", 0.80, {"via": "rules"})

    # 4.1) Listar archivos
    if _match_any(LIST_FILES_KEYWORDS, t):
        return IntentResult("listar_archivos", 0.80, {"via": "rules"})

    # 4.2) Listar carpetas
    if _match_any(LIST_FOLDERS_KEYWORDS, t):
        return IntentResult("listar_carpetas", 0.80, {"via": "rules"})

    # 5) Portapapeles
    if _match_any(CLIP_COPY_KEYWORDS, t):
        return IntentResult("copiar_a_portapapeles", 0.80, {"via": "rules"})
    if _match_any(CLIP_PASTE_KEYWORDS, t):
        return IntentResult("pegar_del_portapapeles", 0.80, {"via": "rules"})

    # 6) Papelera
    if _match_any(EMPTY_BIN_KEYWORDS, t):
        return IntentResult("vaciar_papelera", 0.90, {"via": "rules"})

    # 7) Correos
    if _match_any(EMAIL_DELETE_KEYWORDS, t):
        return IntentResult("borrar_correo", 0.85, {"via": "rules"})

    # 8) Abrir carpeta (alias)
    if _match_any(OPEN_FOLDER_KEYWORDS, t):
        return IntentResult("abrir_carpeta", 0.90, {"via": "rules"})

    # 9) Intents de ventanas
    for key, intent_name in WINDOW_INTENTS.items():
        if re.search(rf"\b{key}\b", t, flags=re.IGNORECASE):
            return IntentResult(intent_name, 0.93, {"via": "rules"})

    # 9.1) Variantes adicionales
    if re.search(r"\btrae(?:r|n)?\s+(?:al\s+)?frente\b", t, flags=re.IGNORECASE) \
       or re.search(r"\btrae(?:r|n)?\s+en\s*frente\b", t, flags=re.IGNORECASE) \
       or re.search(r"\btrae(?:r|n)?\s+enfrente\b", t, flags=re.IGNORECASE):
        return IntentResult("traer_al_frente", 0.93, {"via": "rules"})
    if re.search(r"\bminimi(?:za|zar)\b", t, flags=re.IGNORECASE):
        return IntentResult("minimizar", 0.93, {"via": "rules"})
    if re.search(r"\bmaximi(?:za|zar)\b", t, flags=re.IGNORECASE):
        return IntentResult("maximizar", 0.93, {"via": "rules"})
    if re.search(r"\bcierr?a?\b", t, flags=re.IGNORECASE):
        return IntentResult("cerrar", 0.93, {"via": "rules"})
    if re.search(r"\bforzar\s+cierre\b", t, flags=re.IGNORECASE):
        return IntentResult("forzar_cierre", 0.93, {"via": "rules"})

    # 10) Menú Inicio / Win+X
    if _match_any(OPEN_START_KEYWORDS, t):
        return IntentResult("abrir_inicio", 0.95, {"via": "rules"})

    # [PATCH] antes regresaba "todas_aplicaciones" (no existe en tu dispatcher)
    if _match_any(ALL_APPS_KEYWORDS, t):
        return IntentResult("inicio_todos", 0.95, {"via": "rules"})

    # ==================================================
    # [PATCH] Abrir archivo por número ANTES de abrir_app
    # ==================================================
    for pat in OPEN_FILE_NUMBER_KEYWORDS:
        m = re.search(pat, t, flags=re.IGNORECASE)
        if m:
            num = m.group("num")
            return IntentResult("seleccionar_archivo", 0.95, {"via": "rules", "file_number": num})

    if _match_any(OPEN_APP_KEYWORDS, t):
        return IntentResult("abrir_app", 0.92, {"via": "rules"})

    if _match_any(MENU_RAPIDO_KEYWORDS, t):
        return IntentResult("menu_rapido", 0.92, {"via": "rules"})

    # 11) CIT
    if _match_any(WRITE_NOTEPAD_KEYWORDS, t):
        return IntentResult("escribir_en_bloc_de_notas", 0.90, {"via": "rules"})
    if _match_any(EXECUTE_CLI_KEYWORDS, t):
        return IntentResult("ejecutar_comando_cli", 0.90, {"via": "rules"})

    # 12) Ayuda/Comandos
    if _match_any(HELP_KEYWORDS, t):
        return IntentResult("ayuda", 0.95, {"via": "rules"})

    # Default
    return IntentResult("desconocida", 0.0, {"via": "rules"})
