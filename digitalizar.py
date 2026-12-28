#!/usr/bin/env python3
"""Convierte una imagen PNG/JPG o un SVG en un archivo de bordado para Brother (.pes).

Para usarlo sin código, abre la versión web:  python app.py

Ejemplo:
    python digitalizar.py logo.png --ancho 90 --colores 4 --borde 1.5
"""
import argparse
import os
import sys

from bordado.exportar import escribir
from bordado.proceso import Opciones, generar, hex_a_rgb


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("entrada", help="imagen .png/.jpg o vector .svg")
    ap.add_argument("-o", "--salida", help="archivo de salida (.pes por defecto; también .dst, .jef, .exp...)")
    ap.add_argument("--ancho", type=float, default=90, help="ancho final del bordado en mm (90)")
    ap.add_argument("--colores", type=int, default=4, help="colores para imágenes PNG/JPG, incluido el fondo (4)")
    ap.add_argument("--fondo", choices=["auto", "conservar"], default="auto",
                    help="auto: no borda el color dominante del borde de la imagen")
    ap.add_argument("--densidad", type=float, default=0.4, help="separación entre líneas de relleno en mm (0.4)")
    ap.add_argument("--largo", type=float, default=3.0, help="largo de puntada de relleno en mm (3.0)")
    ap.add_argument("--angulo", type=float, default=45, help="ángulo del relleno en grados (45)")
    ap.add_argument("--min-area", type=float, default=3.0, help="ignorar manchas menores a estos mm² (3)")
    ap.add_argument("--sin-refuerzo", action="store_true", help="no poner puntada de base (underlay)")
    ap.add_argument("--sin-satin", action="store_true", help="rellenar también las líneas finas en vez de satín")
    ap.add_argument("--linea-max", type=float, default=4.0, help="formas más finas que esto (mm) van en satín (4)")
    ap.add_argument("--borde", type=float, help="añadir borde satín de este ancho en mm (p. ej. 1.5)")
    ap.add_argument("--color-borde", help="color del borde, p. ej. '#000000' (por defecto, el de cada forma)")
    a = ap.parse_args()

    base = os.path.splitext(a.salida or a.entrada)[0]
    salida = a.salida or base + ".pes"
    op = Opciones(ancho_mm=a.ancho, colores=a.colores, fondo=a.fondo, densidad=a.densidad,
                  largo=a.largo, angulo=a.angulo, min_area=a.min_area,
                  refuerzo=not a.sin_refuerzo, lineas_satin=not a.sin_satin,
                  ancho_max_linea=a.linea_max, borde=a.borde,
                  color_borde=hex_a_rgb(a.color_borde) if a.color_borde else None)

    print(f"Procesando {a.entrada} ...")
    try:
        r = generar(a.entrada, op)
    except ValueError as e:
        sys.exit(str(e))
    escribir(r.patron, salida)
    with open(base + "_calco.png", "wb") as f:
        f.write(r.png_calco())
    with open(base + "_puntadas.png", "wb") as f:
        f.write(r.png_puntadas())

    e = r.stats
    print(f"Listo: {salida}")
    print("  hilos Brother: " + ", ".join(f"n° {f['brother']['num']} {f['brother']['nom']}" for f in r.fils))
    print(f"  tamaño {e['ancho_mm']:.1f} x {e['alto_mm']:.1f} mm, {e['puntadas']} puntadas, "
          f"{e['colores']} colores, {e['cortes']} cortes de hilo, ~{e['minutos']} min")
    print(f"  previsualización: {base}_calco.png y {base}_puntadas.png")
    print(f"  bastidor: {e['cadre']}" + (f" (mejor: {e['cadre_conseille']})" if e.get("cadre_conseille") else ""))


if __name__ == "__main__":
    main()
