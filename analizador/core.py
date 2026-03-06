import uiautomation as auto
from selenium import webdriver
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.edge.service import Service as EdgeService
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.edge.options import Options as EdgeOptions
import psutil

class Analisis:
    def __init__(self, titulo_ventana, controles):
        self.titulo_ventana = titulo_ventana
        self.controles = controles

# -------------------------
# Detectar navegador activo
# -------------------------
def detectar_navegador_activo():
    for proc in psutil.process_iter(attrs=["name"]):
        nombre = proc.info["name"].lower()
        if "chrome" in nombre:
            return "chrome"
        if "msedge" in nombre:
            return "edge"
    return None

# -------------------------
# Analizar con UIAutomation
# -------------------------
def analizar_uiautomation():
    ventana = auto.GetForegroundControl()
    if not ventana:
        print("[Ruth] No se pudo obtener la ventana activa.")
        return Analisis("(desconocido)", [])

    print(f"[Ruth] Ventana activa (UIAutomation): {ventana.Name or '(sin nombre)'}")
    controles = []

    for ctrl, depth in auto.WalkTree(ventana, getFirstChild=lambda c: c.GetFirstChildControl(),
                                     getNextSibling=lambda c: c.GetNextSiblingControl(),
                                     includeTop=False):
        try:
            if ctrl.ControlTypeName in ("ButtonControl", "EditControl"):
                if ctrl.Name and ctrl.Name.strip():
                    info = {
                        "tipo": ctrl.ControlTypeName.replace("Control", ""),
                        "nombre": ctrl.Name.strip()
                    }
                    controles.append(info)
        except:
            continue

    return Analisis(ventana.Name or "(sin nombre)", controles)

# -------------------------
# Analizar con Selenium (navegador abierto)
# -------------------------
def analizar_selenium():
    navegador = detectar_navegador_activo()
    if not navegador:
        print("[Ruth] No se detectó navegador (Chrome/Edge).")
        return Analisis("(sin navegador)", [])

    try:
        if navegador == "chrome":
            options = ChromeOptions()
            options.debugger_address = "127.0.0.1:9222"
            driver = webdriver.Chrome(service=ChromeService(), options=options)
        else:  # Edge
            options = EdgeOptions()
            options.debugger_address = "127.0.0.1:9222"
            driver = webdriver.Edge(service=EdgeService(), options=options)

        titulo = driver.title or "(sin título)"
        print(f"[Ruth] Conectado a {navegador.capitalize()} con Selenium. Página: {titulo}")

        controles = []
        # Inputs
        for e in driver.find_elements("xpath", "//input[@type='text' or @type='search' or @type='email' or @type='password' or @type='submit']"):
            name = e.get_attribute("aria-label") or e.get_attribute("placeholder") or e.get_attribute("name")
            if name and name.strip():
                controles.append({"tipo": "Input", "nombre": name.strip()})

        # Botones
        for e in driver.find_elements("xpath", "//button"):
            txt = e.text or e.get_attribute("aria-label")
            if txt and txt.strip():
                controles.append({"tipo": "Button", "nombre": txt.strip()})

        # Links
        for e in driver.find_elements("xpath", "//a"):
            txt = e.text or e.get_attribute("href")
            if txt and txt.strip():
                controles.append({"tipo": "Link", "nombre": txt.strip()})

        driver.quit()
        return Analisis(titulo, controles)

    except Exception as e:
        print(f"[Ruth] Error con Selenium: {e}")
        return Analisis("(error selenium)", [])

# -------------------------
# Punto de entrada
# -------------------------
def analizar_ventana_actual():
    analisis = analizar_uiautomation()

    if not analisis.controles:  # Si UIAutomation no detecta nada, probar con Selenium
        return analizar_selenium()

    return analisis
def elegir_enlace_por_indice(analisis, hablar=None):
    print("[Ruth] elegir_enlace_por_indice aún no implementado en esta versión.")
    return None

def abrir_enlace_por_indice(analisis, idx: int, hablar=None):
    print("[Ruth] abrir_enlace_por_indice aún no implementado en esta versión.")
    return False