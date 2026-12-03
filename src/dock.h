// dock.h - dock estilo macOS, independiente (codigo nuevo, no inyectado).
#pragma once

namespace dock {

// Crea el dock en un hilo propio. Devuelve false si esta desactivado
// (dock.enabled=0 en settings.ini) o si falla.
bool Start();

// Cierra el dock y devuelve la barra de tareas de Windows a como estaba.
void Stop();

// Mensaje que el dock le manda a la ventana de la bandeja (app_main.cpp) cuando
// el usuario elige "Quitar Dock" en su menu: la bandeja es la que cierra el
// dock (no se puede cerrar desde su propio hilo).
inline constexpr unsigned int kTrayMsgRemoveDock = 0x8000 + 11;  // WM_APP + 11

// Muestra u oculta el dock (menu del icono de la bandeja).
void ToggleVisible();
bool IsVisible();

// Si quedo la barra de tareas oculta/en autoocultar por un cierre abrupto.
void RestoreTaskbarIfLeftover();

}  // namespace dock
