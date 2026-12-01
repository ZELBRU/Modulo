"""Thèmes de Modulo (Néon sombre par défaut, Clair en option), police et petites icônes vectorielles."""

import os
import sys
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path

def _fichier_theme():
    """theme.txt à côté des sources ; en version empaquetée, dans le dossier de l'utilisateur."""
    if getattr(sys, "frozen", False):
        if sys.platform == "darwin":
            base = Path.home() / "Library" / "Application Support" / "Modulo"
        else:
            base = Path(os.environ.get("APPDATA", Path.home())) / "Modulo"
        try:
            base.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        return base / "theme.txt"
    return Path(__file__).resolve().with_name("theme.txt")


FICHIER = _fichier_theme()

NEON = {
    "nom": "neon", "GLOW": True,
    "FOND": "#06070f", "CARTE": "#0e1126", "VIGN": "#141836", "BLANC": "#1b2050",
    "ACCENT": "#8b5cf6", "ACCENT_SURVOL": "#a78bfa", "ACCENT_CLAIR": "#1a1740",
    "ACCENT_SELECTION": "#2b2468", "SUR_ACCENT": "#ffffff",
    "TEXTE": "#f4f5ff", "SOUS_TEXTE": "#9aa2d6", "BORDURE": "#222850",
    "HOVER": "#131734", "PASTILLE": "#161b3d", "VERT": "#34d399", "ROUGE": "#fb7185",
    "CYAN": "#22d3ee", "ROSE": "#f472b6",
    "BTN_BG": "#1a1f4c", "BTN_HOVER": "#262d6a", "BTN_PRESS": "#343c8c",
    "BTN_OFF": "#12152f", "BTN_FGOFF": "#4b5285",
    "PRI_PRESS": "#6d3fe0", "PRI_OFF": "#2b2560", "PRI_FGOFF": "#7a78ad",
    "ETAPE_OFF_BG": "#171b3d", "ETAPE_OFF_FG": "#5b6396", "LIGNE": "#2a3066",
    "SB": "#303772", "SB_SURVOL": "#5a64b8",
    "CASE_BORD": "#5560a8", "CASE_BORD_OFF": "#2d3366",
    "ZONE_SURVOL": "#12163a", "ZONE_BORD": "#3b4392",
    "PH": "#1d2150", "OMBRE": "#04050c", "POIGNEE": "#6b74b0",
    "BADGE_BG": "#07281f", "BADGE_FG": "#34d399",
    "CARTE_SURVOL": "#131735",
    "TURQ": "#22d3ee", "TURQ_CLAIR": "#0c2a3a", "TURQ_SURVOL": "#67e8f9",
    "GROUPES": ["#38bdf8", "#34d399", "#fbbf24", "#f472b6", "#a78bfa"],
}

CLAIR = {
    "nom": "clair", "GLOW": False,
    "FOND": "#f3f4fb", "CARTE": "#ffffff", "VIGN": "#edeff9", "BLANC": "white",
    "ACCENT": "#5b4ff0", "ACCENT_SURVOL": "#4a3fd8", "ACCENT_CLAIR": "#efedff",
    "ACCENT_SELECTION": "#e2defe", "SUR_ACCENT": "white",
    "TEXTE": "#111827", "SOUS_TEXTE": "#6b7280", "BORDURE": "#e8eaf3",
    "HOVER": "#f7f8ff", "PASTILLE": "#eceef8", "VERT": "#059669", "ROUGE": "#dc2626",
    "CYAN": "#0891b2", "ROSE": "#ec4899",
    "BTN_BG": "#eceefb", "BTN_HOVER": "#dfe3fa", "BTN_PRESS": "#cfd5f7",
    "BTN_OFF": "#f1f2f6", "BTN_FGOFF": "#a1a6b5",
    "PRI_PRESS": "#3730a3", "PRI_OFF": "#c9ccf7", "PRI_FGOFF": "#f1f2ff",
    "ETAPE_OFF_BG": "#e5e7ef", "ETAPE_OFF_FG": "#9ca3af", "LIGNE": "#d5d8e6",
    "SB": "#c3c8e0", "SB_SURVOL": "#8b93b8",
    "CASE_BORD": "#9ca3af", "CASE_BORD_OFF": "#d1d5db",
    "ZONE_SURVOL": "#eef0ff", "ZONE_BORD": "#cdd1f5",
    "PH": "#dfe4ff", "OMBRE": "#c9cde6", "POIGNEE": "#9ca3af",
    "BADGE_BG": "#d1fae5", "BADGE_FG": "#047857",
    "CARTE_SURVOL": "#fbfbff",
    "TURQ": "#0d9488", "TURQ_CLAIR": "#ccfbf1", "TURQ_SURVOL": "#0f766e",
    "GROUPES": ["#3b82f6", "#10b981", "#f59e0b", "#ec4899", "#8b5cf6"],
}


def nom_theme():
    try:
        return "clair" if FICHIER.read_text(encoding="utf-8").strip() == "clair" else "neon"
    except OSError:
        return "neon"


def basculer_theme():
    """Passe à l'autre thème et l'enregistre."""
    global PALETTE
    nouveau = "neon" if nom_theme() == "clair" else "clair"
    try:
        FICHIER.write_text(nouveau, encoding="utf-8")
    except OSError:
        pass
    PALETTE = CLAIR if nouveau == "clair" else NEON     # pris en compte immédiatement
    return nouveau


PALETTE = CLAIR if nom_theme() == "clair" else NEON


def _detecter_police():
    try:
        racine = tk.Tk()
        racine.withdraw()
        familles = set(tkfont.families(racine))
        racine.destroy()
    except Exception:
        return "Segoe UI"
    for f in ("Segoe UI Variable Display", "Segoe UI Variable Text", "Segoe UI", "Inter",
              "SF Pro Display", ".AppleSystemUIFont", "Helvetica Neue", "DejaVu Sans"):
        if f in familles:
            return f
    return "Segoe UI"


POLICE = _detecter_police()


def hex_de(c):
    """'#rrggbb' → (r, g, b)."""
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def melange(c1, c2, t):
    """Mélange c1 → c2 (t de 0 à 1), couleurs au format '#rrggbb'."""
    t = max(0.0, min(1.0, t))
    a, b = hex_de(c1), hex_de(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def dessiner_icone(c, nom, cx, cy, s, col, w=2):
    """Petites icônes vectorielles (s = demi-taille)."""
    k = s
    L = dict(fill=col, width=w, capstyle="round", joinstyle="round")
    if nom == "plus":
        c.create_line(cx - k, cy, cx + k, cy, **L)
        c.create_line(cx, cy - k, cx, cy + k, **L)
    elif nom == "croix":
        c.create_line(cx - k * .8, cy - k * .8, cx + k * .8, cy + k * .8, **L)
        c.create_line(cx - k * .8, cy + k * .8, cx + k * .8, cy - k * .8, **L)
    elif nom == "check":
        c.create_line(cx - k, cy, cx - k * .3, cy + k * .7, cx + k, cy - k * .7, **L)
    elif nom == "fleche_d":
        c.create_line(cx - k, cy, cx + k, cy, **L)
        c.create_line(cx + k * .2, cy - k * .8, cx + k, cy, cx + k * .2, cy + k * .8, **L)
    elif nom == "fleche_g":
        c.create_line(cx + k, cy, cx - k, cy, **L)
        c.create_line(cx - k * .2, cy - k * .8, cx - k, cy, cx - k * .2, cy + k * .8, **L)
    elif nom == "ouvrir":
        c.create_line(cx - k * .7, cy + k * .7, cx + k * .8, cy - k * .8, **L)
        c.create_line(cx - k * .1, cy - k * .8, cx + k * .8, cy - k * .8, cx + k * .8, cy + k * .1, **L)
    elif nom == "dossier":
        c.create_polygon(cx - k, cy + k * .7, cx - k, cy - k * .6, cx - k * .25, cy - k * .6,
                         cx, cy - k * .3, cx + k, cy - k * .3, cx + k, cy + k * .7,
                         fill="", outline=col, width=w, joinstyle="round")
    elif nom == "corbeille":
        c.create_line(cx - k, cy - k * .55, cx + k, cy - k * .55, **L)
        c.create_line(cx - k * .35, cy - k * .55, cx - k * .35, cy - k * .9,
                      cx + k * .35, cy - k * .9, cx + k * .35, cy - k * .55, **L)
        c.create_polygon(cx - k * .7, cy - k * .4, cx - k * .55, cy + k, cx + k * .55, cy + k,
                         cx + k * .7, cy - k * .4, fill="", outline=col, width=w, joinstyle="round")
    elif nom == "ecran":
        for sx in (-1, 1):
            for sy in (-1, 1):
                c.create_line(cx + sx * k, cy + sy * k * .3, cx + sx * k, cy + sy * k,
                              cx + sx * k * .3, cy + sy * k, **L)
    elif nom == "convertir":
        c.create_line(cx - k * .9, cy - k * .45, cx + k * .55, cy - k * .45, **L)
        c.create_line(cx + k * .15, cy - k * .9, cx + k * .7, cy - k * .45, cx + k * .15, cy, **L)
        c.create_line(cx + k * .9, cy + k * .45, cx - k * .55, cy + k * .45, **L)
        c.create_line(cx - k * .15, cy, cx - k * .7, cy + k * .45, cx - k * .15, cy + k * .9, **L)
    elif nom == "compresser":
        c.create_polygon(cx - k, cy - k * .6, cx - k, cy + k * .6, cx - k * .15, cy, fill=col, outline=col)
        c.create_polygon(cx + k, cy - k * .6, cx + k, cy + k * .6, cx + k * .15, cy, fill=col, outline=col)
    elif nom == "bolt":
        c.create_polygon(cx + k * .25, cy - k, cx - k * .6, cy + k * .1, cx - k * .05, cy + k * .1,
                         cx - k * .25, cy + k, cx + k * .6, cy - k * .15, cx + k * .05, cy - k * .15,
                         fill=col, outline=col, joinstyle="round")


# Aperçus déjà calculés (indépendants du thème) : conservés quand les interfaces sont rechargées.
CACHE_PIL = {}


def habiller_barre(fenetre):
    """Colore la barre de titre Windows (fond, texte, bordure) aux couleurs du thème courant.
    Windows 11 : couleurs exactes ; Windows 10 récent : mode sombre/clair ; sinon : sans effet."""
    import sys
    if sys.platform != "win32":
        return
    try:
        import ctypes
        fenetre.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(fenetre.winfo_id()) or fenetre.winfo_id()
        dwm = ctypes.windll.dwmapi

        def reg(attribut, valeur):
            v = ctypes.c_int(valeur)
            return dwm.DwmSetWindowAttribute(hwnd, attribut, ctypes.byref(v), ctypes.sizeof(v))

        def colorref(c):
            r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
            return (b << 16) | (g << 8) | r

        sombre = 1 if nom_theme() == "neon" else 0
        if reg(20, sombre) != 0:
            reg(19, sombre)
        reg(35, colorref(PALETTE["FOND"]))                       # fond de la barre
        reg(36, colorref(PALETTE["TEXTE"]))                      # titre et boutons
        reg(34, colorref(PALETTE["ACCENT"] if nom_theme() == "neon" else PALETTE["BORDURE"]))
        # force le recalcul du cadre pour que Windows 10 applique le mode sombre tout de suite
        ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)
    except Exception:
        pass
