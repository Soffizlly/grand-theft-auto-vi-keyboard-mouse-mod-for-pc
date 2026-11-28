# GTA Chiaki Controls

Usa el teclado y el mouse de Windows para controlar GTA VI desde chiaki-ng. La app convierte las entradas en un mando DualShock 4 virtual, con perfiles separados para jugar a pie y conducir.

## Instalar en Windows x64

1. Instala **chiaki-ng** con su instalador para Windows y comprueba que puedes conectarte a tu PS5. [Instalación de chiaki-ng](https://chiaki-ng.github.io/chiaki-ng/setup/installation/)
2. Instala **ViGEmBus** con el instalador oficial si todavía no lo tienes. [Descargas de ViGEmBus](https://github.com/nefarius/ViGEmBus/releases)
3. En **Releases** de este repositorio, descarga `GTA-Chiaki-Controls-v0.1.0-windows-x64.zip` y extrae toda la carpeta. Abre `GTA-Chiaki-Controls.exe` junto a su carpeta `_internal`. El paquete trae su propio entorno de Python.

## Jugar

1. Abre tu sesión de juego en chiaki-ng. El perfil se abre **pausado**.
2. Con la ventana de chiaki-ng al frente, pulsa **F8** para activar o pausar el perfil.
3. Pulsa **F9** para alternar entre **A pie** y **Conducción** después de entrar o salir de un vehículo. La tecla predeterminada para entrar y salir es **F**.
4. Usa **Alt+Tab** para cambiar de ventana y liberar el mouse. Al volver a chiaki-ng, pulsa **F8** para reactivar el perfil.

A pie, **WASD** mueve al personaje y el mouse controla la cámara. En conducción, **W** acelera, **S** frena o activa la marcha atrás y **A/D** gira. La ventana muestra todas las asignaciones y combinaciones en **Pestañas** o **Lista completa**. También puedes ajustar la sensibilidad del mouse.

## Cambiar las teclas y los botones

Haz doble clic en una asignación o selecciónala y pulsa **F2**. Si la fila tiene varias teclas, elige cuál quieres cambiar. Pulsa la nueva tecla o haz clic en el campo de captura con el botón del mouse que quieras asignar. Pulsa **Guardar** para aplicar el cambio o **Usar original** para recuperar la asignación inicial.

Las asignaciones se guardan en `%LOCALAPPDATA%\GTA-Chiaki-Controls\bindings.json`. Puedes copiar ese archivo para conservar tus cambios o llevarlos a otro PC.

## Ejecutar desde el código fuente

Desde la carpeta del repositorio, usa Python 3.13 para Windows x64 con Tkinter. Para ejecutar la app y comprobar el mando virtual, instala también ViGEmBus.

```powershell
python .\controls.py
python .\controls.py --self-test
```

Genera el paquete portátil de Windows en `dist\` con PowerShell.

```powershell
.\build-windows.ps1 -Version 0.1.0
```

Los componentes incluidos y sus licencias se detallan en [Avisos de terceros](THIRD_PARTY_NOTICES.md).
