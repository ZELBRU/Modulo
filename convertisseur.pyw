"""Convertisseur local : un fichier, un format, une destination, c'est fait.

Même interface que le Compresseur. Aucune connexion réseau : tout est converti sur cet ordinateur.
"""

import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))

import conversion as conv  # noqa: E402
from moteur import formater_taille  # noqa: E402


def _charger_interface():
    """Réutilise les composants graphiques du Compresseur (même style, zéro doublon)."""
    chemin = ICI / "app.pyw"
    loader = importlib.machinery.SourceFileLoader("ui_compresseur", str(chemin))
    spec = importlib.util.spec_from_loader("ui_compresseur", loader)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["ui_compresseur"] = mod
    loader.exec_module(mod)
    return mod


try:
    ui = _charger_interface()
except Exception as erreur:  # app.pyw absent ou illisible
    _r = tk.Tk()
    _r.withdraw()
    messagebox.showerror("Convertisseur", "Le fichier app.pyw doit rester dans le même dossier.\n\n" + str(erreur))
    raise SystemExit(1)

Bouton, Page = ui.Bouton, ui.Page
FOND, CARTE, ACCENT, ACCENT_CLAIR = ui.FOND, ui.CARTE, ui.ACCENT, ui.ACCENT_CLAIR
TEXTE, SOUS_TEXTE, BORDURE, PASTILLE = ui.TEXTE, ui.SOUS_TEXTE, ui.BORDURE, ui.PASTILLE
VERT, VIGN, FONT = ui.VERT, ui.VIGN, ui.FONT
DND_DISPO = ui.DND_DISPO
ROUGE, SUR_ACCENT, P, CYAN, ROSE = ui.ROUGE, ui.SUR_ACCENT, ui.P, ui.CYAN, ui.ROSE

TYPES_OUVERTURE = [
    ("Fichiers convertibles", " ".join(f"*{e}" for e in sorted(conv.TOUTES_EXT))),
    ("Tous les fichiers", "*.*"),
]
ICONES = {"Vidéo": "▶", "Audio": "♪"}


class Pastilles(tk.Frame):
    """Rangée de pastilles qui passe à la ligne selon la largeur disponible."""

    def __init__(self, master, options, choisi, commande, bg):
        super().__init__(master, bg=bg, height=32)
        self.commande = commande
        self.lbls = {}
        for o in options:
            lbl = ui.Chip(self, text=o, bg=PASTILLE, fg=ACCENT, padx=12, pady=4)
            lbl.bind("<Button-1>", lambda e, o=o: self.commande(o))
            self.lbls[o] = lbl
        self.bind("<Configure>", self._placer)
        self.maj(choisi)

    def maj(self, choisi):
        for o, lbl in self.lbls.items():
            if o == choisi:
                lbl.config(bg=ACCENT, fg=SUR_ACCENT)
            else:
                lbl.config(bg=PASTILLE, fg=ACCENT)

    def _placer(self, _e=None):
        largeur = max(self.winfo_width(), 120)
        x = y = 0
        haut = 0
        for lbl in self.lbls.values():
            w, haut = lbl.winfo_reqwidth(), lbl.winfo_reqheight()
            if x and x + w > largeur:
                x, y = 0, y + haut + 2
            lbl.place(x=x, y=y)
            x += w + 2
        h = y + haut
        if h and int(self.cget("height")) != h:
            self.configure(height=h)


class Convertisseur(tk.Frame):
    # composants du Compresseur réutilisés tels quels
    _styles = ui.Application._styles
    _molette = ui.Application._molette
    _touchpad = ui.Application._touchpad
    _defiler_px = ui.Application._defiler_px
    basculer_plein_ecran = ui.Application.basculer_plein_ecran
    _dessiner_zone = ui.Application._dessiner_zone
    _dessiner_zone_net = ui.Application._dessiner_zone_net
    _dessiner_zone_canvas = ui.Application._dessiner_zone_canvas
    _survol_zone = ui.Application._survol_zone
    _init_apercus = ui.Application._init_apercus
    _worker = ui.Application._worker
    _poll_apercus = ui.Application._poll_apercus
    _appliquer = ui.Application._appliquer
    _apercu_dans = ui.Application._apercu_dans
    _lancer_job = ui.Application._lancer_job
    _pdf_sans_rendu = ui.Application._pdf_sans_rendu
    _afficher_bandeau_pdf = ui.Application._afficher_bandeau_pdf
    _fermer_bandeau = ui.Application._fermer_bandeau
    _lancer_install = ui.Application._lancer_install
    _installer_pymupdf = ui.Application._installer_pymupdf
    _fin_install = ui.Application._fin_install
    _lier = ui.Application._lier

    def __init__(self, master, navigation=None):
        super().__init__(master, bg=FOND)
        self.navigation = navigation     # fourni par Modulo : aller(nom)

        self.fichiers = []
        self.dossier = None          # None = à côté de l'original
        self.en_cours = False
        self.fini = False
        self.sorties = []
        self.etape = 1
        self._acc = 0.0
        self._tous = []

        self._init_apercus()
        self._styles()
        self._construire()
        self._raccourcis()
        self._rafraichir()

    # --- construction -------------------------------------------------------
    def _construire(self):
        racine = tk.Frame(self, bg=FOND)
        racine.pack(fill="both", expand=True, padx=30, pady=20)

        entete = tk.Frame(racine, bg=FOND)
        entete.pack(fill="x")
        ui.TitreNeon(entete, "Convertisseur").pack(side="left")
        tk.Label(entete, text="●  100 % local", bg=P["BADGE_BG"], fg=P["BADGE_FG"],
                 font=(FONT, 9, "bold"), padx=12, pady=5).pack(side="right", pady=10)
        Bouton(entete, text="Plein écran (F11)", style="doux",
               command=self.basculer_plein_ecran).pack(side="right", padx=(0, 14))
        if self.navigation is not None:
            ui.barre_modulo(racine, "convertisseur", self.navigation).pack(anchor="w", pady=(2, 0))
        ttk.Label(racine, text="Déposez un fichier, choisissez son nouveau format, c'est fait.",
                  style="Sous.TLabel").pack(anchor="w", pady=(0, 10))

        # Barre du bas (fixe)
        bas = tk.Frame(racine, bg=FOND)
        bas.pack(fill="x", pady=(12, 0), side="bottom")
        self.lbl_info = tk.Label(bas, text="", bg=FOND, fg=SOUS_TEXTE, font=(FONT, 10),
                                 anchor="w", justify="left", wraplength=700)
        self.lbl_info.pack(fill="x", pady=(0, 6))
        self.barre = ttk.Progressbar(bas, mode="determinate")
        self.rang_action = tk.Frame(bas, bg=FOND)
        self.rang_action.pack(fill="x")
        self.btn_vider = Bouton(self.rang_action, text="Tout vider", style="doux", command=self.vider)
        self.btn_vider.pack(side="left")
        self.btn_conv = Bouton(self.rang_action, text="Convertir", style="principal",
                               command=self.convertir)
        self.btn_conv.pack(side="right")
        self.nav_fin = tk.Frame(bas, bg=FOND)
        Bouton(self.nav_fin, text="Ouvrir le dossier du résultat", style="doux",
               command=self._ouvrir_dossier).pack(side="left")
        Bouton(self.nav_fin, text="Nouvelle conversion", style="principal",
               command=self.vider).pack(side="right")

        # Partie défilante
        page = Page(racine)
        page.pack(fill="both", expand=True)
        self.page = page
        self.pages = {1: page}
        corps = page.corps

        ttk.Label(corps, text="1  ·  Votre fichier", style="Etape.TLabel").pack(anchor="w", pady=(0, 10))
        self.zone = tk.Canvas(corps, height=220, bg=FOND, highlightthickness=0, cursor="hand2")
        self.zone.pack(fill="both", expand=True)
        self._zone_hover = False
        self._zone_size = (1, 1)
        self.zone.bind("<Configure>", self._dessiner_zone)
        self.zone.bind("<Enter>", lambda e: self._survol_zone(True))
        self.zone.bind("<Leave>", lambda e: self._survol_zone(False))
        self.zone.bind("<Button-1>", lambda e: self.choisir())
        if DND_DISPO:
            self.zone.drop_target_register(ui.DND_FILES)
            self.zone.dnd_bind("<<Drop>>", self._depot)

        self.partie2 = tk.Frame(corps, bg=FOND)
        ttk.Label(self.partie2, text="2  ·  Nouveau format", style="Etape.TLabel").pack(
            anchor="w", pady=(22, 10))
        self.zone_tous = tk.Frame(self.partie2, bg=FOND)
        self.zone_tous.pack(fill="x")
        self.liste = tk.Frame(self.partie2, bg=FOND)
        self.liste.pack(fill="x")

        ttk.Label(self.partie2, text="3  ·  Destination", style="Etape.TLabel").pack(
            anchor="w", pady=(22, 10))
        carte = tk.Frame(self.partie2, bg=CARTE, highlightthickness=1, highlightbackground=BORDURE)
        carte.pack(fill="x", pady=(0, 6))
        interieur = tk.Frame(carte, bg=CARTE)
        interieur.pack(fill="x", padx=16, pady=14)
        self.seg_dest = Pastilles(interieur, ["Même dossier que l'original", "Un autre dossier…"],
                                  "Même dossier que l'original", self._choisir_destination, CARTE)
        self.seg_dest.pack(fill="x")
        self.lbl_dest = tk.Label(interieur, text="", bg=CARTE, fg=SOUS_TEXTE, font=(FONT, 9),
                                 anchor="w", justify="left", wraplength=700)
        self.lbl_dest.pack(fill="x", pady=(8, 0))

    def _raccourcis(self):
        self._lier("<MouseWheel>", self._molette, partout=True)
        self._lier("<Button-4>", self._molette, partout=True)
        self._lier("<Button-5>", self._molette, partout=True)
        try:
            self._lier("<TouchpadScroll>", self._touchpad, partout=True)
        except tk.TclError:
            pass
        self._lier("<Down>", lambda e: self.page.defiler(60))
        self._lier("<Up>", lambda e: self.page.defiler(-60))
        self._lier("<Next>", lambda e: self.page.defiler(420))
        self._lier("<Prior>", lambda e: self.page.defiler(-420))
        self._lier("<Home>", lambda e: self.page.canvas.yview_moveto(0))
        self._lier("<End>", lambda e: self.page.canvas.yview_moveto(1))
        self._lier("<Control-o>", lambda e: self.choisir())

    # --- ajout de fichiers --------------------------------------------------
    def choisir(self):
        if self.en_cours:
            return
        chemins = filedialog.askopenfilenames(title="Choisir des fichiers", filetypes=TYPES_OUVERTURE)
        if chemins:
            self._ajouter(chemins)

    def _depot(self, event):
        if not self.en_cours:
            self._ajouter(self.tk.splitlist(event.data))

    def _ajouter(self, chemins):
        if self.fini:
            self._reprendre()
        ignores = []
        connus = {f["chemin"] for f in self.fichiers}
        for c in chemins:
            chemin = str(Path(c))
            if chemin in connus or not Path(chemin).is_file():
                continue
            t = conv.type_de(chemin)
            if t is None:
                ignores.append(Path(chemin).name)
                continue
            self.fichiers.append({"chemin": chemin, "type": t, "fmt": None, "etat": None,
                                  "pastilles": None, "statut": None})
            connus.add(chemin)
        self._rafraichir()
        if ignores:
            messagebox.showinfo("Fichiers ignorés", "Type non géré :\n" + "\n".join(ignores))

    def _retirer(self, f):
        if self.en_cours:
            return
        if f in self.fichiers:
            self.fichiers.remove(f)
        self._rafraichir()

    def vider(self):
        if self.en_cours:
            return
        self.fichiers.clear()
        self.sorties = []
        self._reprendre()
        self._rafraichir()

    def _reprendre(self):
        """Revient à l'état « prêt à convertir » après un résultat."""
        self.fini = False
        for f in self.fichiers:
            f["etat"] = None
        self.nav_fin.pack_forget()
        self.rang_action.pack(fill="x")

    # --- affichage ----------------------------------------------------------
    def _rafraichir(self):
        if self.fichiers:
            self.zone.configure(height=100)
            self.zone.pack_configure(expand=False, fill="x")
            self.partie2.pack(fill="x", after=self.zone)
        else:
            self.partie2.pack_forget()
            self.zone.configure(height=220)
            self.zone.pack_configure(expand=True, fill="both")
        for w in self.liste.winfo_children():
            w.destroy()
        for f in self.fichiers:
            self._carte(f)
        self._construire_tous()
        self._maj_dest()
        self._maj_bouton()
        self.update_idletasks()
        self.page.maj()

    def _carte(self, f):
        chemin, t = f["chemin"], f["type"]
        carte = tk.Frame(self.liste, bg=CARTE, highlightthickness=1, highlightbackground=BORDURE)
        carte.pack(fill="x", pady=5)
        tk.Frame(carte, bg=ACCENT, width=6).pack(side="left", fill="y")

        vign = tk.Frame(carte, bg=VIGN, width=84, height=84)
        vign.pack(side="left", padx=(12, 0), pady=12)
        vign.pack_propagate(False)
        img = tk.Label(vign, text="…", bg=VIGN, fg=ACCENT, font=(FONT, 16, "bold"))
        img.place(relx=.5, rely=.5, anchor="center")
        if t in ("Image", "PDF"):
            self._apercu_dans(img, chemin, 0, (80, 80), "PDF" if t == "PDF" else "IMAGE")
        else:
            img.config(text=ICONES[t])

        droite = tk.Frame(carte, bg=CARTE)
        droite.pack(side="right", fill="y", padx=12, pady=10)
        tk.Button(droite, text="✕", bg=CARTE, fg=SOUS_TEXTE, relief="flat", bd=0,
                  activebackground=ACCENT_CLAIR, cursor="hand2", font=(FONT, 11),
                  command=lambda f=f: self._retirer(f)).pack(anchor="ne")
        f["statut"] = tk.Label(droite, text="", bg=CARTE, fg=SOUS_TEXTE, font=(FONT, 9, "bold"),
                               wraplength=200, justify="right")
        f["statut"].pack(side="bottom", anchor="se")

        milieu = tk.Frame(carte, bg=CARTE)
        milieu.pack(side="left", fill="x", expand=True, padx=14, pady=12)
        nom = Path(chemin).name
        tk.Label(milieu, text=nom if len(nom) <= 46 else nom[:43] + "…", bg=CARTE, fg=TEXTE,
                 font=(FONT, 11, "bold"), anchor="w").pack(fill="x")
        infos = tk.Frame(milieu, bg=CARTE)
        infos.pack(fill="x", pady=(4, 8))
        coul = {"Image": CYAN, "PDF": ROSE, "Vidéo": ACCENT, "Audio": VERT}[t]
        tk.Label(infos, text=Path(chemin).suffix.lstrip(".").upper() or "?", bg=ACCENT_CLAIR, fg=coul,
                 font=(FONT, 8, "bold"), padx=8, pady=2).pack(side="left")
        tk.Label(infos, text=f"{t}  ·  {formater_taille(Path(chemin).stat().st_size)}",
                 bg=CARTE, fg=SOUS_TEXTE, font=(FONT, 9)).pack(side="left", padx=(8, 0))
        tk.Label(milieu, text="Convertir en", bg=CARTE, fg=SOUS_TEXTE, font=(FONT, 9),
                 anchor="w").pack(fill="x", pady=(0, 4))
        f["pastilles"] = Pastilles(milieu, conv.formats_pour(chemin), f["fmt"],
                                   lambda o, f=f: self._choisir_format(f, o), CARTE)
        f["pastilles"].pack(fill="x")
        self._maj_statut(f)

    def _construire_tous(self):
        for w in self.zone_tous.winfo_children():
            w.destroy()
        self._tous = []
        for t in ("Image", "PDF", "Vidéo", "Audio"):
            groupe = [f for f in self.fichiers if f["type"] == t]
            if len(groupe) < 2:
                continue
            communs = [x for x in conv.FORMATS[t]
                       if all(x in conv.formats_pour(f["chemin"]) for f in groupe)]
            if not communs:
                continue
            ligne = tk.Frame(self.zone_tous, bg=ACCENT_CLAIR, highlightthickness=1,
                             highlightbackground=BORDURE)
            ligne.pack(fill="x", pady=(0, 6))
            tk.Label(ligne, text=f"Tous les fichiers « {t} » ({len(groupe)}) en :", bg=ACCENT_CLAIR,
                     fg=ACCENT, font=(FONT, 10, "bold"), anchor="w").pack(fill="x", padx=14, pady=(10, 4))
            p = Pastilles(ligne, communs, None, lambda o, t=t: self._tout_en(t, o), ACCENT_CLAIR)
            p.pack(fill="x", padx=14, pady=(0, 10))
            self._tous.append((t, p))
        self._maj_pastilles()

    def _maj_pastilles(self):
        for f in self.fichiers:
            if f["pastilles"] is not None:
                f["pastilles"].maj(f["fmt"])
        for t, p in self._tous:
            fmts = {f["fmt"] for f in self.fichiers if f["type"] == t}
            p.maj(next(iter(fmts)) if len(fmts) == 1 else None)

    def _maj_statut(self, f):
        etat, msg = f["etat"] or (None, "")
        textes = {None: ("", SOUS_TEXTE), "attente": ("En attente", SOUS_TEXTE),
                  "cours": ("⏳  Conversion…", ACCENT), "ok": ("✓  Terminé", VERT),
                  "err": ("✕  " + msg, ROUGE)}
        texte, couleur = textes[etat]
        try:
            f["statut"].config(text=texte, fg=couleur)
        except (tk.TclError, AttributeError):
            pass

    def _maj_bouton(self):
        manque = sum(1 for f in self.fichiers if not f["fmt"])
        pret = bool(self.fichiers) and manque == 0 and not self.en_cours
        self.btn_conv.state(["!disabled"] if pret else ["disabled"])
        self.btn_vider.state(["disabled"] if self.en_cours else ["!disabled"])
        if self.fini or self.en_cours:
            return
        if not self.fichiers:
            self.lbl_info.config(text="", fg=SOUS_TEXTE)
        elif manque:
            self.lbl_info.config(text=f"Choisissez un format pour chaque fichier ({manque} restant(s)).",
                                 fg=SOUS_TEXTE)
        else:
            self.lbl_info.config(text=f"Prêt : {len(self.fichiers)} fichier(s) à convertir.", fg=VERT)

    # --- choix --------------------------------------------------------------
    def _choisir_format(self, f, fmt):
        if self.en_cours:
            return
        if self.fini:
            self._reprendre()
            for g in self.fichiers:
                self._maj_statut(g)
        f["fmt"] = fmt
        self._maj_pastilles()
        self._maj_bouton()

    def _tout_en(self, t, fmt):
        if self.en_cours:
            return
        if self.fini:
            self._reprendre()
            for g in self.fichiers:
                self._maj_statut(g)
        for f in self.fichiers:
            if f["type"] == t and fmt in conv.formats_pour(f["chemin"]):
                f["fmt"] = fmt
        self._maj_pastilles()
        self._maj_bouton()

    def _choisir_destination(self, option):
        if self.en_cours:
            return
        if option.startswith("Un autre"):
            dossier = filedialog.askdirectory(title="Dossier de destination", mustexist=False)
            if not dossier:
                return
            self.dossier = dossier
        else:
            self.dossier = None
        self._maj_dest()

    def _maj_dest(self):
        if self.dossier:
            self.seg_dest.maj("Un autre dossier…")
            self.lbl_dest.config(text=f"Les fichiers seront enregistrés dans : {self.dossier}")
        else:
            self.seg_dest.maj("Même dossier que l'original")
            self.lbl_dest.config(text="Chaque fichier est enregistré à côté de l'original. "
                                      "Rien n'est jamais remplacé.")

    # --- conversion ---------------------------------------------------------
    def convertir(self):
        if self.en_cours or not self.fichiers or any(not f["fmt"] for f in self.fichiers):
            return
        self.en_cours = True
        self.sorties = []
        for f in self.fichiers:
            f["etat"] = ("attente", "")
            self._maj_statut(f)
        self.lbl_info.config(text="Conversion en cours…", fg=ACCENT)
        self._maj_bouton()
        if len(self.fichiers) == 1:
            self.barre.configure(mode="indeterminate")
            self.barre.pack(fill="x", pady=(0, 8), before=self.rang_action)
            self.barre.start(12)
        else:
            self.barre.configure(mode="determinate", maximum=len(self.fichiers), value=0)
            self.barre.pack(fill="x", pady=(0, 8), before=self.rang_action)
        lot = [(f, f["chemin"], f["fmt"]) for f in self.fichiers]
        threading.Thread(target=self._travail, args=(lot, self.dossier), daemon=True).start()

    def _travail(self, lot, dossier):
        erreurs, sorties = [], []
        for i, (f, chemin, fmt) in enumerate(lot, 1):
            self.after(0, self._poser_etat, f, ("cours", ""))
            try:
                sorties += conv.convertir(chemin, fmt, dossier)
                self.after(0, self._poser_etat, f, ("ok", ""))
            except Exception as e:
                msg = str(e) or e.__class__.__name__
                erreurs.append((Path(chemin).name, msg))
                self.after(0, self._poser_etat, f, ("err", msg[:90]))
            self.after(0, self._avancer, i)
        self.after(0, self._fin, erreurs, sorties)

    def _poser_etat(self, f, etat):
        f["etat"] = etat
        self._maj_statut(f)

    def _avancer(self, i):
        if str(self.barre.cget("mode")) == "determinate":
            self.barre.configure(value=i)

    def _fin(self, erreurs, sorties):
        self.en_cours = False
        self.fini = True
        self.sorties = sorties
        self.barre.stop()
        self.barre.pack_forget()
        ok = len(self.fichiers) - len(erreurs)
        self.rang_action.pack_forget()
        if sorties:
            self.nav_fin.pack(fill="x")
        else:
            self.rang_action.pack(fill="x")
            self.fini = False
        self._maj_bouton()
        if erreurs:
            self.lbl_info.config(text=f"{ok} fichier(s) converti(s), {len(erreurs)} échec(s).", fg=ROUGE)
        else:
            self.lbl_info.config(text=f"✓  {ok} fichier(s) converti(s) avec succès.", fg=VERT)
        if erreurs:
            messagebox.showwarning("Conversion", "\n\n".join(f"{n}\n{m}" for n, m in erreurs[:5]))
            if any("pypdfium2" in m or "PyMuPDF" in m for _, m in erreurs):
                self._install_proposee = False
                self._pdf_sans_rendu()

    # --- état transférable (changement de thème sans perdre son travail) -----
    def _avant_bandeau(self):
        return self.page

    def _actualiser_apercus(self):
        self._rafraichir()

    def exporter_etat(self):
        return {"fichiers": [(f["chemin"], f["fmt"]) for f in self.fichiers], "dossier": self.dossier}

    def importer_etat(self, d):
        self.dossier = d["dossier"]
        self._ajouter([c for c, _ in d["fichiers"] if Path(c).is_file()])
        choisis = dict(d["fichiers"])
        for f in self.fichiers:
            fmt = choisis.get(f["chemin"])
            f["fmt"] = fmt if fmt in conv.formats_pour(f["chemin"]) else None
        self._maj_pastilles()
        self._maj_dest()
        self._maj_bouton()

    # --- résultat -------------------------------------------------------------
    def _ouvrir_dossier(self):
        if not self.sorties:
            return
        cible = str(Path(self.sorties[0]).parent)
        try:
            if os.name == "nt":
                os.startfile(cible)
            elif sys.platform == "darwin":
                subprocess.run(["open", cible])
            else:
                subprocess.run(["xdg-open", cible])
        except Exception:
            messagebox.showinfo("Dossier", cible)


if __name__ == "__main__":
    ui.lancer_seul(Convertisseur, "Convertisseur local", "940x740", (640, 520),
                   ICI / "convertisseur.ico")
