import re
import unicodedata
from typing import Dict, Any

# ------------------------
# Diccionarios base
# ------------------------
NUM_WORDS = {
    "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
    "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10,
    "primero": 1, "segundo": 2, "tercero": 3, "cuarto": 4, "quinto": 5,
}

ALIASES_FOLDERS = {
    "descargas": "descargas",
    "documentos": "documentos",
    "imagenes": "imagenes",
    "imágenes": "imagenes",
    "musica": "musica",
    "música": "musica",
    "videos": "videos",
    "escritorio": "escritorio",
    "onedrive": "onedrive",
}

# Alias de aplicaciones (para normalizar nombres ambiguos de Vosk)
APP_ALIASES = {
    "spotify": [
        "spotify", "spoty", "spoti", "es pot y", "sport fae", "es ti fae",
        "es patty fay", "es por y fae", "es pot y fray", "es pot y fay"
    ],
    "chrome": [
        "chrome", "google", "gogle", "gugu", "chom", "crome"
    ],
    "explorador": [
        "explorador", "explorer", "archivos", "mis documentos", "descargas"
    ],
    "vscode": [
        "visual studio code", "visual code", "visual court", "vscode"
    ],
}

# ------------------------
# Helpers
# ------------------------
def _normalize(s: str) -> str:
    """Convierte texto a minúsculas, sin acentos y colapsa espacios."""
    s = s.lower().strip()
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s)

def _extract_number(text: str):
    m = re.search(r"\b(?:n[úu]mero\s*)?(\d{1,3})\b", text, re.IGNORECASE)
    if m:
        return int(m.group(1))
    for w, n in NUM_WORDS.items():
        if re.search(rf"\b{w}\b", text, re.IGNORECASE):
            return n
    return None

def _extract_name(text: str):
    # Texto entre comillas
    m = re.search(r"['\"]([^'\"]+)['\"]", text)
    if m:
        return m.group(1).strip()
    return None

def _extract_folder(text: str):
    # Busca alias conocidos
    for k, v in ALIASES_FOLDERS.items():
        if re.search(rf"\b{k}\b", text, re.IGNORECASE):
            return v
    # "carpeta X"
    m = re.search(r"carpeta\s+([A-Za-z0-9ÁÉÍÓÚáéíóúüÜñÑ\-_ ]+)", text, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return None

def _normalize_app(app: str) -> str:
    """Normaliza un nombre de aplicación según alias definidos."""
    app_low = _normalize(app)
    for canonical, variants in APP_ALIASES.items():
        for v in variants:
            if v in app_low:
                return canonical
    return app_low

# ------------------------
# Función principal
# ------------------------
def extract_entities(text: str, intent_name: str) -> Dict[str, Any]:
    entities: Dict[str, Any] = {}
    t = _normalize(text)

    # --- Seleccionar archivo ---
    if intent_name == "seleccionar_archivo":
        entities["file_number"] = _extract_number(t)
        entities["file_name"] = _extract_name(t)

    # --- Abrir carpeta ---
    elif intent_name == "abrir_carpeta":
        entities["folder_name"] = _extract_folder(t)

    # --- Copiar archivo específico ---
    elif intent_name == "copiar_archivo_especifico":
        if " de " in t and " a " in t:
            try:
                base, dest = t.split(" a ", 1)
                file_name, source_folder = base.replace("copia", "").strip().split(" de ", 1)
                entities["file_name"] = file_name.strip()
                entities["source_folder"] = source_folder.strip()
                entities["destination_folder"] = dest.strip()
            except Exception:
                pass

    elif intent_name == "copiar_elemento_simple":
        if " a " in t:
            partes = t.split(" a ", 1)
            entities["element_name"] = partes[0].replace("copia", "").strip()
            entities["destination_folder"] = partes[1].strip()

    # --- Copiar por tipo ---
    elif intent_name == "copiar_por_tipo":
        m = re.search(r"(imagenes|imágenes|documentos|videos|musica|música)", t)
        if m and " de " in t and " a " in t:
            try:
                tipo = m.group(1)
                base, dest = t.split(" a ", 1)
                _, source_folder = base.split(" de ", 1)
                entities["file_type"] = tipo
                entities["source_folder"] = source_folder.strip()
                entities["destination_folder"] = dest.strip()
            except Exception:
                pass

    # --- Mover ---
    elif intent_name == "mover_elemento":
        if " a " in t:
            parts = t.split(" a ", 1)
            entities["element_name"] = parts[0].replace("mueve", "").strip()
            entities["destination_folder"] = parts[1].strip()
        else:
            parts = t.replace("mueve", "").strip().split()
            if len(parts) >= 2:
                entities["element_name"] = parts[0]
                entities["destination_folder"] = parts[1]

    # --- Renombrar ---
    elif intent_name == "renombrar_elemento":
        if " a " in t:
            parts = t.split(" a ", 1)
            entities["old_name"] = parts[0].replace("renombra", "").strip()
            entities["new_name"] = parts[1].strip()

    # --- Eliminar ---
    elif intent_name == "eliminar_elemento":
        m = re.search(r"(?:elimina|borra)\s+(.+)", t)
        if m:
            entities["element_name"] = m.group(1).strip()

    # --- Fondo de pantalla ---
    elif intent_name == "poner_como_fondo":
        entities["image_name"] = _extract_name(t) or t

    # --- Buscar ---
    elif intent_name == "buscar_elemento":
        m = re.search(r"\bbusca(?:r)?\s+(.+)", t)
        if m:
            entities["search_term"] = m.group(1).strip()
        entities["recursivo"] = "subcarpetas" in t or "recursivo" in t

    # --- Borrar correo ---
    elif intent_name == "borrar_correo":
        entities["email_index"] = _extract_number(t)
        m_from = re.search(r"de\s+([A-Za-z0-9\.\-_]+)", t, re.IGNORECASE)
        if m_from:
            entities["sender"] = m_from.group(1)

    # --- Ventanas (barra de tareas) ---
    elif intent_name in {"traer_al_frente", "minimizar", "maximizar", "cerrar", "forzar_cierre"}:
        m = re.search(
            r"(?:trae(?:r|n)?\s+(?:al\s+)?frente|trae(?:r|n)?\s+en\s*frente|trae(?:r|n)?\s+enfrente"
            r"|minimi(?:za|zar)|maximi(?:za|zar)|cierra(?:r)?|forzar\s+cierre)\s+(.+)", 
            t, 
            re.IGNORECASE
        )
        if m:
            raw_app = m.group(1).strip()
            entities["app"] = _normalize_app(raw_app)

    # --- NUEVO: Menú Inicio ---
    elif intent_name == "abrir_inicio":
        # No requiere entidades
        pass

    elif intent_name == "todas_aplicaciones":
        # No requiere entidades
        pass

    elif intent_name == "abrir_app":
        m = re.search(r"(?:abre|abrir|lanza)\s+(.+)", t)
        if m:
            raw_app = m.group(1).strip()
            entities["app"] = _normalize_app(raw_app)

    elif intent_name == "menu_rapido":
        entities["flechas"] = _extract_number(t) or 0

    # Limpieza final
    return {k: v for k, v in entities.items() if v}
