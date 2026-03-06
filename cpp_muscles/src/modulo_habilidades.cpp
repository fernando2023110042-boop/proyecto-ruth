#include <string>
#include <vector>
#include <algorithm>
#include <stdexcept>
#include <unordered_map>
#include <thread>
#include <chrono>
#include <atomic> 

#ifdef _WIN32
  #include <windows.h>
#endif

#include <filesystem>
namespace fs = std::filesystem;

// ===== Last error (hardening) =====
static thread_local std::wstring g_last_error;

static void set_last_error(const std::wstring& msg) {
#ifdef _WIN32
    OutputDebugStringW((L"[ruth_muscles] " + msg + L"\n").c_str());
#endif
    g_last_error = msg;
}

static std::wstring get_last_error_w() {
    return g_last_error;
}

// ----- utils -----
static std::wstring to_lower(const std::wstring& s) {
    std::wstring out = s;
    std::transform(out.begin(), out.end(), out.begin(), ::towlower);
    return out;
}

// ----- abrir carpeta -----
bool abrir_carpeta(const std::wstring& path_w) {
#ifdef _WIN32
    HINSTANCE h = ShellExecuteW(NULL, L"open", path_w.c_str(), NULL, NULL, SW_SHOWNORMAL);
    if ((INT_PTR)h <= 32) {
        set_last_error(L"abrir_carpeta: ShellExecuteW falló. code=" + std::to_wstring((INT_PTR)h));
        return false;
    }
    return true;
#else
    set_last_error(L"abrir_carpeta: no soportado en este SO");
    return false;
#endif
}


// ----- listar archivos -----
std::vector<std::wstring> listar_archivos(const std::wstring& dir_w) {
    std::vector<std::wstring> out;
    try {
        fs::path p(dir_w);
        if (!fs::exists(p)) return out;
        for (auto& entry : fs::directory_iterator(p)) {
            out.push_back(entry.path().wstring());
        }
    } catch (...) {}
    return out;
}

// ----- traer ventana por título -----
#ifdef _WIN32
static BOOL CALLBACK enum_windows_cb(HWND hWnd, LPARAM lParam) {
    if (!IsWindowVisible(hWnd)) return TRUE;

    int len = GetWindowTextLengthW(hWnd);
    if (len <= 0) return TRUE;

    std::wstring title(len + 1, L'\0');
    GetWindowTextW(hWnd, &title[0], len + 1);
    title.resize(len);

    auto target_substr = reinterpret_cast<std::wstring*>(lParam);
    std::wstring t_low = to_lower(title);
    std::wstring s_low = to_lower(*target_substr);

    if (t_low.find(s_low) != std::wstring::npos) {
        ShowWindow(hWnd, SW_RESTORE);
        SetForegroundWindow(hWnd);
        SetWindowPos(hWnd, HWND_TOP, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW);
        *target_substr = L"";
        return FALSE;
    }
    return TRUE;
}
#endif

bool traer_ventana_por_titulo(const std::wstring& subcadena_titulo) {
#ifdef _WIN32
    if (subcadena_titulo.empty()) return false;
    std::wstring tmp = subcadena_titulo;
    EnumWindows(enum_windows_cb, reinterpret_cast<LPARAM>(&tmp));
    return tmp.empty();
#else
    return false;
#endif
}

// ----- mouse helpers -----
#ifdef _WIN32
static void normalize_abs(int x, int y, LONG &nx, LONG &ny) {
    int screen_w = GetSystemMetrics(SM_CXSCREEN);
    int screen_h = GetSystemMetrics(SM_CYSCREEN);
    double fx = ( (double)x ) * (65535.0 / (screen_w - 1));
    double fy = ( (double)y ) * (65535.0 / (screen_h - 1));
    nx = (LONG)(fx + 0.5);
    ny = (LONG)(fy + 0.5);
}
#endif

bool mouse_move_to(int x, int y) {
#ifdef _WIN32
    INPUT in = {0};
    in.type = INPUT_MOUSE;
    LONG nx, ny;
    normalize_abs(x, y, nx, ny);
    in.mi.dx = nx;
    in.mi.dy = ny;
    in.mi.dwFlags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE;
    return SendInput(1, &in, sizeof(INPUT)) == 1;
#else
    return false;
#endif
}

bool mouse_click(const std::wstring& button, bool is_double) {
#ifdef _WIN32
    DWORD downFlag = 0, upFlag = 0;
    std::wstring b = to_lower(button);
    if (b == L"left" || b == L"izq" || b == L"l") {
        downFlag = MOUSEEVENTF_LEFTDOWN; upFlag = MOUSEEVENTF_LEFTUP;
    } else if (b == L"right" || b == L"der" || b == L"r") {
        downFlag = MOUSEEVENTF_RIGHTDOWN; upFlag = MOUSEEVENTF_RIGHTUP;
    } else if (b == L"middle" || b == L"mid" || b == L"m") {
        downFlag = MOUSEEVENTF_MIDDLEDOWN; upFlag = MOUSEEVENTF_MIDDLEUP;
    } else {
        return false;
    }

    auto do_click = [&](){
        INPUT in[2] = {};
        in[0].type = INPUT_MOUSE; in[0].mi.dwFlags = downFlag;
        in[1].type = INPUT_MOUSE; in[1].mi.dwFlags = upFlag;
        return SendInput(2, in, sizeof(INPUT)) == 2;
    };

    bool ok = do_click();
    if (is_double) {
        std::this_thread::sleep_for(std::chrono::milliseconds(80));
        ok = ok && do_click();
    }
    return ok;
#else
    return false;
#endif
}

bool mouse_wheel(int delta) {
#ifdef _WIN32
    INPUT in = {};
    in.type = INPUT_MOUSE;
    in.mi.dwFlags = MOUSEEVENTF_WHEEL;
    in.mi.mouseData = delta;
    return SendInput(1, &in, sizeof(INPUT)) == 1;
#else
    return false;
#endif
}

// ----- teclado helpers -----
#ifdef _WIN32
static WORD vk_from_string(const std::wstring& key) {
    static const std::unordered_map<std::wstring, WORD> mapNamed = {
        {L"enter", VK_RETURN}, {L"return", VK_RETURN},
        {L"esc", VK_ESCAPE}, {L"escape", VK_ESCAPE},
        {L"tab", VK_TAB}, {L"space", VK_SPACE}, {L"spc", VK_SPACE},
        {L"backspace", VK_BACK}, {L"bksp", VK_BACK}, {L"del", VK_DELETE}, {L"delete", VK_DELETE},
        {L"ins", VK_INSERT}, {L"home", VK_HOME}, {L"end", VK_END},
        {L"pgup", VK_PRIOR}, {L"pageup", VK_PRIOR}, {L"pgdn", VK_NEXT}, {L"pagedown", VK_NEXT},
        {L"up", VK_UP}, {L"down", VK_DOWN}, {L"left", VK_LEFT}, {L"right", VK_RIGHT},
        {L"shift", VK_SHIFT}, {L"ctrl", VK_CONTROL}, {L"control", VK_CONTROL},
        {L"alt", VK_MENU}, {L"menu", VK_MENU}, {L"win", VK_LWIN}, {L"lwin", VK_LWIN}, {L"rwin", VK_RWIN},
        {L"caps", VK_CAPITAL}
    };
    auto k = to_lower(key);
    auto it = mapNamed.find(k);
    if (it != mapNamed.end()) return it->second;

    if (k.size() == 2 && k[0] == L'f' && iswdigit(k[1])) {
        int n = k[1] - L'0';
        if (n >= 1 && n <= 9) return (WORD)(VK_F1 + n - 1);
    }
    if (k.size() == 3 && k[0] == L'f' && iswdigit(k[1]) && iswdigit(k[2])) {
        int n = (k[1] - L'0')*10 + (k[2] - L'0');
        if (n >= 1 && n <= 24) return (WORD)(VK_F1 + n - 1);
    }

    if (k.size() == 1) {
        wchar_t ch = k[0];
        SHORT v = VkKeyScanW(ch);
        if (v != -1) return LOBYTE(v);
    }
    return 0;
}

static bool send_vk_tap(WORD vk) {
    if (!vk) return false;
    INPUT in[2] = {};
    in[0].type = INPUT_KEYBOARD; in[0].ki.wVk = vk;
    in[1].type = INPUT_KEYBOARD; in[1].ki.wVk = vk; in[1].ki.dwFlags = KEYEVENTF_KEYUP;
    return SendInput(2, in, sizeof(INPUT)) == 2;
}

static bool send_vk_down(WORD vk) {
    if (!vk) return false;
    INPUT in = {};
    in.type = INPUT_KEYBOARD; in.ki.wVk = vk;
    return SendInput(1, &in, sizeof(INPUT)) == 1;
}

static bool send_vk_up(WORD vk) {
    if (!vk) return false;
    INPUT in = {};
    in.type = INPUT_KEYBOARD; in.ki.wVk = vk; in.ki.dwFlags = KEYEVENTF_KEYUP;
    return SendInput(1, &in, sizeof(INPUT)) == 1;
}
#endif

bool key_tap(const std::wstring& key) {
#ifdef _WIN32
    WORD vk = vk_from_string(key);
    if (!vk) return false;
    return send_vk_tap(vk);
#else
    return false;
#endif
}

bool key_down(const std::wstring& key) {
#ifdef _WIN32
    WORD vk = vk_from_string(key);
    if (!vk) return false;
    return send_vk_down(vk);
#else
    return false;
#endif
}

bool key_up(const std::wstring& key) {
#ifdef _WIN32
    WORD vk = vk_from_string(key);
    if (!vk) return false;
    return send_vk_up(vk);
#else
    return false;
#endif
}

bool type_text(const std::wstring& text, int per_key_delay_ms) {
#ifdef _WIN32
    for (wchar_t ch : text) {
        SHORT v = VkKeyScanW(ch);
        if (v == -1) continue;
        bool needShift = (HIBYTE(v) & 1) != 0;

        if (needShift) send_vk_down(VK_SHIFT);
        send_vk_tap(LOBYTE(v));
        if (needShift) send_vk_up(VK_SHIFT);

        if (per_key_delay_ms > 0) {
            std::this_thread::sleep_for(std::chrono::milliseconds(per_key_delay_ms));
        }
    }
    return true;
#else
    return false;
#endif
}

// ====== APIs compuestas ======

bool click_at(int x, int y, const std::wstring& button, bool is_double) {
#ifdef _WIN32
    bool ok = mouse_move_to(x, y);
    if (!ok) return false;
    std::this_thread::sleep_for(std::chrono::milliseconds(30));
    return mouse_click(button, is_double);
#else
    return false;
#endif
}

bool key_combo(const std::vector<std::wstring>& keys) {
#ifdef _WIN32
    if (keys.empty()) return false;

    // Convierte a VK y separa modificadores del "main"
    std::vector<WORD> vks;
    vks.reserve(keys.size());
    for (auto& k : keys) {
        WORD vk = 0;
        // Reutilizamos vk_from_string:
        // (declara arriba de ser necesario el prototipo estático o
        // mueve esta función debajo de vk_from_string)
        extern WORD vk_from_string(const std::wstring& key); // si hace falta
        vk = vk_from_string(k);
        if (!vk) return false;
        vks.push_back(vk);
    }

    // Si hay más de 1 tecla: las primeras son modificadores, la última es la principal
    bool ok = true;
    if (vks.size() > 1) {
        for (size_t i = 0; i + 1 < vks.size(); ++i) {
            ok = ok && send_vk_down(vks[i]);
        }
        ok = ok && send_vk_tap(vks.back());
        for (size_t i = vks.size() - 1; i-- > 0;) {
            ok = ok && send_vk_up(vks[i]);
        }
    } else {
        ok = send_vk_tap(vks[0]);
    }
    return ok;
#else
    return false;
#endif
}

bool key_combo_str(const std::wstring& combo) {
#ifdef _WIN32
    if (combo.empty()) {
        set_last_error(L"key_combo: combo vacío");
        return false;
    }
    // split por '+'
    std::vector<std::wstring> tokens;
    std::wstring cur;
    for (wchar_t ch : combo) {
        if (ch == L'+') {
            if (!cur.empty()) { tokens.push_back(cur); cur.clear(); }
        } else if (ch != L' ') {
            cur.push_back(ch);
        }
    }
    if (!cur.empty()) tokens.push_back(cur);
    if (tokens.empty()) {
        set_last_error(L"key_combo: sin tokens");
        return false;
    }

    std::vector<WORD> vks;
    for (auto& t : tokens) {
        WORD vk = vk_from_string(t);
        if (!vk) {
            set_last_error(L"key_combo: tecla no reconocida: " + t);
            return false;
        }
        vks.push_back(vk);
    }

    bool ok = true;
    if (vks.size() > 1) {
        for (size_t i = 0; i + 1 < vks.size(); ++i) ok = ok && send_vk_down(vks[i]);
        ok = ok && send_vk_tap(vks.back());
        for (size_t i = vks.size() - 1; i-- > 0;) ok = ok && send_vk_up(vks[i]);
    } else {
        ok = send_vk_tap(vks[0]);
    }
    if (!ok) set_last_error(L"key_combo: fallo al enviar teclas");
    return ok;
#else
    set_last_error(L"key_combo no soportado en este SO");
    return false;
#endif
}


// ====== NUEVO: cerrar ventana por título ======
bool cerrar_por_titulo(const std::wstring& subcadena_titulo) {
#ifdef _WIN32
    if (subcadena_titulo.empty()) return false;
    bool closed = false;
    struct Finder {
        static BOOL CALLBACK cb(HWND hWnd, LPARAM lParam) {
            if (!IsWindowVisible(hWnd)) return TRUE;
            int len = GetWindowTextLengthW(hWnd);
            if (len <= 0) return TRUE;

            std::wstring title(len + 1, L'\0');
            GetWindowTextW(hWnd, &title[0], len + 1);
            title.resize(len);

            auto target = reinterpret_cast<std::wstring*>(lParam);
            std::wstring t_low(title), s_low(*target);
            std::transform(t_low.begin(), t_low.end(), t_low.begin(), ::towlower);
            std::transform(s_low.begin(), s_low.end(), s_low.begin(), ::towlower);

            if (t_low.find(s_low) != std::wstring::npos) {
                // intenta cerrar
                PostMessageW(hWnd, WM_CLOSE, 0, 0);
                // Señal de encontrado: vaciamos target
                *target = L"";
                return FALSE; // para enumeración
            }
            return TRUE;
        }
    };
    std::wstring tmp = subcadena_titulo;
    EnumWindows(Finder::cb, reinterpret_cast<LPARAM>(&tmp));
    closed = tmp.empty();
    return closed;
#else
    return false;
#endif
}

// ====== NUEVO: abrir programa / archivo ======
bool open_program(const std::wstring& exe_path, const std::wstring& args = L"", const std::wstring& cwd = L"") {
#ifdef _WIN32
    if (exe_path.empty()) {
        set_last_error(L"open_program: ruta vacía");
        return false;
    }

    SHELLEXECUTEINFOW sei{};
    sei.cbSize = sizeof(sei);
    sei.fMask = SEE_MASK_FLAG_DDEWAIT | SEE_MASK_NOASYNC; // esperar arranque básico
    sei.hwnd = NULL;
    sei.lpVerb = L"open";
    sei.lpFile = exe_path.c_str();
    sei.lpParameters = args.empty() ? NULL : args.c_str();
    sei.lpDirectory  = cwd.empty()  ? NULL : cwd.c_str();
    sei.nShow = SW_SHOWNORMAL;

    BOOL ok = ShellExecuteExW(&sei);
    if (!ok) {
        DWORD ec = GetLastError();
        set_last_error(L"open_program falló. GetLastError=" + std::to_wstring(ec));
        return false;
    }
    return true;
#else
    set_last_error(L"open_program no soportado en este SO");
    return false;
#endif
}

// ====== NUEVO: screenshot de toda la pantalla a BMP ======
bool screenshot_screen_bmp(const std::wstring& out_path) {
#ifdef _WIN32
    // Obtener dimensiones
    int w = GetSystemMetrics(SM_CXSCREEN);
    int h = GetSystemMetrics(SM_CYSCREEN);
    HDC hScreen = GetDC(NULL);
    HDC hMem = CreateCompatibleDC(hScreen);
    HBITMAP hBmp = CreateCompatibleBitmap(hScreen, w, h);
    HGDIOBJ old = SelectObject(hMem, hBmp);

    // Copiar la pantalla
    BOOL okBlt = BitBlt(hMem, 0, 0, w, h, hScreen, 0, 0, SRCCOPY | CAPTUREBLT);

    // Volver a dejar el DC bien
    SelectObject(hMem, old);

    bool result = false;
    if (okBlt) {
        // Guardar BMP “a mano”
        BITMAP bmp;
        GetObject(hBmp, sizeof(BITMAP), &bmp);

        BITMAPFILEHEADER bfh{};
        BITMAPINFOHEADER bih{};
        bih.biSize = sizeof(BITMAPINFOHEADER);
        bih.biWidth = bmp.bmWidth;
        bih.biHeight = bmp.bmHeight;
        bih.biPlanes = 1;
        bih.biBitCount = 32; // forzamos 32bpp para simplificar
        bih.biCompression = BI_RGB;
        bih.biSizeImage = bmp.bmWidth * bmp.bmHeight * 4;

        // crear buffer con pixels
        std::vector<BYTE> pixels(bih.biSizeImage);
        BITMAPINFO bi{};
        bi.bmiHeader = bih;
        GetDIBits(hMem, hBmp, 0, bmp.bmHeight, pixels.data(), &bi, DIB_RGB_COLORS);

        // Escribir archivo
        HANDLE hFile = CreateFileW(out_path.c_str(), GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
        if (hFile != INVALID_HANDLE_VALUE) {
            DWORD dwWritten = 0;
            bfh.bfType = 0x4D42; // 'BM'
            bfh.bfOffBits = sizeof(BITMAPFILEHEADER) + sizeof(BITMAPINFOHEADER);
            bfh.bfSize = bfh.bfOffBits + bih.biSizeImage;

            WriteFile(hFile, &bfh, sizeof(bfh), &dwWritten, NULL);
            WriteFile(hFile, &bih, sizeof(bih), &dwWritten, NULL);
            WriteFile(hFile, pixels.data(), bih.biSizeImage, &dwWritten, NULL);

            CloseHandle(hFile);
            result = true;
        }
    }

    // Limpieza
    DeleteObject(hBmp);
    DeleteDC(hMem);
    ReleaseDC(NULL, hScreen);

    return result;
#else
    return false;
#endif
}

// ====== NUEVO: Autoclicker (loop + hotkey stop) ======
#ifdef _WIN32
static std::atomic<bool> g_auto_running{ false };
static int g_auto_x = 0, g_auto_y = 0;
static std::wstring g_auto_button = L"left";
static int g_auto_interval_ms = 50;
static WORD g_stop_vk = VK_END; // por defecto END
static std::thread g_auto_thread;

static void autoclicker_loop() {
    // Llevar cursor a la posición inicial una vez
    mouse_move_to(g_auto_x, g_auto_y);
    std::this_thread::sleep_for(std::chrono::milliseconds(20));

    while (g_auto_running.load()) {
        // Stop key (pulso)
        SHORT s = GetAsyncKeyState(g_stop_vk);
        if (s & 0x8000) { // presionada
            g_auto_running.store(false);
            break;
        }
        // Click
        mouse_click(g_auto_button, false);
        std::this_thread::sleep_for(std::chrono::milliseconds(g_auto_interval_ms));
    }
}
#endif

bool autoclicker_start(int x, int y, const std::wstring& button, int interval_ms) {
#ifdef _WIN32
    if (g_auto_running.load()) return false; // ya está corriendo
    g_auto_x = x;
    g_auto_y = y;
    g_auto_button = button;
    g_auto_interval_ms = (interval_ms < 1 ? 1 : interval_ms);
    g_auto_running.store(true);
    try {
        g_auto_thread = std::thread(autoclicker_loop);
    }
    catch (...) {
        g_auto_running.store(false);
        return false;
    }
    return true;
#else
    return false;
#endif
}

bool autoclicker_stop() {
#ifdef _WIN32
    if (!g_auto_running.load()) return false;
    g_auto_running.store(false);
    if (g_auto_thread.joinable()) {
        g_auto_thread.join();
    }
    return true;
#else
    return false;
#endif
}

bool autoclicker_set_stop_vk(int vk_code) {
#ifdef _WIN32
    if (vk_code <= 0) return false;
    g_stop_vk = (WORD)vk_code;
    return true;
#else
    return false;
#endif
}



#ifndef PW_RENDERFULLCONTENT
#define PW_RENDERFULLCONTENT 0x00000002
#endif

bool screenshot_window_bmp(const std::wstring& substr_title, const std::wstring& out_path) {
#ifdef _WIN32
    if (substr_title.empty() || out_path.empty()) {
        set_last_error(L"screenshot_window_bmp: parámetros vacíos");
        return false;
    }

    // Localiza ventana por subcadena (case-insensitive)
    HWND found = NULL;
    struct Finder {
        static BOOL CALLBACK cb(HWND hWnd, LPARAM lParam) {
            if (!IsWindowVisible(hWnd)) return TRUE;
            int len = GetWindowTextLengthW(hWnd);
            if (len <= 0) return TRUE;

            std::wstring title(len + 1, L'\0');
            GetWindowTextW(hWnd, &title[0], len + 1);
            title.resize(len);

            auto* p = reinterpret_cast<std::pair<std::wstring, HWND*>*>(lParam);
            auto& needle = p->first;
            std::wstring t_low = title, s_low = needle;
            std::transform(t_low.begin(), t_low.end(), t_low.begin(), ::towlower);
            std::transform(s_low.begin(), s_low.end(), s_low.begin(), ::towlower);

            if (t_low.find(s_low) != std::wstring::npos) {
                *(p->second) = hWnd;
                return FALSE;
            }
            return TRUE;
        }
    };
    std::pair<std::wstring, HWND*> ctx{substr_title, &found};
    EnumWindows(Finder::cb, reinterpret_cast<LPARAM>(&ctx));
    if (!found) {
        set_last_error(L"screenshot_window_bmp: ventana no encontrada");
        return false;
    }

    RECT rc{};
    if (!GetWindowRect(found, &rc)) {
        set_last_error(L"screenshot_window_bmp: GetWindowRect falló");
        return false;
    }
    int w = rc.right - rc.left;
    int h = rc.bottom - rc.top;
    if (w <= 0 || h <= 0) {
        set_last_error(L"screenshot_window_bmp: tamaño inválido");
        return false;
    }

    HDC wndDC = GetWindowDC(found);
    if (!wndDC) {
        set_last_error(L"screenshot_window_bmp: GetWindowDC falló");
        return false;
    }
    HDC memDC = CreateCompatibleDC(wndDC);
    HBITMAP hbmp = CreateCompatibleBitmap(wndDC, w, h);
    HGDIOBJ old = SelectObject(memDC, hbmp);

    BOOL okPW = PrintWindow(found, memDC, PW_RENDERFULLCONTENT);
    // Si PrintWindow falla (algunas apps), intentamos BitBlt del área de pantalla
    if (!okPW) {
        HDC screen = GetDC(NULL);
        BitBlt(memDC, 0, 0, w, h, screen, rc.left, rc.top, SRCCOPY | CAPTUREBLT);
        ReleaseDC(NULL, screen);
    }

    SelectObject(memDC, old);

    // Guardar BMP 32bpp
    BITMAP bmp;
    GetObject(hbmp, sizeof(BITMAP), &bmp);

    BITMAPFILEHEADER bfh{};
    BITMAPINFOHEADER bih{};
    bih.biSize = sizeof(BITMAPINFOHEADER);
    bih.biWidth = w;
    bih.biHeight = h;
    bih.biPlanes = 1;
    bih.biBitCount = 32;
    bih.biCompression = BI_RGB;
    bih.biSizeImage = w * h * 4;

    std::vector<BYTE> pixels(bih.biSizeImage);
    BITMAPINFO bi{};
    bi.bmiHeader = bih;
    GetDIBits(memDC, hbmp, 0, h, pixels.data(), &bi, DIB_RGB_COLORS);

    HANDLE hf = CreateFileW(out_path.c_str(), GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    bool saved = false;
    if (hf != INVALID_HANDLE_VALUE) {
        DWORD wr = 0;
        bfh.bfType = 0x4D42; // 'BM'
        bfh.bfOffBits = sizeof(BITMAPFILEHEADER) + sizeof(BITMAPINFOHEADER);
        bfh.bfSize = bfh.bfOffBits + bih.biSizeImage;
        WriteFile(hf, &bfh, sizeof(bfh), &wr, NULL);
        WriteFile(hf, &bih, sizeof(bih), &wr, NULL);
        WriteFile(hf, pixels.data(), bih.biSizeImage, &wr, NULL);
        CloseHandle(hf);
        saved = true;
    } else {
        set_last_error(L"screenshot_window_bmp: CreateFileW falló (ruta inválida o permisos)");
    }

    DeleteObject(hbmp);
    DeleteDC(memDC);
    ReleaseDC(found, wndDC);

    if (!saved) return false;
    return true;
#else
    set_last_error(L"screenshot_window_bmp no soportado en este SO");
    return false;
#endif
}

// --- helpers a nivel de archivo ---
static std::wstring basename_of(const std::wstring& path) {
    size_t pos = path.find_last_of(L"\\/");
    if (pos == std::wstring::npos) return path;
    return path.substr(pos + 1);
}

struct CloseByExeCtx {
    std::wstring needle_low;
    bool* closed;
};

static BOOL CALLBACK enum_close_by_exe(HWND hWnd, LPARAM lParam) {
    if (!IsWindowVisible(hWnd)) return TRUE;

    DWORD pid = 0;
    GetWindowThreadProcessId(hWnd, &pid);
    if (!pid) return TRUE;

    HANDLE hp = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!hp) return TRUE;

    DWORD size = 32767; // en caracteres
    std::wstring buf(size, L'\0');
    BOOL ok = QueryFullProcessImageNameW(hp, 0, &buf[0], &size);
    if (ok) {
        buf.resize(size);
        std::wstring base = basename_of(buf);
        std::wstring base_low = base;
        std::transform(base_low.begin(), base_low.end(), base_low.begin(), ::towlower);

        CloseByExeCtx* ctx = reinterpret_cast<CloseByExeCtx*>(lParam);
        if (base_low == ctx->needle_low) {
            PostMessageW(hWnd, WM_CLOSE, 0, 0);
            *(ctx->closed) = true;
            CloseHandle(hp);
            return FALSE; // detener enumeración
        }
    }
    CloseHandle(hp);
    return TRUE;
}

bool cerrar_por_exe(const std::wstring& exe_basename) {
#ifdef _WIN32
    if (exe_basename.empty()) {
        set_last_error(L"cerrar_por_exe: exe vacío");
        return false;
    }

    std::wstring needle = exe_basename;
    std::transform(needle.begin(), needle.end(), needle.begin(), ::towlower);

    bool closed = false;
    CloseByExeCtx ctx{ needle, &closed };
    EnumWindows(enum_close_by_exe, reinterpret_cast<LPARAM>(&ctx));

    if (!closed) {
        set_last_error(L"cerrar_por_exe: no se encontró ventana de proceso " + exe_basename);
    }
    return closed;
#else
    set_last_error(L"cerrar_por_exe no soportado en este SO");
    return false;
#endif
}

