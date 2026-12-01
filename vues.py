"""Vues propres à Modulo (accueil et cartes). Rechargé à chaud lors d'un changement de thème."""

import sys
import tkinter as tk
from tkinter import ttk

ui = sys.modules["ui_compresseur"]
rendu = ui.rendu
theme = ui.theme

P, GLOW, melange, RENDU = ui.P, ui.GLOW, ui.melange, ui.RENDU
FOND, CARTE, ACCENT, ACCENT_SURVOL = ui.FOND, ui.CARTE, ui.ACCENT, ui.ACCENT_SURVOL
ACCENT_SELECTION, TEXTE, SOUS_TEXTE, BORDURE = ui.ACCENT_SELECTION, ui.TEXTE, ui.SOUS_TEXTE, ui.BORDURE
FONT, Bouton, _rr, CYAN = ui.FONT, ui.Bouton, ui._rr, ui.CYAN
TURQUOISE, TURQUOISE_CLAIR, TURQUOISE_SURVOL = P["TURQ"], P["TURQ_CLAIR"], P["TURQ_SURVOL"]
SUR_FOND_BOUTON = FOND if GLOW else "white"


class CarteOutil(tk.Canvas):
    """Grande carte cliquable : verticale si la place le permet, horizontale sinon."""

    def __init__(self, master, titre, texte, puces, icone, couleur, clair, survol, commande):
        super().__init__(master, bg=FOND, highlightthickness=0, cursor="hand2")
        self.titre, self.texte, self.puces = titre, texte, puces
        self.icone, self.couleur, self.clair, self.couleur_survol = icone, couleur, clair, survol
        self.commande = commande
        self._hover = False
        self._job = None
        self.bind("<Configure>", lambda e: self._planifier())
        self.bind("<Enter>", lambda e: self._survol(True))
        self.bind("<Leave>", lambda e: self._survol(False))
        self.bind("<ButtonRelease-1>", self._clic)

    def _planifier(self):
        """Dessin léger immédiat, puis version nette quand la taille ne bouge plus."""
        taille = (self.winfo_width(), self.winfo_height())
        if taille == getattr(self, "_taille", None):
            return
        self._taille = taille
        self._dessiner(rapide=True)
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
        self._job = self.after(150, self._dessiner)

    def _survol(self, v):
        self._hover = v
        self._dessiner()

    def _clic(self, e):
        if 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height():
            self.commande()

    # ---- dessin ---------------------------------------------------------------
    def _dessiner(self, rapide=False):
        if not rapide:
            self._job = None
        w, h = self.winfo_width(), self.winfo_height()
        if w < 60 or h < 60:
            return
        self.delete("all")
        vertical = h >= 270
        fond = P["CARTE_SURVOL"] if self._hover else CARTE
        bord = self.couleur if self._hover else BORDURE
        second = CYAN if self.icone == "compresser" else ACCENT
        if RENDU and not rapide:
            force = (.75 if self._hover else .22) if GLOW else 0.0
            cle = ("carte", w, h, fond, bord, self.couleur, force, GLOW)
            img = ui.image_cache(cle, lambda: rendu.carte(
                w, h, 14, 28, fond, bord, FOND, self.couleur, force, 2, (self.couleur, second)))
            self._fond_img = img
            self.create_image(0, 0, anchor="nw", image=img)
        else:
            self.create_polygon(_rr(11, 11, w - 11, h - 11, 28), smooth=True, fill=fond,
                                outline=bord, width=2)
        bouton = self.couleur_survol if self._hover else self.couleur
        nom_icone = "compresser" if self.icone == "compresser" else "convertir"
        if vertical:
            self._pose_icone(w / 2, 86, 40, nom_icone)
            self.create_text(w / 2, 154, text=self.titre, font=(FONT, 19, "bold"), fill=TEXTE)
            self.create_text(w / 2, 184, text=self.texte, font=(FONT, 10), fill=SOUS_TEXTE,
                             width=max(w - 100, 120), justify="center", anchor="n")
            self.create_text(w / 2, h - 86, text=self.puces, font=(FONT, 9, "bold"), fill=self.couleur)
            self._pose_bouton(w / 2, h - 46, 160, 40, bouton)
        else:
            self._pose_icone(72, h / 2, 31, nom_icone)
            x = 128
            y0 = max(24, (h - 96) / 2)
            self.create_text(x, y0, text=self.titre, font=(FONT, 15, "bold"), fill=TEXTE, anchor="nw")
            self.create_text(x, y0 + 30, text=self.texte, font=(FONT, 10), fill=SOUS_TEXTE,
                             width=max(w - x - 170, 120), anchor="nw")
            self.create_text(x, y0 + 78, text=self.puces, font=(FONT, 9, "bold"), fill=self.couleur,
                             anchor="nw")
            self._pose_bouton(w - 100, h / 2, 120, 36, bouton)

    def _pose_icone(self, cx, cy, r, nom):
        m = 12
        d = int(2 * r)
        force = (.8 if self._hover else .45) if GLOW else 0.0
        clair, coul = self.clair, self.couleur
        if RENDU:
            cle = ("icone-carte", d, m, clair, coul, force, nom)
            img = ui.image_cache(cle, lambda: rendu.disque(
                d, m, clair, clair, CARTE if not self._hover else P["CARTE_SURVOL"], coul, force,
                ((nom, d / 2 + m, d / 2 + m, r * .46, coul, 3.4),)))
            self._ico = img
            self.create_image(cx - r - m, cy - r - m, anchor="nw", image=img)
        else:
            self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=clair, outline="")
            ui.dessiner_icone(self, nom, cx, cy, r * .46, coul, 4)

    def _pose_bouton(self, cx, cy, bw, bh, couleur):
        m = 5
        W, H = bw + 2 * m, bh + 2 * m
        fond_carte = P["CARTE_SURVOL"] if self._hover else CARTE
        if RENDU:
            force = (.7 if self._hover else .4) if GLOW else 0.0
            cle = ("btn-carte", W, H, couleur, fond_carte, force, self.couleur)
            img = ui.image_cache(cle, lambda: rendu.pilule(
                W, H, m, couleur, melange(couleur, "#ffffff", .25), fond_carte, self.couleur, force,
                True, 0.0, (("fleche_d", W / 2 + 30, H / 2, 6, SUR_FOND_BOUTON, 2.2),)))
            self._bouton_img = img
            self.create_image(cx - W / 2, cy - H / 2, anchor="nw", image=img)
        else:
            self.create_polygon(_rr(cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2, bh / 2),
                                smooth=True, fill=couleur, outline=couleur)
            ui.dessiner_icone(self, "fleche_d", cx + 30, cy, 6, SUR_FOND_BOUTON, 2)
        self.create_text(cx - 10, cy, text="Ouvrir", font=(FONT, 10, "bold"), fill=SUR_FOND_BOUTON)


class Accueil(tk.Frame):
    """Page d'accueil : le choix de l'outil."""

    def __init__(self, master, aller):
        super().__init__(master, bg=FOND)
        self.aller = aller
        racine = tk.Frame(self, bg=FOND)
        racine.pack(fill="both", expand=True, padx=30, pady=20)
        entete = tk.Frame(racine, bg=FOND)
        entete.pack(fill="x")
        logo = ui.logo_image(52)
        if logo is not None:
            ico = tk.Label(entete, image=logo, bg=FOND)
            ico.image = logo
            ico.pack(side="left", padx=(0, 14))
        ui.TitreNeon(entete, "Modulo", 28).pack(side="left")
        tk.Label(entete, text="●  100 % local", bg=P["BADGE_BG"], fg=P["BADGE_FG"],
                 font=(FONT, 9, "bold"), padx=12, pady=5).pack(side="right", pady=10)
        Bouton(entete, text="Plein écran (F11)", style="doux",
               command=master.basculer_plein_ecran).pack(side="right", padx=(0, 14))
        suivant = "Clair" if theme.nom_theme() == "neon" else "Néon"
        Bouton(entete, text=f"Thème {suivant}", style="doux", command=master.changer_theme,
               icone="bolt").pack(side="right", padx=(0, 14))
        ttk.Label(racine, text="Que souhaitez-vous faire ? Choisissez un outil.",
                  style="Sous.TLabel").pack(anchor="w", pady=(0, 14))
        tk.Label(racine, text="Vos fichiers ne quittent jamais cet ordinateur.",
                 bg=FOND, fg=SOUS_TEXTE, font=(FONT, 9)).pack(side="bottom", pady=(14, 0))

        self.zone = tk.Frame(racine, bg=FOND)
        self.zone.pack(fill="both", expand=True)
        self.cartes = [
            CarteOutil(self.zone, "Compresseur",
                       "Réduisez le poids de vos photos, vidéos, PDF et fichiers audio. "
                       "Regroupez des images et des PDF en un seul PDF, avec l'impact et la "
                       "destination de votre choix pour chaque fichier.",
                       "PHOTOS  ·  VIDÉOS  ·  PDF  ·  AUDIO", "compresser",
                       ACCENT, ACCENT_SELECTION, ACCENT_SURVOL,
                       lambda: aller("compresseur")),
            CarteOutil(self.zone, "Convertisseur",
                       "Changez le format d'un fichier en trois gestes : le fichier, son "
                       "nouveau format, la destination.",
                       "IMAGE  ·  PDF  ·  VIDÉO  ·  AUDIO", "convertir",
                       TURQUOISE, TURQUOISE_CLAIR, TURQUOISE_SURVOL,
                       lambda: aller("convertisseur")),
        ]
        self.zone.bind("<Configure>", lambda e: self._placer())

    def _placer(self):
        w = self.zone.winfo_width()
        if w < 20:
            return
        if w >= 820:   # côte à côte
            self.cartes[0].place(relx=0, rely=0, relwidth=.49, relheight=1)
            self.cartes[1].place(relx=.51, rely=0, relwidth=.49, relheight=1)
        else:          # l'une sous l'autre
            self.cartes[0].place(relx=0, rely=0, relwidth=1, relheight=.485)
            self.cartes[1].place(relx=0, rely=.515, relwidth=1, relheight=.485)
