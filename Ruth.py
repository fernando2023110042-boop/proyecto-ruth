# ==================================================
# ===== [BLOQUE 0: IMPORTS + CONFIG GLOBAL] =====
# ==================================================
import sys
import ctypes
import logging
import time
from pathlib import Path
import io
import contextlib
import re
import unicodedata
import subprocess
import atexit
import threading
import inspect

# ==================================================
# ===== [BLOQUE 1: IMPORTS DE NÚCLEO Y AUDIO] =====
# ==================================================
from utils.audio_input import RuthSTT
from utils.audio_output import RuthTTS  # (no lo usamos ahorita, pero lo dejo por compat)
from nlp.intent_recognizer import get_intent
from nlp.entity_extractor import extract_entities
from nlp.dispatcher import Dispatcher, set_global_dispatcher

# ==================================================
# ===== [BLOQUE 2: IMPORTS DE ACCIONES (BASE + OPCIONALES)] =====
# ==================================================
from nlp.dispatcher import (
    action_abrir_carpeta, action_listar_archivos, action_listar_carpetas,
    action_buscar_elemento, action_cerrar_explorador, action_navegar_atras,
    action_navegar_adelante, action_navegar_arriba, action_copiar_elemento_simple,
    action_abrir_elemento, action_copiar_por_tipo, action_copiar_archivo_especifico,
    action_mover_elemento, action_duplicar_elemento, action_renombrar_elemento,
    action_eliminar_elemento, action_vaciar_papelera, action_poner_como_fondo,
    action_copiar_a_portapapeles, action_pegar_del_portapapeles, action_borrar_correo,
    action_seleccionar_archivo, action_seleccionar_carpeta, action_listar_ventanas,
    action_traer_al_frente, action_minimizar, action_maximizar, action_cerrar,
    action_forzar_cierre,

    action_inicio_abrir, action_inicio_todos, action_inicio_abrir_app, action_menu_rapido,
)

try:
    from nlp.dispatcher import (
        action_inicio_cerrar, action_inicio_toggle,
        action_abrir_busqueda, action_abrir_ejecutar, action_ejecutar_comando,
        action_abrir_configuracion, action_abrir_explorador, action_mostrar_escritorio,
        action_bloquear, action_apagar, action_reiniciar, action_cerrar_sesion,
        action_inicio_refrescar_indice, action_inicio_buscar_lista,
    )
except Exception:
    action_inicio_cerrar = None
    action_inicio_toggle = None
    action_abrir_busqueda = None
    action_abrir_ejecutar = None
    action_ejecutar_comando = None
    action_abrir_configuracion = None
    action_abrir_explorador = None
    action_mostrar_escritorio = None
    action_bloquear = None
    action_apagar = None
    action_reiniciar = None
    action_cerrar_sesion = None
    action_inicio_refrescar_indice = None
    action_inicio_buscar_lista = None

# ==================================================
# ===== [BLOQUE 3: IMPORTS DE MÓDULOS] =====
# ==================================================
from modulos.modulo_habilidades_sistema import ModuloHabilidadesSistema
from modulos.modulo_barra_tareas import ModuloBarraTareas
from modulos.modulo_menu_inicio import ModuloMenuInicio
from modulos.borra_correos import ModuloBorraCorreos
from modulos.modulo_creacion_habilidades import ModuloCreacionHabilidades

# ==================================================
# ===== [BLOQUE 4: CONFIG LOGGING] =====
# ==================================================
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


# ==================================================
# ===== [BLOQUE 5: UTILIDADES BASE] =====
# ==================================================
def ensure_admin():
    """Eleva a admin si hace falta (WinAPI/ventanas/etc)."""
    try:
        if not ctypes.windll.shell32.IsUserAnAdmin():
            logging.info("[Sistema] Elevando privilegios...")
            ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(sys.argv), None, 1)
            sys.exit()
    except Exception as e:
        logging.error(f"[Sistema] Error de privilegios: {e}")


def normalize_cmd(text: str) -> str:
    """Normaliza texto para comparar/anti-eco/wake etc."""
    if not text:
        return ""
    t = text.strip().lower()
    t = unicodedata.normalize("NFD", t)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")  # quita acentos
    t = re.sub(r"[^a-z0-9\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


# ==================================================
# ===== [BLOQUE 6: TTS RÁPIDO (SAPI) + FALLBACK] =====
# ==================================================
class WindowsTTS:
    """
    TTS rápido:
    - Preferido: SAPI (pywin32)
    - Fallback: PowerShell persistente
    """
    def __init__(self, voice_name="Microsoft Sabina Desktop", rate=0, volume=100, async_mode=False):
        self.voice_name = voice_name
        self.rate = int(rate)
        self.volume = int(volume)
        self.async_mode = bool(async_mode)

        self._mode = None
        self._sapi = None
        self._ps = None

        # 1) SAPI
        try:
            import win32com.client  # type: ignore
            self._sapi = win32com.client.Dispatch("SAPI.SpVoice")
            self._sapi.Rate = self.rate
            self._sapi.Volume = self.volume
            self._select_sapi_voice(self.voice_name)
            self._mode = "sapi"
            logging.info(f"[TTS] WindowsTTS usando SAPI con voz: {self.voice_name}")
            return
        except Exception as e:
            logging.warning(f"[TTS] SAPI no disponible. Fallback PowerShell. ({e})")

        # 2) PowerShell persistente
        self._mode = "ps"
        self._start_ps_worker()
        logging.info(f"[TTS] WindowsTTS usando PowerShell persistente con voz: {self.voice_name}")

    def _select_sapi_voice(self, voice_name: str):
        try:
            voices = self._sapi.GetVoices()
            for i in range(voices.Count):
                v = voices.Item(i)
                if v.GetDescription().lower() == voice_name.lower():
                    self._sapi.Voice = v
                    return True
        except Exception:
            pass
        return False

    def _start_ps_worker(self):
        ps_script = rf"""
$ErrorActionPreference = "SilentlyContinue"
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {{ $s.SelectVoice("{self.voice_name}") }} catch {{ }}
$s.Rate = {self.rate}
$s.Volume = {self.volume}
while ($true) {{
    $line = [Console]::In.ReadLine()
    if ($null -eq $line) {{ break }}
    if ($line -eq "__EXIT__") {{ break }}
    if ([string]::IsNullOrWhiteSpace($line)) {{ continue }}
    try {{ $s.Speak($line) }} catch {{ }}
}}
"""
        self._ps = subprocess.Popen(
            ["powershell", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True
        )

    def speak(self, text: str):
        if not text:
            return
        text = str(text).strip()
        if not text:
            return

        if self._mode == "sapi" and self._sapi is not None:
            flags = 1 if self.async_mode else 0
            self._sapi.Speak(text, flags)
            return

        if self._mode == "ps" and self._ps is not None and self._ps.stdin:
            self._ps.stdin.write(text.replace("\n", " ") + "\n")
            self._ps.stdin.flush()

    def close(self):
        try:
            if self._ps and self._ps.stdin:
                try:
                    self._ps.stdin.write("__EXIT__\n")
                    self._ps.stdin.flush()
                except Exception:
                    pass
            if self._ps:
                try:
                    self._ps.terminate()
                except Exception:
                    pass
        except Exception:
            pass


# ==================================================
# ===== [BLOQUE 7: HELPERS (SILENCIOSO) + ENTIDADES] =====
# ==================================================
def _listar_ventanas_silencioso(mod_tareas):
    """Si el módulo imprime en consola, aquí lo capturamos."""
    if not hasattr(mod_tareas, "listar_ventanas"):
        return []
    f = io.StringIO()
    res = None
    try:
        with contextlib.redirect_stdout(f), contextlib.redirect_stderr(f):
            res = mod_tareas.listar_ventanas()
    except Exception:
        res = None

    titles = []
    if isinstance(res, dict):
        for k, v in res.items():
            if isinstance(v, str) and v.strip():
                titles.append(v.strip())
            elif isinstance(k, str) and k.strip():
                titles.append(k.strip())
    elif isinstance(res, (list, tuple)):
        for item in res:
            if isinstance(item, str) and item.strip():
                titles.append(item.strip())

    if not titles:
        printed = f.getvalue().splitlines()
        for line in printed:
            m = re.search(r"-\s*(.+?)\s*\(HWND=", line)
            if m:
                titles.append(m.group(1).strip())

    clean = []
    for t in titles:
        if t and t.lower() != "program manager":
            clean.append(t)
    return clean


def _sanitizar_entidades(entities: dict) -> dict:
    """Evita ints donde se espera texto."""
    if not isinstance(entities, dict):
        return entities
    numeric_keys = {"file_number", "folder_number", "index", "numero", "n", "flechas"}
    clean = {}
    for k, v in entities.items():
        if k in numeric_keys:
            clean[k] = v
        else:
            clean[k] = str(v) if isinstance(v, (int, float, bool)) else v
    return clean


# ==================================================
# ===== [BLOQUE 8: CLASE PRINCIPAL - RuthAssistant] =====
# ==================================================
class RuthAssistant:
    def __init__(self):
        ensure_admin()

        base_dir = Path(__file__).parent
        model_path = str(base_dir / "modelos" / "vosk-es")

        # -------------------------
        # [RUTH/STT]
        # -------------------------
        self.stt = RuthSTT(model_path)

        # -------------------------
        # [RUTH/TTS]
        # -------------------------
        # sync para pausar STT mientras habla y evitar eco
        self.tts_engine = WindowsTTS(
            voice_name="Microsoft Sabina Desktop",
            rate=0,
            volume=100,
            async_mode=False
        )
        atexit.register(self.tts_engine.close)

        # -------------------------
        # [RUTH/ANTI-ECO]
        # -------------------------
        self._tts_lock = threading.Lock()
        self._is_speaking = False
        self._last_tts_norm = ""
        self.TTS_COOLDOWN_S = 0.6
        self.ECHO_SIMILARITY_MIN = 0.70

        # -------------------------
        # [RUTH/WAKE: Oye Asistente / Oye Ruth]
        # -------------------------
        self.WAKE_PHRASES = [
            "oye asistente",
            "asistente",
            "oye ruth",
            "ruth",
        ]

        # -------------------------
        # [RUTH/MODO CONVERSACIÓN]
        # -------------------------
        # Si te quedas callado ~2 min, vuelve a pedir wake
        self.CONVERSATION_TIMEOUT_S = 120.0

        # -------------------------
        # [RUTH/MÓDULOS]
        # -------------------------
        self.mod_sistema = ModuloHabilidadesSistema()
        self.mod_tareas = ModuloBarraTareas()
        self.mod_inicio = ModuloMenuInicio()
        self.mod_gmail = ModuloBorraCorreos()
        self.mod_habilidades = ModuloCreacionHabilidades()

        # -------------------------
        # [RUTH/DISPATCHER]
        # -------------------------
        self.dispatcher = Dispatcher(
            mod_habilidades=self.mod_sistema,
            mod_tareas=self.mod_tareas,
            mod_inicio=self.mod_inicio,
            mod_gmail=self.mod_gmail
        )
        set_global_dispatcher(self.dispatcher)
        self._register_actions()

    # ==================================================
    # ===== [BLOQUE 8.1: listen_wake COMPATIBLE] =====
    # ==================================================
    def _listen_wake_compat(self, wake_phrases, timeout_s=999999):
        """
        Llama listen_wake() sin romper aunque tu audio_input cambie la firma.
        Filtra kwargs por signature y evita errores como:
        'got an unexpected keyword argument prompt_every_s'
        """
        fn = getattr(self.stt, "listen_wake", None)
        if not callable(fn):
            logging.error("[STT] Tu RuthSTT no tiene listen_wake(). Revisa utils/audio_input.py")
            return ""

        desired_kwargs = {
            "wake_phrases": wake_phrases,
            "timeout_s": timeout_s,
            "use_grammar": True,
            "allow_partial": True,
            "show_prompt": True,
            "prompt_every_s": 18.0,
        }

        try:
            sig = inspect.signature(fn)
            params = set(sig.parameters.keys())

            # Si acepta wake_phrases por nombre
            if "wake_phrases" in params:
                filtered = {k: v for k, v in desired_kwargs.items() if k in params}
                return fn(**filtered)

            # Si wake_phrases es posicional
            filtered = {k: v for k, v in desired_kwargs.items() if k in params and k != "wake_phrases"}
            return fn(wake_phrases, **filtered)

        except TypeError as e:
            logging.warning(f"[STT] listen_wake compat fallback (TypeError): {e}")
            try:
                return fn(wake_phrases, timeout_s=timeout_s)
            except Exception as e2:
                logging.error(f"[STT] listen_wake fallback falló: {e2}")
                return ""
        except Exception as e:
            logging.error(f"[STT] Error en _listen_wake_compat: {e}")
            return ""

    # ==================================================
    # ===== [BLOQUE 8.2: ANTI-ECO + SPEAK] =====
    # ==================================================
    def _is_echo_of_last_tts(self, heard_norm: str) -> bool:
        if not heard_norm or not self._last_tts_norm:
            return False
        heard = set(heard_norm.split())
        said = set(self._last_tts_norm.split())
        if not said:
            return False
        similarity = len(heard & said) / max(1, len(said))
        return similarity >= self.ECHO_SIMILARITY_MIN

    def _estimate_tts_seconds(self, text: str) -> float:
        words = max(1, len(str(text).split()))
        est = 0.35 + (words / 2.5)
        return min(12.0, max(self.TTS_COOLDOWN_S, est))

    def speak(self, text: str):
        """Habla y pausa STT para que NO se escuche a sí misma."""
        if not text:
            return
        text = str(text).strip()
        if not text:
            return

        with self._tts_lock:
            self._is_speaking = True

        self._last_tts_norm = normalize_cmd(text)

        # pausa STT
        try:
            self.stt.set_pause(True)
        except Exception:
            pass

        # flush si existe
        try:
            if hasattr(self.stt, "flush"):
                self.stt.flush()
        except Exception:
            pass

        t0 = time.time()
        try:
            self.tts_engine.speak(text)
        except Exception as e:
            logging.error(f"[TTS] Error: {e}")

        # cool down (por si el motor regresa antes)
        elapsed = time.time() - t0
        est_total = self._estimate_tts_seconds(text)
        if elapsed < est_total:
            time.sleep(est_total - elapsed)
        else:
            time.sleep(self.TTS_COOLDOWN_S)

        # flush después de hablar
        try:
            if hasattr(self.stt, "flush"):
                self.stt.flush()
        except Exception:
            pass

        # reanuda STT
        try:
            self.stt.set_pause(False)
        except Exception:
            pass

        with self._tts_lock:
            self._is_speaking = False

    # ==================================================
    # ===== [BLOQUE 8.2.1: TTS PATCH - NOMBRE CORTO] =====
    # ==================================================
    def _short_label_for_tts(self, path_or_name: str, max_words: int = 2, max_chars: int = 35) -> str:
        """
        Convierte rutas/nombres largos en algo corto para TTS.
        Ej:
          C:\\Users\\...\\bassflote-fertiger-song-zum-abmischen.mp3
        -> 'bassflote fertiger'
        """
        try:
            name = Path(str(path_or_name)).name  # solo el nombre
        except Exception:
            name = str(path_or_name)

        # quitar extensión
        stem = name.rsplit(".", 1)[0] if "." in name else name

        # separadores comunes -> espacios
        stem = re.sub(r"[_\-]+", " ", stem)
        stem = re.sub(r"\s+", " ", stem).strip()

        if not stem:
            stem = name

        words = stem.split()
        short = " ".join(words[:max_words]) if words else stem

        short = short.strip()
        if len(short) > max_chars:
            short = short[:max_chars].rstrip()

        return short

    # ==================================================
    # ===== [BLOQUE 8.3: REGISTRO DE ACCIONES] =====
    # ==================================================
    def _register_actions(self):
        actions = {
            "abrir_carpeta": action_abrir_carpeta,
            "listar_archivos": action_listar_archivos,
            "listar_carpetas": action_listar_carpetas,
            "buscar_elemento": action_buscar_elemento,
            "abrir_elemento": action_abrir_elemento,
            "cerrar_explorador": action_cerrar_explorador,
            "navegar_atras": action_navegar_atras,
            "navegar_adelante": action_navegar_adelante,
            "navegar_arriba": action_navegar_arriba,
            "copiar_elemento_simple": action_copiar_elemento_simple,
            "copiar_por_tipo": action_copiar_por_tipo,
            "copiar_archivo_especifico": action_copiar_archivo_especifico,
            "mover_elemento": action_mover_elemento,
            "duplicar_elemento": action_duplicar_elemento,
            "renombrar_elemento": action_renombrar_elemento,
            "eliminar_elemento": action_eliminar_elemento,
            "vaciar_papelera": action_vaciar_papelera,
            "poner_como_fondo": action_poner_como_fondo,
            "copiar_a_portapapeles": action_copiar_a_portapapeles,
            "pegar_del_portapapeles": action_pegar_del_portapapeles,
            "seleccionar_archivo": action_seleccionar_archivo,
            "seleccionar_carpeta": action_seleccionar_carpeta,

            "listar_ventanas": action_listar_ventanas,
            "traer_al_frente": action_traer_al_frente,
            "minimizar": action_minimizar,
            "maximizar": action_maximizar,
            "cerrar": action_cerrar,
            "forzar_cierre": action_forzar_cierre,

            "abrir_inicio": action_inicio_abrir,
            "inicio_todos": action_inicio_todos,
            "abrir_app": action_inicio_abrir_app,
            "menu_rapido": action_menu_rapido,

            "borrar_correo": action_borrar_correo,
        }

        optional = {
            "inicio_cerrar": action_inicio_cerrar,
            "inicio_toggle": action_inicio_toggle,
            "abrir_busqueda": action_abrir_busqueda,
            "abrir_ejecutar": action_abrir_ejecutar,
            "ejecutar_comando": action_ejecutar_comando,
            "abrir_configuracion": action_abrir_configuracion,
            "abrir_explorador": action_abrir_explorador,
            "mostrar_escritorio": action_mostrar_escritorio,
            "bloquear": action_bloquear,
            "apagar": action_apagar,
            "reiniciar": action_reiniciar,
            "cerrar_sesion": action_cerrar_sesion,
            "inicio_refrescar_indice": action_inicio_refrescar_indice,
            "inicio_buscar_lista": action_inicio_buscar_lista,
        }

        for k, v in optional.items():
            if callable(v):
                actions[k] = v

        for intent, func in actions.items():
            self.dispatcher.register(intent, func)

        logging.info(f"[Init] {len(self.dispatcher.registry)} acciones vinculadas.")

    # ==================================================
    # ===== [BLOQUE 8.4: PRESENTACIÓN MINIMAL] =====
    # ==================================================
    def _presentacion_inicial(self):
        # Solo esto, como pediste.
        self.speak("Hola, soy Ruth, tu asistente virtual.")

    # ==================================================
    # ===== [BLOQUE 8.5: PROCESAR COMANDO] =====
    # ==================================================
    def _procesar_comando(self, comando: str) -> bool:
        """
        Devuelve True si:
        - Ejecutó algo
        - O dio una respuesta
        """
        if not comando:
            return False

        c_low = comando.lower().strip()
        c_norm = normalize_cmd(comando)

        # Debug visible (para que SIEMPRE veas qué escuchó)
        logging.info(f"[CmdRaw]: {c_low}")
        logging.info(f"[CmdNorm]: {c_norm}")

        # Anti-eco
        if self._is_echo_of_last_tts(c_norm):
            logging.info("[AntiEcho] Ignorado (eco de TTS).")
            return False

        # Triggers antes del NLP
        TRIGGERS_CONTEXT = [
            "que puedo hacer aqui",
            "que puedo hacer en esta pantalla",
            "que puedo hacer en esta ventana",
            "opciones aqui",
            "recomendaciones aqui",
        ]
        TRIGGERS_HELP = ["ayuda", "comandos", "que puedes hacer"]

        if any(t in c_norm for t in TRIGGERS_CONTEXT):
            self.speak(
                "Aquí puedo listar archivos, listar carpetas, buscar, abrir, copiar, pegar, mover, renombrar, eliminar y controlar ventanas."
            )
            return True

        if any(t in c_norm for t in TRIGGERS_HELP):
            self.speak(
                "Puedo manejar archivos y carpetas, y también controlar ventanas. Dime por ejemplo: abre descargas, lista archivos, busca elemento, trae al frente spotify."
            )
            return True

        # NLP
        intent = get_intent(c_low)
        conf = getattr(intent, "confidence", 0.0)
        logging.info(f"[NLP] intent={intent.intent_name} conf={conf}")

        if intent.intent_name != 'desconocida' and conf >= 0.40:
            entities = extract_entities(c_low, intent.intent_name) or {}
            entities = _sanitizar_entidades(entities)
            logging.info(f"[NLP] entities={entities}")

            # parche selección por índice
            if intent.intent_name in ["seleccionar_archivo", "seleccionar_carpeta"]:
                num_key = 'file_number' if 'file_number' in entities else 'folder_number'
                if num_key in entities:
                    try:
                        index = int(entities[num_key])
                        ruta_real = self.mod_sistema.obtener_ruta_por_indice(index)
                        if ruta_real:
                            entities['element_name'] = str(ruta_real)
                            intent.intent_name = "abrir_elemento"
                            logging.info(f"[Core] Índice {index} traducido a ruta: {ruta_real}")
                        else:
                            self.speak(f"No encontré el número {index} en la lista.")
                            return True
                    except (ValueError, TypeError):
                        return False

            respuesta = self.dispatcher.dispatch(intent.intent_name, entities)
            logging.info(f"[Dispatcher] intent={intent.intent_name} entities={entities} respuesta='{respuesta}'")

            # ==================================================
            # ===== [BLOQUE 8.5.1: TTS PATCH abrir_elemento] =====
            # ==================================================
            # Si abrimos archivo, NO leer ruta/nombre completo
            if intent.intent_name == "abrir_elemento":
                element = entities.get("element_name") or ""
                if element:
                    corto = self._short_label_for_tts(str(element), max_words=2)
                    self.speak(f"Abriendo {corto}.")
                    return True  # ya respondimos por voz corto

            if respuesta:
                self.speak(respuesta)
            return True

        return False

    # ==================================================
    # ===== [BLOQUE 8.6: LOOP PRINCIPAL - WAKE + CONVERSACIÓN 2 MIN] =====
    # ==================================================
    def run(self):
        self._presentacion_inicial()

        while True:
            try:
                # -------------------------
                # (1) MODO DORMIDA: esperar wake
                # -------------------------
                logging.info("[STT] (Dormida) Esperando wake: 'oye asistente' / 'oye ruth'...")

                wake = self._listen_wake_compat(
                    self.WAKE_PHRASES,
                    timeout_s=999999
                )
                if not wake:
                    continue

                logging.info(f"[WakeRaw]: {wake}")

                # -------------------------
                # (2) MODO CONVERSACIÓN: 2 min sin wake
                # -------------------------
                active_until = time.time() + self.CONVERSATION_TIMEOUT_S

                while True:
                    if time.time() > active_until:
                        logging.info("[STT] (Dormida) Se acabó el modo conversación. Regresando a wake...")
                        break

                    # si está hablando, no escuches
                    if self._is_speaking:
                        time.sleep(0.05)
                        continue

                    logging.info("[STT] Escuchando comando...")
                    cmd = self.stt.listen(timeout_s=6)

                    if not cmd:
                        # no dijo nada, seguimos dentro del tiempo
                        continue

                    # extendemos ventana si sigue hablando (así no tienes que repetir wake)
                    active_until = time.time() + self.CONVERSATION_TIMEOUT_S

                    ok = self._procesar_comando(cmd)
                    if not ok:
                        self.speak("No entendí. Dímelo más directo, porfa.")

            except KeyboardInterrupt:
                self.speak("Cerrando asistente.")
                break
            except Exception as e:
                logging.error(f"[Error General]: {e}")
                time.sleep(0.3)


# ==================================================
# ===== [BLOQUE 9: MAIN] =====
# ==================================================
if __name__ == "__main__":
    RuthAssistant().run()
