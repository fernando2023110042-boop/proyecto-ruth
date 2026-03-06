from typing import Dict, Any, Callable, Optional, List
import inspect

from modulos.modulo_habilidades_sistema import ModuloHabilidadesSistema
from modulos.borra_correos import ModuloBorraCorreos
from modulos.modulo_barra_tareas import ModuloBarraTareas
from modulos.modulo_menu_inicio import ModuloMenuInicio

ActionFunc = Callable[..., str]


class Dispatcher:
    def __init__(self,
                 mod_habilidades: Optional[ModuloHabilidadesSistema] = None,
                 mod_gmail: Optional[ModuloBorraCorreos] = None,
                 mod_tareas: Optional[ModuloBarraTareas] = None,
                 mod_inicio: Optional[ModuloMenuInicio] = None):
        self.registry: Dict[str, ActionFunc] = {}
        self.mod_habilidades = mod_habilidades
        self.mod_gmail = mod_gmail
        self.mod_tareas = mod_tareas
        self.mod_inicio = mod_inicio

    def register(self, intent_name: str, func: ActionFunc):
        self.registry[intent_name] = func

    def dispatch(self, intent_name: str, entities: Dict[str, Any]) -> str:
        func: Optional[ActionFunc] = self.registry.get(intent_name)
        if not func:
            return f"[Dispatcher] No hay acción registrada para {intent_name}"
        try:
            return func(**entities)
        except TypeError:
            sig = inspect.signature(func)
            kwargs = {k: v for k, v in entities.items() if k in sig.parameters}
            return func(**kwargs)


# ==================================================
# Helper: detectar si app ya está abierta
# ==================================================
def _app_esta_abierta(nombre_app: str) -> bool:
    """
    Usamos el mismo criterio del módulo de barra de tareas:
    si listar_ventanas() contiene el texto, lo consideramos abierto.
    """
    if not dispatcher or not dispatcher.mod_tareas or not nombre_app:
        return False
    try:
        ventanas = dispatcher.mod_tareas.listar_ventanas()
        texto = (nombre_app or "").strip().lower()

        # ventanas suele ser dict: {hwnd:int -> title:str} o lista
        if isinstance(ventanas, dict):
            for _hwnd, title in ventanas.items():
                if isinstance(title, str) and texto in title.lower():
                    return True
        elif isinstance(ventanas, (list, tuple)):
            for item in ventanas:
                if isinstance(item, str) and texto in item.lower():
                    return True
        return False
    except Exception:
        return False


# ==================================================
# Acciones conectadas a ModuloHabilidadesSistema
# ==================================================
def action_abrir_carpeta(folder_name: str = None) -> str:
    if dispatcher and dispatcher.mod_habilidades and folder_name:
        dispatcher.mod_habilidades.abrir_carpeta(folder_name)
        return f"Abrí la carpeta {folder_name}"
    return "No pude abrir la carpeta."


def action_listar_archivos(tipo: str = None, carpeta_alias: str = None) -> str:
    if dispatcher and dispatcher.mod_habilidades:
        archivos = dispatcher.mod_habilidades.listar_archivos(tipo=tipo, carpeta_alias=carpeta_alias)
        if archivos:
            _pending_action.clear()
            _pending_action.update({"accion": "archivo"})
            return f"Mostrando {len(archivos)} archivo(s) en la carpeta actual. Puedes abrir uno diciendo 'abrir archivo 1'."
        return "No encontré archivos en la carpeta actual."
    return "No pude listar archivos."


def action_listar_carpetas(carpeta_alias: str = None) -> str:
    if dispatcher and dispatcher.mod_habilidades:
        carpetas = dispatcher.mod_habilidades.listar_carpetas(carpeta_alias=carpeta_alias)
        if carpetas:
            _pending_action.clear()
            _pending_action.update({"accion": "abrir_carpeta"})
            return f"Mostrando {len(carpetas)} carpeta(s) disponibles. Puedes abrir una diciendo 'abrir carpeta 1'."
        return "No encontré carpetas en la ubicación actual."
    return "No pude listar carpetas."


def action_buscar_elemento(search_term: str = None, recursivo: bool = False) -> str:
    if dispatcher and dispatcher.mod_habilidades and search_term:
        dispatcher.mod_habilidades.buscar(search_term, en_subcarpetas=recursivo)
        return f"Buscando {search_term}{' en subcarpetas' if recursivo else ''}"
    return "No pude buscar."


def action_cerrar_explorador(explorador_id: int = None) -> str:
    if dispatcher and dispatcher.mod_habilidades:
        if explorador_id:
            dispatcher.mod_habilidades._cerrar_explorador_id(explorador_id)
        else:
            dispatcher.mod_habilidades._cerrar_explorador_actual()
        return "Explorador cerrado."
    return "No pude cerrar el explorador."


def action_navegar_atras() -> str:
    if dispatcher and dispatcher.mod_habilidades:
        dispatcher.mod_habilidades.atras()
        return "Navegando hacia atrás."
    return "No pude ir atrás."


def action_navegar_adelante() -> str:
    if dispatcher and dispatcher.mod_habilidades:
        dispatcher.mod_habilidades.adelante()
        return "Navegando hacia adelante."
    return "No pude ir adelante."


def action_navegar_arriba() -> str:
    if dispatcher and dispatcher.mod_habilidades:
        dispatcher.mod_habilidades.arriba()
        return "Subiendo a la carpeta superior."
    return "No pude ir arriba."


# ==================================================
# Selección por número / nombre
# ==================================================
NUM_WORDS = {
    "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4,
    "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10
}

def action_seleccionar_carpeta(folder_number: int = None, folder_name: str = None) -> str:
    if not dispatcher or not dispatcher.mod_habilidades:
        return "No puedo seleccionar carpetas ahora."
    if not _pending_action or _pending_action.get("accion") != "abrir_carpeta":
        return "No hay ninguna acción pendiente de selección."

    if isinstance(folder_number, str):
        folder_number = folder_number.lower().strip()
        if folder_number.isdigit():
            folder_number = int(folder_number)
        elif folder_number in NUM_WORDS:
            folder_number = NUM_WORDS[folder_number]
        else:
            return f"No entendí el número de carpeta: {folder_number}"

    elegido = None
    if folder_number:
        idx = folder_number - 1
        if 0 <= idx < len(dispatcher.mod_habilidades._ultimo_listado):
            elegido = dispatcher.mod_habilidades._ultimo_listado[idx]
    elif folder_name:
        elegido = dispatcher.mod_habilidades._resolver_seleccion(folder_name)

    if not elegido or not elegido.is_dir():
        return "No pude identificar la carpeta de la lista."

    dispatcher.mod_habilidades.abrir_carpeta(elegido.name)
    _pending_action.clear()
    return f"Abrí la carpeta {elegido.name}"


# ==================================================
# Acciones sobre archivos/carpeta
# ==================================================
def action_copiar_por_tipo(file_type: str, source_folder: str, destination_folder: str) -> str:
    if dispatcher and dispatcher.mod_habilidades:
        dispatcher.mod_habilidades.copiar_archivos(file_type, source_folder, destination_folder)
        return f"Copiando {file_type} de {source_folder} a {destination_folder}"
    return "No pude copiar por tipo."


def action_copiar_elemento_simple(element_name: str, destination_folder: str) -> str:
    if dispatcher and dispatcher.mod_habilidades:
        p = dispatcher.mod_habilidades._resolver_seleccion(element_name)
        if p:
            dispatcher.mod_habilidades.copiar_elemento_simple(element_name, destination_folder)
            return f"Copié {element_name} a {destination_folder}"
        else:
            _pending_action.update({"accion": "copiar", "destino": destination_folder})
            return "No encontré el archivo, dime el número de la lista."
    return "No pude copiar el elemento."


def action_copiar_archivo_especifico(file_name: str, source_folder: str, destination_folder: str) -> str:
    if dispatcher and dispatcher.mod_habilidades:
        dispatcher.mod_habilidades.copiar_archivo_especifico(file_name, source_folder, destination_folder)
        return f"Copié {file_name} de {source_folder} a {destination_folder}"
    return "No pude copiar el archivo."


def action_mover_elemento(element_name: str, destination_folder: str) -> str:
    if dispatcher and dispatcher.mod_habilidades:
        p = dispatcher.mod_habilidades._resolver_seleccion(element_name)
        if p:
            dispatcher.mod_habilidades.mover(element_name, destination_folder)
            return f"Moví {element_name} a {destination_folder}"
        else:
            _pending_action.update({"accion": "mover", "destino": destination_folder})
            return "No encontré el archivo, dime el número de la lista."
    return "No pude mover el elemento."


def action_duplicar_elemento(element_name: str) -> str:
    if dispatcher and dispatcher.mod_habilidades:
        dispatcher.mod_habilidades.duplicar(element_name)
        return f"Duplicado {element_name}"
    return "No pude duplicar el elemento."


def action_renombrar_elemento(old_name: str, new_name: str) -> str:
    if dispatcher and dispatcher.mod_habilidades:
        p = dispatcher.mod_habilidades._resolver_seleccion(old_name)
        if p:
            dispatcher.mod_habilidades.renombrar(old_name, new_name)
            return f"Renombrado {old_name} a {new_name}"
        else:
            _pending_action.update({"accion": "renombrar", "nuevo": new_name})
            return "No encontré el archivo, dime el número de la lista."
    return "No pude renombrar."


def action_eliminar_elemento(element_name: str) -> str:
    if dispatcher and dispatcher.mod_habilidades:
        p = dispatcher.mod_habilidades._resolver_seleccion(element_name)
        if p:
            dispatcher.mod_habilidades.eliminar(element_name)
            return f"Eliminado {element_name}"
        else:
            _pending_action.update({"accion": "eliminar"})
            return "No encontré el archivo, dime el número de la lista."
    return "No pude eliminar el elemento."


def action_vaciar_papelera() -> str:
    if dispatcher and dispatcher.mod_habilidades:
        dispatcher.mod_habilidades.vaciar_papelera()
        return "Papelera vaciada."
    return "No pude vaciar la papelera."


def action_poner_como_fondo(image_name: str) -> str:
    if dispatcher and dispatcher.mod_habilidades:
        dispatcher.mod_habilidades.poner_como_fondo(image_name)
        return f"Imagen {image_name} puesta como fondo."
    return "No pude cambiar el fondo."


def action_abrir_elemento(element_name: str) -> str:
    if dispatcher and dispatcher.mod_habilidades:
        dispatcher.mod_habilidades.abrir(element_name)
        return f"Abrí {element_name}"
    return "No pude abrir el elemento."


# ==================================================
# Portapapeles
# ==================================================
def action_copiar_a_portapapeles(element_name: str) -> str:
    if dispatcher and dispatcher.mod_habilidades:
        dispatcher.mod_habilidades.copiar_a_portapapeles(element_name)
        return f"Copié {element_name} al portapapeles"
    return "No pude copiar al portapapeles."


def action_seleccionar_archivo(file_number: int = None, file_name: str = None) -> str:
    if not dispatcher or not dispatcher.mod_habilidades:
        return "No puedo seleccionar archivos ahora."
    if not _pending_action:
        return "No hay ninguna acción pendiente de selección."

    accion = _pending_action.get("accion")
    destino = _pending_action.get("destino")
    nuevo = _pending_action.get("nuevo")

    elegido = None
    if file_number:
        idx = file_number - 1
        if 0 <= idx < len(dispatcher.mod_habilidades._ultimo_listado):
            elegido = dispatcher.mod_habilidades._ultimo_listado[idx]
    elif file_name:
        elegido = dispatcher.mod_habilidades._resolver_seleccion(file_name)

    if not elegido:
        return "No pude identificar el archivo de la lista."

    nombre = elegido.name
    if accion == "copiar":
        dispatcher.mod_habilidades.copiar_elemento_simple(nombre, destino)
        _pending_action.clear()
        return f"Copié {nombre} a {destino}"
    elif accion == "mover":
        dispatcher.mod_habilidades.mover(nombre, destino)
        _pending_action.clear()
        return f"Moví {nombre} a {destino}"
    elif accion == "eliminar":
        dispatcher.mod_habilidades.eliminar(nombre)
        _pending_action.clear()
        return f"Eliminado {nombre}"
    elif accion == "renombrar":
        dispatcher.mod_habilidades.renombrar(nombre, nuevo)
        _pending_action.clear()
        return f"Renombrado {nombre} a {nuevo}"

    return "Acción pendiente desconocida."


def action_pegar_del_portapapeles(destination_folder: str = None) -> str:
    if dispatcher and dispatcher.mod_habilidades:
        dispatcher.mod_habilidades.pegar_portapapeles(destination_folder)
        return f"Pegué en {destination_folder or 'carpeta actual'}"
    return "No pude pegar desde el portapapeles."


# =========================================
# Dispatcher de acciones → Barra de Tareas
# =========================================
def action_listar_ventanas() -> str:
    if dispatcher and dispatcher.mod_tareas:
        ventanas = dispatcher.mod_tareas.listar_ventanas()
        if ventanas:
            return f"Mostrando {len(ventanas)} ventana(s) abiertas. Puedes traer al frente, minimizar, maximizar o cerrarla."
        return "No encontré ventanas abiertas."
    return "[Dispatcher] No hay módulo de barra de tareas disponible."


def action_traer_al_frente(app: str = None) -> str:
    if not app or app == "desconocida":
        return "[Dispatcher] No se indicó la aplicación para traer al frente."
    if dispatcher and dispatcher.mod_tareas:
        app_norm = (app or "").strip().lower()
        dispatcher.mod_tareas.traer_al_frente(app_norm)
        return f"Traje al frente {app_norm}"
    return "[Dispatcher] No hay módulo de barra de tareas disponible."


def action_minimizar(app: str = None) -> str:
    if not app or app == "desconocida":
        return "[Dispatcher] No se indicó la aplicación para minimizar."
    if dispatcher and dispatcher.mod_tareas:
        app_norm = (app or "").strip().lower()
        dispatcher.mod_tareas.minimizar(app_norm)
        return f"Minimicé {app_norm}"
    return "[Dispatcher] No hay módulo de barra de tareas disponible."


def action_maximizar(app: str = None) -> str:
    if not app or app == "desconocida":
        return "[Dispatcher] No se indicó la aplicación para maximizar."
    if dispatcher and dispatcher.mod_tareas:
        app_norm = (app or "").strip().lower()
        dispatcher.mod_tareas.maximizar(app_norm)
        return f"Maximicé {app_norm}"
    return "[Dispatcher] No hay módulo de barra de tareas disponible."


def action_cerrar(app: str = None) -> str:
    if not app or app == "desconocida":
        return "[Dispatcher] No se indicó la aplicación para cerrar."
    if dispatcher and dispatcher.mod_tareas:
        app_norm = (app or "").strip().lower()
        dispatcher.mod_tareas.cerrar_ventana(app_norm)
        return f"Cerré {app_norm}"
    return "[Dispatcher] No hay módulo de barra de tareas disponible."


def action_forzar_cierre(app: str = None) -> str:
    if not app or app == "desconocida":
        return "[Dispatcher] No se indicó la aplicación para forzar cierre."
    if dispatcher and dispatcher.mod_tareas:
        app_norm = (app or "").strip().lower()
        dispatcher.mod_tareas.forzar_cierre(app_norm)
        return f"Forcé cierre de {app_norm}"
    return "[Dispatcher] No hay módulo de barra de tareas disponible."


# ==================================================
# Correo
# ==================================================
def action_borrar_correo(email_index: int = None, sender: str = None, subject: str = None) -> str:
    if dispatcher and dispatcher.mod_gmail:
        dispatcher.mod_gmail.ejecutar()
        return "Borrando correos..."
    return "No pude borrar correos."


# ==================================================
# Menú Inicio / Búsqueda / Ejecutar / Win+X (ROBUSTO)
# ==================================================
def action_inicio_abrir() -> str:
    if dispatcher and dispatcher.mod_inicio:
        dispatcher.mod_inicio.abrir_inicio()
        return "Abrí el menú Inicio."
    return "No pude abrir el menú Inicio."

def action_inicio_cerrar() -> str:
    if dispatcher and dispatcher.mod_inicio:
        dispatcher.mod_inicio.cerrar_inicio()
        return "Cerré el menú Inicio."
    return "No pude cerrar el menú Inicio."

def action_inicio_toggle() -> str:
    if dispatcher and dispatcher.mod_inicio:
        dispatcher.mod_inicio.alternar_inicio()
        return "Listo."
    return "No pude alternar el menú Inicio."

def action_abrir_busqueda() -> str:
    if dispatcher and dispatcher.mod_inicio:
        dispatcher.mod_inicio.abrir_busqueda()
        return "Abrí la búsqueda."
    return "No pude abrir la búsqueda."

def action_abrir_ejecutar() -> str:
    if dispatcher and dispatcher.mod_inicio:
        dispatcher.mod_inicio.abrir_ejecutar()
        return "Abrí ejecutar."
    return "No pude abrir ejecutar."

def action_ejecutar_comando(comando: str = None) -> str:
    if not comando:
        return "No se indicó el comando."
    if dispatcher and dispatcher.mod_inicio:
        ok = dispatcher.mod_inicio.ejecutar_comando(comando)
        return "Listo." if ok else "No pude ejecutar el comando."
    return "No pude usar ejecutar."

def action_abrir_configuracion() -> str:
    if dispatcher and dispatcher.mod_inicio:
        dispatcher.mod_inicio.abrir_configuracion()
        return "Abrí configuración."
    return "No pude abrir configuración."

def action_abrir_explorador() -> str:
    if dispatcher and dispatcher.mod_inicio:
        dispatcher.mod_inicio.abrir_explorador()
        return "Abrí el explorador."
    return "No pude abrir el explorador."

def action_mostrar_escritorio() -> str:
    if dispatcher and dispatcher.mod_inicio:
        dispatcher.mod_inicio.mostrar_escritorio()
        return "Listo, mostrando escritorio."
    return "No pude mostrar el escritorio."

def action_bloquear() -> str:
    if dispatcher and dispatcher.mod_inicio:
        dispatcher.mod_inicio.bloquear()
        return "Bloqueando."
    return "No pude bloquear."

def action_apagar() -> str:
    if dispatcher and dispatcher.mod_inicio:
        ok = dispatcher.mod_inicio.apagar()
        return "Apagando." if ok else "No pude apagar."
    return "No pude apagar."

def action_reiniciar() -> str:
    if dispatcher and dispatcher.mod_inicio:
        ok = dispatcher.mod_inicio.reiniciar()
        return "Reiniciando." if ok else "No pude reiniciar."
    return "No pude reiniciar."

def action_cerrar_sesion() -> str:
    if dispatcher and dispatcher.mod_inicio:
        ok = dispatcher.mod_inicio.cerrar_sesion()
        return "Cerrando sesión." if ok else "No pude cerrar sesión."
    return "No pude cerrar sesión."

def action_inicio_todos() -> str:
    if dispatcher and dispatcher.mod_inicio:
        dispatcher.mod_inicio.ir_a_todas_las_aplicaciones()
        return "Mostré todas las aplicaciones."
    return "No pude mostrar todas las aplicaciones."

def action_inicio_refrescar_indice() -> str:
    if dispatcher and dispatcher.mod_inicio:
        dispatcher.mod_inicio.refrescar_indice()
        return "Índice de aplicaciones actualizado."
    return "No pude actualizar el índice."

def action_inicio_buscar_lista(app: str = None) -> str:
    if not app:
        return "No se indicó qué buscar."
    if dispatcher and dispatcher.mod_inicio:
        hits = dispatcher.mod_inicio.buscar_en_lista(app, limit=10)
        if not hits:
            return f"No encontré coincidencias para {app}."
        return "Encontré: " + ", ".join(hits[:10])
    return "No pude buscar en la lista."

def action_inicio_abrir_app(app: str = None) -> str:
    """
    LÓGICA INTELIGENTE:
    - si ya está abierta -> traer al frente
    - si no -> abrir por Win+S / índice
    """
    if not app:
        return "No se indicó la aplicación a abrir."

    app_txt = (app or "").strip()

    # 1) Si ya está abierta, trae al frente
    if _app_esta_abierta(app_txt):
        if dispatcher and dispatcher.mod_tareas:
            dispatcher.mod_tareas.traer_al_frente(app_txt.lower())
            return f"Ya estaba abierto. Te lo traje al frente: {app_txt}"
        # si no hay mod_tareas, al menos intentamos abrirlo de nuevo
        # (pero idealmente siempre deberías tener mod_tareas)
        pass

    # 2) Si no está abierta, abrir con módulo inicio robusto
    if dispatcher and dispatcher.mod_inicio:
        ok = dispatcher.mod_inicio.abrir_app_inteligente(app_txt)
        if ok:
            return f"Abrí {app_txt}"
        return f"No pude abrir {app_txt}"
    return "No pude usar el menú Inicio."

def action_menu_rapido(flechas: int = 0) -> str:
    if dispatcher and dispatcher.mod_inicio:
        dispatcher.mod_inicio.menu_rapido_navegar(flechas=int(flechas or 0), abrir=True)
        return "Listo."
    return "No pude abrir el menú rápido."


# ==================================================
# Acciones CIT (placeholder)
# ==================================================
def action_escribir_en_bloc_de_notas(contenido: str = None) -> str:
    if contenido:
        return f"Escribiendo en bloc de notas: {contenido}"
    return "Escribiendo en bloc de notas..."


def action_ejecutar_comando_cli(comando: str = None) -> str:
    if comando:
        return f"Ejecutando comando en CLI: {comando}"
    return "Ejecutando comando en CLI..."


# ==================================================
# Selección diferida
# ==================================================
_pending_action: Dict[str, Any] = {}

# ==================================================
# Dispatcher global
# ==================================================
dispatcher: Optional[Dispatcher] = None

def set_global_dispatcher(inst: Dispatcher) -> None:
    global dispatcher
    dispatcher = inst
