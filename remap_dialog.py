"""Edit a keyboard or mouse assignment in the controls window."""

import tkinter as tk
from tkinter import messagebox, ttk

from key_bindings import (
    MOUSE_LEFT_CODE,
    MOUSE_MIDDLE_CODE,
    MOUSE_RIGHT_CODE,
    SHORTCUTS,
    is_bindable,
    key_name,
    normalize,
)


def edit_binding(parent, bindings, scope, choices, action, on_saved, language):
    if not choices:
        return

    text = language.text
    owner = parent.winfo_toplevel()
    previous_focus = owner.focus_get()
    dialog = tk.Toplevel(owner)
    dialog.withdraw()
    dialog.title(text("Cambiar control"))
    dialog.transient(owner)
    dialog.resizable(False, False)

    frame = ttk.Frame(dialog, padding=16)
    frame.grid(sticky="nsew")
    frame.columnconfigure(0, weight=1)
    ttk.Label(frame, text=action, font=("Segoe UI", 11, "bold"), wraplength=380).grid(
        columnspan=2, sticky="w"
    )
    ttk.Label(frame, text=text(scope)).grid(columnspan=2, sticky="w", pady=(2, 12))

    canonical = choices[0][0]
    candidate = None
    keyboard_only = scope == SHORTCUTS
    capture_hint = text("Pulsa una tecla" if keyboard_only else "Pulsa una tecla o haz clic aquí")
    captured_text = tk.StringVar(master=dialog, value=capture_hint)
    feedback = tk.StringVar(master=dialog)

    selector = None
    if len(choices) > 1:
        ttk.Label(frame, text=text("Control")).grid(sticky="w", pady=(0, 6))
        selector = ttk.Combobox(
            frame, state="readonly", values=[caption for _, caption in choices], width=26,
        )
        selector.grid(row=2, column=1, sticky="ew", pady=(0, 6))
        selector.current(0)

    current_label = ttk.Label(frame)
    current_label.grid(row=3, column=0, columnspan=2, sticky="w")
    ttk.Label(frame, text=text("Nueva asignación")).grid(row=4, column=0, sticky="w", padx=(0, 12), pady=(7, 0))
    capture = ttk.Entry(frame, textvariable=captured_text, state="readonly", width=30)
    capture.grid(row=4, column=1, sticky="ew", pady=(7, 0))
    if not keyboard_only:
        ttk.Label(frame, text=text("Acepta clic izquierdo, derecho o central en el campo.")).grid(
            row=5, columnspan=2, sticky="w", pady=(6, 0)
        )
    ttk.Label(frame, textvariable=feedback, wraplength=380).grid(
        row=6, columnspan=2, sticky="w", pady=(6, 0)
    )

    buttons = ttk.Frame(frame)
    buttons.grid(row=7, columnspan=2, sticky="ew", pady=(10, 0))

    def close():
        dialog.destroy()
        if previous_focus is not None and previous_focus.winfo_exists():
            previous_focus.focus_set()

    def save():
        if candidate is None or candidate == bindings.physical(scope, canonical):
            return

        conflicts = bindings.conflicts(scope, canonical, candidate)
        if len(conflicts) > 1:
            feedback.set(text(
                "{candidate} tiene varias asignaciones. Elige otra entrada.",
                candidate=key_name(candidate, text),
            ))
            capture.focus_set()
            return
        if conflicts:
            other_scope, other_key = conflicts[0]
            if not is_bindable(bindings.physical(scope, canonical), other_scope):
                feedback.set(text("La tecla no se puede intercambiar con ese control. Elige otra."))
                capture.focus_set()
                return
            swap = messagebox.askyesno(
                text("Intercambiar asignaciones"),
                text(
                    "{candidate} está asignada al control de {other_key} en {other_scope}. "
                    "¿Intercambiar las asignaciones?",
                    candidate=key_name(candidate, text),
                    other_key=key_name(other_key, text),
                    other_scope=text(other_scope),
                ),
                default="no",
                parent=dialog,
            )
            if not swap:
                capture.focus_set()
                return

        try:
            bindings.assign(scope, canonical, candidate, swap=bool(conflicts))
        except ValueError:
            feedback.set(text("La entrada entra en conflicto con otro control. Elige otra."))
            capture.focus_set()
            return
        except OSError:
            feedback.set(text("No se pudo guardar la asignación. Puedes reintentar."))
            return
        close()
        on_saved()

    save_button = ttk.Button(buttons, text=text("Aplicar"), command=save, state="disabled")
    save_button.pack(side="right")
    save_button.bind("<Return>", lambda _event: save())
    ttk.Button(buttons, text=text("Cancelar"), command=close).pack(side="right", padx=(0, 8))

    def show_candidate(code):
        nonlocal candidate
        code = normalize(code)
        if not is_bindable(code, scope):
            feedback.set(text("Esa tecla está reservada o no se puede asignar. Prueba otra entrada."))
            return "break"
        candidate = code
        captured_text.set(key_name(code, text))
        feedback.set("")
        use_existing = code == bindings.physical(scope, canonical)
        save_button.state(["disabled"] if use_existing else ["!disabled"])
        if not use_existing:
            save_button.focus_set()
        return "break"

    restore_button = ttk.Button(buttons, text=text("Usar original"), command=lambda: show_candidate(canonical))
    restore_button.pack(side="left", padx=(0, 12))

    def select_control(_event=None):
        nonlocal candidate, canonical
        canonical = choices[selector.current() if selector is not None else 0][0]
        current = bindings.physical(scope, canonical)
        candidate = None
        current_label.configure(text=text("Asignación actual · {current}", current=key_name(current, text)))
        captured_text.set(capture_hint)
        feedback.set("")
        save_button.state(["disabled"])
        restore_button.state(["disabled"] if current == canonical else ["!disabled"])
        capture.focus_set()

    if selector is not None:
        selector.bind("<<ComboboxSelected>>", select_control)
    capture.bind("<KeyPress>", lambda event: show_candidate(event.keycode))
    if not keyboard_only:
        for mouse_button, code in (
            (1, MOUSE_LEFT_CODE),
            (2, MOUSE_MIDDLE_CODE),
            (3, MOUSE_RIGHT_CODE),
        ):
            capture.bind(f"<ButtonPress-{mouse_button}>", lambda _event, code=code: show_candidate(code))
    dialog.bind("<Escape>", lambda _event: close())
    dialog.protocol("WM_DELETE_WINDOW", close)
    select_control()
    dialog.update_idletasks()
    x = owner.winfo_rootx() + (owner.winfo_width() - dialog.winfo_reqwidth()) // 2
    y = owner.winfo_rooty() + (owner.winfo_height() - dialog.winfo_reqheight()) // 2
    dialog.geometry(f"+{max(0, x)}+{max(0, y)}")
    dialog.deiconify()
    dialog.wait_visibility()
    dialog.grab_set()
    capture.focus_set()
