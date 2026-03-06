Ruth: Hybrid Intelligent Windows Assistant 🤖💻
Ruth es un asistente virtual de alto rendimiento diseñado específicamente para la automatización y gestión avanzada del entorno Windows 10/11. A diferencia de los asistentes comerciales, Ruth opera bajo una arquitectura híbrida que combina la flexibilidad de Python con la potencia nativa de C++, garantizando baja latencia y control total sobre la API de Windows.

🚀 Diferenciadores de Ingeniería
Arquitectura Híbrida (Python + C++): Utiliza un núcleo lógico en Python para el procesamiento de lenguaje natural y un módulo nativo en C++ (ruth_muscles.pyd) para la ejecución de acciones críticas mediante WinAPI.

Privacidad Offline (Vosk): Implementa el motor de reconocimiento de voz Vosk, permitiendo que Ruth funcione al 100% sin conexión a internet y garantizando que los datos de voz nunca salgan del equipo.

Gestión Asíncrona de Audio: La salida de voz (TTS) se maneja mediante un sistema de colas asíncronas (Threaded Queues), evitando bloqueos en el ciclo principal de escucha.

Dispatcher Basado en Intenciones: Sistema de enrutamiento de comandos escalable que utiliza PLN (Procesamiento de Lenguaje Natural) para mapear comandos de voz a funciones específicas con extracción dinámica de entidades.

🛠️ Estructura del Proyecto
Plaintext

Ruth/
├── modelos/            # Modelos de lenguaje Vosk (Offline)
├── src/                # Código fuente del sistema
│   ├── Ruth.py         # Orquestador principal (Mente)
│   ├── nlp/            # Clasificación de intenciones y entidades
│   ├── modulos/        # Habilidades: Sistema, Barra de tareas, Gmail, CIT
│   └── utils/          # Motores de audio (Input/Output asíncrono)
├── core_native/        # Código fuente en C++ (WinAPI Bindings)
└── tests/              # Pruebas unitarias de lógica y NLP
🧠 Capacidades Principales
Gestión de Archivos: Copiar, mover, renombrar y eliminar archivos o carpetas mediante comandos de voz naturales ("Ruth, mueve la carpeta de descargas a documentos").

Control de Ventanas Nativo: Traer al frente, minimizar, maximizar o forzar el cierre de cualquier aplicación mediante el manejo de Handles (HWND) de Windows.

Capa Inteligente de Texto (CIT): Integración con el dictado nativo de Windows y automatización de escritura en aplicaciones como Bloc de Notas o CLI.

Automatización de Tareas: Incluye módulos para la limpieza automática de correos en Gmail y una grabadora de pasos (Automation Recorder) basada en eventos de mouse y teclado.

🔧 Requisitos e Instalación
Python 3.10+ y un compilador de C++ (MSVC sugerido).

Instalación de dependencias:

Bash

pip install vosk pyttsx3 sounddevice pybind11
Compilación de Músculos (Opcional): Si deseas el máximo rendimiento, compila el módulo de C++ ubicado en /core_native para generar el archivo .pyd.

👨‍💻 Sobre el Desarrollador
Este proyecto representa la convergencia entre la resolución de problemas lógicos y la ingeniería de sistemas. Desarrollado por un apasionado de la eficiencia y la automatización que busca transformar la interacción humano-computadora.