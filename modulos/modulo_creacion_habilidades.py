# modulos/modulo_creacion_habilidades.py
import os
import json
import time
import webbrowser
from pynput import mouse
from autoclicker.core import ejecutar_clics, detectar_tipo_cursor
from utils.voz import hablar, escuchar
from analizador.core import analizar_ventana_actual

SECUENCIA_FOLDER = "automatizaciones"

class ModuloCreacionHabilidades:
    def __init__(self):
        self.secuencia_file = None
        self.lista_pasos = []
        self.tiempos_antes = []
        self.nombre_habilidad = None
        self._ultimo_tiempo = None  # para calcular tiempos reales

    # ================================
    # Registro de un clic con analizador
    # ================================
    def registrar_un_clic(self, idx):
        pos = []

        def on_click(x, y, button, pressed):
            if pressed and button == mouse.Button.right:
                pos.append((x, y))
                return False

        while not pos:
            listener = mouse.Listener(on_click=on_click)
            listener.start()
            listener.join()

        tipo = detectar_tipo_cursor()

        # Intentar análisis de la ventana activa
        analisis = analizar_ventana_actual()
        contexto = None
        if analisis and analisis.controles:
            if len(analisis.controles) > 0:
                contexto = analisis.controles[0]  # futuro: elegir el más cercano

        if contexto:
            hablar(f"Paso {idx+1} registrado en {pos[0]} como {contexto['tipo']} - {contexto['nombre']}")
            paso = {"tipo": contexto["tipo"], "texto": contexto["nombre"], "pos": pos[0]}
        else:
            hablar(f"Paso {idx+1} registrado en {pos[0]} como {tipo.upper()}")
            paso = {"tipo": tipo, "pos": pos[0]}

        # Si es texto, preguntar qué escribir con confirmación
        if paso["tipo"] == "texto" or tipo == "texto":
            while True:
                hablar("¿Qué texto deseas escribir en este cajón?")
                texto = escuchar()

                if not texto:
                    hablar("No entendí. Repite el texto.")
                    continue

                hablar(f"¿Quieres que escriba '{texto}'?")
                confirmacion = escuchar()

                if confirmacion in ["sí", "si", "correcto", "yes"]:
                    paso["descripcion"] = texto
                    paso["press_enter"] = True
                    hablar("Texto confirmado y guardado.")
                    break
                else:
                    hablar("Texto no confirmado. Intentemos de nuevo.")
        return paso

    # ================================
    # Registro de toda la secuencia
    # ================================
    def registrar(self):
        hablar("Iniciando creación de una nueva habilidad. Dime el nombre de la habilidad.")

        # Confirmación del nombre
        nombre = ""
        while True:
            nombre = escuchar()
            if not nombre:
                hablar("No entendí. Repite el nombre de la habilidad.")
                continue

            hablar(f"¿Quieres llamar a esta habilidad '{nombre}'?")
            confirmacion = escuchar()
            if confirmacion in ["sí", "si", "correcto", "yes"]:
                break
            else:
                hablar("De acuerdo, dime nuevamente el nombre.")

        self.nombre_habilidad = nombre.replace(" ", "_")
        self.secuencia_file = os.path.join(SECUENCIA_FOLDER, f"{self.nombre_habilidad}.json")

        self.tiempos_antes = []
        self.lista_pasos = []
        self._ultimo_tiempo = time.time()

        # 🔹 Abrir navegador predeterminado
        hablar("Abriendo navegador predeterminado...")
        webbrowser.open("https://www.google.com")  # ejemplo
        time.sleep(3)

        while True:
            idx = len(self.lista_pasos)
            hablar(f"Posiciona el cursor y haz clic derecho para registrar el paso {idx+1}.")
            paso = self.registrar_un_clic(idx)

            # Calcular tiempo transcurrido desde el último paso
            ahora = time.time()
            delta = ahora - self._ultimo_tiempo
            self._ultimo_tiempo = ahora
            self.tiempos_antes.append(delta)

            self.lista_pasos.append(paso)

            hablar("¿Quieres registrar otro paso?")
            respuesta = escuchar()
            if respuesta in ["no", "terminar", "guardar"]:
                break

        # Preguntar repeticiones con confirmación
        while True:
            hablar("¿Cuántas veces quieres repetir esta secuencia?")
            rep = escuchar()
            try:
                repeticiones = int(rep)
                break
            except:
                hablar("No entendí el número. Repítelo por favor.")
        os.makedirs(SECUENCIA_FOLDER, exist_ok=True)

        secuencia = {
            "pasos": self.lista_pasos,
            "tiempos_antes": self.tiempos_antes,
            "repeticiones": repeticiones
        }

        with open(self.secuencia_file, "w", encoding="utf-8") as f:
            json.dump(secuencia, f, indent=4)

        hablar(f"Habilidad {self.nombre_habilidad} guardada con éxito.")

    # ================================
    # Ejecución
    # ================================
    def ejecutar(self, nombre_habilidad):
        secuencia_file = os.path.join(SECUENCIA_FOLDER, f"{nombre_habilidad}.json")
        if not os.path.exists(secuencia_file):
            hablar("No encontré esa habilidad. ¿Quieres crearla ahora?")
            return

        with open(secuencia_file, "r", encoding="utf-8") as f:
            secuencia = json.load(f)

        pasos = secuencia["pasos"]
        tiempos = secuencia["tiempos_antes"]
        repeticiones = secuencia.get("repeticiones", 1)

        hablar("Ejecutando la habilidad " + nombre_habilidad)
        ejecutar_clics(pasos, tiempos, repeticiones=repeticiones)
