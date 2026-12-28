# brode — de imagen a bordado Brother (.pes)

Prototipo en Python que hace el **calco** (PNG/JPG/SVG → formas vectoriales) y
genera las **puntadas** (relleno tatami, satín y base) en un archivo `.pes` para
máquinas Brother (también `.dst`, `.jef`, `.exp` cambiando la extensión).

## L'atelier de Soizig (interfaz web, en francés)
```bash
python3 lancer.py
```
La primera vez crea `.venv` e instala todo (requiere Internet); después abre
el navegador en http://127.0.0.1:8765/. Ahí se elige la imagen, se ajustan
los parámetros (tamaño, colores, relleno, satín, borde, colores de hilo) con
vista previa inmediata, y se descarga el `.pes`. Se cierra cerrando la ventana
de la terminal. Una vez instalado funciona sin Internet y nada sale del
ordenador (el servidor solo escucha en 127.0.0.1).

## Línea de comandos

```bash
.venv/bin/python digitalizar.py ejemplos/logo.png --ancho 80 --colores 5
.venv/bin/python digitalizar.py ejemplos/corazon.svg --ancho 80
.venv/bin/python digitalizar.py ejemplos/dibujo.jpg --ancho 80 --colores 2
```
Genera `nombre.pes`, `nombre_calco.png` (las formas detectadas) y
`nombre_puntadas.png` (simulación del bordado). Revisa el calco primero: si
faltan o sobran colores, ajusta `--colores` (incluye el color de fondo).

Opciones útiles: `--densidad 0.4` (mm entre líneas), `--largo 3.0` (mm por
puntada), `--angulo 45`, `--min-area 3` (mm², quita motas), `--fondo conservar`,
`--sin-refuerzo`, `--sin-satin`, `--linea-max 4`, `--borde 1.5`,
`--color-borde '#000000'`.

## Máquina: Brother Innov-is NV870 SE (`bordado/machine.py`)
Fuentes: manual 888-G80/G82 (v02, 2015) y nota « JUMP STITCH TRIM » (v01, 2017).
- **Una sola aguja**: para en cada color y se cambia el hilo a mano → se fusionan
  los bloques del mismo hilo que no se tocan y se estima 1,5 min por cambio.
- **Bastidores** (ancho × fondo): muy grande 16×26 (incluido); grande 13×18,
  quilt 15×15, borde 10×18, mediano 10×10, pequeño 6×2 (opcionales). Rotación
  automática de 90° si el motivo solo cabe girado. Zona máxima 16×26 cm.
- **Límites**: ~400 000 puntadas, ~125 cambios de color; .pes/.phc/.dst; nombres
  de archivo solo `A-Z a-z 0-9 - _` (si no, la máquina no los muestra).
- **Cortes**: corte automático al final de cada color; corte de saltos dentro de un
  color con umbral 5–50 mm (los saltos ≤ umbral no se cortan; no funciona con el
  bastidor pequeño). Saltos < 3 mm se cosen recto; se cuentan los que quedan a mano.
- **Densidad**: el manual advierte de roturas con puntadas demasiado densas o 3
  capas superpuestas → densidad mínima 0,36 mm y el relleno se detiene bajo el borde satín.
- Aguja 75/11 (90/14 tela gruesa), canilla de 90, tela < 3 mm; 70–850 ppm.
- **Ficha imprimible** (`/fiche/<session>`): checklist, orden de hilos, cortes.

## Bordado de un solo hilo y letras
- **Estilo de trazos**: `satin`, `triple` (point triple / redwork: cada puntada
  ida-vuelta-ida, línea marcada) o `droit` (un solo pasaje, línea fina).
- **Estilo de formas**: `rempli` (relleno) o `contour` (solo el contorno, a un hilo).
- **Texto**: fuentes Hershey de un solo trazo (paquete `Hershey-Fonts`), con
  los acentos franceses dibujados a mano (é è ê ë à ç œ…), en point droit,
  triple o satín; solo o debajo/encima de la imagen (`bordado/texte.py`).

## Formato PES (lo que se escribe)
- Cabecera PES v6 + bloque **PEC**, que es lo que lee la máquina.
- Los colores en PEC son **índices de la paleta Brother de 64 hilos**; por eso
  cada color se ajusta al hilo Brother más cercano (Lab) y la interfaz muestra
  número y nombre (`bordado/brother.py`). El n° 64 « Appliqué » se excluye.
- Nombre del diseño en PEC: 8 caracteres ASCII (`LA:`).
- Puntadas relativas de 7 bits (±6,3 mm) o 12 bits (±204,7 mm); todo salto
  después del primero se codifica como **salto + corte** (TRIM). Las puntadas
  generadas miden ≤ 4 mm; los remates evitan que el hilo se suelte.
- El diseño va centrado en (0,0); la máquina lo centra en el bastidor.

## Cómo funciona
1. **Calco** (`bordado/calco.py`)
   - PNG/JPG: localización y recorte del motivo, calco a resolución fija
     (1400 px, independiente del tamaño en cm, con caché) → filtro bilateral → k-means en color Lab → filtro de mayoría
     (quita motas, suaviza bordes) → detección del fondo → contornos con
     agujeros (OpenCV) → polígonos en mm (shapely), simplificados y con 0,15 mm
     de compensación de tirón.
   - SVG: lee rellenos y trazos directamente (svgelements), resta lo que queda
     tapado por formas superiores.
2. **Puntadas** (`bordado/puntadas.py`): relleno tatami por líneas paralelas
   agrupadas en bloques continuos, puntadas escalonadas, base perpendicular,
   desplazamientos por el borde para evitar cortes.
   **Satín** (`bordado/satin.py`): las formas finas (líneas de un dibujo) se
   esqueletizan para obtener su eje central y su grosor local y se bordan en
   satín con base de pespunte; el borde satín opcional sigue el contorno de
   las formas rellenas (sin duplicarse en agujeros ocupados por otra forma).
3. **Exportar** (`bordado/exportar.py`): remates, cortes, cambios de color,
   centrado, `.pes` v6 con pyembroidery y previsualizaciones.

## Limitaciones conocidas
- Funciona mejor con logos, dibujos y fotos simplificadas (pocos colores planos).
- Letras muy pequeñas (< 5 mm) siguen saliendo mal.
- Los cruces de líneas en satín pueden acumular hilo.
- Algunos desplazamientos internos pueden verse sobre el relleno.

## Archivos
- `lancer.py` – lanzador (instala y abre la web)
- `app.py` + `web/index.html` – L'atelier de Soizig
- `digitalizar.py` – línea de comandos
- `bordado/` – calco, puntadas, satín, exportación, flujo común (`proceso.py`)

## Documentación y ensayos (diciembre 2026)

- `documentation/NV870SE/`: los PDF oficiales de Brother (manual FR y EN, corte de puntos saltados, guía rápida, motivos, llaves USB, accesorios) y su texto en `texte/` para buscar. No están en el repositorio por los derechos de Brother: `SOURCES.md` explica cómo descargarlos y verificarlos.
- Bastidor de casa: **>MXD6-GF40<**, el extragrande de 16 × 26 cm (vendido suelto como SA441 / EF81).
- `ensayos/PLANCHE_ESSAIS_v1.pes`: la plancha de ensayos (densidad, compensación, satín, trazos, tamaños de texto, borde). Tras bordarla se anotan las mejores casillas en la tarjeta «5. Essais sur tissu»; se guarda en `ensayos/retours.json` y se aplica a ese tejido.
- `ensayos/zorro/`: el zorro en monocromo, bicolor (trazos finos en un segundo hilo), contorno y formato pequeño.
- Texto en «lettres pleines»: una fuente TTF/OTF del ordenador se convierte en contornos SVG (deja de ser texto y pasa a ser dibujo) y se borda como imagen. Para añadir fuentes, ponerlas en `polices/`.

## Aplicación Mac

`empaquetage/` fabrica la aplicación de doble clic para el Mac, con Python y todas las bibliotecas en versiones exactas e incluidas (sin Internet). Ver `empaquetage/MANTENIMIENTO.md`. La carpeta `empaquetage/cache/` (Python + ruedas, unos 650 MB) no está en git: hay que guardar una copia aparte.
