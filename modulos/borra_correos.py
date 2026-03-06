# Ruth/modulos/borra_correos.py
import json
import os
import time
import subprocess
from pynput import mouse
from autoclicker.core import ejecutar_clics

SECUENCIA_FOLDER = "automatizaciones"
SECUENCIA_FILE = os.path.join(SECUENCIA_FOLDER, "borra_mis_correos.json")
URL = "https://mail.google.com"

class ModuloBorraCorreos:
    def __init__(self):
        self.secuencia_file = SECUENCIA_FILE
        self.lista_clics = []
        self.tiempos_antes = []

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
        print(f"[Ruth] Clic #{idx+1} registrado en {pos[0]}")
        return pos[0]

    def registrar(self):
        print("[Ruth] Iniciando registro de clics para Gmail...")
        total_clics = int(input("[Ruth] ¿Cuántos clics deseas registrar?: "))
        self.tiempos_antes = []
        for i in range(total_clics):
            tiempo = float(input(f"[Ruth] Ingresa tiempo de espera antes del clic #{i+1} (segundos): "))
            self.tiempos_antes.append(tiempo)

        print(f"[Ruth] Abriendo {URL} en el navegador...")
        subprocess.Popen(['cmd', '/c', 'start', '', URL])
        time.sleep(3)

        self.lista_clics = []
        for i in range(total_clics):
            print(f"[Ruth] Posiciona el cursor para el clic #{i+1} y haz clic DERECHO...")
            pos = self.registrar_un_clic(i)
            self.lista_clics.append(pos)

        repeticiones = int(input("[Ruth] Ingresa cuántas veces repetir la secuencia: "))
        os.makedirs(os.path.dirname(self.secuencia_file), exist_ok=True)
        secuencia = {"clics": self.lista_clics, "tiempos_antes": self.tiempos_antes, "repeticiones": repeticiones}
        with open(self.secuencia_file, "w") as f:
            json.dump(secuencia, f)
        print(f"[Ruth] Secuencia guardada en {self.secuencia_file}.")

    def ejecutar(self):
        if not os.path.exists(self.secuencia_file):
            print("[Ruth] No hay secuencia guardada, se registrarán los clics...")
            self.registrar()

        with open(self.secuencia_file, "r") as f:
            secuencia = json.load(f)

        pasos = [{"tipo":"clic","pos":pos} for pos in secuencia["clics"]]
        tiempos = secuencia["tiempos_antes"]
        repeticiones = secuencia.get("repeticiones", 1)

        print(f"[Ruth] Abriendo {URL} en el navegador...")
        subprocess.Popen(['cmd', '/c', 'start', '', URL])
        time.sleep(3)

        ejecutar_clics(pasos, tiempos, repeticiones)

    def editar(self):
        if not os.path.exists(self.secuencia_file):
            print("[Ruth] No hay automatizaciones para editar.")
            return
        with open(self.secuencia_file, "r") as f:
            secuencia = json.load(f)
        print(f"[Ruth] Secuencia actual: {secuencia}")
        opcion = input("[Ruth] Cambiar repeticiones (r) o registrar nuevamente (n)?: ").lower()
        if opcion == "r":
            repeticiones = int(input("[Ruth] Nuevo número de repeticiones: "))
            secuencia["repeticiones"] = repeticiones
            with open(self.secuencia_file, "w") as f:
                json.dump(secuencia, f)
            print("[Ruth] Repeticiones actualizadas.")
        elif opcion == "n":
            os.remove(self.secuencia_file)
            print("[Ruth] Secuencia eliminada. Registrando nuevamente...")
            self.registrar()
        else:
            print("[Ruth] Opción no reconocida.")
