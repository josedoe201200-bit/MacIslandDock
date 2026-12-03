#!/usr/bin/env python3
"""Convierte el mod de Windhawk en codigo compilable como aplicacion normal.

Entrada : third_party/mac-island-dock.cpp   (mod original, sin tocar)
Salida  : <out>/island_port.cpp

Cambios (todos mecanicos y verificados; si el original cambia y un marcador
no se encuentra, el script falla en lugar de generar algo a medias):
  1. #include <windhawk_utils.h>  ->  #include "wh_compat.h"
  2. La tabla de simbolos de taskbar.dll (hooks en explorer.exe) se quita:
     HookTaskbarDllSymbols() devuelve false. La app no se inyecta en explorer.
  3. Se corta el "snippet" de Windhawk para tool mods (Wh_ModInit, etc.) y se
     reemplaza por IslandPort_Init / IslandPort_SettingsChanged /
     IslandPort_Uninit, que llaman a WhTool_ModInit/... del propio mod.
  4. Se oculta la pestana "Acerca de" de los ajustes de la isla.
  5. Iconos de la bandeja: sin la parte que corre dentro de explorer.exe, un
     hilo propio lee los iconos que la barra de Windows ya muestra
     (StandaloneTrayThread, al final del archivo generado).
  6. IslandPort_LyricsInTitle / IslandPort_SetLyricsInTitle: la letra de la
     cancion en lugar de su titulo (opcion que ya trae la isla, apagada).
"""
import argparse
import pathlib
import sys

INCLUDE_OLD = "#include <windhawk_utils.h>"
INCLUDE_NEW = '#include "wh_compat.h"'

HOOK_START = "    WindhawkUtils::SYMBOL_HOOK taskbarDllHooks[] = {"
HOOK_END = (
    "    if (!HookSymbols(module, taskbarDllHooks, ARRAYSIZE(taskbarDllHooks))) {\n"
    '        IslandLog(L"HookSymbols failed");\n'
    "        return false;\n"
    "    }\n"
    "    return true;\n"
    "}\n"
)
HOOK_NEW = (
    '    IslandLog(L"Standalone build: taskbar hooks are not available");\n'
    "    (void)module;\n"
    "    return false;\n"
    "}\n"
)

TAIL_MARKER = "bool g_isToolModProcessLauncher;"
TAIL_NEW = r'''
////////////////////////////////////////////////////////////////////////////////
// Standalone entry points (replace Windhawk's tool-mod launcher snippet).

HANDLE g_toolModProcessMutex = nullptr;

// (Definidas mas abajo.)
void StandaloneStartTrayScan();
void StandaloneStopTrayScan();

bool IslandPort_Init() {
    g_module = GetModuleHandle(nullptr);
    g_isExplorer = false;
    // Same mutex name the mod looks for to know whether "the island's process"
    // is running (see IslandProcessRunning).
    g_toolModProcessMutex =
        CreateMutex(nullptr, TRUE, L"windhawk-tool-mod_" WH_MOD_ID);
    if (!g_toolModProcessMutex) {
        return false;
    }
    if (GetLastError() == ERROR_ALREADY_EXISTS) {
        CloseHandle(g_toolModProcessMutex);
        g_toolModProcessMutex = nullptr;
        return false;
    }
    if (WhTool_ModInit() == FALSE) {
        return false;
    }
    StandaloneStartTrayScan();
    return true;
}

void IslandPort_SettingsChanged() { WhTool_ModSettingsChanged(); }

////////////////////////////////////////////////////////////////////////////////
// Standalone: letra de la cancion en lugar de su titulo.
//
// La isla ya trae la opcion ("La letra sustituye el nombre de la musica", en
// sus ajustes, apagada porque usa internet: lrclib.net). Aqui se enciende o
// apaga desde el menu de la bandeja. Necesita la letra, que sustituya al
// titulo y que el titulo salga en la pildora (mediaTitle). La app reinicia la
// isla despues para que lea los valores.

bool IslandPort_LyricsInTitle() {
    return Wh_GetIntValue(L"islandLyrics", 0) != 0 &&
           Wh_GetIntValue(L"islandLyricsInTitle", 0) != 0;
}

void IslandPort_SetLyricsInTitle(bool on) {
    if (on) {
        Wh_SetIntValue(L"islandLyrics", 1);
        Wh_SetIntValue(L"islandLyricsInTitle", 1);
        Wh_SetIntValue(L"mediaTitle", 1);
    } else {
        Wh_SetIntValue(L"islandLyricsInTitle", 0);
    }
}

////////////////////////////////////////////////////////////////////////////////
// Standalone: los iconos de la bandeja de las otras apps.
//
// En el mod, la parte que corre dentro de explorer.exe ve los iconos cuando
// las apps los mandan a la barra de tareas (WM_COPYDATA) y se los pasa a la
// isla. Una app normal no puede estar ahi, asi que aqui se leen los iconos que
// la barra de Windows ya muestra: los botones de sus barras de herramientas
// del area de notificacion. De cada boton explorer guarda la ventana de la
// app, el ID del icono, su mensaje de retorno y el icono (un HICON sirve desde
// cualquier proceso de la sesion). La lista va donde la habria dejado la parte
// de explorer (g_trayIcons) y se avisa a la isla.
//
// Si una version de Windows no deja esos botones a la vista, la lista queda
// vacia (no se rompe nada).

// Lo que explorer (de 64 bits) guarda por cada boton.
struct StandaloneTrayRecord {
    UINT64 window;
    UINT32 id;
    UINT32 callback;
    UINT32 reserved[2];
    UINT64 icon;
};

struct StandaloneScannedIcon {
    TrayIcon icon;
    UINT64 handle = 0;
};

BOOL CALLBACK StandaloneFindToolbars(HWND window, LPARAM param) {
    WCHAR name[64] = L"";
    if (GetClassNameW(window, name, ARRAYSIZE(name)) &&
        wcscmp(name, L"ToolbarWindow32") == 0) {
        ((std::vector<HWND>*)param)->push_back(window);
    }
    return TRUE;
}

void StandaloneScanToolbar(HWND toolbar,
                           std::vector<StandaloneScannedIcon>& found) {
    DWORD taskbarProcessId = 0;
    GetWindowThreadProcessId(toolbar, &taskbarProcessId);
    if (!taskbarProcessId) {
        return;
    }
    DWORD_PTR count = 0;
    if (!SendMessageTimeoutW(toolbar, TB_BUTTONCOUNT, 0, 0, SMTO_ABORTIFHUNG,
                             300, &count) ||
        count == 0 || count > 200) {
        return;
    }
    HANDLE process = OpenProcess(
        PROCESS_VM_OPERATION | PROCESS_VM_READ | PROCESS_VM_WRITE, FALSE,
        taskbarProcessId);
    if (!process) {
        return;
    }
    // Memoria en explorer donde la barra de herramientas escribe el boton
    // (TBBUTTON) y su texto.
    BYTE* remote = (BYTE*)VirtualAllocEx(process, nullptr, 4096,
                                         MEM_COMMIT | MEM_RESERVE,
                                         PAGE_READWRITE);
    if (!remote) {
        CloseHandle(process);
        return;
    }
    for (DWORD_PTR index = 0; index < count; index++) {
        DWORD_PTR ok = 0;
        if (!SendMessageTimeoutW(toolbar, TB_GETBUTTON, (WPARAM)index,
                                 (LPARAM)remote, SMTO_ABORTIFHUNG, 300, &ok) ||
            !ok) {
            continue;
        }
        TBBUTTON button{};
        SIZE_T read = 0;
        if (!ReadProcessMemory(process, remote, &button, sizeof(button),
                               &read) ||
            read != sizeof(button) || (button.fsState & TBSTATE_HIDDEN) ||
            !button.dwData) {
            continue;
        }
        StandaloneTrayRecord record{};
        if (!ReadProcessMemory(process, (LPCVOID)(ULONG_PTR)button.dwData,
                               &record, sizeof(record), &read) ||
            read != sizeof(record)) {
            continue;
        }
        const HWND owner = (HWND)(ULONG_PTR)record.window;
        DWORD ownerProcessId = 0;
        if (!IsWindow(owner) ||
            !GetWindowThreadProcessId(owner, &ownerProcessId) ||
            !ownerProcessId) {
            continue;
        }
        // Los iconos del propio Windows (volumen, red, bateria...) son de
        // explorer: la isla los muestra a su manera.
        if (ownerProcessId == taskbarProcessId) {
            continue;
        }

        StandaloneScannedIcon scanned;
        TrayIcon& icon = scanned.icon;
        icon.owner = owner;
        icon.id = record.id;
        icon.callback = record.callback;
        icon.version = kTrayVersionUnknown;
        icon.processId = ownerProcessId;
        icon.key = TrayIconKey(icon);
        scanned.handle = record.icon;

        // El texto del boton (lo que dice al pasar el raton).
        WCHAR* remoteText = (WCHAR*)(remote + 512);
        DWORD_PTR length = 0;
        if (SendMessageTimeoutW(toolbar, TB_GETBUTTONTEXTW,
                                (WPARAM)button.idCommand, (LPARAM)remoteText,
                                SMTO_ABORTIFHUNG, 300, &length) &&
            (LONG_PTR)length > 0 && length < 255) {
            WCHAR text[256] = L"";
            if (ReadProcessMemory(process, remoteText, text,
                                  (length + 1) * sizeof(WCHAR), &read)) {
                text[length] = L'\0';
                icon.tip = text;
            }
        }

        const bool repeated = std::any_of(
            found.begin(), found.end(), [&](const StandaloneScannedIcon& other) {
                return other.icon.key == icon.key;
            });
        if (!repeated) {
            found.push_back(std::move(scanned));
        }
    }
    VirtualFreeEx(process, remote, 0, MEM_RELEASE);
    CloseHandle(process);
}

std::vector<StandaloneScannedIcon> StandaloneScanTray() {
    std::vector<StandaloneScannedIcon> found;
    std::vector<HWND> toolbars;
    if (HWND taskbar = FindWindowW(L"Shell_TrayWnd", nullptr)) {
        EnumChildWindows(taskbar, StandaloneFindToolbars, (LPARAM)&toolbars);
    }
    // Los iconos que la barra guarda en el menu desplegable.
    if (HWND overflow = FindWindowW(L"NotifyIconOverflowWindow", nullptr)) {
        EnumChildWindows(overflow, StandaloneFindToolbars, (LPARAM)&toolbars);
    }
    for (HWND toolbar : toolbars) {
        StandaloneScanToolbar(toolbar, found);
    }
    return found;
}

// Pone lo leido en g_trayIcons (el icono que no cambio se queda como estaba).
// Devuelve true si la lista cambio.
bool StandaloneMergeTrayIcons(
    std::vector<StandaloneScannedIcon>& found,
    std::vector<std::pair<std::wstring, UINT64>>& handles) {
    std::vector<TrayIcon> merged;
    std::vector<std::pair<std::wstring, UINT64>> newHandles;
    bool changed = false;
    AcquireSRWLockExclusive(&g_trayIconsLock);
    for (auto& entry : found) {
        TrayIcon icon = entry.icon;
        const TrayIcon* old = nullptr;
        for (const auto& known : g_trayIcons) {
            if (known.key == icon.key) {
                old = &known;
                break;
            }
        }
        UINT64 oldHandle = 0;
        for (const auto& kept : handles) {
            if (kept.first == icon.key) {
                oldHandle = kept.second;
                break;
            }
        }
        if (old && old->icon && oldHandle == entry.handle) {
            icon.icon = old->icon;
            icon.serial = old->serial;
        } else {
            HICON copy = entry.handle
                             ? CopyIcon((HICON)(ULONG_PTR)entry.handle)
                             : nullptr;
            if (copy) {
                icon.icon = std::make_shared<OwnedIcon>(copy);
                icon.serial = ++g_trayIconSerial;
            } else if (old) {
                icon.icon = old->icon;
                icon.serial = old->serial;
            }
        }
        newHandles.emplace_back(icon.key, entry.handle);
        merged.push_back(std::move(icon));
    }
    if (merged.size() != g_trayIcons.size()) {
        changed = true;
    } else {
        for (size_t i = 0; i < merged.size(); i++) {
            if (merged[i].key != g_trayIcons[i].key ||
                merged[i].serial != g_trayIcons[i].serial ||
                merged[i].tip != g_trayIcons[i].tip) {
                changed = true;
                break;
            }
        }
    }
    if (changed) {
        g_trayIcons = std::move(merged);
    }
    ReleaseSRWLockExclusive(&g_trayIconsLock);
    handles = std::move(newHandles);
    return changed;
}

HANDLE g_standaloneTrayThread = nullptr;
HANDLE g_standaloneTrayStop = nullptr;

DWORD WINAPI StandaloneTrayThread(LPVOID) {
    std::vector<std::pair<std::wstring, UINT64>> handles;
    HWND lastIsland = nullptr;
    do {
        if (g_settings.showIsland && g_settings.islandTray) {
            std::vector<StandaloneScannedIcon> found = StandaloneScanTray();
            const bool changed = StandaloneMergeTrayIcons(found, handles);
            const HWND island = FindIslandWnd();
            // Tambien cuando aparece una isla nueva (la isla pide la lista al
            // arrancar, pero asi no depende del orden).
            if (changed || (island && island != lastIsland)) {
                for (HWND window = nullptr;
                     (window = FindWindowExW(nullptr, window, kIslandClassName,
                                             nullptr)) != nullptr;) {
                    PostMessage(window, WM_APP_TRAY, 0, 0);
                }
            }
            lastIsland = island;
        }
    } while (WaitForSingleObject(g_standaloneTrayStop, 1500) == WAIT_TIMEOUT);
    return 0;
}

void StandaloneStartTrayScan() {
    if (g_standaloneTrayThread) {
        return;
    }
    g_standaloneTrayStop = CreateEvent(nullptr, TRUE, FALSE, nullptr);
    if (!g_standaloneTrayStop) {
        return;
    }
    g_standaloneTrayThread =
        CreateThread(nullptr, 0, StandaloneTrayThread, nullptr, 0, nullptr);
    if (!g_standaloneTrayThread) {
        CloseHandle(g_standaloneTrayStop);
        g_standaloneTrayStop = nullptr;
    }
}

void StandaloneStopTrayScan() {
    if (!g_standaloneTrayThread) {
        return;
    }
    SetEvent(g_standaloneTrayStop);
    WaitForSingleObject(g_standaloneTrayThread, 5000);
    CloseHandle(g_standaloneTrayThread);
    CloseHandle(g_standaloneTrayStop);
    g_standaloneTrayThread = nullptr;
    g_standaloneTrayStop = nullptr;
}

void IslandPort_Uninit() {
    StandaloneStopTrayScan();
    WhTool_ModUninit();
}
'''


def replace_once(text: str, old: str, new: str, what: str) -> str:
    if text.count(old) != 1:
        sys.exit(f"ERROR: marcador '{what}' encontrado {text.count(old)} veces (se esperaba 1)")
    return text.replace(old, new)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", dest="out", required=True)
    args = ap.parse_args()

    text = pathlib.Path(args.src).read_text(encoding="utf-8")

    text = replace_once(text, INCLUDE_OLD, INCLUDE_NEW, "include windhawk_utils.h")

    # Ajustes de compatibilidad con Windows SDK / MSVC.
    text = text.replace(
        INCLUDE_NEW,
        INCLUDE_NEW + "\n#ifdef small\n#undef small\n#endif\n"
        "#ifndef WINBOOL\n#define WINBOOL BOOL\n#endif"
    )

    # Windows headers define "small" as a macro; clear it after all SDK/WinRT includes.
    marker = "#undef WINRT_LEAN_AND_MEAN"
    if marker not in text:
        sys.exit("ERROR: no se encontro el marcador WINRT_LEAN_AND_MEAN")
    text = text.replace(marker, marker + "\n#ifdef small\n#undef small\n#endif", 1)
    # SUBCLASSPROC requiere WINAPI (__stdcall), sin depender de CALLBACK.
    for proc in ("ThumbnailSubclassProc", "TaskbarSubclassProc", "TaskbandSubclassProc"):
        text = text.replace(
            f"LRESULT CALLBACK {proc}(",
            f"LRESULT __stdcall {proc}("
        )

    # Evita colisiones con las interfaces ya declaradas por mfidl.h.
    for name in (
        "IMFSensorProcessActivity",
        "IMFSensorActivityReport",
        "IMFSensorActivitiesReport",
        "IMFSensorActivitiesReportCallback",
        "IMFSensorActivityMonitor",
    ):
        text = text.replace(name, name + "Compat")

    # shellapi.h redirige ShellExecute a ShellExecuteW, también en el método COM.
    old_call = (
        "    const HRESULT hr =\n"
        "        file ? shell->ShellExecute(file, args, none, none, show)\n"
        "             : E_OUTOFMEMORY;"
    )
    new_call = (
        '    #pragma push_macro("ShellExecute")\n'
        "    #undef ShellExecute\n"
        "    const HRESULT hr =\n"
        "        file ? shell->ShellExecute(file, args, none, none, show)\n"
        "             : E_OUTOFMEMORY;\n"
        '    #pragma pop_macro("ShellExecute")'
    )
    if text.count(old_call) != 1:
        sys.exit("ERROR: no se encontro la llamada COM ShellExecute esperada")
    text = text.replace(old_call, new_call)

    # La pestana "Acerca de" de los ajustes de la isla se quita: ni en la barra
    # lateral ni en la busqueda.
    text = replace_once(
        text,
        "    return tab >= 0 && tab < kTabCount &&\n"
        "           (tab != kTabMonitors || GetSystemMetrics(SM_CMONITORS) > 1);",
        "    return tab >= 0 && tab < kTabCount && tab != kTabAbout &&\n"
        "           (tab != kTabMonitors || GetSystemMetrics(SM_CMONITORS) > 1);",
        "SettingTabShown",
    )
    text = replace_once(
        text,
        "        if (entry.section == kSectionMonitors && MonitorCount() < 2) {\n"
        "            entry.shown = false;\n"
        "        }",
        "        if (entry.section == kSectionMonitors && MonitorCount() < 2) {\n"
        "            entry.shown = false;\n"
        "        }\n"
        "        if (entry.section == kSectionAbout) {\n"
        "            entry.shown = false;\n"
        "        }",
        "entry.shown de Monitors",
    )

    start = text.find(HOOK_START)
    end = text.find(HOOK_END)
    if start < 0 or end < 0 or end < start or text.count(HOOK_START) != 1:
        sys.exit("ERROR: no se encontro la tabla SYMBOL_HOOK de taskbar.dll")
    text = text[:start] + HOOK_NEW + text[end + len(HOOK_END):]

    tail = text.find(TAIL_MARKER)
    if tail < 0 or text.count(TAIL_MARKER) != 1:
        sys.exit("ERROR: no se encontro el snippet de tool mod de Windhawk")
    text = text[:tail] + TAIL_NEW

    for leftover in ("WindhawkUtils::SYMBOL_HOOK", "HookSymbols(", "Wh_SetFunctionHook",
                     "windhawk_utils.h"):
        if leftover in text:
            sys.exit(f"ERROR: quedo una referencia a {leftover}")

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    print(f"OK: {out} ({len(text.splitlines())} lineas)")


if __name__ == "__main__":
    main()
