"""Deterministic PNG frame renderer for Crosswire Arena (renderer-1).

The renderer is a pure function of (state, inputs, meta, rules).  It uses only
Pillow's bundled Aileron font and vector drawing primitives: no external
images, fonts, textures or random numbers are involved.  Re-rendering the same
state with the same Pillow build yields identical RGB pixels.
"""

from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .sim import input_text, storm_margin

RENDERER = "renderer-1"

CELL = 32
MARGIN = 24
TOP = 64
BOTTOM = 24
HUD_GAP = 20
HUD_W = 260

BG = (10, 14, 28)
PANEL = (17, 24, 44)
CARD = (24, 34, 60)
CARD_DEAD = (44, 26, 34)
FLOOR_A = (17, 26, 48)
FLOOR_B = (20, 30, 55)
GRID_LINE = (32, 44, 76)
WALL = (64, 80, 112)
WALL_HI = (98, 118, 158)
STORM_A = (64, 22, 34)
STORM_B = (72, 26, 38)
STORM_LINE = (255, 92, 92)
TEXT = (226, 234, 250)
MUTED = (130, 146, 180)
GOOD = (120, 235, 170)
BAD = (255, 110, 110)
WARN = (255, 200, 90)
SLOT_COLORS = {1: (80, 220, 255), 2: (255, 176, 86)}
TRAIL_COLORS = {1: (28, 112, 148), 2: (150, 96, 40)}
DARK = (10, 14, 28)


@lru_cache(maxsize=None)
def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def canvas_size(rules):
    grid = rules["grid"]
    return (
        MARGIN * 2 + grid["width"] * CELL + HUD_GAP + HUD_W,
        TOP + grid["height"] * CELL + BOTTOM,
    )


def _fit(draw, text, font, max_width):
    if draw.textlength(text, font=font) <= max_width:
        return text
    cut = text
    while cut and draw.textlength(cut + "...", font=font) > max_width:
        cut = cut[:-1]
    return cut + "..."


def _draw_chevron(draw, cx, cy, direction, color):
    if direction == "R":
        pts = [(cx + 9, cy), (cx - 3, cy - 8), (cx - 3, cy + 8)]
    elif direction == "L":
        pts = [(cx - 9, cy), (cx + 3, cy - 8), (cx + 3, cy + 8)]
    elif direction == "U":
        pts = [(cx, cy - 9), (cx - 8, cy + 3), (cx + 8, cy + 3)]
    else:
        pts = [(cx, cy + 9), (cx - 8, cy - 3), (cx + 8, cy - 3)]
    draw.polygon(pts, fill=color)


def _draw_arena(state, inputs, meta, rules):
    grid = rules["grid"]
    width, height = grid["width"], grid["height"]
    aw, ah = width * CELL, height * CELL
    arena = Image.new("RGB", (aw, ah), FLOOR_A)
    draw = ImageDraw.Draw(arena)
    walls = {tuple(w) for w in rules["walls"]}
    margin = state["storm"]

    # floor
    for y in range(height):
        for x in range(width):
            color = FLOOR_A if (x + y) % 2 == 0 else FLOOR_B
            if x < margin or y < margin or x >= width - margin or y >= height - margin:
                color = STORM_A if (x + y) % 2 == 0 else STORM_B
            draw.rectangle([x * CELL, y * CELL, x * CELL + CELL - 1, y * CELL + CELL - 1], fill=color)

    # grid lines
    for x in range(width + 1):
        draw.line([x * CELL, 0, x * CELL, ah], fill=GRID_LINE, width=1)
    for y in range(height + 1):
        draw.line([0, y * CELL, aw, y * CELL], fill=GRID_LINE, width=1)

    # safe-area boundary
    if margin > 0:
        x0, y0 = margin * CELL, margin * CELL
        x1, y1 = (width - margin) * CELL - 1, (height - margin) * CELL - 1
        draw.rectangle([x0 - 1, y0 - 1, x1 + 1, y1 + 1], outline=STORM_LINE, width=2)

    # walls
    for (wx, wy) in sorted(walls):
        if not (0 <= wx < width and 0 <= wy < height):
            continue
        x0, y0 = wx * CELL, wy * CELL
        draw.rounded_rectangle([x0 + 2, y0 + 2, x0 + CELL - 3, y0 + CELL - 3], radius=5, fill=WALL)
        draw.line([x0 + 6, y0 + 6, x0 + CELL - 8, y0 + 6], fill=WALL_HI, width=2)

    # trails
    for slot in (1, 2):
        for cx, cy in state["trails"][str(slot)]:
            x0, y0 = cx * CELL, cy * CELL
            draw.rounded_rectangle(
                [x0 + 8, y0 + 8, x0 + CELL - 9, y0 + CELL - 9],
                radius=3,
                fill=TRAIL_COLORS[slot],
            )

    # heads
    for p in state["players"]:
        slot = p["slot"]
        x0, y0 = p["x"] * CELL, p["y"] * CELL
        if p["alive"]:
            draw.rounded_rectangle(
                [x0 + 2, y0 + 2, x0 + CELL - 3, y0 + CELL - 3],
                radius=7,
                fill=SLOT_COLORS[slot],
                outline=DARK,
                width=2,
            )
            _draw_chevron(draw, x0 + CELL // 2, y0 + CELL // 2, p["dir"], DARK)
        elif 0 <= p["x"] < width and 0 <= p["y"] < height:
            draw.rounded_rectangle(
                [x0 + 2, y0 + 2, x0 + CELL - 3, y0 + CELL - 3],
                radius=7,
                fill=(92, 98, 114),
                outline=BAD,
                width=2,
            )
            draw.line([x0 + 8, y0 + 8, x0 + CELL - 9, y0 + CELL - 9], fill=BAD, width=3)
            draw.line([x0 + CELL - 9, y0 + 8, x0 + 8, y0 + CELL - 9], fill=BAD, width=3)
    return arena


def _draw_header(draw, meta, rules, full_w):
    draw.text((MARGIN, 9), "CROSSWIRE ARENA", font=_font(24), fill=TEXT)
    grid = rules["grid"]
    sub = "HARD PROFILE  ·  2 PLAYERS  ·  %d Hz  ·  %d x %d GRID  ·  BLINK %d / %d PER ROUND" % (
        rules["tick_rate_hz"],
        grid["width"],
        grid["height"],
        rules["blink"]["cells"],
        rules["blink"]["charges_per_round"],
    )
    draw.text((MARGIN, 40), sub, font=_font(11), fill=MUTED)
    version = meta.get("version", "")
    match_id = meta.get("match_id", "")
    right1 = "v%s  ·  %s" % (version, match_id)
    right1 = _fit(draw, right1, _font(13), 420)
    draw.text((full_w - MARGIN - draw.textlength(right1, font=_font(13)), 12), right1, font=_font(13), fill=TEXT)
    right2 = "renderer-1  ·  rules %s" % (meta.get("rules_hash", "")[:12],)
    draw.text((full_w - MARGIN - draw.textlength(right2, font=_font(11)), 35), right2, font=_font(11), fill=MUTED)


def _draw_hud(draw, state, inputs, meta, rules, x0, y0, panel_h):
    width, height = rules["grid"]["width"], rules["grid"]["height"]
    draw.rounded_rectangle([x0, y0, x0 + HUD_W - 1, y0 + panel_h - 1], radius=10, fill=PANEL, outline=GRID_LINE)
    x = x0 + 14
    inner = HUD_W - 28

    def label(y, text, size=11, color=MUTED, bold_color=None):
        draw.text((x, y), text, font=_font(size), fill=color)

    label(y0 + 14, "MATCH")
    draw.text((x, y0 + 28), _fit(draw, meta.get("match_id", ""), _font(15), inner), font=_font(15), fill=TEXT)
    draw.line([x, y0 + 52, x + inner, y0 + 52], fill=GRID_LINE, width=1)

    label(y0 + 60, "TICK")
    tick_text = "%04d" % state["tick"]
    draw.text((x, y0 + 72), tick_text, font=_font(28), fill=TEXT)
    secs = state["tick"] / float(rules["tick_rate_hz"])
    sec_text = "%.2f s" % secs
    draw.text((x + inner - draw.textlength(sec_text, font=_font(14)), y0 + 86), sec_text, font=_font(14), fill=WARN)
    draw.text((x, y0 + 108), "round %d/%d  ·  round tick %d" % (state["round"], rules["match"]["max_rounds"], state["round_tick"]), font=_font(11), fill=MUTED)
    sw, sh = width - 2 * state["storm"], height - 2 * state["storm"]
    draw.text((x, y0 + 123), "storm margin %d  ·  safe %d x %d" % (state["storm"], sw, sh), font=_font(11), fill=STORM_LINE if state["storm"] else MUTED)

    names = meta.get("names", {})
    for index, p in enumerate(state["players"]):
        slot = p["slot"]
        cy = y0 + 144 + index * 74
        fill = CARD if p["alive"] else CARD_DEAD
        outline = SLOT_COLORS[slot] if p["alive"] else BAD
        draw.rounded_rectangle([x, cy, x + inner, cy + 66], radius=8, fill=fill, outline=outline, width=1)
        name = names.get(str(slot), "PLAYER-%d" % slot)
        draw.text((x + 8, cy + 6), _fit(draw, "P%d  %s" % (slot, name), _font(13), inner - 68), font=_font(13), fill=TEXT)
        draw.text((x + 8, cy + 25), "SCORE %d" % p["score"], font=_font(21), fill=SLOT_COLORS[slot])
        itext = "in " + input_text(inputs.get(str(slot)) or {})
        draw.text((x + inner - 8 - draw.textlength(itext, font=_font(12)), cy + 31), itext, font=_font(12), fill=MUTED)
        state_text = "dir %s  ·  blink %d/%d  ·  %s" % (
            p["dir"],
            p["blink"],
            rules["blink"]["charges_per_round"],
            "ALIVE" if p["alive"] else "OUT",
        )
        draw.text((x + 8, cy + 49), state_text, font=_font(11), fill=GOOD if p["alive"] else BAD)

    # status block
    sy = y0 + 296
    draw.line([x, sy, x + inner, sy], fill=GRID_LINE, width=1)
    label(sy + 8, "STATUS")
    if state["finished"]:
        winner = state["winner"]
        headline = ("WINNER: P%d" % winner) if winner else "MATCH DRAW"
        detail = "%s  ·  rounds %d" % (state["end_reason"], state["round"])
        color = GOOD if winner else WARN
    elif state["round_result"] == "point":
        headline = "ROUND %d: P%d +1" % (state["round"], state["round_winner"])
        detail = "next tick: fresh round"
        color = SLOT_COLORS[state["round_winner"]]
    elif state["round_result"] == "draw":
        headline = "ROUND %d: DRAW" % state["round"]
        detail = "both eliminated  ·  next tick reset"
        color = WARN
    elif state["round_result"] == "draw_timeout":
        headline = "ROUND %d: DRAW (timeout)" % state["round"]
        detail = "next tick: fresh round"
        color = WARN
    else:
        headline = "LIVE"
        detail = "round tick %d / %d" % (state["round_tick"], rules["match"]["round_max_ticks"])
        color = GOOD
    draw.text((x, sy + 23), _fit(draw, headline, _font(17), inner), font=_font(17), fill=color)
    draw.text((x, sy + 47), _fit(draw, detail, _font(12), inner), font=_font(12), fill=TEXT)
    scores = "P1 %d  :  %d P2" % (state["players"][0]["score"], state["players"][1]["score"])
    draw.text((x, sy + 66), scores, font=_font(12), fill=MUTED)

    # legend
    ly = y0 + panel_h - 62
    draw.line([x, ly - 8, x + inner, ly - 8], fill=GRID_LINE, width=1)
    draw.text((x, ly), "L/R = turn 90 deg   B = blink 3 cells", font=_font(10), fill=MUTED)
    draw.text((x, ly + 15), "red = storm (lethal)   grey blocks = walls", font=_font(10), fill=MUTED)
    draw.text((x, ly + 30), "frame every %d ticks + final tick" % rules["frame_every_n_ticks"], font=_font(10), fill=MUTED)


def render_frame(state, inputs, meta, rules):
    """Return a new RGB PIL image for one recorded tick."""
    full_w, full_h = canvas_size(rules)
    img = Image.new("RGB", (full_w, full_h), BG)
    draw = ImageDraw.Draw(img)
    _draw_header(draw, meta, rules, full_w)

    arena = _draw_arena(state, inputs, meta, rules)
    grid = rules["grid"]
    img.paste(arena, (MARGIN, TOP))

    hud_x = MARGIN + grid["width"] * CELL + HUD_GAP
    _draw_hud(draw, state, inputs, meta, rules, hud_x, TOP, grid["height"] * CELL)
    return img
