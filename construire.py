"""Construit Modulo en application autonome (Windows : dossier Modulo + zip ; Mac : Modulo.app + dmg).

L'utilisateur final n'a rien à installer : Python, les bibliothèques et ffmpeg sont embarqués.

Usage (sur la machine de la plateforme visée) :
    pip install -r requirements.txt
    # placer ffmpeg (et ffprobe si présent) dans le dossier bin/ à côté de ce script
    python construire.py
Le résultat est dans le dossier dist/.
"""

import ast
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
NOM = "Modulo"
SOURCES_DYNAMIQUES = ["app.pyw", "convertisseur.pyw", "vues.py"]      # chargés par modulo.pyw au lancement
MODULES_LOCAUX = ["moteur", "conversion", "theme", "rendu"]
DONNEES = SOURCES_DYNAMIQUES + ["logo.png", "modulo.ico", "convertisseur.ico", "LISEZMOI.txt", "LICENCES.txt",
                                 "LICENCE_FR.txt"]


def importations(fichiers):
    """Tous les modules importés par les fichiers .pyw (PyInstaller ne les voit pas tout seul)."""
    noms = set()
    for f in fichiers:
        arbre = ast.parse((ICI / f).read_text(encoding="utf-8"))
        for n in ast.walk(arbre):
            if isinstance(n, ast.Import):
                noms.update(a.name for a in n.names)
            elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                noms.add(n.module)
                noms.update(f"{n.module}.{a.name}" for a in n.names)
    locaux = set(MODULES_LOCAUX) | {Path(f).stem for f in DONNEES}
    return sorted(x for x in noms if x.split(".")[0] not in locaux)


def fichier_version(version):
    """Métadonnées de l'exécutable Windows (nom du produit, version) : un .exe documenté est moins suspect."""
    n = (tuple(int(x) for x in version.split(".") if x.isdigit()) + (0, 0, 0, 0))[:4]
    texte = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={n}, prodvers={n}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040C04B0', [
      StringStruct('CompanyName', 'ZELBRU'),
      StringStruct('FileDescription', 'Modulo - compression et conversion de fichiers, 100 % local'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('InternalName', 'Modulo'),
      StringStruct('OriginalFilename', 'Modulo.exe'),
      StringStruct('ProductName', 'Modulo'),
      StringStruct('ProductVersion', '{version}')])]),
    VarFileInfo([VarStruct('Translation', [1036, 1200])])
  ])
"""
    chemin = ICI / "build" / "version.txt"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(texte, encoding="utf-8")
    return chemin


def main():
    mac = sys.platform == "darwin"
    windows = sys.platform == "win32"
    sep = os.pathsep
    ffmpeg = ICI / "bin" / ("ffmpeg.exe" if windows else "ffmpeg")
    if not ffmpeg.exists():
        print("ATTENTION : bin/ffmpeg est absent. La vidéo et l'audio ne fonctionneront que si "
              "ffmpeg est installé sur l'ordinateur de l'utilisateur.")

    travail = ICI / "build" / "entree"
    travail.mkdir(parents=True, exist_ok=True)
    entree = travail / "modulo_entree.py"          # PyInstaller veut un .py : copie du lanceur
    shutil.copyfile(ICI / "modulo.pyw", entree)

    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
           "--name", NOM, "--paths", str(ICI), "--distpath", str(ICI / "dist"),
           "--workpath", str(ICI / "build" / "pyi"), "--specpath", str(ICI / "build")]
    for d in DONNEES:
        if (ICI / d).exists():
            cmd += ["--add-data", f"{ICI / d}{sep}."]
    if ffmpeg.exists():
        cmd += ["--add-binary", f"{ICI / 'bin'}{sep}bin"]
    for mod in MODULES_LOCAUX + importations(SOURCES_DYNAMIQUES + ["modulo.pyw"]):
        cmd += ["--hidden-import", mod]
    for paquet in ("tkinterdnd2", "pypdfium2", "pypdfium2_raw", "pypdf"):
        if importlib.util.find_spec(paquet):
            cmd += ["--collect-all", paquet]
    cmd.append("--noupx")                           # la compression UPX déclenche beaucoup de faux positifs
    if windows:
        cmd += ["--icon", str(ICI / "modulo.ico"),
                "--version-file", str(fichier_version(os.environ.get("MODULO_VERSION", "1.0.0")))]
    if mac:
        from PIL import Image
        icns = ICI / "build" / "modulo.icns"
        Image.open(ICI / "logo.png").convert("RGBA").save(icns)
        cmd += ["--icon", str(icns), "--osx-bundle-identifier", "app.modulo.local"]
    cmd.append(str(entree))
    subprocess.run(cmd, check=True)

    dist = ICI / "dist"
    if windows:
        for f in ("LISEZMOI.txt", "LICENCES.txt", "LICENCE_FR.txt"):
            if (ICI / f).exists():
                shutil.copyfile(ICI / f, dist / NOM / f)
        archive = shutil.make_archive(str(dist / f"{NOM}-Windows"), "zip", dist, NOM)
        print("Prêt :", archive)
    elif mac:
        dmg = dist / f"{NOM}-Mac.dmg"
        if dmg.exists():
            dmg.unlink()
        subprocess.run(["hdiutil", "create", "-volname", NOM, "-srcfolder", str(dist / f"{NOM}.app"),
                        "-ov", "-format", "UDZO", str(dmg)], check=True)
        print("Prêt :", dmg)
    else:
        print("Prêt dans", dist / NOM)


if __name__ == "__main__":
    main()
