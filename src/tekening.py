# SPDX-License-Identifier: GPL-3.0-or-later
"""Tekeningen: oortjes en doosje voor het venster, en een oortje voor het paneel."""
import math, os

GROEN, ORANJE, ROOD = (.36, .75, .38), (.95, .62, .2), (.9, .3, .27)


def kleur(lading):
    return GROEN if lading > 50 else ORANJE if lading > 20 else ROOD


def rond(cr, x, y, b, h, r):
    cr.new_sub_path()
    for mx, my, a in ((x + b - r, y + r, -1), (x + b - r, y + h - r, 0), (x + r, y + h - r, 1), (x + r, y + r, 2)):
        cr.arc(mx, my, r, a * math.pi / 2, (a + 1) * math.pi / 2)
    cr.close_path()


def bliksem(cr, mx, my, g):
    punten = [(.15, -.5), (-.3, .08), (0, .08), (-.15, .5), (.3, -.08), (0, -.08)]
    cr.move_to(mx + punten[0][0] * g, my + punten[0][1] * g)
    for px, py in punten[1:]:
        cr.line_to(mx + px * g, my + py * g)
    cr.close_path()


def oortje_vorm(cr, x, y, g, links):
    """Linker- of rechteroortje in een vak van g hoog en .62 g breed: kop met dopje, en een steel."""
    b = g * .62
    cr.save()
    cr.translate(x if links else x + b, y)
    cr.scale(g if links else -g, g)
    cr.new_path()
    cr.move_to(.10, .30)
    cr.curve_to(.10, .10, .26, .02, .38, .06)
    cr.curve_to(.48, .08, .50, .14, .56, .15)
    cr.curve_to(.63, .17, .62, .38, .55, .40)
    cr.curve_to(.48, .42, .40, .50, .30, .54)
    cr.line_to(.30, .90)
    cr.curve_to(.30, .99, .12, .99, .12, .90)
    cr.close_path()
    cr.restore()


def oortje(cr, x, y, g, links, aan=True):
    oortje_vorm(cr, x + 1.5, y + 2, g, links)
    cr.set_source_rgba(0, 0, 0, .3)
    cr.fill()
    oortje_vorm(cr, x, y, g, links)
    cr.set_source_rgb(*((.95, .95, .96) if aan else (.68, .68, .7)))
    cr.fill_preserve()
    cr.set_source_rgb(.6, .6, .64)
    cr.set_line_width(1.2)
    cr.stroke()
    # siliconen dopje en het zwarte roostertje
    spiegel = (lambda v: x + v * g) if links else (lambda v: x + (.62 - v) * g)
    cr.set_line_width(g * .035)
    cr.set_line_cap(1)
    cr.set_source_rgb(.62, .62, .66)
    cr.move_to(spiegel(.50), y + .17 * g)
    cr.line_to(spiegel(.49), y + .38 * g)
    cr.stroke()
    cr.set_source_rgb(.2, .2, .22)
    cr.move_to(spiegel(.24), y + .20 * g)
    cr.line_to(spiegel(.32), y + .17 * g)
    cr.stroke()


def doosje(cr, x, y, b, h, aan=True):
    for dx, dy, k in ((1.5, 2, (0, 0, 0, .3)), (0, 0, (.95, .95, .96, 1) if aan else (.68, .68, .7, 1))):
        rond(cr, x + dx, y + dy, b, h, h * .32)
        cr.set_source_rgba(*k)
        cr.fill()
    rond(cr, x, y, b, h, h * .32)
    cr.set_source_rgb(.6, .6, .64)
    cr.set_line_width(1.2)
    cr.stroke()
    cr.move_to(x, y + h * .36)
    cr.line_to(x + b, y + h * .36)
    cr.set_line_width(1)
    cr.stroke()
    cr.arc(x + b / 2, y + h * .55, 2, 0, 2 * math.pi)
    cr.set_source_rgb(*(GROEN if aan else (.5, .5, .5)))
    cr.fill()


def accu(cr, x, y, stand, tekst, sterk=1):
    """Liggend accuutje van 27 bij 13; stand is (lading, laadt), tekst de tekstkleur."""
    b, h = 24, 13
    rond(cr, x + .5, y + .5, b - 1, h - 1, 3.8)
    cr.set_source_rgba(*tekst, .4 * sterk)
    cr.set_line_width(1)
    cr.stroke()
    rond(cr, x + b + 1, y + 4.2, 1.8, 4.6, .9)
    cr.fill()
    lading, laadt = stand
    cr.save()
    rond(cr, x + 2, y + 2, b - 4, h - 4, 2.4)
    cr.clip()
    cr.rectangle(x + 2, y + 2, max(2.5, (b - 4) * lading / 100), h - 4)
    cr.set_source_rgba(*(GROEN if laadt else ROOD if lading <= 20 else tekst), sterk)
    cr.fill()
    cr.restore()
    if laadt:
        bliksem(cr, x + b / 2, y + h / 2, 15)
        cr.set_line_join(1)
        cr.set_source_rgba(0, 0, 0, .55 * sterk)
        cr.set_line_width(2)
        cr.stroke_preserve()
        cr.set_source_rgba(1, 1, 1, sterk)
        cr.fill()


def meterblokjes(cr, b, h, db, laag, hoog, grens, kleur_, tekst):
    """Geluidsmeter met een blokje per 5 dB; het blokje bij de grens is hoger en het laatste kan half branden."""
    n = (hoog - laag) // 5
    breed = b / (n + (n - 1) * .7)
    for i in range(n):
        van = laag + 5 * i
        rand = 0 if van == grens else 4
        rond(cr, i * breed * 1.7, rand, breed, h - 2 * rand, min(4, breed / 3))
        cr.set_source_rgba(*tekst, .28 if van == grens else .16)
        vol = 0 if db is None else min(1, max(0, (db - van) / 5))
        if vol:
            cr.fill_preserve()
            cr.set_source_rgba(*kleur_, .35 + .65 * vol)
        cr.fill()


def merkje(cr, g, kleur_, goed):
    """Rondje met een vinkje, of met een uitroepteken als het te hard is."""
    cr.arc(g / 2, g / 2, g / 2, 0, 2 * math.pi)
    cr.set_source_rgb(*kleur_)
    cr.fill()
    cr.set_source_rgb(1, 1, 1)
    cr.set_line_width(g * .12)
    cr.set_line_cap(1)
    cr.set_line_join(1)
    if goed:
        cr.move_to(g * .3, g * .53)
        cr.line_to(g * .45, g * .68)
        cr.line_to(g * .71, g * .35)
        cr.stroke()
    else:
        cr.move_to(g * .5, g * .26)
        cr.line_to(g * .5, g * .55)
        cr.stroke()
        cr.arc(g * .5, g * .74, g * .07, 0, 2 * math.pi)
        cr.fill()


def teken_paneel(cr, g, stand):
    """Oortje dat van onder volloopt; zonder stand alleen de omtrek, gedimd."""
    h = g * .94
    x, y = (g - h * .62) / 2 - h * .02, g * .03
    if stand:
        cr.save()
        oortje_vorm(cr, x, y, h, True)
        cr.clip()
        vol = h * stand[0] / 100
        cr.rectangle(0, y + h - vol, g, vol)
        cr.set_source_rgb(*kleur(stand[0]))
        cr.fill()
        cr.restore()
    lw = max(1.5, g / 16)
    sterk = 1 if stand else .55
    for breedte, k in ((lw + 1.5, (0, 0, 0, .5 * sterk)), (lw, (1, 1, 1, sterk))):
        oortje_vorm(cr, x, y, h, True)
        cr.set_source_rgba(*k)
        cr.set_line_width(breedte)
        cr.stroke()
    if stand and stand[1]:
        bliksem(cr, g * .7, g * .72, g * .5)
        cr.set_source_rgb(1, 1, 1)
        cr.fill_preserve()
        cr.set_source_rgba(0, 0, 0, .7)
        cr.set_line_width(max(1, g / 24))
        cr.stroke()


def paneelplaatje(stand, map_, grootte=48):
    """Schrijft het paneelicoontje als PNG (één per 5 procent) en geeft het pad terug."""
    import cairo
    if stand:
        stand = (int(round(stand[0] / 5.0) * 5), stand[1])
    pad = os.path.join(map_, 'oortje-%s.png' % ('uit' if not stand else '%d%s' % (stand[0], '-laadt' * stand[1])))
    if not os.path.exists(pad):
        os.makedirs(map_, exist_ok=True)
        vlak = cairo.ImageSurface(cairo.FORMAT_ARGB32, grootte, grootte)
        teken_paneel(cairo.Context(vlak), grootte, stand)
        vlak.write_to_png(pad + '.nieuw')
        os.replace(pad + '.nieuw', pad)
    return pad
