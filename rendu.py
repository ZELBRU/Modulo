"""Rendu net (anti-crénelé) des éléments d'interface : pilules, cartes, cercles, halos néon, icônes.

Tout est dessiné en 4× puis réduit avec Pillow ; aucune dépendance à Tkinter dans ce fichier.
"""

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SS = 4   # facteur de sur-échantillonnage


def rgb(c):
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def melange(c1, c2, t):
    t = max(0.0, min(1.0, t))
    a, b = rgb(c1), rgb(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _halo(img, masque, couleur, force, flou):
    """Pose un halo coloré (masque flouté) sur l'image."""
    if force <= 0:
        return img
    m = masque.filter(ImageFilter.GaussianBlur(flou)).point(lambda v: int(min(255, v * force)))
    return Image.composite(Image.new("RGB", img.size, couleur), img, m)


def pilule(w, h, m, fond, bord, base, glow=None, force=0.0, reflet=True, pulse=0.0, icones=(), ss=SS):
    S = ss
    """Pilule w×h (marge m pour le halo). pulse : 0 = aucun, de 0 à 1 = onde qui s'éloigne."""
    W, H, M = w * S, h * S, m * S
    img = Image.new("RGB", (W, H), base)
    box = (M, M, W - M - 1, H - M - 1)
    rad = (H - 2 * M) // 2
    if glow and force > 0 and M > 0:
        mk = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mk).rounded_rectangle(box, rad, fill=255)
        img = _halo(img, mk, glow, force * 1.7, M * .8)
    if glow and 0 < pulse < 1 and M > 0:
        e = int(pulse * M)
        mk = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mk).rounded_rectangle((box[0] - e, box[1] - e, box[2] + e, box[3] + e),
                                             rad + e, outline=255, width=2 * S)
        img = _halo(img, mk, glow, (1 - pulse) * 1.1, S * .6)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box, rad, fill=fond, outline=bord, width=S)
    if reflet:
        d.line((box[0] + rad, box[1] + 2 * S, box[2] - rad, box[1] + 2 * S),
               fill=melange(fond, "#ffffff", .22), width=S)
    _poser(img, icones, S)
    return img.resize((w, h), Image.LANCZOS)


def disque(d_px, m, fond, bord, base, glow=None, force=0.0, icones=(), ss=SS):
    S = ss
    """Disque de diamètre d_px (marge m pour le halo)."""
    T = (d_px + 2 * m) * S
    img = Image.new("RGB", (T, T), base)
    M = m * S
    box = (M, M, T - M - 1, T - M - 1)
    if glow and force > 0 and M > 0:
        mk = Image.new("L", (T, T), 0)
        ImageDraw.Draw(mk).ellipse(box, fill=255)
        img = _halo(img, mk, glow, force * 1.7, M * .8)
    ImageDraw.Draw(img).ellipse(box, fill=fond, outline=bord, width=S if bord != fond else 0)
    _poser(img, icones, S)
    return img.resize((d_px + 2 * m, d_px + 2 * m), Image.LANCZOS)


def carte(w, h, m, rayon, fond, bord, base, glow=None, force=0.0, bord_px=2, liseré=None, icones=(), ss=3):
    S = ss
    """Carte arrondie avec halo ; liseré = (couleur_gauche, couleur_droite) pour le filet du haut."""
    W, H, M, R = w * S, h * S, m * S, rayon * S
    img = Image.new("RGB", (W, H), base)
    box = (M, M, W - M - 1, H - M - 1)
    if glow and force > 0 and M > 0:
        mk = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mk).rounded_rectangle(box, R, fill=255)
        img = _halo(img, mk, glow, force * 1.6, M * .55)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box, R, fill=fond, outline=bord, width=bord_px * S)
    if liseré:
        x0, x1 = box[0] + R * .8, box[2] - R * .8
        n = 48
        for i in range(n):
            xa = x0 + (x1 - x0) * i / n
            d.line((xa, box[1] + bord_px * S, xa + (x1 - x0) / n + 1, box[1] + bord_px * S),
                   fill=melange(liseré[0], liseré[1], i / (n - 1)), width=2 * S)
    _poser(img, icones, S)
    return img.resize((w, h), Image.LANCZOS)


def zone_pointillee(w, h, rayon, fond, bord, base, glow=None, force=0.0, m=8, trait=9, vide=7, icones=(), ss=3):
    S = ss
    """Zone de dépôt : rectangle arrondi en pointillés, avec halo."""
    import math
    W, H, M, R = w * S, h * S, m * S, rayon * S
    img = Image.new("RGB", (W, H), base)
    box = (M, M, W - M - 1, H - M - 1)
    if glow and force > 0:
        mk = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mk).rounded_rectangle(box, R, fill=255)
        img = _halo(img, mk, glow, force * 1.4, M * .5)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box, R, fill=fond)
    # périmètre échantillonné puis découpé en tirets
    x0, y0, x1, y1 = box
    pts = []
    def arc(cx, cy, a0, a1):
        for k in range(25):
            a = math.radians(a0 + (a1 - a0) * k / 24)
            pts.append((cx + R * math.cos(a), cy + R * math.sin(a)))
    pts.append((x0 + R, y0)); pts.append((x1 - R, y0)); arc(x1 - R, y0 + R, -90, 0)
    pts.append((x1, y1 - R)); arc(x1 - R, y1 - R, 0, 90)
    pts.append((x0 + R, y1)); arc(x0 + R, y1 - R, 90, 180)
    pts.append((x0, y0 + R)); arc(x0 + R, y0 + R, 180, 270)
    pts.append(pts[0])
    cycle, on, reste, ecrit = (trait + vide) * S, trait * S, 0.0, 0.0
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        seg = math.hypot(bx - ax, by - ay)
        if seg == 0:
            continue
        t = 0.0
        while t < seg:
            pos = (ecrit + t) % cycle
            pas = min(seg - t, (on - pos) if pos < on else (cycle - pos))
            if pos < on and pas > 0:
                d.line((ax + (bx - ax) * t / seg, ay + (by - ay) * t / seg,
                        ax + (bx - ax) * (t + pas) / seg, ay + (by - ay) * (t + pas) / seg),
                       fill=bord, width=2 * S)
            t += max(pas, 0.01)
        ecrit += seg
    _poser(img, icones, S)
    return img.resize((w, h), Image.LANCZOS)


def _poser(img, icones, ss):
    for spec in icones:
        icone(img, *spec, ss=ss)


def _trait(d, pts, col, w):
    d.line(pts, fill=col, width=w, joint="curve")
    r = w / 2
    for x, y in (pts[0], pts[-1]):
        d.ellipse((x - r, y - r, x + r, y + r), fill=col)


def icone(img, nom, cx, cy, s, col, w=2, ss=SS):
    """Icône vectorielle nette, dessinée sur une image sur-échantillonnée (coordonnées en px finaux)."""
    d = ImageDraw.Draw(img)
    k, cx, cy, W = s * ss, cx * ss, cy * ss, int(w * ss)
    P = lambda *xy: [(cx + xy[i] * k, cy + xy[i + 1] * k) for i in range(0, len(xy), 2)]
    if nom == "fleche_h":
        _trait(d, P(0, 1, 0, -1), col, W); _trait(d, P(-.8, -.2, 0, -1, .8, -.2), col, W)
    elif nom == "plus":
        _trait(d, P(-1, 0, 1, 0), col, W); _trait(d, P(0, -1, 0, 1), col, W)
    elif nom == "croix":
        _trait(d, P(-.8, -.8, .8, .8), col, W); _trait(d, P(-.8, .8, .8, -.8), col, W)
    elif nom == "check":
        _trait(d, P(-1, 0, -.3, .7, 1, -.7), col, W)
    elif nom == "fleche_d":
        _trait(d, P(-1, 0, 1, 0), col, W); _trait(d, P(.2, -.8, 1, 0, .2, .8), col, W)
    elif nom == "fleche_g":
        _trait(d, P(1, 0, -1, 0), col, W); _trait(d, P(-.2, -.8, -1, 0, -.2, .8), col, W)
    elif nom == "ouvrir":
        _trait(d, P(-.7, .7, .8, -.8), col, W); _trait(d, P(-.1, -.8, .8, -.8, .8, .1), col, W)
    elif nom == "dossier":
        pts = P(-1, .7, -1, -.6, -.25, -.6, 0, -.3, 1, -.3, 1, .7, -1, .7)
        _trait(d, pts, col, W)
    elif nom == "corbeille":
        _trait(d, P(-1, -.55, 1, -.55), col, W)
        _trait(d, P(-.35, -.55, -.35, -.9, .35, -.9, .35, -.55), col, W)
        _trait(d, P(-.7, -.4, -.55, 1, .55, 1, .7, -.4), col, W)
    elif nom == "ecran":
        for sx in (-1, 1):
            for sy in (-1, 1):
                _trait(d, P(sx, sy * .3, sx, sy, sx * .3, sy), col, W)
    elif nom == "convertir":
        _trait(d, P(-.9, -.45, .55, -.45), col, W); _trait(d, P(.15, -.9, .7, -.45, .15, 0), col, W)
        _trait(d, P(.9, .45, -.55, .45), col, W); _trait(d, P(-.15, 0, -.7, .45, -.15, .9), col, W)
    elif nom == "compresser":
        d.polygon(P(-1, -.6, -1, .6, -.15, 0), fill=col)
        d.polygon(P(1, -.6, 1, .6, .15, 0), fill=col)
    elif nom == "bolt":
        d.polygon(P(.25, -1, -.6, .1, -.05, .1, -.25, 1, .6, -.15, .05, -.15), fill=col)


def police_ttf(gras=True, noms=None):
    """Cherche un fichier de police (Segoe UI sous Windows, DejaVu ailleurs)."""
    essais = noms or (["segoeuib.ttf", "seguisb.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"] if gras
                      else ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"])
    for n in essais:
        try:
            ImageFont.truetype(n, 12)
            return n
        except OSError:
            continue
    return None


def titre(texte, police, px, base, couleur, halo=None, barre=None, largeur_barre=150):
    """Titre net avec halo néon et barre dégradée. Renvoie une image RGB."""
    f = ImageFont.truetype(police, px * SS)
    l, t, r, b = f.getbbox(texte)
    marge = 14
    W, H = (r - l) + 2 * marge * SS, (b - t) + 2 * marge * SS + 8 * SS
    img = Image.new("RGB", (W, H), base)
    pos = (marge * SS - l, marge * SS - t)
    if halo:
        mk = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mk).text(pos, texte, font=f, fill=255)
        img = _halo(img, mk, halo, 1.3, 7 * SS)
        img = _halo(img, mk, halo, .7, 2.5 * SS)
    ImageDraw.Draw(img).text(pos, texte, font=f, fill=couleur)
    if barre:
        d = ImageDraw.Draw(img)
        n, y = 40, H - 5 * SS
        x0, lg = marge * SS, largeur_barre * SS
        for i in range(n):
            xa = x0 + lg * i / n
            d.line((xa, y, xa + lg / n + 1, y), fill=melange(barre[0], barre[1], i / (n - 1)), width=3 * SS)
    return img.resize((W // SS, H // SS), Image.LANCZOS)
