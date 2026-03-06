import pyttsx3
import threading
import queue
import logging

class RuthTTS:
    """Clase profesional para el manejo de salida de voz (TTS) con cola de mensajes."""
    
    def __init__(self, rate: int = 170, volume: float = 1.0):
        self._engine = pyttsx3.init()
        self._engine.setProperty("rate", rate)
        self._engine.setProperty("volume", volume)
        
        self._queue = queue.Queue()
        self._stop_event = threading.Event()
        self._is_active = True
        
        # Hilo trabajador para procesar la cola de habla
        self._worker_thread = threading.Thread(target=self._worker, daemon=True)
        self._worker_thread.start()
        
        logging.info("[TTS] Motor de salida de voz inicializado con sistema de colas.")

    def set_active(self, status: bool):
        """Activa o desactiva la salida de voz globalmente."""
        self._is_active = status
        state = "activada" if status else "desactivada"
        print(f"[Ruth] Voz {state}.")

    def speak(self, text: str):
        """Encola un texto para ser hablado de forma asíncrona."""
        if not self._is_active or not text:
            return
        self._queue.put(text)

    def _worker(self):
        """Bucle del hilo que procesa los textos uno por uno."""
        while not self._stop_event.is_set():
            try:
                # Espera 1 segundo por un mensaje para no saturar el CPU
                text = self._queue.get(timeout=1)
                self._engine.say(text)
                self._engine.runAndWait()
                self._queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                logging.error(f"[TTS] Error en el hilo de habla: {e}")

    def stop(self):
        """Detiene el hilo trabajador de forma segura."""
        self._stop_event.set()
        self._worker_thread.join()