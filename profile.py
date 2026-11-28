"""Translate Windows keyboard and mouse inputs into a GTA VI DS4 report."""

VK_BACKSPACE = 0x08
VK_ENTER = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_ESCAPE = 0x1B
VK_SPACE = 0x20
VK_HOME = 0x24
VK_LEFT = 0x25
VK_UP = 0x26
VK_RIGHT = 0x27
VK_DOWN = 0x28
VK_TAB = 0x09
VK_LSHIFT = 0xA0
VK_RSHIFT = 0xA1
VK_LCONTROL = 0xA2
VK_RCONTROL = 0xA3

MOUSE_LEFT = 1
MOUSE_RIGHT = 2

DS4_SQUARE = 1 << 4
DS4_CROSS = 1 << 5
DS4_CIRCLE = 1 << 6
DS4_TRIANGLE = 1 << 7
DS4_L1 = 1 << 8
DS4_R1 = 1 << 9
DS4_L2 = 1 << 10
DS4_R2 = 1 << 11
DS4_OPTIONS = 1 << 13
DS4_L3 = 1 << 14
DS4_R3 = 1 << 15

# DS4 encodes directions as a hat in the four lowest bits of wButtons.
_DPAD_HAT = {
    (0, 1): 0,
    (1, 1): 1,
    (1, 0): 2,
    (1, -1): 3,
    (0, -1): 4,
    (-1, -1): 5,
    (-1, 0): 6,
    (-1, 1): 7,
    (0, 0): 8,
}

_SHARED_BUTTONS = {
    VK_BACKSPACE: DS4_CIRCLE,
    VK_ENTER: DS4_CROSS,
    VK_ESCAPE: DS4_OPTIONS,
    VK_SPACE: DS4_CROSS,
    VK_TAB: DS4_L1,
    ord("C"): DS4_R3,
    ord("F"): DS4_TRIANGLE,
    ord("R"): DS4_SQUARE,
}

_FOOT_BUTTONS = {
    VK_SHIFT: DS4_L3,
    VK_LSHIFT: DS4_L3,
    VK_RSHIFT: DS4_L3,
    VK_CONTROL: DS4_CIRCLE,
    VK_LCONTROL: DS4_CIRCLE,
    VK_RCONTROL: DS4_CIRCLE,
    ord("Q"): DS4_R1,
}

_DRIVING_BUTTONS = {
    ord("G"): DS4_L3,
    ord("H"): DS4_CIRCLE,
}

GAME_KEYS = {
    *_SHARED_BUTTONS,
    *_FOOT_BUTTONS,
    *_DRIVING_BUTTONS,
    VK_HOME,
    VK_LEFT,
    VK_UP,
    VK_RIGHT,
    VK_DOWN,
    ord("A"),
    ord("D"),
    ord("M"),
    ord("S"),
    ord("W"),
}

_DIAGONAL_SCALE = 2 ** -0.5


def make_report(
    keys: set[int], mouse_buttons: set[int], driving: bool
) -> tuple[float, float, float, float, int, bool, bool]:
    """Return left X/Y (up positive), L2/R2, wButtons, touchpad and PS."""
    dpad_x = (VK_RIGHT in keys) - (VK_LEFT in keys)
    dpad_y = (VK_UP in keys) - (VK_DOWN in keys)
    buttons = _DPAD_HAT[dpad_x, dpad_y]

    mode_buttons = _DRIVING_BUTTONS if driving else _FOOT_BUTTONS
    for key in keys:
        buttons |= _SHARED_BUTTONS.get(key, 0) | mode_buttons.get(key, 0)

    left_x = float((ord("D") in keys) - (ord("A") in keys))
    forward = (ord("W") in keys) - (ord("S") in keys)
    left_y = 0.0

    if driving:
        left_trigger = float(forward < 0)
        right_trigger = float(forward > 0)
        if MOUSE_LEFT in mouse_buttons:
            buttons |= DS4_R1
    else:
        left_y = float(forward)
        if left_x and left_y:
            left_x *= _DIAGONAL_SCALE
            left_y *= _DIAGONAL_SCALE
        left_trigger = float(MOUSE_RIGHT in mouse_buttons)
        right_trigger = float(MOUSE_LEFT in mouse_buttons)

    # Mirror the analog trigger values in their corresponding DS4 digital bits.
    if left_trigger:
        buttons |= DS4_L2
    if right_trigger:
        buttons |= DS4_R2

    return (
        left_x,
        left_y,
        left_trigger,
        right_trigger,
        buttons,
        ord("M") in keys,
        VK_HOME in keys,
    )
