"""Compresseur local : assistant en trois étapes, sans fenêtre de commande.

1 Fichiers  ->  2 Organisation  ->  3 Résumé et validation.
Étape 2 : glisser la poignée ≡ pour réordonner, régler l'impact sur chaque ligne,
ou cocher « Sélectionner » pour traiter plusieurs fichiers à la fois.
Aucune connexion réseau n'est utilisée.
"""

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rendu  # noqa: E402
import theme  # noqa: E402
from moteur import (  # noqa: E402
    rendu_pdf_disponible,
    EXT_AUDIO, EXT_IMAGE, EXT_PDF, EXT_VIDEO,
    apercu, compresser, compresser_groupe, est_groupable, formater_taille, nb_pages,
)

try:  # aperçus : nécessite Pillow (ImageTk)
    from PIL import ImageTk
    APERCU_DISPO = True
except ImportError:
    APERCU_DISPO = False
RENDU = APERCU_DISPO          # rendu net (anti-crénelé) si Pillow ImageTk est là
_CACHE_IMG = {}


def image_cache(cle, fabrique):
    """PhotoImage mise en cache (les widgets gardent aussi leur propre référence)."""
    ph = _CACHE_IMG.get(cle)
    if ph is None:
        if len(_CACHE_IMG) > 500:
            _CACHE_IMG.clear()
        ph = _CACHE_IMG[cle] = ImageTk.PhotoImage(fabrique())
    return ph

try:  # glisser-déposer depuis l'Explorateur (facultatif : pip install tkinterdnd2)
    from tkinterdnd2 import DND_FILES, TkinterDnD
    BASE = TkinterDnD.Tk
    DND_DISPO = True
except ImportError:
    BASE = tk.Tk
    DND_DISPO = False

EXTENSIONS = EXT_IMAGE | EXT_PDF | EXT_VIDEO | EXT_AUDIO
TYPES = [
    ("Fichiers compressibles", " ".join(f"*{e}" for e in sorted(EXTENSIONS))),
    ("Tous les fichiers", "*.*"),
]

IMPACTS = ["Léger", "Moyen", "Fort"]   # l'index est le niveau transmis au moteur
IMPACT_DEFAUT = 1

P = theme.PALETTE
GLOW = P["GLOW"]
FOND, CARTE, VIGN, BLANC = P["FOND"], P["CARTE"], P["VIGN"], P["BLANC"]
ACCENT, ACCENT_SURVOL, ACCENT_CLAIR = P["ACCENT"], P["ACCENT_SURVOL"], P["ACCENT_CLAIR"]
ACCENT_SELECTION, SUR_ACCENT = P["ACCENT_SELECTION"], P["SUR_ACCENT"]
TEXTE, SOUS_TEXTE, BORDURE = P["TEXTE"], P["SOUS_TEXTE"], P["BORDURE"]
HOVER, PASTILLE, VERT, ROUGE = P["HOVER"], P["PASTILLE"], P["VERT"], P["ROUGE"]
CYAN, ROSE = P["CYAN"], P["ROSE"]
COULEURS_GROUPES = P["GROUPES"]
VH = 150                # hauteur des vignettes
BOITE_VIGN = (240, 150)
MEME_DOSSIER = "Même dossier"
FONT = theme.POLICE
melange, dessiner_icone = theme.melange, theme.dessiner_icone


def _rr(x0, y0, x1, y1, r):
    """Points d'un rectangle arrondi (à tracer avec smooth=True)."""
    return [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
            x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]


# Icône et libellé ajoutés automatiquement à certains boutons : (icône, texte affiché, à droite ?)
AUTO_BOUTONS = {
    "Plein écran (F11)": ("ecran", None, False),
    "Tout vider": ("corbeille", None, False),
    "Valider la sélection": ("check", None, False),
    "Terminer": ("check", None, False),
    "Annuler": ("croix", None, False),
    "Destination…": ("dossier", None, False),
    "Même dossier": ("dossier", None, False),
    "Regrouper en un PDF": ("compresser", None, False),
    "Ouvrir le PDF ↗": ("ouvrir", "Ouvrir le PDF", False),
    "Voir le PDF final": ("ouvrir", None, False),
    "Voir l'aperçu du fichier sélectionné": ("ouvrir", None, False),
    "Valider et compresser": ("bolt", None, False),
    "Convertir": ("convertir", None, False),
    "Nouvelle compression": ("plus", None, False),
    "Nouvelle conversion": ("plus", None, False),
    "Ouvrir le dossier du résultat": ("dossier", None, False),
    "←  Retour": ("fleche_g", "Retour", False),
    "←  Modifier": ("fleche_g", "Modifier", False),
    "Suivant  →": ("fleche_d", "Suivant", True),
    "◀  Précédent": ("fleche_g", "Précédent", False),
    "Suivant  ▶": ("fleche_d", "Suivant", True),
}


class Bouton(tk.Canvas):
    """Bouton en pilule : lueur néon, icône, survol, appui et pulsation au clic."""

    M = 5   # marge réservée à la lueur
    COULEURS = {
        "principal": {"bg": ACCENT, "hover": ACCENT_SURVOL, "press": P["PRI_PRESS"], "fg": SUR_ACCENT,
                      "off": P["PRI_OFF"], "fgoff": P["PRI_FGOFF"], "pad": 22, "h": 42, "glow": ACCENT},
        "doux": {"bg": P["BTN_BG"], "hover": P["BTN_HOVER"], "press": P["BTN_PRESS"], "fg": ACCENT_SURVOL if GLOW else ACCENT,
                 "off": P["BTN_OFF"], "fgoff": P["BTN_FGOFF"], "pad": 16, "h": 36, "glow": ACCENT},
    }

    def __init__(self, master, text="", command=None, style="doux", icone=None):
        super().__init__(master, bg=master.cget("bg"), highlightthickness=0, cursor="hand2")
        self._font = tkfont.Font(family=FONT, size=10, weight="bold")
        self._icone, self._droite = icone, False
        auto = AUTO_BOUTONS.get(text)
        if auto and icone is None:
            self._icone, texte_aff, self._droite = auto
            text = texte_aff or text
        self._text, self._style, self.command = text, style, command
        self._off = self._hover = self._press = False
        self._pulse = None
        self.bind("<Enter>", lambda e: self._etat(hover=True))
        self.bind("<Leave>", lambda e: self._etat(hover=False, press=False))
        self.bind("<ButtonPress-1>", lambda e: self._etat(press=True))
        self.bind("<ButtonRelease-1>", self._relache)
        self._mesurer()

    def _mesurer(self):
        c = self.COULEURS[self._style]
        ic = 24 if self._icone else 0
        tk.Canvas.configure(self, width=self._font.measure(self._text) + 2 * c["pad"] + ic + 2 * self.M,
                            height=c["h"] + 2 * self.M)
        self._dessiner()

    def _base(self):
        r, g, b = self.winfo_rgb(self.cget("bg"))
        return "#%02x%02x%02x" % (r >> 8, g >> 8, b >> 8)

    def _dessiner(self):
        if RENDU:
            self._dessiner_net()
        else:
            self._dessiner_canvas()

    def _dessiner_net(self):
        c, M = self.COULEURS[self._style], self.M
        W, H = int(self["width"]), int(self["height"])
        base = self._base()
        actif = not self._off
        if not actif:
            fond, fg = c["off"], c["fgoff"]
        else:
            fond = c["press"] if self._press else c["hover"] if self._hover else c["bg"]
            fg = c["fg"]
        force = 0.0
        if actif and GLOW:
            principal = self._style == "principal"
            force = (.5 if principal else 0.0) + (.35 if self._hover else 0.0) + (.15 if self._press else 0.0)
        bord = melange(fond, ACCENT, .5) if (GLOW and self._style == "doux" and actif) else \
            melange(fond, "#ffffff", .22) if actif else fond
        pulse = (self._pulse / 8) if self._pulse is not None else 0.0
        cy = H / 2 + (1 if self._press and actif else 0)
        tw = self._font.measure(self._text)
        total = tw + (22 if self._icone else 0)
        sx = W / 2 - total / 2
        icones = ()
        if self._icone and not self._droite:
            icones = ((self._icone, sx + 7, cy, 6, fg, 2),)
            tx, ancre = sx + 22, "w"
        elif self._icone:
            icones = ((self._icone, sx + tw + 15, cy, 6, fg, 2),)
            tx, ancre = sx, "w"
        else:
            tx, ancre = W / 2, "center"
        cle = ("bouton", W, H, M, fond, bord, base, c["glow"], round(force, 2), round(pulse, 2), icones)
        img = image_cache(cle, lambda: rendu.pilule(W, H, M, fond, bord, base, c["glow"], force,
                                                    True, pulse, icones))
        self.delete("all")
        self._img = img
        self.create_image(0, 0, anchor="nw", image=img)
        self.create_text(tx, cy, text=self._text, fill=fg, font=self._font, anchor=ancre)

    def _dessiner_canvas(self):
        c, M = self.COULEURS[self._style], self.M
        W, H = int(self["width"]), int(self["height"])
        base = self._base()
        if self._off:
            fond, fg = c["off"], c["fgoff"]
        else:
            fond = c["press"] if self._press else c["hover"] if self._hover else c["bg"]
            fg = c["fg"]
        x0, y0, x1, y1 = M, M, W - M, H - M
        if self._press and not self._off:
            x0, y0, x1, y1 = x0 + 1, y0 + 1, x1 - 1, y1 - 1
        r = (y1 - y0) / 2
        self.delete("all")
        actif = not self._off
        if actif and GLOW and (self._style == "principal" or self._hover or self._press):
            fort = self._style == "principal"
            for k, a in enumerate((.55, .3, .13) if fort else (.35, .18, .08)):
                self.create_polygon(_rr(x0 - 1 - k, y0 - 1 - k, x1 + 1 + k, y1 + 1 + k, r + 1 + k),
                                    smooth=True, fill="", outline=melange(base, c["glow"], a))
        if self._pulse is not None:      # pulsation à la relâche du clic
            p = self._pulse / 8
            e = M * p
            self.create_polygon(_rr(x0 - e, y0 - e, x1 + e, y1 + e, r + e), smooth=True, fill="",
                                outline=melange(base, c["glow"], .85 * (1 - p)), width=2)
        bord = melange(fond, ACCENT, .45) if (GLOW and self._style == "doux" and actif) else \
            melange(fond, "#ffffff", .22) if actif else fond
        self.create_polygon(_rr(x0, y0, x1, y1, r), smooth=True, fill=fond, outline=bord)
        if actif:   # reflet fin sur le bord haut
            self.create_line(x0 + r, y0 + 2, x1 - r, y0 + 2, fill=melange(fond, "#ffffff", .2))
        cy = (y0 + y1) / 2
        tw = self._font.measure(self._text)
        total = tw + (22 if self._icone else 0)
        sx = W / 2 - total / 2
        if self._icone and not self._droite:
            dessiner_icone(self, self._icone, sx + 7, cy, 6, fg, 2)
            self.create_text(sx + 22, cy, text=self._text, fill=fg, font=self._font, anchor="w")
        elif self._icone:
            self.create_text(sx, cy, text=self._text, fill=fg, font=self._font, anchor="w")
            dessiner_icone(self, self._icone, sx + tw + 15, cy, 6, fg, 2)
        else:
            self.create_text(W / 2, cy, text=self._text, fill=fg, font=self._font)

    def _etat(self, **kw):
        if "hover" in kw:
            self._hover = kw["hover"]
        if "press" in kw:
            self._press = kw["press"] and not self._off
        self._dessiner()

    def _anim(self):
        try:
            if self._pulse is None:
                return
            self._pulse += 1
            if self._pulse >= 8:
                self._pulse = None
            else:
                self.after(26, self._anim)
            self._dessiner()
        except tk.TclError:
            pass

    def _relache(self, e):
        was = self._press
        self._press = False
        if was and not self._off:
            self._pulse = 0
            self.after(26, self._anim)
        self._dessiner()
        if was and not self._off and 0 <= e.x <= int(self["width"]) and 0 <= e.y <= int(self["height"]):
            if self.command:
                self.command()

    def state(self, spec=None):
        for item in (spec or []):
            if item == "disabled":
                self._off = True
            elif item == "!disabled":
                self._off = False
        self.configure(cursor="arrow" if self._off else "hand2")
        self._dessiner()

    def configure(self, cnf=None, **kw):
        texte, style = kw.pop("text", None), kw.pop("style", None)
        if texte is not None or style is not None:
            if texte is not None:
                self._text = texte
            if style is not None:
                self._style = style
            self._mesurer()
        if cnf or kw:
            return tk.Canvas.configure(self, cnf, **kw)

    config = configure


_POLICE_TTF = []


def police_ttf():
    if not _POLICE_TTF:
        _POLICE_TTF.append(rendu.police_ttf())
    return _POLICE_TTF[0]


class TitreNeon(tk.Canvas):
    """Titre avec halo néon et barre dégradée."""

    def __init__(self, master, texte, taille=24):
        fond = master.cget("bg")
        police = police_ttf() if RENDU else None
        if police:
            img = rendu.titre(texte, police, int(taille * 96 / 72), fond, TEXTE,
                              ACCENT if GLOW else None, (ACCENT, CYAN))
            super().__init__(master, width=img.width, height=img.height, bg=fond, highlightthickness=0)
            self._img = ImageTk.PhotoImage(img)
            self.create_image(0, 0, anchor="nw", image=self._img)
            return
        f = tkfont.Font(family=FONT, size=taille, weight="bold")
        w, h = f.measure(texte) + 14, f.metrics("linespace") + 16
        super().__init__(master, width=w, height=h, bg=fond, highlightthickness=0)
        x, y = 5, h / 2 - 4
        if GLOW:
            for dx, dy, a in ((-2, 0, .18), (2, 0, .18), (0, -2, .18), (0, 2, .18),
                              (-1, -1, .34), (1, 1, .34), (-1, 1, .34), (1, -1, .34)):
                self.create_text(x + dx, y + dy, text=texte, anchor="w", font=f,
                                 fill=melange(fond, ACCENT, a))
        self.create_text(x, y, text=texte, anchor="w", font=f, fill=TEXTE)
        n, largeur = 28, min(w - 10, 150)
        for i in range(n):
            x0 = 5 + i * largeur / n
            self.create_line(x0, h - 5, x0 + largeur / n + 1, h - 5, width=3,
                             fill=melange(ACCENT, CYAN, i / (n - 1)))


class Chip(tk.Canvas):
    """Pastille arrondie nette, compatible avec l'API d'un Label (config bg=fond de la pastille, fg=texte)."""

    M = 3

    def __init__(self, master, text="", bg=None, fg=None, font=None, padx=12, pady=5,
                 cursor="hand2", **_ignore):
        self._f = tkfont.Font(family=FONT, size=9, weight="bold")
        self._fill, self._fg, self._text = bg or PASTILLE, fg or ACCENT, text
        w = self._f.measure(text) + 2 * padx + 2 * self.M
        h = self._f.metrics("linespace") + 2 * pady + 2 * self.M
        super().__init__(master, width=w, height=h, bg=master.cget("bg"),
                         highlightthickness=0, cursor=cursor)
        self.bind("<Configure>", lambda e: self._dessiner())
        self._dessiner()

    def configure(self, cnf=None, **kw):
        if "bg" in kw:
            self._fill = kw.pop("bg")
        if "fg" in kw:
            self._fg = kw.pop("fg")
        if "text" in kw:
            self._text = kw.pop("text")
        if cnf or kw:
            tk.Canvas.configure(self, cnf, **kw)
        self._dessiner()

    config = configure

    def _dessiner(self):
        W = max(self.winfo_width(), 4) if self.winfo_width() > 1 else int(self["width"])
        H = max(self.winfo_height(), 4) if self.winfo_height() > 1 else int(self["height"])
        self.delete("all")
        if RENDU:
            r, g, b = self.winfo_rgb(self.cget("bg"))
            base = "#%02x%02x%02x" % (r >> 8, g >> 8, b >> 8)
            fond = self._fill
            sel = fond == ACCENT
            bord = melange(fond, "#ffffff", .2) if sel else (melange(fond, ACCENT, .22) if GLOW else fond)
            force = .55 if (sel and GLOW) else 0.0
            M = self.M
            img = image_cache(("chip", W, H, fond, bord, base, force),
                              lambda: rendu.pilule(W, H, M, fond, bord, base, ACCENT, force, sel))
            self._img = img
            self.create_image(0, 0, anchor="nw", image=img)
        else:
            self.create_polygon(_rr(1, 1, W - 1, H - 1, (H - 2) / 2), smooth=True,
                                fill=self._fill, outline=self._fill)
        self.create_text(W / 2, H / 2, text=self._text, fill=self._fg, font=self._f)


class Stepper(tk.Canvas):
    """Indicateur d'étapes : pastilles numérotées, cliquables pour revenir."""

    def __init__(self, master, noms, command):
        super().__init__(master, height=48, bg=FOND, highlightthickness=0, cursor="hand2")
        self.noms, self.command = noms, command
        self.etape = self.max_etape = 1
        self.zones = []
        self._font = tkfont.Font(family=FONT, size=11, weight="bold")
        self.bind("<Configure>", lambda e: self._dessiner())
        self.bind("<Button-1>", self._clic)

    def maj(self, etape, max_etape):
        self.etape, self.max_etape = etape, max_etape
        self._dessiner()

    def _dessiner(self):
        self.delete("all")
        self.zones = []
        self._imgs = []
        x, cy = 8, 24
        for i, nom in enumerate(self.noms, 1):
            if i == self.etape:
                rond, chiffre, texte = ACCENT, SUR_ACCENT, TEXTE
                if GLOW and RENDU:
                    pass
                elif GLOW:
                    for k, a in ((7, .1), (5, .2), (3, .38)):
                        self.create_oval(x - k, cy - 14 - k, x + 28 + k, cy + 14 + k, fill="",
                                         outline=melange(FOND, ACCENT, a), width=1)
            elif i <= self.max_etape:
                rond, chiffre, texte = ACCENT_SELECTION, ACCENT_SURVOL if GLOW else ACCENT, TEXTE
            else:
                rond, chiffre, texte = P["ETAPE_OFF_BG"], P["ETAPE_OFF_FG"], P["ETAPE_OFF_FG"]
            if RENDU:
                m = 7 if (i == self.etape and GLOW) else 0
                coche = ((("check", 14 + m, 14 + m, 5, chiffre, 2),) if i < self.etape else ())
                img = image_cache(("etape", rond, FOND, m, GLOW and i == self.etape, coche),
                                  lambda r=rond, m=m, c=coche: rendu.disque(
                                      28, m, r, r, FOND, ACCENT if m else None, .55 if m else 0, c))
                self._imgs.append(img)
                self.create_image(x - m, cy - 14 - m, anchor="nw", image=img)
            else:
                self.create_oval(x, cy - 14, x + 28, cy + 14, fill=rond, outline="")
            if i < self.etape:
                if not RENDU:
                    dessiner_icone(self, "check", x + 14, cy, 5, chiffre, 2)
            else:
                self.create_text(x + 14, cy, text=str(i), fill=chiffre, font=(FONT, 10, "bold"))
            self.create_text(x + 38, cy, text=nom, anchor="w", fill=texte, font=self._font)
            fin = x + 38 + self._font.measure(nom)
            self.zones.append((x, fin, i))
            if i < len(self.noms):
                self.create_line(fin + 14, cy, fin + 54, cy, fill=P["LIGNE"], width=2, capstyle="round")
                x = fin + 68

    def _clic(self, e):
        for x0, x1, i in self.zones:
            if x0 <= e.x <= x1:
                self.command(i)
                return


class ModernScrollbar(tk.Canvas):
    """Barre de défilement fine et arrondie, qui n'apparaît que si nécessaire."""

    def __init__(self, master, command):
        super().__init__(master, width=12, bg=FOND, highlightthickness=0)
        self.command = command
        self.first, self.last = 0.0, 1.0
        self._off = 0
        self._survol = False
        self.actif = False   # piloté par la page : vrai seulement si le contenu dépasse
        self.bind("<Configure>", lambda e: self._dessiner())
        self.bind("<ButtonPress-1>", self._presse)
        self.bind("<B1-Motion>", self._glisse)
        self.bind("<Enter>", lambda e: self._set_survol(True))
        self.bind("<Leave>", lambda e: self._set_survol(False))

    def set(self, first, last):
        self.first, self.last = float(first), float(last)
        self._dessiner()

    def _set_survol(self, v):
        self._survol = v
        self._dessiner()

    def _dessiner(self):
        self.delete("all")
        if not self.actif or (self.first <= 0.002 and self.last >= 0.998):
            return
        h = self.winfo_height()
        y0 = self.first * h
        y1 = max(self.last * h, y0 + 36)
        couleur = P["SB_SURVOL"] if self._survol else P["SB"]
        self.create_line(6, y0 + 5, 6, y1 - 5, width=7, capstyle="round", fill=couleur)

    def _presse(self, e):
        h = max(1, self.winfo_height())
        y0, y1 = self.first * h, self.last * h
        self._off = e.y - y0 if y0 <= e.y <= y1 else (y1 - y0) / 2
        self._glisse(e)

    def _glisse(self, e):
        h = max(1, self.winfo_height())
        frac = (e.y - self._off) / h
        frac = min(max(frac, 0.0), max(0.0, 1.0 - (self.last - self.first)))
        self.command("moveto", frac)


class Check(tk.Canvas):
    """Case à cocher dessinée, arrondie."""

    def __init__(self, master, bg=CARTE, command=None, on=False, taille=22):
        super().__init__(master, width=taille, height=taille, bg=bg,
                         highlightthickness=0, cursor="hand2")
        self.t, self.on, self.command, self.enabled = taille, on, command, True
        self.bind("<Button-1>", lambda e: self.basculer())
        self._dessiner()

    def _dessiner(self):
        self.delete("all")
        t = self.t
        if RENDU:
            if self.on:
                fond = bord = ACCENT
            else:
                fond, bord = BLANC, (P["CASE_BORD"] if self.enabled else P["CASE_BORD_OFF"])
            r, g, b = self.winfo_rgb(self.cget("bg"))
            base = "#%02x%02x%02x" % (r >> 8, g >> 8, b >> 8)
            coche = (("check", t / 2, t / 2 + .5, t * .22, SUR_ACCENT, 2.4),) if self.on else ()
            force = .5 if (self.on and GLOW) else 0.0
            img = image_cache(("case", t, fond, bord, base, force, bool(coche)),
                              lambda: rendu.carte(t, t, 2, 5, fond, bord, base, ACCENT, force, 2,
                                                  None, coche, 4))
            self._img = img
            self.create_image(0, 0, anchor="nw", image=img)
            return
        if self.on:
            fill = out = ACCENT
            if GLOW:
                self.create_polygon(_rr(.5, .5, t - .5, t - .5, 6), smooth=True, fill="",
                                    outline=melange(self.cget("bg"), ACCENT, .35))
        else:
            fill, out = BLANC, (P["CASE_BORD"] if self.enabled else P["CASE_BORD_OFF"])
        self.create_polygon(_rr(2, 2, t - 2, t - 2, 5), smooth=True, fill=fill,
                            outline=out, width=2)
        if self.on:
            self.create_line(t * .28, t * .52, t * .44, t * .68, t * .74, t * .34,
                             fill=SUR_ACCENT, width=2.5, capstyle="round", joinstyle="round")

    def set(self, on):
        self.on = on
        self._dessiner()

    def basculer(self):
        if not self.enabled:
            return
        self.on = not self.on
        self._dessiner()
        if self.command:
            self.command(self.on)

    def activer(self, actif):
        self.enabled = actif
        self.configure(cursor="hand2" if actif else "arrow")
        self._dessiner()


class Toggle(tk.Frame):
    """Case à cocher avec son texte."""

    def __init__(self, master, texte, command):
        super().__init__(master, bg=FOND, cursor="hand2")
        self.check = Check(self, bg=FOND, command=command)
        self.check.pack(side="left")
        lbl = tk.Label(self, text=texte, bg=FOND, fg=TEXTE, font=(FONT, 10, "bold"),
                       cursor="hand2")
        lbl.pack(side="left", padx=(8, 0))
        lbl.bind("<Button-1>", lambda e: self.check.basculer())

    def set(self, on):
        self.check.set(on)


class Page(tk.Frame):
    """Étape défilante, avec barre fine ; le contenu s'étire si la fenêtre est grande."""

    def __init__(self, master):
        super().__init__(master, bg=FOND)
        self.canvas = tk.Canvas(self, bg=FOND, highlightthickness=0, yscrollincrement=1)
        self.sb = ModernScrollbar(self, self.canvas.yview)
        self.corps = tk.Frame(self.canvas, bg=FOND)
        self._fen = self.canvas.create_window((0, 0), window=self.corps, anchor="nw")
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side="right", fill="y", padx=(10, 0))
        self.canvas.pack(side="left", fill="both", expand=True)
        self.corps.bind("<Configure>", self._layout)
        self.canvas.bind("<Configure>", self._layout)
        self._py = None
        self.deborde = False
        self._derniere = (0, 0)
        self.after(150, self._poll)
        for w in (self.corps, self.canvas):  # glisser le fond de la page fait défiler (écran tactile)
            w.bind("<ButtonPress-1>", self._presse, add="+")
            w.bind("<B1-Motion>", self._glisse, add="+")

    def _presse(self, e):
        self._py = e.y_root

    def _glisse(self, e):
        if self._py is None or not self.deborde:
            return
        self.canvas.yview_scroll(int(self._py - e.y_root), "units")
        self._py = e.y_root

    def _layout(self, _e=None):
        w = self.canvas.winfo_width()
        ch, req = self.canvas.winfo_height(), self.corps.winfo_reqheight()
        h = max(ch, req)
        self.canvas.itemconfigure(self._fen, width=w, height=h)
        self.canvas.configure(scrollregion=(0, 0, w, h))
        self.deborde = req > ch + 1
        self.sb.actif = self.deborde
        if not self.deborde:
            self.canvas.yview_moveto(0)
        self.sb._dessiner()

    def _poll(self):
        """La fenêtre interne a une hauteur imposée : on surveille donc le contenu à la main."""
        try:
            mesure = (self.corps.winfo_reqheight(), self.canvas.winfo_height())
            if mesure != self._derniere:
                self._derniere = mesure
                self._layout()
            self.after(150, self._poll)
        except tk.TclError:
            pass

    def maj(self):
        self.after_idle(self._layout)

    def defiler(self, pixels):
        if self.deborde:
            self.canvas.yview_scroll(int(pixels), "units")


def _tous(w):
    """Un widget et tous ses descendants."""
    yield w
    for enfant in w.winfo_children():
        yield from _tous(enfant)


def ouvrir_dossier(chemin):
    """Ouvre un dossier dans l'Explorateur / le Finder / le gestionnaire de fichiers."""
    try:
        if os.name == "nt":
            os.startfile(chemin)
        else:
            subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", str(chemin)])
    except Exception:
        pass


def logo_image(taille):
    """Logo officiel de Modulo (logo.png) à la taille demandée, ou None s'il est absent."""
    f = Path(__file__).resolve().parent / "logo.png"
    if not f.exists():
        return None
    try:
        from PIL import Image
        return image_cache(("logo", taille), lambda: Image.open(f).convert("RGBA").resize(
            (taille, taille), Image.LANCZOS))
    except Exception:
        return None


def barre_modulo(parent, actif, aller):
    """Sélecteur Modulo (Accueil / Compresseur / Convertisseur) affiché en haut de chaque outil."""
    ligne = tk.Frame(parent, bg=FOND)
    logo = logo_image(30)
    if logo is not None:
        ico = tk.Label(ligne, image=logo, bg=FOND, cursor="hand2")
        ico.image = logo
        ico.pack(side="left", padx=(0, 10))
        ico.bind("<Button-1>", lambda e: aller("accueil"))
    seg = tk.Frame(ligne, bg=PASTILLE, padx=3, pady=3)
    seg.pack(side="left")
    for cle, texte in (("accueil", "⌂  Accueil"), ("compresseur", "Compresseur"),
                       ("convertisseur", "Convertisseur")):
        lbl = Chip(seg, text=texte, padx=12, pady=4,
                   bg=ACCENT if cle == actif else PASTILLE,
                   fg=SUR_ACCENT if cle == actif else ACCENT,
                   cursor="arrow" if cle == actif else "hand2")
        lbl.pack(side="left", padx=0)
        if cle != actif:
            lbl.bind("<Button-1>", lambda e, c=cle: aller(c))
    return ligne


def lancer_seul(classe, titre, geometrie, mini, icone=None):
    """Lance un outil dans sa propre fenêtre (hors Modulo)."""
    racine = BASE()
    racine.title(titre)
    racine.geometry(geometrie)
    racine.minsize(*mini)
    racine.configure(bg=FOND)
    if icone is not None and Path(icone).exists():
        try:
            racine.iconbitmap(str(icone))
        except tk.TclError:
            pass
    theme.habiller_barre(racine)
    outil = classe(racine)
    outil.pack(fill="both", expand=True)
    racine.bind("<F11>", lambda e: racine.attributes("-fullscreen", not bool(racine.attributes("-fullscreen"))))
    racine.bind("<Escape>", lambda e: racine.attributes("-fullscreen", False))
    racine.mainloop()


class Visionneuse(tk.Toplevel):
    """Aperçu page par page d'un PDF regroupé, dans l'ordre d'assemblage."""

    def __init__(self, app, titre, membres):
        super().__init__(app)
        self.app = app
        self.title(titre)
        self.geometry("760x900")
        self.minsize(520, 560)
        self.configure(bg=FOND)
        self.transient(app.winfo_toplevel())
        self.pages = []
        for m in membres:
            if Path(m).suffix.lower() in EXT_PDF:
                self.pages += [(m, i) for i in range(nb_pages(m))]
            else:
                self.pages.append((m, 0))
        self.i = 0

        tete = tk.Frame(self, bg=FOND)
        tete.pack(fill="x", padx=24, pady=(18, 6))
        self.lbl_titre = tk.Label(tete, text=titre, bg=FOND, fg=TEXTE, font=(FONT, 14, "bold"))
        self.lbl_titre.pack(side="left")
        self.lbl_page = tk.Label(self, bg=FOND, fg=SOUS_TEXTE, font=(FONT, 10))
        self.lbl_page.pack(anchor="w", padx=24)

        nav = tk.Frame(self, bg=FOND)
        nav.pack(fill="x", padx=24, pady=(10, 18), side="bottom")
        Bouton(nav, text="◀  Précédent", style="doux", command=lambda: self.aller(-1)).pack(side="left")
        Bouton(nav, text="Suivant  ▶", style="principal", command=lambda: self.aller(1)).pack(side="right")
        self.lbl_compte = tk.Label(nav, bg=FOND, fg=TEXTE, font=(FONT, 11, "bold"))
        self.lbl_compte.pack(expand=True)

        cadre = tk.Frame(self, bg=CARTE, highlightthickness=1, highlightbackground=BORDURE)
        cadre.pack(fill="both", expand=True, padx=24, pady=10)
        self.img = tk.Label(cadre, bg=CARTE, fg=SOUS_TEXTE, font=(FONT, 12, "bold"))
        self.img.pack(expand=True)

        self.bind("<Left>", lambda e: self.aller(-1))
        self.bind("<Right>", lambda e: self.aller(1))
        self.bind("<Escape>", lambda e: self.destroy())
        self.focus_set()
        self.afficher()

    def aller(self, delta):
        self.i = min(max(self.i + delta, 0), len(self.pages) - 1)
        self.afficher()

    def afficher(self):
        m, pg = self.pages[self.i]
        est_pdf = Path(m).suffix.lower() in EXT_PDF
        self.lbl_compte.config(text=f"Page {self.i + 1} / {len(self.pages)}")
        self.lbl_page.config(text=Path(m).name + (f"  ·  page {pg + 1}" if est_pdf else ""))
        self.img.config(image="", text="Chargement…")
        self.app._apercu_dans(self.img, m, pg, (700, 780), "Aperçu indisponible")
        if self.i + 1 < len(self.pages):  # précharge la page suivante
            m2, p2 = self.pages[self.i + 1]
            self.app._precharger(m2, p2, (700, 780))


class Application(tk.Frame):
    """Compresseur : un cadre qui se place dans Modulo, ou seul dans une fenêtre (lancer_seul)."""

    def __init__(self, master, navigation=None):
        super().__init__(master, bg=FOND)
        self.navigation = navigation     # fourni par Modulo : aller(nom)

        # Modèle
        self.ordre = []
        self.dest = {}
        self.impact = {}
        self.groupe_de = {}
        self.groupes = {}
        self.prochain_groupe = 1

        # Étape 2 : sélection
        self.mode_select = False
        self.sel_valide = False
        self.sel = set()
        self.rowmap = {}
        self._drag = None
        self._drag_y = 0
        self._drag_x = 0
        self._cible = None
        self._tick_actif = False
        self._compact = False
        self._acc = 0.0
        self._hover = None
        self._frame2row = {}
        self.vue = "liste"          # « liste » ou « apercu » (miniatures)
        self._vue_labels = []
        self._g = None              # grille courante (étapes 1 et 2)
        self._geom = None
        self.sorties3 = []
        self._cartes3 = []

        self.etape = 1
        self.max_etape = 1
        self.en_cours = False
        self.dossier_sortie = None

        self._init_apercus()
        self._styles()
        self._construire()
        self._raccourcis()
        self._aller(1)

    # --- style --------------------------------------------------------------
    def _styles(self):
        st = ttk.Style(self)
        if "clam" in st.theme_names():
            st.theme_use("clam")
        st.configure(".", font=(FONT, 10), background=FOND, foreground=TEXTE)
        st.configure("Fond.TFrame", background=FOND)
        st.configure("Vert.TLabel", background=FOND, foreground=VERT, font=(FONT, 10, "bold"))
        st.configure("Titre.TLabel", background=FOND, font=(FONT, 22, "bold"))
        st.configure("Sous.TLabel", background=FOND, foreground=SOUS_TEXTE, font=(FONT, 10))
        st.configure("Etape.TLabel", background=FOND, foreground=ACCENT, font=(FONT, 14, "bold"))
        st.configure("Statut.TLabel", background=FOND, foreground=TEXTE, font=(FONT, 10))
        st.configure("Carte.TLabel", background=CARTE, foreground=TEXTE, font=(FONT, 10, "bold"))
        st.configure("principal", background=ACCENT, foreground=SUR_ACCENT,
                     font=(FONT, 10, "bold"), padding=(22, 11), borderwidth=0, focusthickness=0)
        st.map("principal",
               background=[("active", ACCENT_SURVOL), ("disabled", P["PRI_OFF"])],
               foreground=[("disabled", P["PRI_FGOFF"])])
        st.configure("doux", background=CARTE, foreground=ACCENT,
                     font=(FONT, 10, "bold"), padding=(14, 8), borderwidth=0, focusthickness=0)
        st.map("doux",
               background=[("active", ACCENT_CLAIR), ("disabled", P["BTN_OFF"])],
               foreground=[("disabled", P["BTN_FGOFF"])])
        st.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=ACCENT_SELECTION,
                     borderwidth=0, thickness=6)
        st.configure("Treeview", background=CARTE, fieldbackground=CARTE, foreground=TEXTE,
                     rowheight=34, font=(FONT, 10), borderwidth=0)
        st.map("Treeview", background=[("selected", ACCENT_SELECTION)],
               foreground=[("selected", TEXTE)])
        st.configure("Treeview.Heading", background=FOND, foreground=SOUS_TEXTE,
                     font=(FONT, 9, "bold"), padding=(8, 8), relief="flat")

    # --- construction -------------------------------------------------------
    def _construire(self):
        racine = tk.Frame(self, bg=FOND)
        racine.pack(fill="both", expand=True, padx=30, pady=20)

        entete = tk.Frame(racine, bg=FOND)
        entete.pack(fill="x")
        TitreNeon(entete, "Compresseur").pack(side="left")
        tk.Label(entete, text="●  100 % local", bg=P["BADGE_BG"], fg=P["BADGE_FG"],
                 font=(FONT, 9, "bold"), padx=12, pady=5).pack(side="right", pady=10)
        Bouton(entete, text="Plein écran (F11)", style="doux",
                   command=self.basculer_plein_ecran).pack(side="right", padx=(0, 14))
        if self.navigation is not None:
            barre_modulo(racine, "compresseur", self.navigation).pack(anchor="w", pady=(2, 0))

        self.stepper = Stepper(racine, ["Fichiers", "Organisation", "Résumé"], self._aller)
        self.stepper.pack(fill="x", pady=(10, 12))

        self.conteneur = tk.Frame(racine, bg=FOND)
        self.conteneur.pack(fill="both", expand=True)
        self.cadre2 = tk.Frame(self.conteneur, bg=FOND)
        self.pages = {1: Page(self.conteneur), 2: Page(self.cadre2), 3: Page(self.conteneur)}
        self.hotes = {1: self.pages[1], 2: self.cadre2, 3: self.pages[3]}
        self._build_etape1(self.pages[1].corps)
        self._build_etape2(self.cadre2, self.pages[2])
        self._build_etape3(self.pages[3].corps)

    # --- étape 1 ------------------------------------------------------------
    def _build_etape1(self, parent):
        tete = tk.Frame(parent, bg=FOND)
        tete.pack(fill="x", pady=(0, 12))
        ttk.Label(tete, text="Ajoutez les fichiers à compresser",
                  style="Etape.TLabel").pack(side="left")
        self._toggle_vue(tete, FOND).pack(side="right")

        self.zone = tk.Canvas(parent, height=220, bg=FOND,
                              highlightthickness=0, cursor="hand2")
        self.zone.pack(fill="both", expand=True)
        self._zone_hover = False
        self._zone_size = (1, 1)
        self.zone.bind("<Configure>", self._dessiner_zone)
        self.zone.bind("<Enter>", lambda e: self._survol_zone(True))
        self.zone.bind("<Leave>", lambda e: self._survol_zone(False))
        self.zone.bind("<Button-1>", lambda e: self.choisir())
        if DND_DISPO:
            self.zone.drop_target_register(DND_FILES)
            self.zone.dnd_bind("<<Drop>>", self._depot)

        self.liste1 = tk.Frame(parent, bg=FOND)
        self.liste1.bind("<Configure>", lambda e: self._grille_positionner(e.widget))

        self.bas1 = tk.Frame(parent, bg=FOND)
        self.bas1.pack(fill="x", pady=(16, 0), side="bottom")
        Bouton(self.bas1, text="Tout vider", style="doux",
                   command=self.vider).pack(side="left")
        self.btn_suiv1 = Bouton(self.bas1, text="Suivant  →", style="principal",
                                    command=lambda: self._aller(2))
        self.btn_suiv1.pack(side="right")

    def _survol_zone(self, v):
        self._zone_hover = v
        self._dessiner_zone()

    def _dessiner_zone(self, event=None):
        """Redimensionnement : dessin immédiat et léger (suit la fenêtre sans décalage), puis
        version nette (anti-crénelée) une fois la taille stabilisée."""
        if event is not None:
            if (event.width, event.height) == self._zone_size and getattr(self, "_zone_dessinee", False):
                return
            self._zone_size = (event.width, event.height)
            self._dessiner_zone_canvas()
            self._zone_dessinee = True
            delai = 150
        else:
            delai = 1                       # survol : l'image est déjà en cache
        if not RENDU:
            return
        job = getattr(self, "_zone_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        self._zone_job = self.after(delai, self._dessiner_zone_net)

    def _dessiner_zone_net(self):
        self._zone_job = None
        w, h = self._zone_size
        if w < 40 or h < 40:
            return
        z = self.zone
        survol = self._zone_hover
        fond = P["ZONE_SURVOL"] if survol else CARTE
        bord = ACCENT if survol else P["ZONE_BORD"]
        force = (.6 if survol else .0) if GLOW else 0.0
        compact = h < 150
        icones = ()
        cy = h / 2 - 34
        img = image_cache(("zone", w, h, fond, bord, FOND, force),
                          lambda: rendu.zone_pointillee(w, h, 26, fond, bord, FOND, ACCENT, force))
        z.delete("all")
        self._zone_img = img
        z.create_image(0, 0, anchor="nw", image=img)
        titre = "Glissez vos fichiers ici" if DND_DISPO else "Cliquez pour ajouter des fichiers"
        sous = ("ou cliquez pour parcourir" if DND_DISPO
                else "Photos, vidéos, PDF, audio · glisser-déposer : installer tkinterdnd2")
        if compact:
            z.create_text(w / 2, h / 2 - 11, text=titre, font=(FONT, 13, "bold"), fill=ACCENT)
            z.create_text(w / 2, h / 2 + 14, text=sous, font=(FONT, 10), fill=SOUS_TEXTE)
            return
        pastille = image_cache(("zone-ico", ACCENT_SELECTION, fond, GLOW, ACCENT),
                               lambda: rendu.disque(68, 12, ACCENT_SELECTION, ACCENT_SELECTION, fond,
                                                    ACCENT if GLOW else None, .6,
                                                    (("fleche_h", 46, 46, 13, ACCENT_SURVOL if GLOW else ACCENT, 4),)))
        self._zone_ico = pastille
        z.create_image(w / 2 - 46, cy - 46, anchor="nw", image=pastille)
        z.create_text(w / 2, cy + 62, text=titre, font=(FONT, 15, "bold"), fill=TEXTE)
        z.create_text(w / 2, cy + 90, text=sous, font=(FONT, 10), fill=SOUS_TEXTE)

    def _dessiner_zone_canvas(self):
        w, h = self._zone_size
        z = self.zone
        z.delete("all")
        fond = P["ZONE_SURVOL"] if self._zone_hover else CARTE
        if self._zone_hover and GLOW:
            for k, a in ((6, .08), (4, .16), (2, .3)):
                z.create_polygon(_rr(4 - k, 4 - k, w - 4 + k, h - 4 + k, 26 + k), smooth=True, fill="",
                                 outline=melange(FOND, ACCENT, a), width=1)
        z.create_polygon(_rr(4, 4, w - 4, h - 4, 26), smooth=True, fill=fond,
                         outline=ACCENT if self._zone_hover else P["ZONE_BORD"], dash=(7, 6), width=2)
        compact = h < 150
        titre = "Glissez vos fichiers ici" if DND_DISPO else "Cliquez pour ajouter des fichiers"
        sous = ("ou cliquez pour parcourir" if DND_DISPO
                else "Photos, vidéos, PDF, audio · glisser-déposer : installer tkinterdnd2")
        if compact:
            z.create_text(w / 2, h / 2 - 11, text=titre, font=(FONT, 13, "bold"), fill=ACCENT)
            z.create_text(w / 2, h / 2 + 14, text=sous, font=(FONT, 10), fill=SOUS_TEXTE)
            return
        cy = h / 2 - 34
        if GLOW:
            for k, a in ((10, .08), (7, .16), (4, .3)):
                z.create_oval(w / 2 - 34 - k, cy - 34 - k, w / 2 + 34 + k, cy + 34 + k, fill="",
                              outline=melange(CARTE, ACCENT, a))
        z.create_oval(w / 2 - 34, cy - 34, w / 2 + 34, cy + 34, fill=ACCENT_SELECTION, outline="")
        z.create_line(w / 2, cy + 15, w / 2, cy - 15, fill=ACCENT, width=4, capstyle="round")
        z.create_line(w / 2 - 12, cy - 3, w / 2, cy - 15, w / 2 + 12, cy - 3, fill=ACCENT,
                      width=4, capstyle="round", joinstyle="round")
        z.create_text(w / 2, cy + 62, text=titre, font=(FONT, 15, "bold"), fill=TEXTE)
        z.create_text(w / 2, cy + 90, text=sous, font=(FONT, 10), fill=SOUS_TEXTE)

    # --- étape 2 ------------------------------------------------------------
    def _build_etape2(self, hote, page):
        # Partie fixe : les options restent visibles quand la liste défile
        barre = tk.Frame(hote, bg=FOND, height=54)
        barre.pack_propagate(False)
        barre.pack(fill="x", pady=(0, 8))
        self.chk_tout = Toggle(barre, "Tout sélectionner", self._on_tout)
        self.chk_tout.pack(side="left", padx=(0, 22))
        self.chk_sel = Toggle(barre, "Sélectionner", self._on_sel)
        self.chk_sel.pack(side="left")

        self.zone_valid = tk.Frame(barre, bg=FOND)
        self.lbl_compte = tk.Label(self.zone_valid, text="", bg=FOND, fg=SOUS_TEXTE, font=(FONT, 10))
        self.lbl_compte.pack(side="left", padx=(0, 10))
        self.btn_valid_sel = Bouton(self.zone_valid, text="Valider la sélection",
                                        style="principal", command=self._valider_selection)
        self.btn_valid_sel.pack(side="left")
        self.btn_terminer = Bouton(self.zone_valid, text="Terminer", style="doux",
                                       command=self._sortir_selection)

        actions = tk.Frame(hote, bg=CARTE, highlightthickness=1, highlightbackground=BORDURE)
        actions.pack(fill="x", pady=(0, 8))
        l1 = tk.Frame(actions, bg=CARTE)
        l1.pack(fill="x", padx=14, pady=(8, 2))
        tk.Label(l1, text="Impact de la sélection", bg=CARTE, fg=SOUS_TEXTE,
                 font=(FONT, 10)).pack(side="left", padx=(0, 10))
        seg = tk.Frame(l1, bg=PASTILLE, padx=3, pady=3)
        seg.pack(side="left")
        for v, nom in enumerate(IMPACTS):
            lbl = Chip(seg, text=nom, bg=PASTILLE, fg=ACCENT, padx=14, pady=4)
            lbl.pack(side="left", padx=0)
            lbl.bind("<Button-1>", lambda e, v=v: self._impact_selection(v))
        self._toggle_vue(l1, CARTE).pack(side="right")
        l2 = tk.Frame(actions, bg=CARTE)
        l2.pack(fill="x", padx=10, pady=(0, 8))
        for texte, cmd in [("Regrouper en un PDF", self.regrouper),
                           ("Séparer", self.separer),
                           ("Destination…", self.changer_destination),
                           ("Même dossier", self.destination_meme_dossier),
                           ("Ouvrir le PDF ↗", self.ouvrir_selection)]:
            Bouton(l2, text=texte, style="doux", command=cmd).pack(
                side="left", padx=(4, 2))

        bas = tk.Frame(hote, bg=FOND)
        bas.pack(fill="x", pady=(10, 0), side="bottom")
        Bouton(bas, text="←  Retour", style="doux",
                   command=lambda: self._aller(1)).pack(side="left")
        Bouton(bas, text="Suivant  →", style="principal",
                   command=lambda: self._aller(3)).pack(side="right")

        page.pack(fill="both", expand=True)

        # Partie défilante : titre et liste des fichiers
        corps = page.corps
        ttk.Label(corps, text="Organisez vos fichiers", style="Etape.TLabel").pack(anchor="w")
        ttk.Label(corps, text="Glissez ≡ pour changer l'ordre. Cliquez sur un fichier pour le "
                              "sélectionner, ou réglez l'impact directement sur sa ligne.",
                  style="Sous.TLabel", wraplength=600, justify="left").pack(anchor="w", pady=(2, 10))
        self.liste2 = tk.Frame(corps, bg=FOND)
        self.liste2.pack(fill="both", expand=True)
        self.liste2.bind("<Configure>", lambda e: self._adapter_lignes())
        self.liste2.bind("<Configure>", lambda e: self._grille_positionner(e.widget), add="+")
        self.etiq_drag = tk.Label(self, bg=ACCENT, fg=SUR_ACCENT, font=(FONT, 10, "bold"),
                                  padx=10, pady=4)                     # « Position n / N »

    # --- étape 3 ------------------------------------------------------------
    def _build_etape3(self, parent):
        tete = tk.Frame(parent, bg=FOND)
        tete.pack(fill="x")
        ttk.Label(tete, text="Résumé avant compression", style="Etape.TLabel").pack(side="left")
        self._toggle_vue(tete, FOND).pack(side="right")
        self.lbl_total = ttk.Label(parent, text="", style="Sous.TLabel", wraplength=600, justify="left")
        self.lbl_total.pack(anchor="w", pady=(2, 12))

        self.cadre3 = tk.Frame(parent, bg=CARTE, highlightthickness=1, highlightbackground=BORDURE)
        self.cadre3.pack(fill="both", expand=True)
        self.tv3 = ttk.Treeview(self.cadre3, columns=("sortie", "contenu", "impact", "dest"),
                                show="headings", height=9, selectmode="browse")
        for col, titre, largeur, anchor, etire in [
            ("sortie", "Fichier créé", 280, "w", True),
            ("contenu", "Contenu", 200, "w", True),
            ("impact", "Impact", 90, "center", False),
            ("dest", "Destination", 240, "w", True),
        ]:
            self.tv3.heading(col, text=titre)
            self.tv3.column(col, width=largeur, anchor=anchor, stretch=etire)
        self.tv3.pack(fill="both", expand=True, padx=4, pady=4)
        self.tv3.bind("<Double-1>", lambda e: self._apercu_selection3())
        self.tv3.bind("<<TreeviewSelect>>", lambda e: self._maj_btn_apercu())
        bas3 = tk.Frame(self.cadre3, bg=CARTE)
        bas3.pack(fill="x", padx=8, pady=(0, 8))
        self.btn_apercu3 = Bouton(bas3, text="Voir l'aperçu du fichier sélectionné", style="doux",
                                  command=self._apercu_selection3)
        self.btn_apercu3.pack(side="left")
        self.btn_apercu3.state(["disabled"])

        self.liste3 = tk.Frame(parent, bg=FOND)
        self.liste3.bind("<Configure>", lambda e: self._grille3())

        self.barre = ttk.Progressbar(parent, mode="indeterminate")
        self.lbl_resultat = ttk.Label(parent, text="", style="Statut.TLabel", wraplength=600, justify="left")

        self.nav3 = tk.Frame(parent, bg=FOND)
        self.nav3.pack(fill="x", pady=(16, 0), side="bottom")
        Bouton(self.nav3, text="←  Modifier", style="doux",
                   command=lambda: self._aller(2)).pack(side="left")
        Bouton(self.nav3, text="Annuler", style="doux",
                   command=self._annuler).pack(side="left", padx=8)
        self.btn_valider = Bouton(self.nav3, text="Valider et compresser",
                                      style="principal", command=self.valider)
        self.btn_valider.pack(side="right")

        self.nav_fin = tk.Frame(parent, bg=FOND)
        Bouton(self.nav_fin, text="Ouvrir le dossier du résultat", style="doux",
                   command=self._ouvrir_dossier).pack(side="left")
        Bouton(self.nav_fin, text="Nouvelle compression", style="principal",
                   command=self._nouvelle).pack(side="right")

    # --- navigation ---------------------------------------------------------
    def _aller(self, n):
        if self.en_cours:
            return
        if n > 1 and not self.ordre:
            messagebox.showinfo("Fichiers", "Ajoutez d'abord des fichiers.")
            return
        self._reset_select()
        for p in self.hotes.values():
            p.pack_forget()
        self.hotes[n].pack(fill="both", expand=True)
        self.pages[n].canvas.yview_moveto(0)
        self.pages[n].maj()
        self.etape = n
        self.max_etape = max(self.max_etape, n)
        if n == 1:
            self._rafraichir1()
        elif n == 2:
            self._rendre_lignes(2)
        else:
            self._rafraichir3()
        self._maj_etiquettes()

    def _maj_etiquettes(self):
        self.stepper.maj(self.etape, self.max_etape)

    def _molette(self, event):
        """Souris et pavé tactile : les petits deltas du touchpad sont cumulés au pixel."""
        d = event.delta if isinstance(event.delta, int) else 0
        if event.num == 4:
            px = -72.0
        elif event.num == 5:
            px = 72.0
        elif sys.platform == "win32":
            px = -d * 0.6 if abs(d) >= 120 else -d * 1.5
        else:
            px = -d * 4.0
        self._defiler_px(px, event.x_root, event.y_root)

    def _touchpad(self, event):
        """Tk 9 : événement de défilement précis des pavés tactiles."""
        try:
            parts = self.tk.splitlist(self.tk.call("tk::PreciseScrollDeltas", event.delta))
            self._defiler_px(-float(parts[1]), event.x_root, event.y_root)
        except (tk.TclError, ValueError, IndexError):
            pass

    def _defiler_px(self, px, x_root, y_root):
        self._acc += px
        n = int(self._acc)
        if n == 0:
            return
        self._acc -= n
        try:
            w = self.winfo_containing(x_root, y_root)
        except KeyError:
            w = None
        if isinstance(w, ttk.Treeview):
            w.yview_scroll(1 if n > 0 else -1, "units")
            return
        self.pages[self.etape].defiler(n)

    def _lier(self, sequence, fonction, partout=False):
        """Raccourci actif seulement quand cet outil est affiché (Modulo en héberge plusieurs)."""
        def gestionnaire(e):
            try:
                if self.winfo_viewable():
                    fonction(e)
            except tk.TclError:
                pass        # cette page a été détruite (changement de thème)
        cible = self.winfo_toplevel()
        (cible.bind_all if partout else cible.bind)(sequence, gestionnaire, add="+")

    def _raccourcis(self):
        self._lier("<MouseWheel>", self._molette, partout=True)
        self._lier("<Button-4>", self._molette, partout=True)
        self._lier("<Button-5>", self._molette, partout=True)
        try:
            self._lier("<TouchpadScroll>", self._touchpad, partout=True)
        except tk.TclError:
            pass  # Tk 8.6 : événement inconnu, la molette suffit
        self._lier("<Down>", lambda e: self.pages[self.etape].defiler(60))
        self._lier("<Up>", lambda e: self.pages[self.etape].defiler(-60))
        self._lier("<Next>", lambda e: self.pages[self.etape].defiler(420))
        self._lier("<Prior>", lambda e: self.pages[self.etape].defiler(-420))
        self._lier("<Home>", lambda e: self.pages[self.etape].canvas.yview_moveto(0))
        self._lier("<End>", lambda e: self.pages[self.etape].canvas.yview_moveto(1))
        self._lier("<Control-o>", lambda e: self.choisir() if self.etape == 1 else None)

    def basculer_plein_ecran(self):
        haut = self.winfo_toplevel()
        haut.attributes("-fullscreen", not bool(haut.attributes("-fullscreen")))

    # --- modèle -------------------------------------------------------------
    def _type_de(self, chemin):
        ext = Path(chemin).suffix.lower()
        if ext in EXT_IMAGE:
            return "Image"
        if ext in EXT_PDF:
            return "PDF"
        if ext in EXT_VIDEO:
            return "Vidéo"
        return "Audio"

    def _ajouter(self, chemins):
        ignores = []
        for c in chemins:
            chemin = str(Path(c))
            if chemin in self.dest:
                continue
            if Path(chemin).suffix.lower() not in EXTENSIONS:
                ignores.append(Path(chemin).name)
                continue
            self.ordre.append(chemin)
            self.dest[chemin] = None
            self.impact[chemin] = IMPACT_DEFAUT
        self._rafraichir1()
        if ignores:
            messagebox.showinfo("Fichiers ignorés", "Type non géré :\n" + "\n".join(ignores))

    def _retirer_du_groupe(self, chemin):
        gid = self.groupe_de.pop(chemin, None)
        if gid is not None and gid not in self.groupe_de.values():
            self.groupes.pop(gid, None)

    def _supprimer(self, chemin):
        self._retirer_du_groupe(chemin)
        self.dest.pop(chemin, None)
        self.impact.pop(chemin, None)
        if chemin in self.ordre:
            self.ordre.remove(chemin)
        self.sel.discard(chemin)

    def _valeurs(self, c):
        """(dossier, impact) effectifs d'une ligne, en tenant compte de son groupe."""
        gid = self.groupe_de.get(c)
        if gid is None:
            return self.dest.get(c), self.impact.get(c, IMPACT_DEFAUT)
        g = self.groupes[gid]
        return g["dest"], g["impact"]

    def _dest_texte(self, dossier):
        if not dossier:
            return MEME_DOSSIER
        return dossier if len(dossier) <= 40 else "…" + dossier[-38:]

    def _couleur_type(self, t):
        return {"Image": CYAN, "PDF": ROSE, "Vidéo": ACCENT, "Audio": VERT}.get(t, ACCENT)

    def _nom_court(self, c, n=52):
        nom = Path(c).name
        return nom if len(nom) <= n else nom[:n - 3] + "…"

    # --- lignes (étapes 1 et 2) ---------------------------------------------
    def _rafraichir1(self):
        self._rendre_lignes(1)
        if self.ordre:
            self.zone.configure(height=100)
            self.zone.pack_configure(expand=False, fill="x")
            self.liste1.pack(fill="both", expand=True, pady=(14, 0), after=self.zone)
        else:
            self.liste1.pack_forget()
            self.zone.configure(height=220)
            self.zone.pack_configure(expand=True, fill="both")
        self.btn_suiv1.state(["!disabled"] if self.ordre else ["disabled"])
        self.pages[1].maj()

    def _rendre_lignes(self, mode):
        conteneur = self.liste1 if mode == 1 else self.liste2
        page = self.pages[mode]
        y = page.canvas.yview()[0]
        for w in conteneur.winfo_children():
            w.destroy()
        self.rowmap = {}
        self._frame2row = {}
        self._hover = None
        if self.vue == "apercu":
            conteneur.pack_propagate(False)
            self._g = {"cont": conteneur, "mode": mode,
                       "cw_min": 200 if mode == 1 else 230, "ch": 236 if mode == 1 else 340}
            for i, c in enumerate(self.ordre, 1):
                self._carte_apercu(conteneur, c, i, mode)
            self.update_idletasks()
            self._grille_positionner(conteneur)
        else:
            self._g = None
            conteneur.pack_propagate(True)
            conteneur.configure(height=0)
            for i, c in enumerate(self.ordre, 1):
                self._construire_ligne(conteneur, c, i, mode)
        if mode == 2:
            self._maj_valeurs()
            self._colorer_lignes()
            self._maj_compteur()
        self.update_idletasks()
        if mode == 2:
            self._adapter_lignes(force=True)
            self.update_idletasks()
        page._layout()
        page.canvas.yview_moveto(y)

    def _construire_ligne(self, parent, c, numero, mode):
        gid = self.groupe_de.get(c) if mode == 2 else None
        couleur_groupe = COULEURS_GROUPES[(gid - 1) % len(COULEURS_GROUPES)] if gid else CARTE

        cadre = tk.Frame(parent, bg=CARTE, highlightthickness=1, highlightbackground=BORDURE)
        cadre.pack(fill="x", pady=4)
        fond = [cadre]
        clics = [cadre]
        info = {"frame": cadre, "fond": fond, "check": None, "num": None,
                "pills": [], "dest": None, "ctrl": None}

        tk.Frame(cadre, bg=couleur_groupe, width=6).pack(side="left", fill="y")

        if mode == 1:
            tk.Button(cadre, text="✕", bg=CARTE, fg=SOUS_TEXTE, relief="flat", bd=0,
                      activebackground=ACCENT_CLAIR, cursor="hand2", font=(FONT, 11),
                      command=lambda c=c: self._retirer_une(c)).pack(side="right", padx=12)
            if Path(c).suffix.lower() in EXT_PDF:
                tk.Button(cadre, text="↗ Ouvrir", bg=CARTE, fg=ACCENT, relief="flat", bd=0,
                          activebackground=ACCENT_CLAIR, cursor="hand2", font=(FONT, 9, "bold"),
                          command=lambda c=c: self._ouvrir_navigateur(c)).pack(side="right")
            tk.Label(cadre, text=formater_taille(Path(c).stat().st_size), bg=CARTE,
                     fg=SOUS_TEXTE, font=(FONT, 10)).pack(side="right", padx=8)
            tk.Label(cadre, text="●  " + self._type_de(c), bg=ACCENT_CLAIR,
                     fg=self._couleur_type(self._type_de(c)),
                     font=(FONT, 9, "bold"), padx=10, pady=3).pack(side="right", padx=8)
            tk.Label(cadre, text=self._nom_court(c), bg=CARTE, fg=TEXTE, font=(FONT, 11),
                     anchor="w").pack(side="left", fill="x", expand=True, padx=12, pady=10)
            self.rowmap[c] = info
            return

        corps = tk.Frame(cadre, bg=CARTE)
        corps.pack(side="left", fill="both", expand=True)
        corps.grid_columnconfigure(1, weight=1)
        fond.append(corps)
        gauche = tk.Frame(corps, bg=CARTE)
        gauche.grid(row=0, column=0, sticky="w")
        fond.append(gauche)

        chk = Check(gauche, bg=CARTE, on=c in self.sel,
                    command=lambda on, c=c: self._cocher_ligne(c, on))
        chk.activer(not self.sel_valide)
        info["check"] = chk
        fond.append(chk)
        poignee = tk.Label(gauche, text="≡", bg=CARTE, fg=P["POIGNEE"], font=(FONT, 16),
                           cursor="fleur", padx=10)
        poignee.pack(side="left")
        info["poignee"] = poignee

        def _show(vis, chk=chk, poignee=poignee):
            if vis:
                chk.pack(side="left", padx=(12, 0), before=poignee)
            else:
                chk.pack_forget()
        info["show_check"] = _show
        if self.mode_select:
            chk.pack(side="left", padx=(12, 0), before=poignee)
        poignee.bind("<ButtonPress-1>", lambda e, c=c: self._debut_drag(c, e))
        poignee.bind("<B1-Motion>", self._drag_move)
        poignee.bind("<ButtonRelease-1>", lambda e: self._fin_drag())
        fond.append(poignee)
        num = tk.Label(gauche, text=str(numero), bg=CARTE, fg=SOUS_TEXTE,
                       font=(FONT, 10, "bold"), width=3)
        num.pack(side="left")
        fond.append(num)
        info["num"] = num
        if gid:
            tk.Label(gauche, text=f"PDF {gid}", bg=couleur_groupe, fg=P["FOND"] if GLOW else "white",
                     font=(FONT, 9, "bold"), padx=8, pady=2).pack(side="left", padx=(2, 6))

        nom = tk.Label(corps, text=self._nom_court(c), bg=CARTE, fg=TEXTE,
                       font=(FONT, 11), anchor="w")
        nom.grid(row=0, column=1, sticky="ew", padx=8, pady=10)
        fond.append(nom)

        ctrl = tk.Frame(corps, bg=CARTE)
        fond.append(ctrl)
        dest = tk.Label(ctrl, text="", bg=CARTE, fg=ACCENT, font=(FONT, 9),
                        cursor="hand2", anchor="e")
        dest.pack(side="left", padx=(0, 10))
        dest.bind("<Button-1>", lambda e, c=c: self._changer_destination_ligne(c))
        fond.append(dest)
        info["dest"] = dest
        zone_imp = tk.Frame(ctrl, bg=PASTILLE, padx=3, pady=3)
        zone_imp.pack(side="left")
        for v, nom_imp in enumerate(IMPACTS):
            lbl = Chip(zone_imp, text=nom_imp, padx=12, pady=3)
            lbl.pack(side="left", padx=0)
            lbl.bind("<Button-1>", lambda e, c=c, v=v: self._definir_impact_ligne(c, v))
            info["pills"].append((lbl, v))
        info["ctrl"] = ctrl

        self.rowmap[c] = info
        self._frame2row[cadre] = c
        for w in [cadre] + fond + [lbl for lbl, _ in info["pills"]]:
            w.bind("<Enter>", self._maj_survol, add="+")
            w.bind("<Leave>", self._maj_survol, add="+")
        for w in (cadre, corps, gauche, num, nom):
            w.bind("<Button-1>", lambda e, c=c: self._clic_ligne(c), add="+")

    def _adapter_lignes(self, force=False):
        """Fenêtre réduite : impact et destination passent sous le nom du fichier."""
        compact = self.liste2.winfo_width() < 800
        if compact == self._compact and not force:
            return
        self._compact = compact
        for info in self.rowmap.values():
            ctrl = info.get("ctrl")
            if ctrl is None:
                continue
            if compact:
                ctrl.grid(row=1, column=0, columnspan=3, sticky="w", padx=(46, 12), pady=(0, 10))
            else:
                ctrl.grid(row=0, column=2, columnspan=1, sticky="e", padx=(0, 12), pady=0)

    def _maj_valeurs(self):
        """Met à jour impact et destination affichés, sans reconstruire les lignes."""
        for c, info in self.rowmap.items():
            dossier, impact = self._valeurs(c)
            for lbl, v in info["pills"]:
                if v == impact:
                    lbl.config(bg=ACCENT, fg=SUR_ACCENT)
                else:
                    lbl.config(bg=PASTILLE, fg=SOUS_TEXTE)
            if info["dest"] is not None:
                info["dest"].config(text=self._dest_texte(dossier))

    def _colorer_ligne(self, c):
        info = self.rowmap.get(c)
        if info is None:
            return
        choisi = c in self.sel
        bg = ACCENT_SELECTION if choisi else HOVER if (c == self._hover and not self._drag) else CARTE
        info["frame"].config(highlightbackground=ACCENT if choisi else BORDURE)
        for w in info["fond"]:
            w.config(bg=bg)
        if info["check"] is not None:
            info["check"].set(choisi)

    def _colorer_lignes(self):
        for c in self.rowmap:
            self._colorer_ligne(c)

    def _maj_survol(self, _e=None):
        self.after_idle(self._calc_survol)

    def _calc_survol(self):
        if self._drag:
            return
        try:
            w = self.winfo_containing(*self.winfo_pointerxy())
        except KeyError:
            w = None
        c = None
        while w is not None and c is None:
            c = self._frame2row.get(w)
            w = getattr(w, "master", None)
        if c != self._hover:
            ancien, self._hover = self._hover, c
            self._colorer_ligne(ancien)
            self._colorer_ligne(c)

    # --- sélection (étape 2) ------------------------------------------------
    def _clic_ligne(self, c):
        if self.sel_valide:
            return
        if self.mode_select:  # mode « Sélectionner » : cases à cocher, sélection multiple
            self._cocher_ligne(c, c not in self.sel)
            return
        self.sel = {c}        # sélection simple : un seul fichier, sans cases
        self._colorer_lignes()

    def _cocher_ligne(self, c, on):
        if on:
            self.sel.add(c)
        else:
            self.sel.discard(c)
        self._colorer_lignes()
        self.chk_tout.set(len(self.sel) == len(self.ordre) and bool(self.ordre))
        self._maj_compteur()

    def _afficher_checks(self, visible):
        """Affiche ou masque les cases sans reconstruire la liste."""
        for info in self.rowmap.values():
            fn = info.get("show_check")
            if fn is not None:
                fn(visible)

    def _on_tout(self, on):
        if on and not self.mode_select:
            self.mode_select = True
            self.chk_sel.set(True)
            self.sel = set(self.ordre)
            self._afficher_checks(True)
        else:
            self.sel = set(self.ordre) if on else set()
        self._colorer_lignes()
        self._maj_compteur()

    def _on_sel(self, on):
        if on:
            self.mode_select = True
            self.sel_valide = False
            self.chk_tout.set(len(self.sel) == len(self.ordre) and bool(self.ordre))
            self._afficher_checks(True)
            self._colorer_lignes()
            self._maj_compteur()
        else:
            self._sortir_selection()

    def _maj_compteur(self):
        n = len(self.sel)
        if self.mode_select:
            self.zone_valid.pack(side="right")
            self.lbl_compte.config(text=f"{n} sélectionné(s)")
            if self.sel_valide:
                self.btn_valid_sel.config(text="Modifier la sélection", style="doux")
                self.btn_terminer.pack(side="left", padx=(8, 0))
            else:
                self.btn_valid_sel.config(text="Valider la sélection", style="principal")
                self.btn_terminer.pack_forget()
            self.btn_valid_sel.state(["!disabled"] if (n or self.sel_valide) else ["disabled"])
        else:
            self.zone_valid.pack_forget()

    def _valider_selection(self):
        """Bascule entre « choisir les fichiers » et « sélection verrouillée »."""
        if not self.sel_valide and not self.sel:
            return
        self.sel_valide = not self.sel_valide
        for info in self.rowmap.values():
            if info["check"] is not None:
                info["check"].activer(not self.sel_valide)
        self._maj_compteur()

    def _reset_select(self):
        self.mode_select = False
        self.sel_valide = False
        self.sel = set()
        self.chk_sel.set(False)
        self.chk_tout.set(False)
        self.zone_valid.pack_forget()
        self.btn_terminer.pack_forget()

    def _sortir_selection(self):
        self._reset_select()
        if self.etape == 2:
            self._afficher_checks(False)
            self._colorer_lignes()

    def _cibles(self):
        cibles = [c for c in self.ordre if c in self.sel]
        if not cibles:
            messagebox.showinfo(
                "Sélection",
                "Cochez « Sélectionner » (ou « Tout sélectionner »), choisissez des fichiers, "
                "puis utilisez ce bouton.")
        return cibles

    def _impact_selection(self, v):
        for c in self._cibles():
            self._poser_impact(c, v)
        self._maj_valeurs()

    # --- aperçus : génération en arrière-plan, cache, livraison dans l'interface ---
    def _init_apercus(self):
        self.cache_pil = theme.CACHE_PIL      # survit au changement de thème
        self.cache_tk = {}
        self._en_cours_ap = {}
        self._attente = {}
        self._jobs = queue.Queue()
        self._resultats = queue.Queue()
        self._tour = 0
        for _ in range(3):
            threading.Thread(target=self._worker, daemon=True).start()
        self.after(60, self._poll_apercus)

    def _worker(self):
        while True:
            cle, chemin, page, boite = self._jobs.get()
            try:
                pil = apercu(chemin, page, boite)
            except Exception:
                pil = None
            self._resultats.put((cle, pil))

    def _poll_apercus(self):
        try:
            if not self.winfo_exists():
                return                      # page détruite : on arrête la boucle
        except tk.TclError:
            return
        try:
            self._tour += 1
            if self._tour % 3 == 0:         # petit indicateur de chargement
                glyphe = "◐◓◑◒"[(self._tour // 3) % 4]
                for liste in self._attente.values():
                    for lbl in liste:
                        try:
                            lbl.configure(text=glyphe)
                        except tk.TclError:
                            pass
            for _ in range(12):
                try:
                    cle, pil = self._resultats.get_nowait()
                except queue.Empty:
                    break
                self.cache_pil[cle] = pil
                self._en_cours_ap.pop(cle, None)
                if pil is None and Path(cle[0]).suffix.lower() in EXT_PDF:
                    self.after(200, self._pdf_sans_rendu)
                for lbl in self._attente.pop(cle, []):
                    self._appliquer(lbl, cle)
        finally:
            self.after(60, self._poll_apercus)

    def _appliquer(self, lbl, cle):
        try:
            if not lbl.winfo_exists() or getattr(lbl, "cle_voulue", cle) != cle:
                return
            pil = self.cache_pil.get(cle)
            if pil is None or not APERCU_DISPO:
                lbl.configure(image="", text=getattr(lbl, "repli", ""))
                return
            tkimg = self.cache_tk.get(cle)
            if tkimg is None:
                tkimg = self.cache_tk[cle] = ImageTk.PhotoImage(pil)
            lbl.configure(image=tkimg, text="")
            lbl.image = tkimg
        except tk.TclError:
            pass

    def _apercu_dans(self, lbl, chemin, page, boite, repli):
        """Affiche l'aperçu dans le label dès qu'il est prêt (immédiat s'il est en cache)."""
        cle = (str(chemin), page, boite)
        lbl.repli, lbl.cle_voulue = repli, cle
        if cle in self.cache_pil:
            self._appliquer(lbl, cle)
            return
        self._attente.setdefault(cle, []).append(lbl)
        self._lancer_job(cle, chemin, page, boite)

    def _precharger(self, chemin, page, boite):
        cle = (str(chemin), page, boite)
        if cle not in self.cache_pil:
            self._lancer_job(cle, chemin, page, boite)

    def _lancer_job(self, cle, chemin, page, boite):
        if cle not in self._en_cours_ap:
            self._en_cours_ap[cle] = True
            self._jobs.put((cle, chemin, page, boite))

    # --- ouvrir un PDF dans le navigateur (lecture 100 % locale, file://) ---
    def _ouvrir_navigateur(self, c):
        import webbrowser
        try:
            webbrowser.open(Path(c).resolve().as_uri())
        except Exception:
            messagebox.showerror("Ouverture impossible", "Le PDF n'a pas pu être ouvert.")

    def ouvrir_selection(self):
        cibles = self._cibles()
        if not cibles:
            return
        pdfs = [c for c in cibles if Path(c).suffix.lower() in EXT_PDF]
        if not pdfs:
            messagebox.showinfo("Ouvrir le PDF", "Aucun PDF dans la sélection.")
            return
        if len(pdfs) > 5 and not messagebox.askyesno(
                "Ouvrir le PDF", f"Ouvrir {len(pdfs)} PDF dans le navigateur ?"):
            return
        for c in pdfs:
            self._ouvrir_navigateur(c)

    def _pdf_sans_rendu(self):
        """Une page de PDF n'a pas pu être rendue : bandeau discret pour installer PyMuPDF."""
        if getattr(self, "_install_proposee", False):
            return
        if rendu_pdf_disponible() or getattr(sys, "frozen", False):
            return                      # version empaquetée : rien à installer, jamais de bandeau
        self._install_proposee = True
        self._afficher_bandeau_pdf()

    def _afficher_bandeau_pdf(self):
        if getattr(self, "bandeau", None) is not None:
            return
        b = tk.Frame(self, bg=ACCENT_CLAIR, highlightthickness=1, highlightbackground=ACCENT)
        self.bandeau = b
        tk.Label(b, text="PDF", bg=ACCENT, fg=SUR_ACCENT, font=(FONT, 8, "bold"),
                 padx=8, pady=2).pack(side="left", padx=(12, 10), pady=10)
        tk.Label(b, text="Les aperçus des PDF « texte » demandent un petit module local (pypdfium2). "
                         "Internet n'est utilisé qu'une fois pour l'installer.",
                 bg=ACCENT_CLAIR, fg=TEXTE, font=(FONT, 9), anchor="w", justify="left",
                 wraplength=520).pack(side="left", fill="x", expand=True)
        tk.Button(b, text="✕", bg=ACCENT_CLAIR, fg=SOUS_TEXTE, relief="flat", bd=0, cursor="hand2",
                  activebackground=ACCENT_SELECTION, font=(FONT, 10),
                  command=self._fermer_bandeau).pack(side="right", padx=8)
        self.btn_install = Bouton(b, text="Installer", style="principal", command=self._lancer_install)
        self.btn_install.pack(side="right", padx=4, pady=2)
        b.pack(fill="x", pady=(0, 10), before=self._avant_bandeau())

    def _fermer_bandeau(self):
        if getattr(self, "bandeau", None) is not None:
            self.bandeau.destroy()
            self.bandeau = None

    def _lancer_install(self):
        self.btn_install.configure(text="Installation…")
        self.btn_install.state(["disabled"])
        threading.Thread(target=self._installer_pymupdf, daemon=True).start()

    def _installer_pymupdf(self):
        flags = 0x08000000 if os.name == "nt" else 0
        try:
            subprocess.run([sys.executable.replace("pythonw.exe", "python.exe"), "-m", "pip",
                            "install", "pypdfium2"], check=True, timeout=300, creationflags=flags)
            ok = True
        except Exception:
            ok = False
        try:
            self.after(0, lambda: self._fin_install(ok))
        except (tk.TclError, RuntimeError):
            pass

    def _fin_install(self, ok):
        import importlib
        if ok:
            importlib.invalidate_caches()
            if not rendu_pdf_disponible():
                ok = False
        if not ok:
            self.btn_install.configure(text="Réessayer")
            self.btn_install.state(["!disabled"])
            messagebox.showwarning(
                "Installation impossible",
                "L'installation a échoué. Dans une invite de commandes, tapez :\n\n"
                "pip install pypdfium2\n\npuis relancez l'application.")
            return
        self._fermer_bandeau()
        self._install_proposee = False
        for cle in [k for k, v in self.cache_pil.items() if v is None]:
            self.cache_pil.pop(cle, None)
        self._actualiser_apercus()      # les aperçus apparaissent sans redémarrer

    def _avant_bandeau(self):
        return self.stepper

    def _actualiser_apercus(self):
        self._aller(self.etape)

    # --- état transférable (changement de thème sans perdre son travail) -----
    def exporter_etat(self):
        return {"ordre": list(self.ordre), "dest": dict(self.dest), "impact": dict(self.impact),
                "groupe_de": dict(self.groupe_de),
                "groupes": {k: dict(v) for k, v in self.groupes.items()},
                "prochain": self.prochain_groupe, "vue": self.vue, "etape": self.etape,
                "max": self.max_etape, "sortie": self.dossier_sortie}

    def importer_etat(self, d):
        self.ordre = [c for c in d["ordre"] if Path(c).exists()]
        self.dest = {c: v for c, v in d["dest"].items() if c in self.ordre}
        self.impact = {c: v for c, v in d["impact"].items() if c in self.ordre}
        self.groupe_de = {c: g for c, g in d["groupe_de"].items() if c in self.ordre}
        self.groupes = {k: dict(v) for k, v in d["groupes"].items()
                        if k in set(self.groupe_de.values())}
        self.prochain_groupe = d["prochain"]
        self.dossier_sortie = d["sortie"]
        self.vue = d["vue"]
        self._style_vue()
        self.max_etape = d["max"] if self.ordre else 1
        self._aller(d["etape"] if self.ordre else 1)

    # --- bascule Liste / Aperçus ---------------------------------------------
    def _toggle_vue(self, parent, bg):
        seg = tk.Frame(parent, bg=PASTILLE, padx=3, pady=3)
        for v, nom in (("liste", "Liste"), ("apercu", "Aperçus")):
            lbl = Chip(seg, text=nom, padx=12, pady=3)
            lbl.pack(side="left", padx=0)
            lbl.bind("<Button-1>", lambda e, v=v: self._changer_vue(v))
            self._vue_labels.append((lbl, v))
        self._style_vue()
        return seg

    def _style_vue(self):
        for lbl, v in self._vue_labels:
            if v == self.vue:
                lbl.config(bg=ACCENT, fg=SUR_ACCENT)
            else:
                lbl.config(bg=PASTILLE, fg=SOUS_TEXTE)

    def _changer_vue(self, v):
        if v == self.vue or self.en_cours:
            return
        self.vue = v
        self._style_vue()
        if self.etape == 1:
            self._rafraichir1()
        elif self.etape == 2:
            self._rendre_lignes(2)
        else:
            self._rafraichir3()

    # --- grille de cartes (placement manuel : le réordonnancement est instantané) -
    def _geometrie(self, cont, n, cw_min, ch):
        gap = 14
        largeur = max(cont.winfo_width(), cw_min)
        cols = max(1, (largeur + gap) // (cw_min + gap))
        cw = (largeur - (cols - 1) * gap) / cols
        rangs = max(1, -(-n // cols))
        cont.configure(height=rangs * ch + (rangs - 1) * gap)
        return cols, cw, gap

    def _placer_cartes(self, cartes, geom):
        cols, cw, gap, ch = geom
        self._geom = geom
        for i, carte in enumerate(cartes):
            r, k = divmod(i, cols)
            carte.place(x=int(k * (cw + gap)), y=r * (ch + gap), width=int(cw), height=ch)

    def _grille_positionner(self, cont=None):
        g = self._g
        if self.vue != "apercu" or not g or (cont is not None and cont is not g["cont"]):
            return
        if not self.rowmap:
            return
        cartes = [self.rowmap[x]["frame"] for x in self.ordre if x in self.rowmap]
        cols, cw, gap = self._geometrie(g["cont"], len(cartes), g["cw_min"], g["ch"])
        self._placer_cartes(cartes, (cols, cw, gap, g["ch"]))

    def _carte_apercu(self, parent, c, numero, mode):
        gid = self.groupe_de.get(c) if mode == 2 else None
        couleur = COULEURS_GROUPES[(gid - 1) % len(COULEURS_GROUPES)] if gid else CARTE
        carte = tk.Frame(parent, bg=CARTE, highlightthickness=1, highlightbackground=BORDURE)
        info = {"frame": carte, "fond": [carte], "check": None, "num": None, "pills": [],
                "dest": None, "ctrl": None, "show_check": None}
        fond = info["fond"]
        tk.Frame(carte, bg=couleur, height=5).pack(side="top", fill="x")
        vign = tk.Frame(carte, bg=VIGN, height=VH)
        vign.pack(fill="x")
        vign.pack_propagate(False)
        t = self._type_de(c)
        repli = {"Image": "IMAGE", "PDF": "PDF", "Vidéo": "▶  VIDÉO", "Audio": "♪  AUDIO"}[t]
        img = tk.Label(vign, text="…", bg=VIGN, fg=SOUS_TEXTE, font=(FONT, 11, "bold"))
        img.place(relx=.5, rely=.5, anchor="center")
        if t in ("Image", "PDF"):
            self._apercu_dans(img, c, 0, BOITE_VIGN, repli)
        else:
            img.config(text=repli)

        if t == "PDF":
            tk.Button(vign, text="↗", bg=BLANC, fg=ACCENT, activebackground=ACCENT_SELECTION, relief="flat", bd=0,
                      cursor="hand2", font=(FONT, 10, "bold"), padx=6,
                      command=lambda c=c: self._ouvrir_navigateur(c)).place(
                relx=1, x=-44 if mode == 1 else -8, y=8, anchor="ne")
        if mode == 1:
            tk.Button(vign, text="✕", bg=BLANC, fg=SOUS_TEXTE, activebackground=ACCENT_SELECTION, relief="flat", bd=0,
                      cursor="hand2", font=(FONT, 10), padx=6,
                      command=lambda c=c: self._retirer_une(c)).place(relx=1, x=-8, y=8, anchor="ne")
        else:
            poignee = tk.Label(vign, text="≡", bg=BLANC, fg=SOUS_TEXTE, font=(FONT, 14),
                               padx=7, cursor="fleur")
            poignee.place(x=8, y=8)
            poignee.bind("<ButtonPress-1>", lambda e, c=c: self._debut_drag(c, e))
            poignee.bind("<B1-Motion>", self._drag_move)
            poignee.bind("<ButtonRelease-1>", lambda e: self._fin_drag())
            chk = Check(vign, bg=VIGN, on=c in self.sel,
                        command=lambda on, c=c: self._cocher_ligne(c, on))
            chk.activer(not self.sel_valide)
            info["check"] = chk

            def _show(vis, chk=chk):
                if vis:
                    chk.place(x=52, y=9)
                else:
                    chk.place_forget()
            info["show_check"] = _show
            if self.mode_select:
                _show(True)
            num = tk.Label(vign, text=str(numero), bg=ACCENT, fg=SUR_ACCENT,
                           font=(FONT, 9, "bold"), padx=8, pady=2)
            num.place(x=8, rely=1, y=-8, anchor="sw")
            info["num"] = num
            if gid:
                tk.Label(vign, text=f"PDF {gid}", bg=couleur, fg=P["FOND"] if GLOW else "white", font=(FONT, 9, "bold"),
                         padx=8, pady=2).place(relx=1, x=-8, rely=1, y=-8, anchor="se")

        nom = tk.Label(carte, text=self._nom_court(c, 30), bg=CARTE, fg=TEXTE,
                       font=(FONT, 10, "bold"), anchor="w")
        nom.pack(fill="x", padx=12, pady=(10, 0))
        fond.append(nom)
        ligne = tk.Frame(carte, bg=CARTE)
        ligne.pack(fill="x", padx=12, pady=(5, 0))
        fond.append(ligne)
        chip = tk.Label(ligne, text=Path(c).suffix.lstrip(".").upper() or "?", bg=ACCENT_CLAIR,
                        fg=ACCENT, font=(FONT, 8, "bold"), padx=7, pady=2)
        chip.pack(side="left")
        taille = tk.Label(ligne, text=formater_taille(Path(c).stat().st_size), bg=CARTE,
                          fg=SOUS_TEXTE, font=(FONT, 9))
        taille.pack(side="left", padx=(8, 0))
        fond.append(taille)

        if mode == 2:
            seg = tk.Frame(carte, bg=PASTILLE, padx=3, pady=3)
            seg.pack(fill="x", padx=12, pady=(10, 0))
            for v, nom_imp in enumerate(IMPACTS):
                lbl = Chip(seg, text=nom_imp, padx=4, pady=3)
                lbl.pack(side="left", expand=True, fill="x", padx=0)
                lbl.bind("<Button-1>", lambda e, c=c, v=v: self._definir_impact_ligne(c, v))
                info["pills"].append((lbl, v))
            dest = tk.Label(carte, text="", bg=CARTE, fg=ACCENT, font=(FONT, 9),
                            cursor="hand2", anchor="w")
            dest.pack(fill="x", padx=12, pady=(8, 0))
            dest.bind("<Button-1>", lambda e, c=c: self._changer_destination_ligne(c))
            fond.append(dest)
            info["dest"] = dest

        self.rowmap[c] = info
        if mode == 2:
            self._frame2row[carte] = c
            for w in _tous(carte):
                w.bind("<Enter>", self._maj_survol, add="+")
                w.bind("<Leave>", self._maj_survol, add="+")
            for w in (carte, vign, img, nom, ligne, taille, chip):
                w.bind("<Button-1>", lambda e, c=c: self._clic_ligne(c), add="+")

    # --- glisser dans la grille : la carte suit la souris, les autres s'écartent ---
    def _debut_drag_g(self, c, event):
        info = self.rowmap[c]
        carte, cont = info["frame"], self._g["cont"]
        self._drag = c
        self._drag_y, self._drag_x = event.y_root, event.x_root
        self._dec = (event.x_root - carte.winfo_rootx(), event.y_root - carte.winfo_rooty())
        self._pos = self.ordre.index(c)
        self._ph = tk.Frame(cont, bg=P["PH"])
        self._ombre = tk.Frame(cont, bg=P["OMBRE"])
        carte.config(highlightbackground=ACCENT)
        for w in info["fond"]:
            w.config(bg=ACCENT_SELECTION)
        if not self._tick_actif:
            self._tick_actif = True
            self._tick()
        self._maj_drag_g()

    def _maj_drag_g(self):
        c = self._drag
        if not c or c not in self.rowmap or getattr(self, "_ph", None) is None or not self._geom:
            return
        cont = self._g["cont"]
        carte = self.rowmap[c]["frame"]
        cols, cw, gap, ch = self._geom
        x = self._drag_x - self._dec[0] - cont.winfo_rootx()
        y = self._drag_y - self._dec[1] - cont.winfo_rooty()
        x = max(0, min(x, max(0, cont.winfo_width() - cw)))
        y = max(0, min(y, max(0, cont.winfo_height() - ch)))
        self._ombre.place(x=int(x) + 6, y=int(y) + 6, width=int(cw), height=ch)
        carte.place(x=int(x), y=int(y), width=int(cw), height=ch)
        self._ombre.lift()
        carte.lift()

        n = len(self.ordre)
        col = min(max(int((x + cw / 2) // (cw + gap)), 0), cols - 1)
        rang = max(int((y + ch / 2) // (ch + gap)), 0)
        idx = min(max(rang * cols + col, 0), n - 1)
        if idx != self._pos:
            self._pos = idx
            autres = [x_ for x_ in self.ordre if x_ != c]
            cartes = [self.rowmap[x_]["frame"] for x_ in autres]
            cartes.insert(idx, self._ph)
            self._placer_cartes(cartes, self._geom)
            for i, x_ in enumerate(autres[:idx] + [c] + autres[idx:], 1):
                self.rowmap[x_]["num"].config(text=str(i))
        self.etiq_drag.config(text=f"Position {self._pos + 1} / {n}")
        self.etiq_drag.place(x=self._drag_x - self.winfo_rootx() + 18,
                             y=self._drag_y - self.winfo_rooty() + 14)
        self.etiq_drag.lift()

    def _fin_drag_g(self):
        c, pos = self._drag, self._pos
        self._drag = None
        self._drag_y = 0
        self.etiq_drag.place_forget()
        if not c or c not in self.rowmap or getattr(self, "_ph", None) is None:
            return
        self._ph.destroy()
        self._ombre.destroy()
        self._ph = self._ombre = None
        autres = [x for x in self.ordre if x != c]
        self.ordre[:] = autres[:pos] + [c] + autres[pos:]
        for i, x in enumerate(self.ordre, 1):
            self.rowmap[x]["num"].config(text=str(i))
        self._grille_positionner(self._g["cont"])
        self._colorer_lignes()

    # --- étape 1 : actions --------------------------------------------------
    def choisir(self):
        if self.en_cours:
            return
        chemins = filedialog.askopenfilenames(title="Choisir des fichiers", filetypes=TYPES)
        if chemins:
            self._ajouter(chemins)

    def _depot(self, event):
        if not self.en_cours:
            self._ajouter(self.tk.splitlist(event.data))

    def _retirer_une(self, c):
        if self.en_cours:
            return
        self._supprimer(c)
        self._rafraichir1()

    def vider(self):
        if self.en_cours:
            return
        self.ordre.clear()
        self.dest.clear()
        self.impact.clear()
        self.groupe_de.clear()
        self.groupes.clear()
        self.sel.clear()
        if self.etape == 1:
            self._rafraichir1()

    # --- étape 2 : la ligne est « soulevée » et suit la souris ----------------
    def _debut_drag(self, c, event):
        if self.en_cours or c not in self.rowmap:
            return
        if self.vue == "apercu":
            self._debut_drag_g(c, event)
            return
        info = self.rowmap[c]
        cadre = info["frame"]
        self._drag = c
        self._drag_y, self._drag_x = event.y_root, event.x_root
        self._h = cadre.winfo_height()
        self._decal = event.y_root - cadre.winfo_rooty()
        self._pos = self.ordre.index(c)
        # Emplacement vide à la place d'origine, puis la ligne est détachée du flux
        self._ph = tk.Frame(self.liste2, bg=P["PH"], height=self._h)
        self._ph.pack(fill="x", pady=4, before=cadre)
        cadre.pack_forget()
        self._ombre = tk.Frame(self.liste2, bg=P["OMBRE"])
        cadre.config(highlightbackground=ACCENT)
        for w in info["fond"]:
            w.config(bg=ACCENT_SELECTION)
        if not self._tick_actif:
            self._tick_actif = True
            self._tick()
        self._maj_drag()

    def _drag_move(self, event):
        self._drag_y = event.y_root
        self._drag_x = event.x_root
        self._maj_drag()

    def _tick(self):
        """Défilement automatique près des bords pendant le glissement."""
        if not self._drag:
            self._tick_actif = False
            return
        canvas = self.pages[2].canvas
        haut = canvas.winfo_rooty()
        bas = haut + canvas.winfo_height()
        if self._drag_y and self._drag_y < haut + 50:
            canvas.yview_scroll(-16, "units")
            self._maj_drag()
        elif self._drag_y and self._drag_y > bas - 50:
            canvas.yview_scroll(16, "units")
            self._maj_drag()
        self.after(35, self._tick)

    def _maj_drag(self):
        """La ligne suit la souris ; les autres s'écartent en direct pour lui faire de la place."""
        c = self._drag
        if not c or c not in self.rowmap:
            return
        if self.vue == "apercu":
            self._maj_drag_g()
            return
        liste = self.liste2
        cadre = self.rowmap[c]["frame"]
        haut = liste.winfo_rooty()
        y = self._drag_y - self._decal - haut
        y = max(0, min(y, max(0, liste.winfo_height() - self._h)))
        self._ombre.place(x=5, y=y + 6, relwidth=1, width=-5, height=self._h)
        cadre.place(x=0, y=y, relwidth=1, height=self._h)
        self._ombre.lift()
        cadre.lift()

        autres = [x for x in self.ordre if x != c]
        centre = haut + y + self._h / 2
        pos = sum(1 for x in autres
                  if self.rowmap[x]["frame"].winfo_rooty()
                  + self.rowmap[x]["frame"].winfo_height() / 2 < centre)
        if pos != self._pos:
            self._pos = pos
            if pos >= len(autres):
                self._ph.pack_configure(after=self.rowmap[autres[-1]]["frame"])
            else:
                self._ph.pack_configure(before=self.rowmap[autres[pos]]["frame"])
            for i, x in enumerate(autres[:pos] + [c] + autres[pos:], 1):
                self.rowmap[x]["num"].config(text=str(i))
            self.update_idletasks()
        self.etiq_drag.config(text=f"Position {pos + 1} / {len(self.ordre)}")
        self.etiq_drag.place(x=self._drag_x - self.winfo_rootx() + 18,
                             y=self._drag_y - self.winfo_rooty() + 14)
        self.etiq_drag.lift()

    def _fin_drag(self):
        if self.vue == "apercu":
            self._fin_drag_g()
            return
        c, pos = self._drag, self._pos
        self._drag = None
        self._drag_y = 0
        self.etiq_drag.place_forget()
        if not c or c not in self.rowmap or getattr(self, "_ph", None) is None:
            return
        cadre = self.rowmap[c]["frame"]
        cadre.place_forget()
        cadre.pack(fill="x", pady=4, before=self._ph)
        self._ph.destroy()
        self._ombre.destroy()
        self._ph = self._ombre = None
        autres = [x for x in self.ordre if x != c]
        self.ordre[:] = autres[:pos] + [c] + autres[pos:]
        for i, x in enumerate(self.ordre, 1):
            self.rowmap[x]["num"].config(text=str(i))
        self._colorer_lignes()

    # --- étape 2 : impact, destination, groupes -------------------------------
    def _poser_impact(self, c, v):
        gid = self.groupe_de.get(c)
        if gid is None:
            self.impact[c] = v
        else:
            self.groupes[gid]["impact"] = v

    def _poser_dest(self, c, dossier):
        gid = self.groupe_de.get(c)
        if gid is None:
            self.dest[c] = dossier
        else:
            self.groupes[gid]["dest"] = dossier

    def _definir_impact_ligne(self, c, v):
        if self.en_cours:
            return
        self._poser_impact(c, v)
        self._maj_valeurs()

    def _changer_destination_ligne(self, c):
        if self.en_cours:
            return
        dossier = filedialog.askdirectory(title="Dossier de destination")
        if dossier:
            self._poser_dest(c, dossier)
            self._maj_valeurs()

    def changer_destination(self):
        cibles = self._cibles()
        if self.en_cours or not cibles:
            return
        dossier = filedialog.askdirectory(title="Dossier de destination")
        if dossier:
            for c in cibles:
                self._poser_dest(c, dossier)
            self._maj_valeurs()

    def destination_meme_dossier(self):
        for c in self._cibles():
            self._poser_dest(c, None)
        self._maj_valeurs()

    def regrouper(self):
        sel = self._cibles()
        if self.en_cours or not sel:
            return
        groupables = [c for c in sel if est_groupable(c)]
        exclus = [c for c in sel if not est_groupable(c)]
        if not groupables:
            messagebox.showwarning(
                "Regroupement impossible",
                "Seules les images et les PDF peuvent être regroupés.\n"
                "Les vidéos et l'audio restent compressés séparément.")
            return
        if exclus:
            messagebox.showinfo(
                "Regroupement",
                "Vidéos et audio exclus du regroupement (ils restent séparés) :\n"
                + "\n".join(Path(c).name for c in exclus))
        for c in groupables:
            self._retirer_du_groupe(c)
        gid = self.prochain_groupe
        self.prochain_groupe += 1
        self.groupes[gid] = {"dest": None, "impact": self.impact[groupables[0]]}
        for c in groupables:
            self.groupe_de[c] = gid
        self._rendre_lignes(2)

    def separer(self):
        if self.en_cours:
            return
        for c in self._cibles():
            self._retirer_du_groupe(c)
        self._rendre_lignes(2)

    # --- étape 3 : résumé et validation ---------------------------------------
    def _rafraichir3(self):
        sorties, vus = [], set()
        for c in self.ordre:
            gid = self.groupe_de.get(c)
            dossier, impact = self._valeurs(c)
            if gid is None:
                stem, ext = Path(c).stem, Path(c).suffix.lower()
                t = self._type_de(c)
                ext = ".mp4" if t == "Vidéo" else ".mp3" if t == "Audio" else ext
                sorties.append({"sortie": f"{stem}_compresse{ext}", "contenu": Path(c).name,
                                "impact": impact, "dest": dossier, "membres": [c], "gid": None,
                                "taille": Path(c).stat().st_size, "ext": ext})
            elif gid not in vus:
                vus.add(gid)
                membres = [m for m in self.ordre if self.groupe_de.get(m) == gid]
                sorties.append({"sortie": f"regroupement_{gid}_compresse.pdf",
                                "contenu": f"{len(membres)} image(s) / PDF",
                                "impact": impact, "dest": dossier, "membres": membres, "gid": gid,
                                "taille": sum(Path(m).stat().st_size for m in membres), "ext": ".pdf"})
        self.sorties3 = sorties

        self.tv3.delete(*self.tv3.get_children())
        for i, o in enumerate(sorties, 1):
            self.tv3.insert("", "end", iid=f"r{i}", values=(
                o["sortie"], o["contenu"], IMPACTS[o["impact"]], o["dest"] or MEME_DOSSIER))
        self._maj_btn_apercu()
        for w in self.liste3.winfo_children():
            w.destroy()
        self._cartes3 = []
        if self.vue == "apercu":
            self.cadre3.pack_forget()
            self.liste3.pack(fill="both", expand=True, after=self.lbl_total)
            self.liste3.pack_propagate(False)
            for o in sorties:
                self._cartes3.append(self._carte_resume(self.liste3, o))
            self.update_idletasks()
            self._grille3()
        else:
            self.liste3.pack_forget()
            self.cadre3.pack(fill="both", expand=True, after=self.lbl_total)

        total = sum(Path(c).stat().st_size for c in self.ordre if Path(c).exists())
        self.lbl_total.config(
            text=f"{len(self.ordre)} fichier(s) → {len(sorties)} fichier(s) créé(s) · "
                 f"taille actuelle : {formater_taille(total)}")
        self.barre.pack_forget()
        self.lbl_resultat.pack_forget()
        self.nav_fin.pack_forget()
        self.nav3.pack(fill="x", pady=(16, 0), side="bottom")
        self.btn_valider.state(["!disabled"])
        self.lbl_resultat.config(text="")
        self.pages[3].maj()

    def _sortie_selectionnee(self):
        sel = self.tv3.selection()
        if not sel:
            return None
        try:
            return self.sorties3[int(sel[0][1:]) - 1]
        except (ValueError, IndexError):
            return None

    def _previsualisable(self, o):
        return all(self._type_de(m) in ("Image", "PDF") for m in o["membres"])

    def _maj_btn_apercu(self):
        o = self._sortie_selectionnee()
        self.btn_apercu3.state(["!disabled"] if (o and self._previsualisable(o)) else ["disabled"])

    def _apercu_selection3(self):
        o = self._sortie_selectionnee()
        if o and self._previsualisable(o):
            Visionneuse(self, o["sortie"], o["membres"])

    def _grille3(self):
        if self.vue != "apercu" or not self._cartes3:
            return
        cols, cw, gap = self._geometrie(self.liste3, len(self._cartes3), 230, 316)
        self._placer_cartes(self._cartes3, (cols, cw, gap, 316))

    def _carte_resume(self, parent, o):
        groupe = o["gid"] is not None
        carte = tk.Frame(parent, bg=CARTE, highlightthickness=1, highlightbackground=BORDURE)
        couleur = COULEURS_GROUPES[(o["gid"] - 1) % len(COULEURS_GROUPES)] if groupe else CARTE
        tk.Frame(carte, bg=couleur, height=5).pack(side="top", fill="x")
        vign = tk.Frame(carte, bg=VIGN, height=VH)
        vign.pack(fill="x")
        vign.pack_propagate(False)
        if groupe:
            rang = tk.Frame(vign, bg=VIGN)
            rang.place(relx=.5, rely=.5, anchor="center")
            prev = [m for m in o["membres"] if self._type_de(m) in ("Image", "PDF")]
            for m in prev[:3]:
                lbl = tk.Label(rang, text="…", bg=VIGN, fg=SOUS_TEXTE, font=(FONT, 9, "bold"))
                lbl.pack(side="left", padx=4)
                self._apercu_dans(lbl, m, 0, (84, 120), "PDF")
            if len(o["membres"]) > 3:
                tk.Label(rang, text=f"+{len(o['membres']) - 3}", bg=VIGN, fg=ACCENT,
                         font=(FONT, 12, "bold")).pack(side="left", padx=6)
        else:
            c = o["membres"][0]
            t = self._type_de(c)
            repli = {"Image": "IMAGE", "PDF": "PDF", "Vidéo": "▶  VIDÉO", "Audio": "♪  AUDIO"}[t]
            img = tk.Label(vign, text="…", bg=VIGN, fg=SOUS_TEXTE, font=(FONT, 11, "bold"))
            img.place(relx=.5, rely=.5, anchor="center")
            if t in ("Image", "PDF"):
                self._apercu_dans(img, c, 0, BOITE_VIGN, repli)
                img.config(cursor="hand2")
                img.bind("<Button-1>", lambda e, o=o: Visionneuse(self, o["sortie"], o["membres"]))
            else:
                img.config(text=repli)
        tk.Label(carte, text=self._nom_court(o["sortie"], 30), bg=CARTE, fg=TEXTE,
                 font=(FONT, 10, "bold"), anchor="w").pack(fill="x", padx=12, pady=(10, 0))
        ligne = tk.Frame(carte, bg=CARTE)
        ligne.pack(fill="x", padx=12, pady=(5, 0))
        tk.Label(ligne, text=o["ext"].lstrip(".").upper(), bg=ACCENT_CLAIR, fg=ACCENT,
                 font=(FONT, 8, "bold"), padx=7, pady=2).pack(side="left")
        tk.Label(ligne, text=formater_taille(o["taille"]), bg=CARTE, fg=SOUS_TEXTE,
                 font=(FONT, 9)).pack(side="left", padx=(8, 0))
        tk.Label(carte, text=f"Impact {IMPACTS[o['impact']]}  ·  {self._dest_texte(o['dest'])}",
                 bg=CARTE, fg=SOUS_TEXTE, font=(FONT, 9), anchor="w").pack(fill="x", padx=12, pady=(8, 0))
        if groupe:
            Bouton(carte, text="Voir le PDF final", style="doux",
                   command=lambda o=o: Visionneuse(self, o["sortie"], o["membres"])).pack(
                anchor="w", padx=12, pady=(10, 0))
        return carte

    def _lot(self):
        groupes_lot, seuls = {}, []
        for c in self.ordre:
            gid = self.groupe_de.get(c)
            if gid is None:
                seuls.append((c, self.dest[c], self.impact[c]))
            else:
                groupes_lot.setdefault(gid, []).append(c)
        return {
            "groupes": {gid: (m, self.groupes[gid]["dest"], self.groupes[gid]["impact"])
                        for gid, m in groupes_lot.items()},
            "seuls": seuls,
        }

    def valider(self):
        if self.en_cours or not self.ordre:
            return
        lot = self._lot()
        self.en_cours = True
        self.btn_valider.state(["disabled"])
        self.nav3.pack_forget()
        self.lbl_resultat.config(text="Compression en cours…")
        self.lbl_resultat.pack(anchor="w", pady=(14, 0))
        self.barre.pack(fill="x", pady=(10, 0))
        self.barre.start(12)
        threading.Thread(target=self._travail, args=(lot,), daemon=True).start()

    def _travail(self, lot):
        resultats, erreurs = [], []
        total = len(lot["groupes"]) + len(lot["seuls"])
        n = 0
        for gid, (membres, dest, impact) in lot["groupes"].items():
            n += 1
            self.after(0, self._maj_resultat, f"Regroupement {n}/{total}…")
            try:
                resultats.append(compresser_groupe(membres, impact, dest, nom=f"regroupement_{gid}"))
            except Exception as e:
                erreurs.append(f"Groupe {gid} : {e}")
        for chemin, dest, impact in lot["seuls"]:
            n += 1
            self.after(0, self._maj_resultat, f"Fichier {n}/{total} : {Path(chemin).name}")
            try:
                resultats.append(compresser(chemin, impact, dest))
            except Exception as e:
                erreurs.append(f"{Path(chemin).name} : {e}")
        self.after(0, self._fin_lot, resultats, erreurs)

    def _maj_resultat(self, texte):
        self.lbl_resultat.config(text=texte)

    def _fin_lot(self, resultats, erreurs):
        self.barre.stop()
        self.barre.pack_forget()
        self.en_cours = False
        if resultats:
            avant = sum(r["taille_avant"] for r in resultats)
            apres = sum(r["taille_apres"] for r in resultats)
            gain = (1 - apres / avant) * 100 if avant else 0
            self.dossier_sortie = str(Path(resultats[-1]["sortie"]).parent)
            self.lbl_resultat.config(
                text=f"✓ Terminé : {len(resultats)} fichier(s) créé(s), "
                     f"{formater_taille(avant)} → {formater_taille(apres)} ({gain:+.0f} %)")
            self.nav_fin.pack(fill="x", pady=(16, 0), side="bottom")
        else:
            self.lbl_resultat.config(text="Aucun fichier compressé.")
            self.nav3.pack(fill="x", pady=(16, 0), side="bottom")
            self.btn_valider.state(["!disabled"])
        if erreurs:
            messagebox.showerror("Erreurs", "\n".join(erreurs))

    def _annuler(self):
        if self.en_cours:
            return
        if messagebox.askyesno("Annuler", "Abandonner la compression et vider la liste ?"):
            self.vider()
            self.max_etape = 1
            self._aller(1)

    def _nouvelle(self):
        self.vider()
        self.max_etape = 1
        self._aller(1)

    def _ouvrir_dossier(self):
        if self.dossier_sortie and os.path.isdir(self.dossier_sortie):
            ouvrir_dossier(self.dossier_sortie)


if __name__ == "__main__":
    lancer_seul(Application, "Compresseur local", "980x760", (640, 520))
