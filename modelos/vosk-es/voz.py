import json
import pyttsx3
import pyaudio
from vosk import Model, KaldiRecognizer

# ======================
# TTS (pyttsx3)
# ======================
_tts = pyttsx3.init()
_tts.setProperty("rate", 170)
_tts.setProperty("volume", 1.0)

_voz_activa = True

def activar_voz():
    global _voz_activa
    _voz_activa = True
    print("[Ruth] Voz activada.")

def desactivar_voz():
    global _voz_activa
    _voz_activa = False
    print("[Ruth] Voz desactivada.")

def hablar(texto: str):
    """Imprime y habla el texto si la voz está activa."""
    print(f"[Ruth] {texto}")
    if _voz_activa:
        _tts.say(texto)
        _tts.runAndWait()

# ======================
# STT (Vosk offline)
# ======================
# Importante: carga UN SOLO modelo global para todo el programa.
# Ruta por defecto esperada: modelos/vosk-es
try:
    _vosk_model = Model("modelos/vosk-es")
    _recognizer = KaldiRecognizer(_vosk_model, 16000)
except Exception as e:
    _vosk_model = None
    _recognizer = None
    print("[Ruth] ATENCIÓN: No pude cargar el modelo de Vosk. Error:", e)

def escuchar() -> str:
    """Escucha por micrófono y devuelve la frase en minúsculas. Vacío si no entiende."""
    if _recognizer is None:
        hablar("No tengo el reconocimiento de voz configurado.")
        return ""

    print("\n[Ruth] Escuchando...")
    pa = pyaudio.PyAudio()
    stream = pa.open(format=pyaudio.paInt16, channels=1, rate=16000,
                     input=True, frames_per_buffer=8192)
    stream.start_stream()

    texto = ""
    try:
        while True:
            data = stream.read(4096, exception_on_overflow=False)
            if _recognizer.AcceptWaveform(data):
                result = json.loads(_recognizer.Result())
                texto = (result.get("text") or "").strip().lower()
                break
    finally:
        stream.stop_stream()
        stream.close()
        pa.terminate()

    if texto:
        print(f"[Tú]: {texto}")
        return texto
    else:
        hablar("No entendí lo que dijiste.")
        return ""
