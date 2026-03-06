import pyautogui
import threading
import time
import speech_recognition as sr
from pynput import keyboard
import ctypes
from ctypes import wintypes

# ===========================
# Estado global
# ===========================
stop_event = threading.Event()

# ===========================
# Listener de tecla de pánico (ESC)
# ===========================
def escuchar_tecla_panico():
    def on_press(key):
        if key == keyboard.Key.esc:
            stop_event.set()
            print("\n[Autoclicker] ⚠️ Ejecución detenida por tecla de pánico.")

    listener = keyboard.Listener(on_press=on_press)
    listener.start()

# ===========================
# Voz → Texto con confirmación
# ===========================
def escuchar_y_confirmar(mensaje):
    recognizer = sr.Recognizer()
    mic = sr.Microphone()
    while True:
        try:
            print(f"[Ruth] Dime {mensaje}...")
            with mic as source:
                recognizer.adjust_for_ambient_noise(source)
                audio = recognizer.listen(source, timeout=5, phrase_time_limit=10)
            texto = recognizer.recognize_google(audio, language="es-ES").strip()
            print(f"[Tú]: {texto}")

            # Confirmación
            print(f"[Ruth] ¿Es correcto '{texto}'? Di 'correcto' o 'negativo'...")
            while True:
                with mic as source:
                    recognizer.adjust_for_ambient_noise(source)
                    audio_conf = recognizer.listen(source, timeout=5, phrase_time_limit=5)
                try:
                    confirmacion = recognizer.recognize_google(audio_conf, language="es-ES").lower().strip()
                    if confirmacion in ["correcto", "yes", "sí", "si"]:
                        print(f"[Ruth] ✅ Texto confirmado: '{texto}'")
                        return texto
                    elif confirmacion in ["negativo", "incorrecto", "mal", "no"]:
                        print("[Ruth] ❌ Vamos a intentar de nuevo...")
                        break
                    else:
                        print("[Ruth] No entendí la confirmación, di 'correcto' o 'negativo'.")
                except sr.UnknownValueError:
                    print("[Ruth] No entendí, di 'correcto' o 'negativo'.")
        except (sr.UnknownValueError, sr.WaitTimeoutError):
            print("[Ruth] No entendí, intenta de nuevo.")

# ===========================
# Cursor (detección tipo)
# ===========================
class CURSORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hCursor", wintypes.HANDLE),
        ("ptScreenPos", wintypes.POINT)
    ]

STANDARD_CURSORS = {
    32512: ("Arrow", "clic"),
    32513: ("I-Beam", "texto"),
    32514: ("Wait", "ninguno"),
    32549: ("Hand", "clic")
}

def get_cursor_type():
    cursor_info = CURSORINFO()
    cursor_info.cbSize = ctypes.sizeof(cursor_info)
    ctypes.windll.user32.GetCursorInfo(ctypes.byref(cursor_info))
    hcursor = cursor_info.hCursor
    for idc, (name, categoria) in STANDARD_CURSORS.items():
        if hcursor == ctypes.windll.user32.LoadCursorW(None, idc):
            return name, categoria
    return "Desconocido", "ninguno"

# ===========================
# Interacciones de alto nivel
# ===========================
def clic_en_control(control):
    """
    Ejecuta clic en el control detectado.
    El control debe ser un dict con al menos {"pos": (x,y), "tipo": "Button/Link/etc.", "texto": "..."}
    """
    if not control:
        print("[Autoclicker] ⚠️ No se recibió control.")
        return

    x, y = control.get("pos", (None, None))
    if x is None or y is None:
        print(f"[Autoclicker] ⚠️ Control sin posición: {control}")
        return

    pyautogui.click(x, y)
    print(f"[Autoclicker] ✅ Clic en control: {control.get('tipo', 'desconocido')} - {control.get('texto', '')}")

def escribir_en_control(control, descripcion="texto a escribir"):
    """
    Ejecuta clic + escritura en el control detectado.
    """
    if not control:
        print("[Autoclicker] ⚠️ No se recibió control.")
        return

    x, y = control.get("pos", (None, None))
    if x is None or y is None:
        print(f"[Autoclicker] ⚠️ Control sin posición: {control}")
        return

    pyautogui.click(x, y)
    texto = escuchar_y_confirmar(descripcion)
    pyautogui.typewrite(texto)
    print(f"[Autoclicker] ✅ Texto '{texto}' escrito en control: {descripcion}")

# ===========================
# Ejecución de secuencia (compatibilidad)
# ===========================
def ejecutar_clics(pasos, tiempos_antes, repeticiones=1):
    """
    Ejecución de secuencias predefinidas (modo clásico).
    """
    stop_event.clear()
    threading.Thread(target=escuchar_tecla_panico, daemon=True).start()

    print("[Autoclicker] 🚀 Ejecutando secuencia...")

    for ciclo in range(1, repeticiones + 1):
        if stop_event.is_set():
            break

        for idx, paso in enumerate(pasos):
            if stop_event.is_set():
                break

            wait = tiempos_antes[idx] if idx < len(tiempos_antes) else 0.5
            time.sleep(wait)

            x, y = int(paso["pos"][0]), int(paso["pos"][1])
            pyautogui.moveTo(x, y, duration=0.1)
            tipo_guardado = paso.get("tipo", "clic")

            if tipo_guardado == "clic":
                pyautogui.click(x, y)
                print(f"[Autoclicker] ✅ Clic en {x},{y}")

            elif tipo_guardado == "texto":
                pyautogui.click(x, y)
                texto = escuchar_y_confirmar(paso.get("descripcion", "el texto a escribir"))
                pyautogui.typewrite(texto)
                if paso.get("press_enter"):
                    pyautogui.press("enter")
                print(f"[Autoclicker] ✅ Texto '{texto}' en {x},{y}")

    if not stop_event.is_set():
        print("[Autoclicker] ✅ Secuencia completada.")
def detectar_tipo_cursor():
    """
    Devuelve la categoría actual del cursor (clic, texto o ninguno).
    """
    _, categoria = get_cursor_type()
    return categoria
