# Mac Island & Dock — app para Windows

App independiente (un `.exe`, sin Windhawk) basada en el mod
[mac-island-dock](https://windhawk.net/mods/mac-island-dock) v3.3.0 de **caliberda**
(GPL-3.0).

## Qué es cada parte

| Parte | Cómo está hecha |
|---|---|
| **Isla** (reloj, centro de control, notificaciones, media, calendario, mascota, ajustes propios…) | **El código original del mod, sin reescribir** (`third_party/mac-island-dock.cpp`, 151k líneas). `tools/make_island_port.py` lo convierte en código de app normal y `src/wh_compat.h` reemplaza las ~8 funciones de Windhawk que usa (valores, ajustes, ruta de almacenamiento, log). |
| **Dock** | **Código nuevo** (`src/dock.cpp`). El dock del mod se inyecta en el XAML de la barra de tareas dentro de `explorer.exe`; una app normal no puede hacer eso, así que aquí es una ventana propia con el mismo estilo: panel redondeado translúcido, magnificación, punto de app abierta, separador, rebote al abrir, autoocultar y etiqueta con el nombre. |
| **Bandeja (icono de la app)** | `src/app_main.cpp`: mostrar/ocultar/**quitar**/activar dock, **letra en vez del título**, reiniciar isla, iniciar con Windows, abrir carpeta de datos, salir. |
| **Iconos de la bandeja de Windows en la isla** | Un hilo propio (`StandaloneTrayThread`, añadido por `tools/make_island_port.py`) lee los iconos que la barra de Windows ya muestra y se los da a la isla. Ver abajo. |

### Lo que NO se puede (y por qué)
- Los hooks a `taskbar.dll` (la parte del mod que corre dentro de explorer.exe) no
  existen: se quitan en la conversión. Por eso el dock es nuevo. Los iconos de la bandeja
  del sistema ya no llegan *desde explorer*: la app los lee de las barras de herramientas
  del área de notificación de la barra de Windows (lo que la barra ya muestra, incluido el
  menú desplegable) cada ~1,5 s. Los clics se mandan a cada app como lo haría la barra.
  Si una versión de Windows 11 no deja esos botones a la vista, la lista de la isla queda
  vacía (no se rompe nada). Los iconos del propio Windows (volumen, red, batería) los dibuja
  la isla a su manera y no salen en esa lista.
- El fondo del dock es translúcido, **sin desenfoque (blur)** del escritorio.
- Los ajustes que en Windhawk estaban en su pantalla de ajustes ahora están en
  `%LOCALAPPDATA%\MacIslandDock\settings.ini` (los valores por defecto son una estimación;
  la isla guarda el resto de sus opciones en su propia pantalla de ajustes).

## Compilar (sin instalar nada en tu PC): GitHub Actions
1. Sube esta carpeta a un repositorio nuevo de GitHub (el `.github/workflows/build.yml` ya está).
2. Pestaña **Actions → Build MacIslandDock → Run workflow** (o simplemente haz *push*).
3. Al terminar, descarga el artefacto `MacIslandDock-ClangCL` (o `-v143`) → `MacIslandDock.exe`.

La compilación del archivo de la isla es muy pesada (puede tardar varios minutos).

### Compilar en tu PC
Visual Studio 2022 (carga de trabajo *Desarrollo para el escritorio con C++* y, para el
primer toolset, el componente *Herramientas de C++ Clang*), CMake y Python 3:
```
cmake -S . -B build -G "Visual Studio 17 2022" -A x64 -T ClangCL
cmake --build build --config Release
```

## Uso
- Ejecuta `MacIslandDock.exe`. Aparece un icono en la bandeja y arrancan la isla y el dock.
- Por defecto la barra de Windows pasa a *autoocultar* (se restaura al salir). En
  `settings.ini`, `dock.taskbar` acepta `autohide`, `hide` o `keep`.
- Si el programa se cerró de golpe y la barra quedó rara: `MacIslandDock.exe --restore-taskbar`.
- Argumentos: `--no-dock`, `--no-island`.
- **Quitar el dock:** clic en el icono de la bandeja → *Quitar Dock* (o clic derecho en el
  dock → *Quitar Dock*). La barra de Windows vuelve a como estaba y el dock **no arranca**
  la próxima vez (`dock.enabled=0` en `settings.ini`). Para volver a ponerlo: bandeja →
  *Activar Dock*. *Ocultar Dock* solo lo esconde mientras la app sigue abierta.
- **Letra en vez del título de la canción:** bandeja → *Mostrar la letra en vez del título*.
  Enciende la letra de la isla (se busca en lrclib.net, necesita internet), hace que
  sustituya al título y que el título salga en la píldora; reinicia la isla. Volver a
  pulsarla deja el título como antes. Más opciones (tamaño, color, ancho, apps) en los
  ajustes de la isla → *Letra de la canción*.
- La pestaña **Acerca de** de los ajustes de la isla se quitó.
- Dock: clic = abrir/activar/minimizar; clic central = nueva instancia; clic derecho = menú
  (mantener/quitar del Dock, cerrar, ocultar automáticamente). Las apps fijadas se importan
  la primera vez desde las fijadas en la barra de Windows.

### Modificar el Dock
- **Reordenar:** arrastra un icono fijado a izquierda/derecha y suéltalo.
- **Quitar:** arrastra un icono fijado hacia arriba, fuera del dock (aparece «Quitar del Dock»), y suéltalo.
  También: clic derecho → *Quitar del Dock*.
- **Agregar:** arrastra un `.exe`, acceso directo, carpeta o archivo desde el Explorador y suéltalo en el
  dock (se inserta donde lo sueltes), o clic derecho → *Agregar aplicación…*. Una app abierta se fija con
  clic derecho → *Mantener en el Dock*.
- **Mover sin arrastrar:** clic derecho sobre el icono → *Mover a la izquierda / derecha*.
- **Apariencia:** clic derecho → *Personalizar Dock* (tamaño de iconos, magnificación, opacidad del fondo,
  separación, mostrar fondo, punto de app abierta, restablecer). Se guarda en `settings.ini`.

## Ajustes de `settings.ini` (sección `[settings]`)
`dock.enabled`, `dock.taskbar`, `dock.iconSize` (24–64), `dock.iconGap`, `dock.bottomGap`,
`dock.cornerRadius`, `dock.background`, `dock.backgroundOpacity` (0–100),
`dock.dotIndicator`, `dock.separator`, `icons.magnification` (100–200),
`icons.magnificationRange`, `icons.bounceOnLaunch`, `hiding.autoHide`, `hiding.showDelay`,
`hiding.hideDelay`, `hiding.revealHeight`, `hiding.fullscreenGuard`, `showIsland`,
`animations.*`. Añade `[app]` / `log=1` para escribir `log.txt`.

## Estado
Escrito y revisado **sin poder compilar** (el entorno donde se creó no tiene compilador de
Windows). El generador `make_island_port.py` sí se probó contra el archivo original. Es
probable que la primera compilación pida pequeños ajustes (librerías de enlace, algún
encabezado que MSVC/Clang-CL trate distinto a MinGW): pega el log de Actions y se corrigen.

## Licencia y créditos
GPL-3.0. Isla: © 2026 caliberda — https://github.com/cesarkali . El código que alcanza el XAML
de la barra en el mod original se basa en "Taskbar tray auto-hide" de m417z. Ver `NOTICE`.
