import json
import logging
import queue
import time
import audioop
from typing import Optional, List

from vosk import Model, KaldiRecognizer

try:
    import sounddevice as sd
    _SD_AVAILABLE = True
except ImportError:
    _SD_AVAILABLE = False


class RuthSTT:
    """
    STT con Vosk + sounddevice

    ✅ Resample REAL si input_sr != vosk_sr (audioop.ratecv)
    ✅ flush() para limpiar cola + Reset()
    ✅ listen() para comandos normales
    ✅ listen_wake() para wake words con grammar y partial
    """

    def __init__(self, model_path: str, vosk_sr: int = 16000, device: Optional[int] = None):
        if not _SD_AVAILABLE:
            raise RuntimeError("sounddevice no está instalado. pip install sounddevice")

        self.vosk_sr = int(vosk_sr)
        self.device = device
        self.audio_queue: "queue.Queue[bytes]" = queue.Queue(maxsize=80)

        self._is_paused = False
        self._ratecv_state = None  # estado interno para ratecv()

        self.model = Model(model_path)

        # Detectar sample rate real del dispositivo
        try:
            dev_info = sd.query_devices(device, "input")
            self.input_sr = int(dev_info.get("default_samplerate", 44100))
        except Exception:
            self.input_sr = 44100

        # recognizer principal (comandos)
        self.recognizer = KaldiRecognizer(self.model, self.vosk_sr)

        logging.info(f"[STT] Modelo cargado: {model_path}")
        logging.info(f"[STT] Dispositivo: {self.device} | input_sr={self.input_sr} -> vosk_sr={self.vosk_sr}")

    def set_pause(self, status: bool):
        self._is_paused = bool(status)
        state = "Pausado" if status else "Reanudado"
        logging.info(f"[STT] Reconocimiento de voz {state}.")

    def flush(self):
        """Limpia cola y resetea recognizer."""
        try:
            while True:
                self.audio_queue.get_nowait()
        except queue.Empty:
            pass

        try:
            self.recognizer.Reset()
        except Exception:
            pass

        self._ratecv_state = None

    def _audio_callback(self, indata, frames, time_info, status):
        if status:
            logging.debug(f"[STT] Status de audio: {status}")

        if self._is_paused:
            return

        try:
            raw = bytes(indata)

            # Resample REAL si el mic NO está en 16k
            if self.input_sr != self.vosk_sr:
                # width=2 (int16), channels=1
                raw, self._ratecv_state = audioop.ratecv(
                    raw, 2, 1, self.input_sr, self.vosk_sr, self._ratecv_state
                )

            if self.audio_queue.full():
                try:
                    self.audio_queue.get_nowait()
                except queue.Empty:
                    pass

            self.audio_queue.put_nowait(raw)

        except Exception:
            pass

    @staticmethod
    def _contains_phrase(text_norm: str, phrases_norm: List[str]) -> Optional[str]:
        for p in phrases_norm:
            if p and p in text_norm:
                return p
        return None

    def listen(self, timeout_s: Optional[float] = None) -> str:
        """
        Escucha y devuelve texto final (Result) con recognizer normal.
        """
        if self._is_paused:
            return ""

        self.flush()

        blocksize = int(self.input_sr * 0.25)  # 250ms
        with sd.RawInputStream(
            samplerate=self.input_sr,
            blocksize=blocksize,
            dtype="int16",
            channels=1,
            callback=self._audio_callback,
            device=self.device
        ):
            start = time.time()

            while True:
                if timeout_s and (time.time() - start) > timeout_s:
                    return ""

                try:
                    data = self.audio_queue.get(timeout=0.6)
                except queue.Empty:
                    continue

                if self.recognizer.AcceptWaveform(data):
                    result = json.loads(self.recognizer.Result())
                    text = (result.get("text") or "").strip().lower()
                    if text:
                        return text

    def listen_wake(
        self,
        wake_phrases: List[str],
        timeout_s: float = 15.0,
        use_grammar: bool = True,
        allow_partial: bool = True,
        show_prompt: bool = True,
        prompt_every_s: float = 18.0
    ) -> str:
        """
        Espera a que aparezca la frase wake.
        Retorna la frase detectada (normalizada a minúsculas).
        """
        if self._is_paused:
            return ""

        phrases_norm = [p.strip().lower() for p in (wake_phrases or []) if p and p.strip()]
        if not phrases_norm:
            return ""

        self.flush()

        # recognizer dedicado para wake (más preciso)
        if use_grammar:
            grammar = json.dumps(phrases_norm, ensure_ascii=False)
            rec = KaldiRecognizer(self.model, self.vosk_sr, grammar)
        else:
            rec = KaldiRecognizer(self.model, self.vosk_sr)

        blocksize = int(self.input_sr * 0.25)

        with sd.RawInputStream(
            samplerate=self.input_sr,
            blocksize=blocksize,
            dtype="int16",
            channels=1,
            callback=self._audio_callback,
            device=self.device
        ):
            start = time.time()
            last_prompt = 0.0

            while True:
                if timeout_s and (time.time() - start) > timeout_s:
                    return ""

                now = time.time()
                if show_prompt and (now - last_prompt) > prompt_every_s:
                    logging.info("[STT] (Dormida) Di 'oye asistente' o 'oye ruth' para activarme...")
                    last_prompt = now

                try:
                    data = self.audio_queue.get(timeout=0.6)
                except queue.Empty:
                    continue

                if rec.AcceptWaveform(data):
                    result = json.loads(rec.Result())
                    text = (result.get("text") or "").strip().lower()
                    if text:
                        hit = self._contains_phrase(text, phrases_norm)
                        if hit:
                            logging.info(f"[STT] Wake detectado: {hit}")
                            return hit

                if allow_partial:
                    try:
                        partial = json.loads(rec.PartialResult()).get("partial", "").strip().lower()
                        if partial:
                            hit = self._contains_phrase(partial, phrases_norm)
                            if hit:
                                logging.info(f"[STT] Wake detectado (partial): {hit}")
                                return hit
                    except Exception:
                        pass
