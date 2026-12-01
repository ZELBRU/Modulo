"""Moteur de compression locale.

Aucun appel réseau : tout se fait sur cet ordinateur, avec des outils installés
localement (ffmpeg, Ghostscript si présent) ou des bibliothèques Python (Pillow, pypdf).
"""

import io
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageOps

NIVEAUX = ("Léger", "Équilibré", "Fort")

EXT_IMAGE = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
EXT_VIDEO = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
EXT_AUDIO = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".opus", ".aac"}
EXT_PDF = {".pdf"}

# Réglages par niveau : index 0 = Léger, 1 = Équilibré, 2 = Fort
QUALITE_JPEG = (88, 80, 65)
COTE_MAX_PX = (3000, 2400, 1600)
CRF_VIDEO = (23, 28, 32)
DEBIT_AUDIO = ("192k", "128k", "96k")
REGLAGE_GS = ("/printer", "/ebook", "/screen")
COTE_MAX_PDF_IMAGE = (2400, 1600, 1000)


def _creer_no_window():
    """Empêche l'ouverture d'une fenêtre console sous Windows."""
    return subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def _dossiers_outils():
    """Dossiers où chercher les outils embarqués (ffmpeg…) : à côté du programme, sous bin/."""
    bases = []
    if getattr(sys, "frozen", False):
        bases += [getattr(sys, "_MEIPASS", None), os.path.dirname(sys.executable)]
        if sys.platform == "darwin":   # …/Modulo.app/Contents/MacOS/Modulo → …/Resources
            bases.append(os.path.join(os.path.dirname(sys.executable), "..", "Resources"))
    bases.append(os.path.dirname(os.path.abspath(__file__)))
    sorties = []
    for b in bases:
        if b:
            sorties += [os.path.join(b, "bin"), b]
    return sorties


def _trouver_outil(*noms):
    for nom in noms:                    # d'abord les outils livrés avec l'application
        for dossier in _dossiers_outils():
            for suffixe in ("", ".exe"):
                chemin = os.path.join(dossier, nom + suffixe)
                if os.path.isfile(chemin):
                    return chemin
    for nom in noms:
        chemin = shutil.which(nom)
        if chemin:
            return chemin
    return None


def rendu_pdf_disponible() -> bool:
    """Vrai si une page de PDF « texte » peut être rendue (pdfium, PyMuPDF ou Ghostscript)."""
    for module in ("pypdfium2", "fitz"):
        try:
            __import__(module)
            return True
        except ImportError:
            continue
    return _trouver_outil("gswin64c", "gswin32c", "gs") is not None


def chemin_sortie(entree: Path, extension: str = None, dossier: Path = None) -> Path:
    """Crée un nom 'fichier_compresse.ext' qui n'écrase jamais un fichier existant."""
    ext = extension or entree.suffix.lower()
    dossier = dossier or entree.parent
    sortie, n = dossier / f"{entree.stem}_compresse{ext}", 2
    while sortie.exists():
        sortie = dossier / f"{entree.stem}_compresse_{n}{ext}"
        n += 1
    return sortie


def compresser_image(entree: Path, sortie: Path, niveau: int) -> None:
    with Image.open(entree) as img:
        img = ImageOps.exif_transpose(img)  # applique la rotation, supprime le reste des métadonnées
        cote = COTE_MAX_PX[niveau]
        if max(img.size) > cote:
            img.thumbnail((cote, cote), Image.LANCZOS)
        ext = entree.suffix.lower()
        if ext == ".png" and img.mode in ("RGBA", "LA") and "A" in img.getbands():
            img.save(sortie, optimize=True)  # transparence conservée
        elif ext == ".png":
            img.convert("RGB").save(sortie.with_suffix(".png"), optimize=True)
        else:
            img.convert("RGB").save(sortie, quality=QUALITE_JPEG[niveau], optimize=True)


def compresser_pdf(entree: Path, sortie: Path, niveau: int) -> None:
    gs = _trouver_outil("gswin64c", "gswin32c", "gs")
    if gs:
        subprocess.run(
            [gs, "-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=pdfwrite",
             f"-dPDFSETTINGS={REGLAGE_GS[niveau]}",
             f"-sOutputFile={sortie}", str(entree)],
            check=True, creationflags=_creer_no_window(),
        )
        return
    # Repli sans Ghostscript : réencodage des images du PDF avec pypdf + Pillow
    from pypdf import PdfReader, PdfWriter

    lecteur = PdfReader(str(entree))
    ecrivain = PdfWriter(clone_from=lecteur)
    for page in ecrivain.pages:
        for image in page.images:
            try:
                pil = image.image
            except Exception:
                continue  # image non décodable : on la laisse telle quelle
            if pil is None:
                continue
            if pil.mode not in ("RGB", "L"):
                pil = pil.convert("RGB")
            cote = COTE_MAX_PDF_IMAGE[niveau]
            if max(pil.size) > cote:
                pil.thumbnail((cote, cote), Image.LANCZOS)
            image.replace(pil, quality=QUALITE_JPEG[niveau])
        page.compress_content_streams()
    ecrivain.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)
    with open(sortie, "wb") as f:
        ecrivain.write(f)


def _ffmpeg():
    chemin = _trouver_outil("ffmpeg")
    if not chemin:
        raise RuntimeError(
            "ffmpeg est introuvable. Installe-le (voir LISEZMOI.txt) puis relance l'appli."
        )
    return chemin


def compresser_video(entree: Path, sortie: Path, niveau: int) -> None:
    subprocess.run(
        [_ffmpeg(), "-y", "-loglevel", "error", "-i", str(entree),
         "-c:v", "libx264", "-crf", str(CRF_VIDEO[niveau]), "-preset", "medium",
         "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
         str(sortie)],
        check=True, creationflags=_creer_no_window(),
    )


def compresser_audio(entree: Path, sortie: Path, niveau: int) -> None:
    subprocess.run(
        [_ffmpeg(), "-y", "-loglevel", "error", "-i", str(entree),
         "-vn", "-c:a", "libmp3lame", "-b:a", DEBIT_AUDIO[niveau],
         str(sortie)],
        check=True, creationflags=_creer_no_window(),
    )


def compresser(entree: str, niveau: int = 1, dossier_sortie: str = None) -> dict:
    """Compresse un fichier et renvoie le chemin de sortie et les tailles.

    niveau : 0 = Léger, 1 = Équilibré, 2 = Fort.
    dossier_sortie : dossier de destination ; None = même dossier que l'original.
    """
    source = Path(entree)
    if not source.is_file():
        raise FileNotFoundError(f"Fichier introuvable : {source}")
    ext = source.suffix.lower()
    dossier = Path(dossier_sortie) if dossier_sortie else None
    taille_avant = source.stat().st_size

    if ext in EXT_IMAGE:
        sortie = chemin_sortie(source, dossier=dossier)
        compresser_image(source, sortie, niveau)
    elif ext in EXT_PDF:
        sortie = chemin_sortie(source, dossier=dossier)
        compresser_pdf(source, sortie, niveau)
    elif ext in EXT_VIDEO:
        sortie = chemin_sortie(source, ".mp4", dossier)
        compresser_video(source, sortie, niveau)
    elif ext in EXT_AUDIO:
        sortie = chemin_sortie(source, ".mp3", dossier)
        compresser_audio(source, sortie, niveau)
    else:
        raise ValueError(f"Type de fichier non géré : {ext or 'sans extension'}")

    taille_apres = sortie.stat().st_size
    return {
        "sortie": str(sortie),
        "taille_avant": taille_avant,
        "taille_apres": taille_apres,
    }


def formater_taille(octets: int) -> str:
    for unite in ("o", "Ko", "Mo", "Go"):
        if octets < 1024 or unite == "Go":
            return f"{octets:.1f} {unite}" if unite != "o" else f"{octets} o"
        octets /= 1024


def est_groupable(chemin) -> bool:
    """Seules les images et les PDF peuvent être regroupés en un seul PDF."""
    return Path(chemin).suffix.lower() in EXT_IMAGE | EXT_PDF


def fusionner_en_pdf(fichiers, sortie: Path, niveau: int) -> None:
    """Assemble images et PDF dans l'ordre donné, puis compresse le PDF résultant."""
    from pypdf import PdfReader, PdfWriter

    ecrivain = PdfWriter()
    for f in fichiers:
        f = Path(f)
        if f.suffix.lower() in EXT_PDF:
            ecrivain.append(str(f))
        else:
            buf = io.BytesIO()
            with Image.open(f) as img:
                img = ImageOps.exif_transpose(img)
                cote = COTE_MAX_PX[niveau]
                if max(img.size) > cote:
                    img.thumbnail((cote, cote), Image.LANCZOS)
                img.convert("RGB").save(buf, "PDF", resolution=100.0,
                                        quality=QUALITE_JPEG[niveau])
            buf.seek(0)
            ecrivain.append(PdfReader(buf))

    tmp = sortie.with_name(f"{sortie.stem}_tmp.pdf")
    with open(tmp, "wb") as f:
        ecrivain.write(f)
    try:
        compresser_pdf(tmp, sortie, niveau)
    finally:
        tmp.unlink(missing_ok=True)


def compresser_groupe(fichiers, niveau: int = 1, dossier_sortie: str = None,
                      nom: str = "regroupement") -> dict:
    """Regroupe plusieurs images/PDF en un seul PDF compressé."""
    fichiers = [Path(f) for f in fichiers]
    if not fichiers:
        raise ValueError("Aucun fichier à regrouper.")
    if not all(est_groupable(f) for f in fichiers):
        raise ValueError("Le regroupement ne concerne que les images et les PDF.")
    dossier = Path(dossier_sortie) if dossier_sortie else fichiers[0].parent
    sortie = chemin_sortie(Path(f"{nom}.pdf"), ".pdf", dossier)
    taille_avant = sum(f.stat().st_size for f in fichiers)
    fusionner_en_pdf(fichiers, sortie, niveau)
    return {
        "sortie": str(sortie),
        "taille_avant": taille_avant,
        "taille_apres": sortie.stat().st_size,
    }


# --- Aperçus (miniatures et pages) : tout se fait localement -------------------

def nb_pages(chemin) -> int:
    """Nombre de pages d'un PDF (1 si illisible)."""
    try:
        from pypdf import PdfReader
        return max(1, len(PdfReader(str(chemin)).pages))
    except Exception:
        return 1


def _page_pdf(chemin: Path, page: int, boite):
    """Rend une page de PDF en image : PyMuPDF si présent, sinon Ghostscript, sinon pypdf."""
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(chemin))
        try:
            pg = doc[min(page, len(doc) - 1)]
            largeur, hauteur = pg.get_size()
            img = pg.render(scale=min(boite[0] / largeur, boite[1] / hauteur) * 1.5).to_pil().convert("RGB")
        finally:
            doc.close()
        img.thumbnail(boite, Image.LANCZOS)
        return img
    except Exception:
        pass
    try:
        import fitz  # PyMuPDF, facultatif
        doc = fitz.open(str(chemin))
        pg = doc[min(page, len(doc) - 1)]
        s = min(boite[0] / pg.rect.width, boite[1] / pg.rect.height) * 1.5
        pix = pg.get_pixmap(matrix=fitz.Matrix(s, s), alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        img.thumbnail(boite, Image.LANCZOS)
        return img
    except Exception:
        pass
    gs = _trouver_outil("gswin64c", "gswin32c", "gs")
    if gs:
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        try:
            dpi = 72 if max(boite) < 400 else 110
            subprocess.run(
                [gs, "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=png16m", f"-r{dpi}",
                 f"-dFirstPage={page + 1}", f"-dLastPage={page + 1}",
                 f"-sOutputFile={tmp}", str(chemin)],
                check=True, timeout=40, creationflags=_creer_no_window())
            with Image.open(tmp) as im:
                img = im.convert("RGB")
            img.thumbnail(boite, Image.LANCZOS)
            return img
        except Exception:
            pass
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass
    try:  # PDF scanné : on récupère l'image de la page
        from pypdf import PdfReader
        pg = PdfReader(str(chemin)).pages[page]
        images = list(pg.images)
        if images:
            img = max(images, key=lambda i: len(i.data)).image.convert("RGB")
            img.thumbnail(boite, Image.LANCZOS)
            return img
    except Exception:
        pass
    return None


def apercu(chemin, page: int = 0, boite=(240, 150)):
    """Image PIL d'aperçu d'une photo ou d'une page de PDF (None si indisponible)."""
    chemin = Path(chemin)
    ext = chemin.suffix.lower()
    if ext in EXT_IMAGE:
        with Image.open(chemin) as img:
            try:
                img.draft("RGB", (boite[0] * 2, boite[1] * 2))  # lecture JPEG accélérée
            except Exception:
                pass
            img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail(boite, Image.LANCZOS)
        return img
    if ext in EXT_PDF:
        return _page_pdf(chemin, page, boite)
    return None
