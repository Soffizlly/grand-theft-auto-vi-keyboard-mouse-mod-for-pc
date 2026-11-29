"""Editable in-app reference for the GTA keyboard and mouse profile."""

from tkinter import font as tkfont, ttk

from key_bindings import (
    DRIVE, FOOT, MODE_KEY, MOUSE_LEFT_CODE, MOUSE_RIGHT_CODE, SHARED,
    SHORTCUTS, TOGGLE_KEY, key_name,
)
from profile import (
    VK_BACKSPACE, VK_CONTROL, VK_DOWN, VK_ENTER, VK_ESCAPE, VK_HOME, VK_LEFT,
    VK_RIGHT, VK_SHIFT, VK_SPACE, VK_TAB, VK_UP,
)
from remap_dialog import edit_binding


W, A, S, D = map(ord, "WASD")
ENTER_VEHICLE = ord("F")
MOVE_KEYS = (W, A, S, D)
DPAD_KEYS = (VK_UP, VK_LEFT, VK_DOWN, VK_RIGHT)
CONFIRM_KEYS = (VK_SPACE, VK_ENTER)
EXAMPLES = "Combinaciones"

CONTROL_PAGES = (
    (SHARED, (
        ((ord("R"),), "□ Cuadrado", "Recargar o realizar la acción contextual"),
        ((ENTER_VEHICLE,), "△ Triángulo", "Entrar o salir del vehículo"),
        (CONFIRM_KEYS, "✕ Cruz", "Confirmar en menús"),
        ((VK_BACKSPACE,), "○ Círculo", "Volver en menús"),
        ((VK_ESCAPE,), "Options", "Pausar el juego"),
        ((), "Stick derecho", "Mover la cámara"),
        ((VK_TAB,), "L1", "Abrir la rueda de armas"),
        ((ord("C"),), "R3", "Mirar atrás o realizar la acción contextual"),
        ((ord("M"),), "Panel táctil", "Pulsar el panel táctil"),
        ((VK_HOME,), "PS", "Abrir el centro de control de PS5"),
        (DPAD_KEYS, "Cruceta", "Navegar o realizar la acción contextual"),
    )),
    (FOOT, (
        (MOVE_KEYS, "Stick izquierdo", "Moverse"),
        ((VK_SHIFT,), "L3", "Correr"),
        (CONFIRM_KEYS, "✕ Cruz", "Saltar"),
        ((VK_CONTROL,), "○ Círculo", "Agacharse"),
        ((ord("Q"),), "R1", "Cubrirse"),
        ((MOUSE_RIGHT_CODE,), "L2", "Apuntar"),
        ((MOUSE_LEFT_CODE,), "R2", "Disparar"),
    )),
    (DRIVE, (
        ((W,), "R2", "Acelerar"),
        ((S,), "L2", "Frenar o dar reversa"),
        ((A, D), "Stick izquierdo", "Girar"),
        (CONFIRM_KEYS, "✕ Cruz", "Usar el freno de mano"),
        ((ord("G"),), "L3", "Tocar el claxon"),
        ((ord("H"),), "○ Círculo", "Cambiar las luces"),
        ((MOUSE_LEFT_CODE,), "R1", "Disparar desde el vehículo"),
    )),
    (SHORTCUTS, (
        ((TOGGLE_KEY,), "—", "Activar o pausar el perfil"),
        ((MODE_KEY,), "—", "Alternar entre a pie y conducción"),
    )),
)
DEFAULT_BINDINGS = {
    scope: {key for keys, _, _ in rows for key in keys}
    for scope, rows in CONTROL_PAGES
    if scope == SHARED
}
for scope, rows in CONTROL_PAGES[1:]:
    DEFAULT_BINDINGS[scope] = {
        key for keys, _, _ in rows for key in keys if key not in DEFAULT_BINDINGS[SHARED]
    }

DIRECTION_LABELS = {
    W: "Adelante", A: "Izquierda", S: "Atrás", D: "Derecha",
    VK_UP: "Arriba", VK_LEFT: "Izquierda", VK_DOWN: "Abajo", VK_RIGHT: "Derecha",
    VK_SPACE: "Principal", VK_ENTER: "Alternativa",
}


def physical_labels(bindings, scope, keys, text):
    if not keys:
        return text("Mover el mouse")
    scope = SHARED if keys == CONFIRM_KEYS else scope
    actual = tuple(bindings.physical(scope, key) for key in keys)
    names = tuple(text("Ctrl (solo)") if key == VK_CONTROL else key_name(key, text) for key in actual)
    if keys == MOVE_KEYS and all(len(name) == 1 and name.isalpha() for name in names):
        return "".join(names)
    if keys == DPAD_KEYS and actual == keys:
        return text("Flechas")
    return " / ".join(names)


def combination_rows(bindings, text):
    def label(scope, *keys):
        return physical_labels(bindings, scope, keys, text)

    move = label(FOOT, *MOVE_KEYS)
    steer = label(DRIVE, A, D)
    forward = label(DRIVE, W)
    brake = label(DRIVE, S)
    confirm = label(SHARED, VK_SPACE)
    examples = (
        (f"{label(FOOT, W)} + {label(FOOT, A, D)}", "Stick izquierdo", "Ir en diagonal a pie"),
        (text("{move} + mouse", move=move), "Ambos sticks", "Moverse y mirar a pie"),
        (f"{move} + {label(FOOT, VK_SHIFT)}", "Stick izquierdo + L3", "Correr a pie en la dirección elegida"),
        (f"{label(FOOT, MOUSE_RIGHT_CODE)} + {label(FOOT, MOUSE_LEFT_CODE)}", "L2 + R2", "Apuntar y disparar a pie"),
        (f"{move} + {confirm}", "Stick izquierdo + Cruz", "Saltar mientras te mueves a pie"),
        (f"{forward} + {steer}", "R2 + stick izquierdo", "Acelerar mientras giras"),
        (f"{steer} + {confirm}", "Stick izquierdo + Cruz", "Girar usando el freno de mano"),
        (f"{brake} + {steer}", "L2 + stick izquierdo", "Frenar o retroceder mientras giras"),
        (f"{forward} + {label(DRIVE, MOUSE_LEFT_CODE)}", "R2 + R1", "Acelerar y disparar desde el vehículo"),
    )
    return tuple((inputs, text(controller), text(action)) for inputs, controller, action in examples)


def add_control_reference(parent, bindings, language, view, on_saved=None):
    text = language.text
    get_bindings = bindings if callable(bindings) else lambda: bindings
    style = ttk.Style(parent)
    body_font = ("Segoe UI", 10)
    bold_font = ("Segoe UI", 10, "bold")
    measure = tkfont.Font(root=parent, font=body_font)
    measure_bold = tkfont.Font(root=parent, font=bold_font)
    row_height = measure.metrics("linespace") + 7
    style.configure("Controls.Treeview", font=body_font, rowheight=row_height)
    style.configure("Controls.Treeview.Heading", font=bold_font)

    headings = ("Teclado y mouse", "Mando PS", "Acción")
    tables = []
    notes = {}

    def binding_saved():
        refresh()
        if on_saved is not None:
            on_saved()

    def make_table(container, height, sections, grouped=False):
        table = ttk.Treeview(
            container, columns=("input", "pad", "action"), show="headings",
            style="Controls.Treeview", height=height, selectmode="browse",
        )
        for column in table["columns"]:
            table.heading(column, anchor="w")
            table.column(column, stretch=column == "action")

        vertical = ttk.Scrollbar(container, orient="vertical", command=table.yview)
        horizontal = ttk.Scrollbar(container, orient="horizontal", command=table.xview)

        def show_horizontal(first, last):
            horizontal.set(first, last)
            if float(first) > 0 or float(last) < 1:
                horizontal.grid(row=1, column=0, sticky="ew")
            else:
                horizontal.grid_remove()

        table.configure(yscrollcommand=vertical.set, xscrollcommand=show_horizontal)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(0, weight=1)
        table.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        table.tag_configure("section", font=bold_font, background=style.lookup("TFrame", "background"))

        editable = {}
        tables.append((table, sections, grouped, editable))

        def edit_row(item):
            if item not in editable:
                return
            scope, keys, action = editable[item]
            choices = tuple((key, text(DIRECTION_LABELS[key]) if len(keys) > 1 else action) for key in keys)
            edit_binding(
                parent.winfo_toplevel(), get_bindings(), scope, choices, action, binding_saved, language,
            )

        table.bind("<Double-Button-1>", lambda event: edit_row(table.identify_row(event.y)))
        table.bind("<F2>", lambda _event: edit_row(table.focus()))
        return table

    def refresh():
        bindings = get_bindings()
        pages = {
            scope: [
                ((physical_labels(bindings, scope, keys, text), text(pad), text(action)), keys)
                for keys, pad, action in rows
            ] for scope, rows in CONTROL_PAGES
        }
        pages[EXAMPLES] = [(row, ()) for row in combination_rows(bindings, text)]
        translated_headings = tuple(map(text, headings))
        rows = [values for page in pages.values() for values, _ in page]
        widths = [
            max(measure_bold.measure(heading), *(measure.measure(value) for value in values)) + 24
            for heading, values in zip(translated_headings, zip(*rows))
        ]
        widths[0] = max(widths[0], max(measure_bold.measure(text(name)) for name in pages) + 24)
        for tab, section in zip(notebook.tabs(), sections):
            notebook.tab(tab, text=text(section))
        for table, table_sections, grouped, editable in tables:
            selected = table.focus()
            vertical_position = table.yview()[0]
            table.delete(*table.get_children())
            editable.clear()
            for section in table_sections:
                if grouped:
                    table.insert("", "end", iid=f"{section}-header", values=(text(section), "", ""), tags=("section",))
                for index, (values, keys) in enumerate(pages[section]):
                    item = table.insert("", "end", iid=f"{section}-{index}", values=values)
                    if keys:
                        scope = SHARED if keys == CONFIRM_KEYS else section
                        editable[item] = (scope, keys, values[2])
            for column, heading, width in zip(table["columns"], translated_headings, widths):
                table.heading(column, text=heading)
                table.column(column, width=width, minwidth=width)
            if selected and table.exists(selected):
                table.focus(selected)
                table.selection_set(selected)
            table.yview_moveto(vertical_position)

        vehicle = physical_labels(bindings, SHARED, (ENTER_VEHICLE,), text)
        mode_key = physical_labels(bindings, SHORTCUTS, (MODE_KEY,), text)
        brake = physical_labels(bindings, DRIVE, (S,), text)
        forward = physical_labels(bindings, DRIVE, (W,), text)
        notes[DRIVE].configure(text=text(
            "Pulsa {vehicle} para subir o bajar y luego {mode_key} para cambiar de modo. "
            "Suelta las teclas de movimiento antes de cambiar.",
            vehicle=vehicle,
            mode_key=mode_key,
        ))
        notes[EXAMPLES].configure(text=text(
            "Las direcciones opuestas se anulan, incluso {forward} + {brake} al conducir. "
            "Si usas Ctrl, púlsalo por separado.",
            forward=forward,
            brake=brake,
        ))

    selector = ttk.Frame(parent)
    selector.grid(sticky="ew", pady=(12, 6))
    language.label(ttk.Label(selector), "Vista").pack(side="left", padx=(0, 10))

    content = ttk.Frame(parent)
    content.grid(sticky="nsew", pady=(0, 4))
    parent.rowconfigure(content.grid_info()["row"], weight=1)
    content.columnconfigure(0, weight=1)
    content.rowconfigure(0, weight=1)
    notebook = ttk.Notebook(content)
    sections = tuple(scope for scope, _ in CONTROL_PAGES) + (EXAMPLES,)
    height = max(len(rows) for _, rows in CONTROL_PAGES)
    for section in sections:
        page = ttk.Frame(notebook, padding=8)
        make_table(page, height, (section,))
        if section in (DRIVE, EXAMPLES):
            note = ttk.Label(page, wraplength=480, justify="left")
            note.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 0))
            def wrap_note(event):
                # Hidden tab panes briefly report a width of one pixel.
                if event.width >= 160 and int(event.widget["wraplength"]) != event.width:
                    event.widget.configure(wraplength=event.width)

            note.bind("<Configure>", wrap_note)
            notes[section] = note
        notebook.add(page)
    notebook.enable_traversal()

    full_list = ttk.Frame(content, padding=(0, 0, 0, 8))
    make_table(full_list, height + 3, sections, grouped=True)

    def show_view(*_):
        visible, hidden = (notebook, full_list) if view.get() == "tabs" else (full_list, notebook)
        hidden.grid_remove()
        visible.grid(row=0, column=0, sticky="nsew")

    for label, value in (("Pestañas", "tabs"), ("Lista completa", "list")):
        option = ttk.Radiobutton(selector, value=value, variable=view)
        language.label(option, label).pack(side="left", padx=(0, 16))
    refresh()
    language.on_change(refresh)
    view.trace_add("write", show_view)
    show_view()
    return content, (height - 4) * row_height, refresh
