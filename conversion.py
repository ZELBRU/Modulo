"""Moteur de conversion de fichiers, 100 % local (Pillow, pypdf, ffmpeg ; PyMuPDF/Ghostscript pour lire les PDF)."""

import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

from moteur import _creer_no_window, _trouver_outil, nb_pages

EXT_IMAGE = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".ico"}
EXT_PDF = {".pdf"}
EXT_VIDEO = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv", ".flv", ".mpg", ".mpeg"}
EXT_AUDIO = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".opus", ".aac", ".wma", ".aiff", ".aif"}
TOUTES_EXT = EXT_IMAGE | EXT_PDF | EXT_VIDEO | EXT_AUDIO

FORMATS = {
    "Image": ["PNG", "JPG", "WEBP", "BMP", "GIF", "TIFF", "ICO", "PDF"],
    "PDF": ["PNG", "JPG", "TXT"],
    "Vidéo": ["MP4", "MKV", "WEBM", "AVI", "MOV", "GIF", "MP3", "WAV"],
    "Audio": ["MP3", "WAV", "FLAC", "OGG", "OPUS", "M4A", "AAC"],
}
_EQUIV = {"JPEG": "JPG", "TIF": "TIFF", "AIF": "AIFF"}


def type_de(chemin):
    ext = Path(chemin).suffix.lower()
    if ext in EXT_IMAGE:
        return "Image"
    if ext in EXT_PDF:
        return "PDF"
    if ext in EXT_VIDEO:
        return "Vidéo"
    if ext in EXT_AUDIO:
        return "Audio"
    return None


def formats_pour(chemin):
    """Formats proposés : tous ceux de la famille, sauf le format actuel."""
    t = type_de(chemin)
    if t is None:
        return []
    actuel = Path(chemin).suffix.lstrip(".").upper()
    actuel = _EQUIV.get(actuel, actuel)
    return [f for f in FORMATS[t] if f != actuel]


def chemin_unique(dossier: Path, nom: str, ext: str) -> Path:
    sortie, n = dossier / f"{nom}{ext}", 2
    while sortie.exists():
        sortie = dossier / f"{nom} ({n}){ext}"
        n += 1
    return sortie


# --- images --------------------------------------------------------------------

def _a_alpha(img):
    return img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)


def _plat(img):
    """Aplatit la transparence sur fond blanc (JPG, BMP, GIF, PDF ne la gèrent pas)."""
    if _a_alpha(img):
        rgba = img.convert("RGBA")
        fond = Image.new("RGB", rgba.size, "white")
        fond.paste(rgba, mask=rgba.split()[3])
        return fond
    return img.convert("RGB")


def _convertir_image(entree, fmt, dossier):
    ext = "." + fmt.lower()
    sortie = chemin_unique(dossier, entree.stem, ext)
    with Image.open(entree) as im:
        im = ImageOps.exif_transpose(im)
        im.load()
        if fmt == "JPG":
            _plat(im).save(sortie, "JPEG", quality=92, optimize=True)
        elif fmt == "PNG":
            im.convert("RGBA" if _a_alpha(im) else "RGB").save(sortie, "PNG", optimize=True)
        elif fmt == "WEBP":
            im.convert("RGBA" if _a_alpha(im) else "RGB").save(sortie, "WEBP", quality=90)
        elif fmt == "BMP":
            _plat(im).save(sortie, "BMP")
        elif fmt == "GIF":
            _plat(im).convert("P", palette=Image.ADAPTIVE).save(sortie, "GIF")
        elif fmt == "TIFF":
            im.convert("RGBA" if _a_alpha(im) else "RGB").save(sortie, "TIFF", compression="tiff_lzw")
        elif fmt == "ICO":
            ico = im.convert("RGBA")
            ico.thumbnail((256, 256))
            tailles = [(s, s) for s in (16, 32, 48, 64, 128, 256) if s <= max(ico.size)]
            ico.save(sortie, "ICO", sizes=tailles or [ico.size])
        elif fmt == "PDF":
            _plat(im).save(sortie, "PDF", resolution=100.0)
        else:
            raise ValueError(f"Format inconnu : {fmt}")
    return [sortie]


# --- PDF -----------------------------------------------------------------------

def _pages_pdf(chemin, dpi):
    """Rend chaque page en image : PyMuPDF si présent, sinon Ghostscript."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        pdfium = None
    if pdfium:
        doc = pdfium.PdfDocument(str(chemin))
        try:
            for i in range(len(doc)):
                yield doc[i].render(scale=dpi / 72).to_pil().convert("RGB")
        finally:
            doc.close()
        return
    try:
        import fitz
    except ImportError:
        fitz = None
    if fitz:
        doc = fitz.open(str(chemin))
        for pg in doc:
            pix = pg.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), alpha=False)
            yield Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        return
    gs = _trouver_outil("gswin64c", "gswin32c", "gs")
    if not gs:
        raise RuntimeError("Pour lire un PDF en images, installez pypdfium2 "
                           "(pip install pypdfium2) ou Ghostscript.")
    for i in range(nb_pages(chemin)):
        fd, tmp = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        try:
            subprocess.run([gs, "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=png16m",
                            f"-r{dpi}", f"-dFirstPage={i + 1}", f"-dLastPage={i + 1}",
                            f"-sOutputFile={tmp}", str(chemin)],
                           check=True, timeout=120, creationflags=_creer_no_window())
            with Image.open(tmp) as im:
                yield im.convert("RGB").copy()
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _convertir_pdf(entree, fmt, dossier):
    if fmt == "TXT":
        from pypdf import PdfReader
        pages = [(p.extract_text() or "").strip() for p in PdfReader(str(entree)).pages]
        if not any(pages):
            raise RuntimeError("Ce PDF ne contient pas de texte (document scanné) : "
                               "la reconnaissance de caractères n'est pas disponible hors ligne.")
        sortie = chemin_unique(dossier, entree.stem, ".txt")
        sortie.write_text("\n\n".join(pages), encoding="utf-8")
        return [sortie]
    ext = ".png" if fmt == "PNG" else ".jpg"
    n = nb_pages(entree)
    cible = dossier
    if n > 1:  # plusieurs pages : un sous-dossier dédié
        cible = chemin_unique(dossier, f"{entree.stem}_pages", "")
        cible.mkdir()
    sorties = []
    for i, img in enumerate(_pages_pdf(entree, 150), 1):
        nom = entree.stem if n == 1 else f"{entree.stem}_p{i:03d}"
        sortie = chemin_unique(cible, nom, ext)
        if fmt == "PNG":
            img.save(sortie, "PNG", optimize=True)
        else:
            img.save(sortie, "JPEG", quality=92, optimize=True)
        sorties.append(sortie)
    if not sorties:
        raise RuntimeError("Aucune page n'a pu être lue dans ce PDF.")
    return sorties


# --- audio / vidéo (ffmpeg) --------------------------------------------------------

_PAIR = "scale=trunc(iw/2)*2:trunc(ih/2)*2"
_VIDEO = {
    "MP4": (["-map", "0:v:0", "-map", "0:a:0?", "-vf", _PAIR, "-c:v", "libx264", "-crf", "20",
             "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
             "-movflags", "+faststart"], ".mp4"),
    "MOV": (["-map", "0:v:0", "-map", "0:a:0?", "-vf", _PAIR, "-c:v", "libx264", "-crf", "20",
             "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"], ".mov"),
    "MKV": (["-map", "0:v:0", "-map", "0:a:0?", "-vf", _PAIR, "-c:v", "libx264", "-crf", "20",
             "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"], ".mkv"),
    "WEBM": (["-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0",
              "-row-mt", "1", "-cpu-used", "4", "-c:a", "libopus", "-b:a", "128k"], ".webm"),
    "AVI": (["-map", "0:v:0", "-map", "0:a:0?", "-c:v", "mpeg4", "-q:v", "4",
             "-c:a", "libmp3lame", "-q:a", "4"], ".avi"),
    "GIF": (["-map", "0:v:0", "-an", "-vf",
             "fps=12,scale=480:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse",
             "-loop", "0"], ".gif"),
}
_AUDIO = {
    "MP3": (["-c:a", "libmp3lame", "-q:a", "2"], ".mp3"),
    "WAV": (["-c:a", "pcm_s16le"], ".wav"),
    "FLAC": (["-c:a", "flac"], ".flac"),
    "OGG": (["-c:a", "libvorbis", "-q:a", "5"], ".ogg"),
    "OPUS": (["-c:a", "libopus", "-b:a", "128k"], ".opus"),
    "M4A": (["-c:a", "aac", "-b:a", "192k"], ".m4a"),
    "AAC": (["-c:a", "aac", "-b:a", "192k", "-f", "adts"], ".aac"),
}


def _convertir_ffmpeg(entree, fmt, dossier, type_source):
    ffmpeg = _trouver_outil("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg est introuvable (installez-le : winget install ffmpeg).")
    if fmt in _AUDIO:
        args, ext = _AUDIO[fmt]
        args = ["-map", "0:a:0", "-vn"] + args
    elif type_source == "Vidéo" and fmt in _VIDEO:
        args, ext = _VIDEO[fmt]
    else:
        raise ValueError(f"Conversion {type_source} → {fmt} non prise en charge.")
    sortie = chemin_unique(dossier, entree.stem, ext)
    cmd = [ffmpeg, "-y", "-v", "error", "-i", str(entree)] + args + [str(sortie)]
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                       creationflags=_creer_no_window())
    if r.returncode != 0 or not sortie.exists():
        try:
            sortie.unlink()
        except OSError:
            pass
        detail = (r.stderr or "").strip().splitlines()
        raise RuntimeError("ffmpeg a échoué : " + (detail[-1] if detail else "erreur inconnue"))
    return [sortie]


# --- point d'entrée -------------------------------------------------------------------

def convertir(entree, fmt, dossier_sortie=None):
    """Convertit un fichier et renvoie la liste des fichiers créés. Ne remplace jamais rien."""
    entree = Path(entree)
    dossier = Path(dossier_sortie) if dossier_sortie else entree.parent
    dossier.mkdir(parents=True, exist_ok=True)
    t = type_de(entree)
    if t is None:
        raise ValueError("Type de fichier non géré.")
    if t == "Image":
        return _convertir_image(entree, fmt, dossier)
    if t == "PDF":
        return _convertir_pdf(entree, fmt, dossier)
    return _convertir_ffmpeg(entree, fmt, dossier, t)
