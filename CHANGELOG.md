# Cambios del perfil de GTA

## v0.3.0

- Renamed the GitHub repository and updated the download and installer links.
- Added named profiles with separate key bindings, shortcuts and mouse sensitivity. Each profile saves changes automatically. Import and export share profiles as `.gtk` files.
- The shortcuts for activating the remapper and changing modes are editable. Their default keys are F8 and F9.
- Existing key bindings and mouse sensitivity carry over to the default profile. The app remembers the active profile and saves its controls view separately.
- Added a button that checks GitHub for a newer version and offers to open its download page.

## v0.2.0

- Added a native Windows ARM64 portable build and clearer architecture labels for downloads. ARM64 gameplay remains untested.
- English, Spanish and Russian are available in the app and its setup wizard.
- The app uses the language chosen in setup, or the Windows display language when using the portable ZIP. The language picker updates the interface immediately and saves your choice.
- The remapping table and editor display Unicode key labels for the active Windows keyboard layout, including Cyrillic.
- The Windows x64 installer creates a Start menu shortcut and offers the official ViGEmBus installer when the driver is missing. The portable ZIP remains available.
- The README starts in English and includes full Spanish and Russian instructions. Credits identify @Soffizlly.

## v0.1.0

- Primera compilación portable para Windows x64 con Python y Tk incluidos.
- La versión distribuida guarda sus ajustes en `%LOCALAPPDATA%\GTA-Chiaki-Controls` y acepta chiaki-ng instalado en cualquier carpeta.
- El repositorio incluye instrucciones de compilación, los requisitos para jugar y los avisos de terceros.

## 2026-11-28

- La ventana del perfil muestra las asignaciones de teclado, mouse y mando en las pestañas Ambos modos, A pie y Conducción.
- La pestaña Combinaciones incluye ejemplos de entradas simultáneas y explica las excepciones de Ctrl y los sentidos opuestos. Conducción describe cuándo pulsar F9 al entrar o salir.
- La guía muestra el botón del mando junto a la acción porque GTA VI aplica esquemas contextuales. [Esquemas de mando de GTA VI](https://support.rockstargames.com/articles/4jUHNdP22SmaKSF8DWqhXC/how-to-change-grand-theft-auto-vi-settings)
- El selector Pestañas / Lista completa permite ver los controles y combinaciones en una tabla desplazable, con las mismas secciones y asignaciones. [Tabla y desplazamiento en ttk](https://docs.python.org/3.13/library/tkinter.ttk.html#treeview)
- La ventana se puede redimensionar y maximizar. Ambas vistas expanden sus tablas y permiten desplazarse con tamaños reducidos.
- Doble clic o F2 abre el editor de asignaciones. Los cambios de teclado y mouse se guardan por modo y actualizan las combinaciones. El editor puede intercambiar una asignación en conflicto o recuperar su tecla original. [Selección de filas en ttk](https://docs.python.org/3.13/library/tkinter.ttk.html#tkinter.ttk.Treeview.identify_row)
