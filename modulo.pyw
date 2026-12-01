"""Modulo : l'application commune. Un accueil pour choisir entre le Compresseur et le Convertisseur.

Les deux outils sont intégrés dans cette unique fenêtre : un sélecteur en haut de chaque outil permet
de passer de l'un à l'autre sans rien perdre. Le thème (Néon / Clair) se change à chaud.
Aucune connexion réseau n'est utilisée.
"""

import importlib.machinery
import importlib.util
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))

mod_conv = ui = vues = None
CHARGEMENT = "Chargement…"


def _charger(nom, fichier):
    loader = importlib.machinery.SourceFileLoader(nom, str(ICI / fichier))
    spec = importlib.util.spec_from_loader(nom, loader)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nom] = mod
    loader.exec_module(mod)
    return mod


def charger_modules():
    """(Re)charge les interfaces avec le thème courant : nouvelles couleurs, mêmes fichiers."""
    global mod_conv, ui, vues
    mod_conv = _charger("convertisseur_mod", "convertisseur.pyw")   # charge aussi app.pyw
    ui = mod_conv.ui
    vues = _charger("modulo_vues", "vues.py")


try:
    charger_modules()
except SystemExit:
    raise
except Exception as erreur:
    _r = tk.Tk()
    _r.withdraw()
    messagebox.showerror("Modulo", "Les fichiers de l'application doivent rester ensemble dans le "
                                   "même dossier (app.pyw, convertisseur.pyw, moteur.py, conversion.py, "
                                   "theme.py, rendu.py, vues.py).\n\n" + str(erreur))
    raise SystemExit(1)


class Modulo(ui.BASE):
    """Fenêtre unique : l'accueil et les deux outils sont des pages de cette fenêtre."""

    def __init__(self):
        super().__init__()
        self.title("Modulo")
        self.geometry("980x760")
        self.minsize(640, 540)
        self.configure(bg=ui.FOND)
        ico = ICI / "modulo.ico"
        if ico.exists():
            try:
                self.iconbitmap(str(ico))
            except tk.TclError:
                pass
        png = ICI / "logo.png"
        if png.exists():
            try:                     # icône nette dans la barre de titre / barre des tâches
                self._logo_fenetre = tk.PhotoImage(file=str(png))
                self.iconphoto(True, self._logo_fenetre)
            except tk.TclError:
                pass
        ui.Application._styles(self)
        self.pages = {}
        self.etats = {}
        self.courante = None
        self.bind("<F11>", lambda e: self.basculer_plein_ecran())
        self.bind("<Escape>", lambda e: self.attributes("-fullscreen", False))
        self.bind("<Control-m>", lambda e: self.aller("accueil"))
        self.bind("1", lambda e: self.aller("compresseur") if self.courante == "accueil" else None)
        self.bind("2", lambda e: self.aller("convertisseur") if self.courante == "accueil" else None)
        self.aller("accueil")
        ui.theme.habiller_barre(self)

    def basculer_plein_ecran(self):
        self.attributes("-fullscreen", not bool(self.attributes("-fullscreen")))

    def _creer(self, nom):
        if nom == "accueil":
            return vues.Accueil(self, self.aller)
        page = (ui.Application(self, navigation=self.aller) if nom == "compresseur"
                else mod_conv.Convertisseur(self, navigation=self.aller))
        etat = self.etats.pop(nom, None)
        if etat is not None:
            page.importer_etat(etat)
        return page

    def _occupe(self):
        return any(getattr(p, "en_cours", False) for p in self.pages.values())

    def _afficher(self, nom, page):
        """Met `page` à l'écran sans jamais montrer un état intermédiaire : elle est mise en place
        SOUS la page actuelle, mise en page et dessinée là, puis passée au-dessus d'un coup."""
        ancienne = self.pages.get(self.courante)
        page.place(x=0, y=0, relwidth=1, relheight=1)
        if ancienne is not None and ancienne is not page:
            page.lower()
        self.update()                      # mise en page et dessin pendant qu'elle est cachée
        page.tkraise()
        if ancienne is not None and ancienne is not page:
            ancienne.place_forget()
        self.courante = nom
        self.title("Modulo" if nom == "accueil" else
                   "Modulo · " + ("Compresseur" if nom == "compresseur" else "Convertisseur"))

    def aller(self, nom):
        if nom == self.courante:
            return
        actuelle = self.pages.get(self.courante)
        if actuelle is not None and getattr(actuelle, "en_cours", False):
            messagebox.showinfo("Modulo", "Une opération est en cours : attendez la fin "
                                          "avant de changer d'outil.")
            return
        if nom not in self.pages:          # chaque outil n'est construit qu'à sa première ouverture
            attente = tk.Label(self, text=CHARGEMENT, bg=ui.FOND, fg=ui.SOUS_TEXTE,
                               font=(ui.FONT, 12))
            attente.place(x=0, y=0, relwidth=1, relheight=1)
            attente.tkraise()
            self.update_idletasks()
            try:
                self.pages[nom] = self._creer(nom)
                self._afficher(nom, self.pages[nom])
            finally:
                attente.destroy()
        else:
            self._afficher(nom, self.pages[nom])

    def changer_theme(self):
        """Bascule Néon / Clair à chaud. La nouvelle interface est construite et dessinée sous
        l'ancienne, puis la remplace d'un seul coup : aucun rechargement visible. Le travail en
        cours est conservé."""
        if self._occupe():
            messagebox.showinfo("Modulo", "Une opération est en cours : attendez la fin.")
            return
        etats = dict(self.etats)        # outils pas encore rouverts depuis le dernier changement
        etats.update({n: p.exporter_etat() for n, p in self.pages.items() if hasattr(p, "exporter_etat")})
        courante = self.courante or "accueil"
        anciennes = list(self.pages.values())
        self.configure(cursor="watch")
        try:
            ui.theme.basculer_theme()
            charger_modules()
            ui.Application._styles(self)
            self.etats = etats
            self.pages = {}
            nouvelle = self._creer(courante)
            self.pages[courante] = nouvelle
            nouvelle.place(x=0, y=0, relwidth=1, relheight=1)
            nouvelle.lower()
            self.configure(bg=ui.FOND)
            self.update()
            nouvelle.tkraise()
            ui.theme.habiller_barre(self)
            self.courante = courante
            for page in anciennes:
                page.destroy()
        finally:
            self.configure(cursor="")


if __name__ == "__main__":
    Modulo().mainloop()
