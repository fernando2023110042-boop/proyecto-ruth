#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

namespace py = pybind11;

// ====== SOLO PROTOTIPOS (declaraciones) ======
bool abrir_carpeta(const std::wstring& path_w);
std::vector<std::wstring> listar_archivos(const std::wstring& dir_w);
bool traer_ventana_por_titulo(const std::wstring& subcadena_titulo);
std::wstring get_last_error_w();

// Mouse
bool mouse_move_to(int x, int y);
bool mouse_click(const std::wstring& button, bool is_double);
bool mouse_wheel(int delta);

// Teclado
bool key_tap(const std::wstring& key);
bool key_down(const std::wstring& key);
bool key_up(const std::wstring& key);
bool type_text(const std::wstring& text, int per_key_delay_ms);

bool click_at(int x, int y, const std::wstring& button, bool is_double);
bool key_combo(const std::vector<std::wstring>& keys);

bool cerrar_por_titulo(const std::wstring& subcadena_titulo);

bool screenshot_screen_bmp(const std::wstring& out_path);

// Autoclicker
bool autoclicker_start(int x, int y, const std::wstring& button, int interval_ms);
bool autoclicker_stop();
bool autoclicker_set_stop_vk(int vk_code);

// Hardening
std::wstring get_last_error_w();

// Nuevas funciones
bool screenshot_window_bmp(const std::wstring& substr_title, const std::wstring& out_path);
bool cerrar_por_exe(const std::wstring& exe_basename);
bool open_program(const std::wstring& exe_path, const std::wstring& args, const std::wstring& cwd);
bool key_combo_str(const std::wstring& combo);


// ====== pybind11 module ======
PYBIND11_MODULE(ruth_muscles, m) {
    m.doc() = "Ruth C++ muscles - modulo habilidades sistema";

    // Sistema / archivos
    m.def("abrir_carpeta", [](const std::string &path) {
    #ifdef _WIN32
        std::wstring path_w(path.begin(), path.end());
        return abrir_carpeta(path_w);
    #else
        return false;
    #endif
    });

    m.def("listar_archivos", [](const std::string &dir) {
    #ifdef _WIN32
        std::wstring dir_w(dir.begin(), dir.end());
        return listar_archivos(dir_w);
    #else
        return std::vector<std::wstring>{};
    #endif
    });

    m.def("traer_ventana_por_titulo", [](const std::string &substr_title) {
    #ifdef _WIN32
        std::wstring w(substr_title.begin(), substr_title.end());
        return traer_ventana_por_titulo(w);
    #else
        return false;
    #endif
    });

    // Mouse
    m.def("mouse_move_to", &mouse_move_to, "Mueve el cursor a x,y absolutos");
    
    m.def("mouse_click", [](const std::string& button, bool is_double) {
        std::wstring w(button.begin(), button.end());
        return mouse_click(w, is_double);
    }, py::arg("button") = "left", py::arg("is_double") = false);
    
    m.def("mouse_wheel", &mouse_wheel, py::arg("delta"));

    // Teclado
    m.def("key_tap", [](const std::string& key){
        std::wstring w(key.begin(), key.end());
        return key_tap(w);
    });
    
    m.def("key_down", [](const std::string& key){
        std::wstring w(key.begin(), key.end());
        return key_down(w);
    });
    
    m.def("key_up", [](const std::string& key){
        std::wstring w(key.begin(), key.end());
        return key_up(w);
    });
    
    m.def("type_text", [](const std::string& text, int per_key_delay_ms){
        std::wstring w(text.begin(), text.end());
        return type_text(w, per_key_delay_ms);
    }, py::arg("text"), py::arg("per_key_delay_ms") = 10);

    // ===== Compuestas =====
    m.def("click_at", [](int x, int y, const std::string& button, bool is_double) {
        std::wstring w(button.begin(), button.end());
        return click_at(x, y, w, is_double);
        }, py::arg("x"), py::arg("y"), py::arg("button") = "left", py::arg("is_double") = false,
            "Mueve a (x,y) y hace click (left/right/middle), doble opcional.");

    
    m.def("key_combo_list", [](const std::vector<std::string>& keys) {
        std::vector<std::wstring> wk;
        wk.reserve(keys.size());
        for (auto& s : keys) wk.emplace_back(s.begin(), s.end());
        return key_combo(wk);
        }, py::arg("keys"), "Presiona combinaci�n: ej. ['ctrl','s'] o ['alt','f4'].");
    
    // ===== Ventanas extra =====
    
    m.def("cerrar_por_titulo", [](const std::string& substr) {
        std::wstring w(substr.begin(), substr.end());
        return cerrar_por_titulo(w);
        }, "Cierra la primera ventana cuyo t�tulo contenga la subcadena.");

    // ===== Programas =====
    
    m.def("open_program", [](const std::string& exe, py::object args, py::object cwd){
        std::wstring wexe(exe.begin(), exe.end());
        std::wstring wargs, wcwd;
        if (!args.is_none()) {
            auto s = py::cast<std::string>(args);
            wargs.assign(s.begin(), s.end());
        }
        if (!cwd.is_none()) {
            auto s = py::cast<std::string>(cwd);
            wcwd.assign(s.begin(), s.end());
        }
        return open_program(wexe, wargs, wcwd);
    }, py::arg("exe_path"), py::arg("args") = py::none(), py::arg("cwd") = py::none(),
       "Abre programa/archivo con parámetros y directorio de trabajo opcional.");

    // ===== Screenshot =====
    m.def("screenshot_screen_bmp", [](const std::string& out_path) {
        std::wstring w(out_path.begin(), out_path.end());
        return screenshot_screen_bmp(w);
        }, "Captura la pantalla completa a un BMP en out_path.");

    // ===== Autoclicker =====
    m.def("autoclicker_start", [](int x, int y, const std::string& button, int interval_ms) {
        std::wstring w(button.begin(), button.end());
        return autoclicker_start(x, y, w, interval_ms);
        }, py::arg("x"), py::arg("y"), py::arg("button") = "left", py::arg("interval_ms") = 50,
            "Inicia autoclicker (hotkey stop por defecto VK_END).");

   
    m.def("autoclicker_stop", &autoclicker_stop, "Detiene autoclicker si est� activo.");
    
    m.def("autoclicker_set_stop_vk", &autoclicker_set_stop_vk, py::arg("vk_code"),
        "Define la tecla VK usada para detener (por defecto VK_END=0x23).");

        // ===== Hardening =====
    m.def("get_last_error", [](){
        auto w = get_last_error_w();
        return std::string(w.begin(), w.end());
    }, "Devuelve el último mensaje de error (si alguna operación falló).");

    // ===== Window screenshot =====
    m.def("screenshot_window_bmp", [](const std::string& substr, const std::string& out_path){
        std::wstring ws(substr.begin(), substr.end());
        std::wstring wo(out_path.begin(), out_path.end());
        return screenshot_window_bmp(ws, wo);
    }, "Captura solo la ventana cuyo título contenga la subcadena.");

    // ===== Cerrar por exe =====
    m.def("cerrar_por_exe", [](const std::string& exe){
        std::wstring w(exe.begin(), exe.end());
        return cerrar_por_exe(w);
    }, "Cierra la primera ventana cuyo proceso (basename) coincida, ej. 'notepad.exe'.");
    
    // ===== Key combo string =====
    m.def("key_combo", [](const std::string& combo){
        std::wstring w(combo.begin(), combo.end());
        return key_combo_str(w);
    }, "Envía combos tipo 'ctrl+shift+esc', 'alt+f4', 'ctrl+s'.");
    }

