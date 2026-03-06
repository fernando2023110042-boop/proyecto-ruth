# ruth/utils/voz.py
# ===========================================
# Voz de Ruth: TTS (pyttsx3) + STT (Vosk)
# - TTS robusto con control de velocidad/volumen/voz y modo asíncrono
# - STT con Vosk: pausa/reanudación (semáforo), timeout, y fallback a PyAudio
# - Utilidades para listar y elegir dispositivo de entrada
# ===========================================

import json
import threading
import time
from typing import Optional, Callable, List

import pyttsx3

# ---- Dependencias de audio para entrada (STT) ----
# Preferimos sounddevice; si no, intentamos PyAudio como fallback.
try:
    import sounddevice as sd
    _SD_OK = True
except Exception:
    sd = None
    _SD_OK = False

try:
    import pyaudio
    _PA_OK = True
except Exception:
    pyaudio = None
    _PA_OK = False

from vosk import KaldiRecognizer

# ======================
# TTS (pyttsx3)
# ======================
_TTS_LOCK = threading.RLock()
_tts = pyttsx3.init()  # en Windows usa sapi5
_tts.setProperty("rate", 170)
_tts.setProperty("volume", 1.0)

_voz_activa = True
_tts_hilo: Optional[threading.Thread] = None

def activar_voz():
    """Activa la salida de voz de Ruth (TTS)."""
    global _voz_activa
    _voz_activa = True
    print("[Ruth] Voz activada.")

def desactivar_voz():
    """Desactiva la salida de voz de Ruth (TTS)."""
    global _voz_activa
    _voz_activa = False
    print("[Ruth] Voz desactivada.")

def configurar_tts(velocidad: Optional[int] = None, volumen: Optional[float] = None, voz_nombre_contiene: Optional[str] = None):
    """Configura propiedades del TTS: velocidad (wpm), volumen (0-1), y voz que contenga cierto texto en su nombre/idioma."""
    with _TTS_LOCK:
        if velocidad is not None:
            _tts.setProperty("rate", int(velocidad))
        if volumen is not None:
            _tts.setProperty("volume", float(volumen))
        if voz_nombre_contiene:
            try:
                voces = _tts.getProperty("voices") or []
                target = voz_nombre_contiene.lower()
                for v in voces:
                    nm = f"{getattr(v, 'name', '')} {getattr(v, 'languages', '')}".lower()
                    if target in nm:
                        _tts.setProperty("voice", v.id)
                        break
            except Exception as e:
                print(f"[Ruth][TTS] No se pudo seleccionar voz: {e}")

def _tts_say_blocking(texto: str):
    with _TTS_LOCK:
        _tts.say(texto)
        _tts.runAndWait()

def hablar(texto: str, bloquear: bool = True):
    """
    Imprime y habla el texto si la voz está activa.
    - bloquear=True (por defecto): se espera a que termine de hablar (comportamiento clásico).
    - bloquear=False: habla en un hilo aparte (no bloquea).
    """
    print(f"[Ruth] {texto}")
    if not _voz_activa or not texto:
        return

    if bloquear:
        try:
            _tts_say_blocking(texto)
        except Exception as e:
            print(f"[Ruth][TTS] Error al hablar: {e}")
        return

    # Modo no bloqueante
    global _tts_hilo
    def _runner():
        try:
            _tts_say_blocking(texto)
        except Exception as e:
            print(f"[Ruth][TTS] Error en hilo TTS: {e}")

    # Evitar lanzar demasiados hilos simultáneos:
    if _tts_hilo and _tts_hilo.is_alive():
        # Dejamos que el hilo actual termine; lanzamos otro en paralelo si es necesario
        pass
    _tts_hilo = threading.Thread(target=_runner, daemon=True)
    _tts_hilo.start()

# ======================
# STT (Vosk offline)
# ======================

# Semáforo de pausa (para coexistir con dictado nativo Win+H)
_is_paused = False
_listeners_estado: List[Callable[[bool], None]] = []

# Dispositivo de entrada (índice o nombre). Si None => default del SO
_input_device_index: Optional[int] = None
_samplerate_default = 16000  # Típico para Vosk; ideal si el dispositivo lo soporta.

def registrar_listener_cambio_estado(cb: Callable[[bool], None]):
    """Registra callbacks que se disparan cuando se pausa/reanuda el STT."""
    _listeners_estado.append(cb)

def _emitir_estado():
    for cb in _listeners_estado:
        try:
            cb(_is_paused)
        except Exception:
            pass

def pausar_vosk():
    """Activa pausa: el bucle de escucha no debería capturar audio."""
    global _is_paused
    _is_paused = True
    print("[Vosk] Pausado para ceder el micrófono (p. ej. a Windows H).")
    _emitir_estado()

def reanudar_vosk():
    """Quita pausa: el bucle de escucha vuelve a capturar audio."""
    global _is_paused
    _is_paused = False
    print("[Vosk] Reanudado. Ruth vuelve a escuchar comandos.")
    _emitir_estado()

def esta_pausado() -> bool:
    """Devuelve True si el STT está pausado."""
    return _is_paused

def listar_dispositivos_entrada() -> list:
    """Devuelve una lista de dicts con info de dispositivos de entrada disponibles."""
    dispositivos = []
    if _SD_OK:
        try:
            for idx, dev in enumerate(sd.query_devices()):
                if dev.get("max_input_channels", 0) > 0:
                    dispositivos.append({
                        "index": idx,
                        "name": dev.get("name", f"Device {idx}"),
                        "hostapi": dev.get("hostapi", None),
                        "default_samplerate": dev.get("default_samplerate", None)
                    })
        except Exception as e:
            print(f"[Ruth][STT] Error listando con SoundDevice: {e}")

    if not dispositivos and _PA_OK:
        try:
            pa = pyaudio.PyAudio()
            for idx in range(pa.get_device_count()):
                info = pa.get_device_info_by_index(idx)
                if info.get("maxInputChannels", 0) > 0:
                    dispositivos.append({
                        "index": idx,
                        "name": info.get("name", f"Device {idx}"),
                        "hostapi": info.get("hostApi", None),
                        "default_samplerate": info.get("defaultSampleRate", None)
                    })
            pa.terminate()
        except Exception as e:
            print(f"[Ruth][STT] Error listando con PyAudio: {e}")

    return dispositivos

def configurar_dispositivo_entrada(index: Optional[int] = None):
    """Fija el índice del dispositivo de entrada a usar (None para default)."""
    global _input_device_index
    _input_device_index = index
    print(f"[Ruth][STT] Dispositivo de entrada fijado a: {index if index is not None else 'default'}")

def _escuchar_sd(model, samplerate: int, timeout_s: Optional[float], devolver_parcial: bool) -> str:
    """Ruta con sounddevice."""
    import queue
    q = queue.Queue()
    recognizer = KaldiRecognizer(model, samplerate)

    def callback(indata, frames, time_info, status):
        if status:
            print(f"[Vosk][SD] {status}", flush=True)
        try:
            q.put(bytes(indata))
        except Exception:
            pass

    # Selección de dispositivo
    sd_kwargs = {
        "samplerate": samplerate,
        "blocksize": 8000,
        "dtype": "int16",
        "channels": 1,
        "callback": callback
    }
    if _input_device_index is not None:
        sd_kwargs["device"] = _input_device_index

    t0 = time.time()
    with sd.RawInputStream(**sd_kwargs):
        print("\n[Ruth] Escuchando...")
        texto_final = ""
        while True:
            if _is_paused:
                # Si está pausado, salimos devolviendo vacío (no bloquear)
                print("[Vosk] Escucha pausada. Saliendo sin capturar.")
                return ""

            if timeout_s is not None and (time.time() - t0) > timeout_s:
                # Timeout duro: devolvemos lo que haya (final o parcial)
                try:
                    parcial = json.loads(recognizer.PartialResult()).get("partial", "").strip().lower()
                except Exception:
                    parcial = ""
                return texto_final or parcial

            try:
                data = q.get(timeout=0.5)
            except Exception:
                continue

            if recognizer.AcceptWaveform(data):
                try:
                    result = json.loads(recognizer.Result())
                    texto_final = (result.get("text") or "").strip().lower()
                except Exception:
                    texto_final = ""
                break
            elif devolver_parcial:
                # Podemos ir actualizando un parcial si se requiere
                try:
                    parcial = json.loads(recognizer.PartialResult()).get("partial", "").strip().lower()
                    if parcial:
                        texto_final = parcial
                except Exception:
                    pass

    return texto_final

def _escuchar_pyaudio(model, samplerate: int, timeout_s: Optional[float], devolver_parcial: bool) -> str:
    """Ruta con PyAudio (fallback cuando sounddevice no está disponible)."""
    if not _PA_OK:
        return ""

    recognizer = KaldiRecognizer(model, samplerate)
    pa = pyaudio.PyAudio()

    # Dispositivo
    stream_kwargs = {
        "format": pyaudio.paInt16,
        "channels": 1,
        "rate": samplerate,
        "input": True,
        "frames_per_buffer": 8000
    }
    if _input_device_index is not None:
        stream_kwargs["input_device_index"] = _input_device_index

    stream = pa.open(**stream_kwargs)
    stream.start_stream()

    print("\n[Ruth] Escuchando...")
    t0 = time.time()
    texto_final = ""
    try:
        while True:
            if _is_paused:
                print("[Vosk] Escucha pausada. Saliendo sin capturar.")
                return ""

            if timeout_s is not None and (time.time() - t0) > timeout_s:
                try:
                    parcial = json.loads(recognizer.PartialResult()).get("partial", "").strip().lower()
                except Exception:
                    parcial = ""
                return texto_final or parcial

            data = stream.read(8000, exception_on_overflow=False)
            if recognizer.AcceptWaveform(data):
                try:
                    result = json.loads(recognizer.Result())
                    texto_final = (result.get("text") or "").strip().lower()
                except Exception:
                    texto_final = ""
                break
            elif devolver_parcial:
                try:
                    parcial = json.loads(recognizer.PartialResult()).get("partial", "").strip().lower()
                    if parcial:
                        texto_final = parcial
                except Exception:
                    pass
    finally:
        try:
            stream.stop_stream()
            stream.close()
        except Exception:
            pass
        try:
            pa.terminate()
        except Exception:
            pass

    return texto_final

def escuchar(model=None,
             samplerate: int = _samplerate_default,
             timeout_s: Optional[float] = None,
             devolver_parcial: bool = False,
             esperar_si_pausado: bool = False) -> str:
    """
    Escucha por micrófono y devuelve la frase en minúsculas.
    - model: instancia de vosk.Model previamente cargada (requerida).
    - samplerate: Hz (por defecto 16000). Usar el que soporte tu dispositivo.
    - timeout_s: si se excede, devuelve lo que tenga (final o parcial).
    - devolver_parcial: True => permite devolver texto parcial si no hubo final.
    - esperar_si_pausado: False => si está pausado, sale y devuelve "" inmediato.
                            True  => espera a que se quite la pausa (útil en workflows específicos).
    """
    if model is None:
        hablar("No tengo el reconocimiento de voz configurado.")
        return ""

    # Si está pausado y no queremos esperar, salimos
    if _is_paused and not esperar_si_pausado:
        print("[Vosk] Está en pausa. No se capturó audio.")
        return ""

    # Si queremos esperar a que se quite la pausa (p. ej. tras Win+H)
    if _is_paused and esperar_si_pausado:
        print("[Vosk] Pausado; esperando reanudación...")
        while _is_paused:
            time.sleep(0.05)

    # Ruta preferida: sounddevice
    if _SD_OK:
        try:
            texto = _escuchar_sd(model, samplerate, timeout_s, devolver_parcial)
            if texto:
                print(f"[Tú]: {texto}")
            elif texto == "":
                # Silencioso o pausa; evitamos mensaje intrusivo aquí
                pass
            return texto or ""
        except Exception as e:
            print(f"[Ruth][STT] Error con SoundDevice: {e}")

    # Fallback: PyAudio
    if _PA_OK:
        try:
            texto = _escuchar_pyaudio(model, samplerate, timeout_s, devolver_parcial)
            if texto:
                print(f"[Tú]: {texto}")
            return texto or ""
        except Exception as e:
            print(f"[Ruth][STT] Error con PyAudio: {e}")

    # Si no tenemos ni SD ni PA operativos
    hablar("No tengo acceso al micrófono. Revisa las dependencias de audio.")
    return ""
