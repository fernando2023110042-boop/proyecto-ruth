# modulos/modulo_cit.py
# ========================================================
# Capa Inteligente de Interacción de Texto (CIT)
# - Orquesta dictado nativo (Win+H) y fallback con Vosk.
# - Detecta cajones de texto, pausa STT de Ruth, lanza dictado,
#   ejecuta acción posterior y reanuda STT.
# ========================================================

import time
from typing import Optional, Literal

import keyboard
import pyautogui
import pyperclip
import uiautomation as auto

from utils import voz

# ------------------------
# Tipos y constantes
# ------------------------
EstadoCIT = Literal["OK_WINH", "FALLO_SIN_FALLBACK", "FALLBACK_PEGADO"]

DICTATION_NAME_CANDIDATES = [
    # Posibles nombres del panel de dictado (ES / EN)
    "Dictado", "Escritura por voz", "Escritura mediante voz",
    "Voice typing", "Dictation", "Voice typing menu", "Dictation toolbar"
]

EDIT_TYPENAMES = {"Edit", "Document", "Text"}

POST_ENTER = {"buscar_elemento", "ejecutar_comando_cli"}
POST_ESCAPE_OR_TAB = {"escribir_en_bloc_de_notas"}


class ModuloCIT:
    def __init__(self,
                 max_tries_tab: int = 4,
                 dictation_appear_timeout: float = 2.0,
                 dictation_close_timeout: float = 60.0):
        """
        :param max_tries_tab: Nº máximo de TABs para intentar enfocar un cajón de texto.
        :param dictation_appear_timeout: segundos para esperar que aparezca Win+H.
        :param dictation_close_timeout: segundos máximo antes de disparar post-acción.
        """
        self.max_tries_tab = max_tries_tab
        self.dictation_appear_timeout = dictation_appear_timeout
        self.dictation_close_timeout = dictation_close_timeout

    # =====================================================
    # UTILIDADES UIA
    # =====================================================
    def _focused_control(self):
        try:
            return auto.GetFocusedControl()
        except Exception:
            return None

    def _is_text_input(self, ctrl) -> bool:
        if not ctrl:
            return False
        return getattr(ctrl, "ControlTypeName", "") in EDIT_TYPENAMES

    def _ensure_focus_on_textbox(self) -> bool:
        """
        Si no hay cajón enfocado, intenta TAB hasta encontrar uno.
        """
        ctrl = self._focused_control()
        if self._is_text_input(ctrl):
            return True

        for _ in range(self.max_tries_tab):
            keyboard.send("tab")
            time.sleep(0.15)
            ctrl = self._focused_control()
            if self._is_text_input(ctrl):
                return True
        return False

    def _dictation_ui_visible(self) -> bool:
        """
        Heurística: busca ventana/panel con nombre típico de dictado.
        """
        root = auto.GetRootControl()
        for w in root.GetChildren():
            name = (getattr(w, "Name", None) or "").strip()
            if not name:
                continue
            for token in DICTATION_NAME_CANDIDATES:
                if token.lower() in name.lower():
                    return True
        return False

    def _wait_for_dictation_to_appear(self, timeout: float) -> bool:
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self._dictation_ui_visible():
                return True
            time.sleep(0.1)
        return False

    def _wait_for_dictation_to_close(self, timeout: float) -> bool:
        """
        Espera a que el panel de dictado desaparezca (usuario terminó).
        Si no lo detecta, al vencer timeout continúa igual.
        """
        t0 = time.time()
        while time.time() - t0 < timeout:
            if not self._dictation_ui_visible():
                return True
            time.sleep(0.1)
        return False

    # =====================================================
    # ACCIONES
    # =====================================================
    def _launch_win_h(self) -> bool:
        keyboard.send("windows+h")
        return self._wait_for_dictation_to_appear(self.dictation_appear_timeout)

    def _post_action(self, intencion: str):
        if intencion in POST_ENTER:
            keyboard.send("enter")
        elif intencion in POST_ESCAPE_OR_TAB:
            keyboard.send("escape")  # o "tab"
        else:
            pass

    # =====================================================
    # API PRINCIPAL
    # =====================================================
    def iniciar_dictado(self,
                        intencion_contextual: str,
                        texto_fallback: Optional[str] = None,
                        auto_enter_al_cerrar_dictado: bool = True) -> EstadoCIT:
        """
        Orquesta el ciclo de dictado:
        1) Pausa Vosk
        2) Garantiza foco en cajón de texto
        3) Lanza Win+H → espera cierre → post-acción
        4) Si falla Win+H, usa fallback (Ctrl+V)
        5) Reanuda Vosk
        """
        try:
            voz.pausar_vosk()

            if not self._ensure_focus_on_textbox():
                print("[CIT] No pude enfocar un cajón de texto.")

            ok = self._launch_win_h()
            if ok:
                print("[CIT] Dictado nativo activo.")
                if auto_enter_al_cerrar_dictado:
                    self._wait_for_dictation_to_close(self.dictation_close_timeout)
                    self._post_action(intencion_contextual)
                return "OK_WINH"
            else:
                print("[CIT] Win+H no apareció. Activando fallback.")
                if texto_fallback:
                    pyperclip.copy(texto_fallback)
                    time.sleep(0.05)
                    pyautogui.hotkey("ctrl", "v")
                    self._post_action(intencion_contextual)
                    return "FALLBACK_PEGADO"
                else:
                    return "FALLO_SIN_FALLBACK"
        finally:
            voz.reanudar_vosk()

    def pegar_y_ejecutar(self, intencion_contextual: str, texto: str) -> EstadoCIT:
        """
        Ruta de segundo paso cuando el dispatcher consiguió texto por Vosk.
        """
        pyperclip.copy(texto)
        time.sleep(0.05)
        pyautogui.hotkey("ctrl", "v")
        self._post_action(intencion_contextual)
        return "FALLBACK_PEGADO"
