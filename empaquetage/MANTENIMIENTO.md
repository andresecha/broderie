# Empaquetado y mantenimiento de L'atelier de Soizig

El objetivo de esta carpeta es que la aplicación siga funcionando durante años sin
mantenimiento. Para eso:
- **nada se descarga al abrirla**;
- **ninguna versión queda abierta**: no hay ni `latest` ni `>=`.

## Qué está fijado y dónde

| Qué | Versión exacta | Dónde se fija | Verificación |
|---|---|---|---|
| Python | 3.12.16, python-build-standalone `20261215` | `versions_python.json` (URL + SHA-256 por plataforma) | `construire.py` compara el SHA-256 |
| 10 dependencias directas | ver `requirements.in` | `requirements.in` | — |
| Las 22 bibliotecas, incluidas las indirectas | ver `requirements.lock` | `requirements.lock`, generado con `uv 0.11.23` | `pip --require-hashes` al construir **y** al instalar en el Mac |
| pip | el que trae Python 3.12.16 | incluido en el tarball de Python | — |
| Versión de la app | `VERSION` (2026.12.28) | raíz del proyecto | — |

Decisiones de compatibilidad:
- **OpenCV 4.10.0.84** en lugar de 5.1: la 5.1 solo tiene ruedas para macOS 15 o
  superior. Con la 4.10, el mínimo es **macOS 12 Monterey**. Ese mínimo lo imponen
  OpenCV en los Mac Intel y SciPy 1.18 en los Apple Silicon.
- Sin dependencias innecesarias. Se quitaron scikit-learn y otras que no se usaban.

## Construir

```bash
.venv/bin/python empaquetage/construire.py
```

Genera en `empaquetage/dist/`:
- `Atelier-de-Soizig-<versión>-mac.zip`, de unos 280 MB. Contiene la app Mac, que vale
  para los Mac Apple Silicon y los Intel, y `LISEZ-MOI-Mac.txt`, las instrucciones en
  francés para la madre.
- `atelier-soizig-linux/`, el mismo paquete para probarlo aquí:

  ```bash
  empaquetage/dist/atelier-soizig-linux/lancer-atelier.sh
  ```

**`empaquetage/cache/` es la garantía a largo plazo.** Ahí están los tarballs de Python
y las ruedas, unos 650 MB. Con esa carpeta se puede reconstruir el paquete idéntico sin
Internet, aunque PyPI o GitHub cambien. **Guarda una copia de `cache/` y del zip** en
un disco o en la nube.

## Cómo funciona en el Mac

1. Doble clic en «L'atelier de Soizig». El ejecutable es un script bash
   (`Contents/MacOS/atelier`, copia de `lanceur.sh`). Python y las ruedas vienen dentro
   del paquete, en `Contents/Resources`.
2. La primera vez, y después de cada nueva `VERSION`, descomprime Python en
   `~/Library/Application Support/Atelier de Soizig/python-<versión>-<plataforma>` e
   instala las ruedas con `--no-index --require-hashes`. Tarda alrededor de un minuto y
   muestra una notificación. Después borra las versiones viejas.
3. Lanza `app.py` con `python -E -s -B`, así Python ignora cualquier instalación del Mac.
   El navegador se abre solo.
4. Los datos de la usuaria (`polices/`, `essais/`) están en esa misma carpeta de
   `Application Support` y sobreviven a las actualizaciones: al actualizar solo se borran
   las carpetas `python-*` viejas.
5. Cuándo se detiene:
   - con el botón «Fermer l'atelier»;
   - solo, 30 minutos después de que ninguna pestaña dé señales de vida. La página envía
     un latido cada 20 s.
6. Registro: `~/Library/Application Support/Atelier de Soizig/journal.txt`.

### Qué escribe en el Mac (y nada más)

Solo usa estas dos carpetas, verificado con una traza de todas las escrituras de archivos
(`strace`) durante una instalación y una sesión completas:

| Carpeta | Contenido |
|---|---|
| `~/Library/Application Support/Atelier de Soizig/` | Python privado (`python-<versión>-<plataforma>`), `polices/`, `essais/retours.json`, `journal.txt`, `temporaire/` (se vacía en cada arranque) |

Nada en `~/Documents`: macOS pediría permiso (TCC) y, si se negara, la app quedaría bloqueada.
`Application Support` no pide nada. El botón «Ajouter mes polices…» abre `polices/` en el Finder.

No instala nada en el sistema: ni Python global, ni Homebrew, ni perfiles del shell, ni
`~/.local`, ni cachés de pip. Python y pip corren en un entorno vacío (`env -i`,
`python -I`, `PIP_CONFIG_FILE=/dev/null`). Así, ni las variables `PYTHON*`/`PIP*` ni un
`pip.conf` del Mac pueden desviar la instalación. Se probó a propósito con `PIP_USER=1`,
`PIP_TARGET`, `PYTHONPATH`, `PYTHONUSERBASE` y un `pip.conf` con `user = true`, y la
instalación no se desvió. Los temporales de la app (`TMPDIR`) también van a la carpeta
privada.

**Desinstalar:** borrar la app y esa carpeta.

La app no está firmada por Apple. La primera vez hay que abrirla con clic derecho y
«Ouvrir» (en macOS 15: Réglages Système → Confidentialité et sécurité → «Ouvrir quand
même»). Si se copia **por memoria USB**, el Mac no la marca como descargada y se abre
directamente.

## Actualizar algo (solo si de verdad hace falta)

1. Cambiar la versión en `requirements.in` o en `versions_python.json`.
2. Regenerar el lock:

   ```bash
   uv pip compile empaquetage/requirements.in --universal --python-version 3.12 \
       --generate-hashes --no-header -o empaquetage/requirements.lock
   ```

3. Borrar `empaquetage/cache/wheels/` (o solo la plataforma afectada).
4. Subir `VERSION` (por ejemplo `2027.03.01`). Eso fuerza la reinstalación en el Mac.
5. Ejecutar `construire.py`, probar `atelier-soizig-linux/` y después enviar el zip.

Para el entorno de desarrollo, `requirements.txt` apunta a `empaquetage/requirements.lock`:

```bash
.venv/bin/pip install --require-hashes -r requirements.txt
```

## Seguridad del servidor local

- Escucha solo en `127.0.0.1`. Es invisible desde la red y el cortafuegos no pregunta nada.
- Se rechazan con 403 las peticiones cuyo `Host` no es `127.0.0.1:<puerto>` o
  `localhost:<puerto>`. Eso bloquea el *DNS rebinding*.
- Se rechazan las peticiones POST que no llevan `X-Atelier: 1` o que llevan una `Origin` ajena.
  Eso bloquea las peticiones falsificadas desde otras webs.
- Cabeceras `X-Frame-Options: DENY`, `nosniff` y `no-referrer`. Flask funciona sin modo debug.
- Si otro programa ocupa el 8765, la app comprueba `/api/identite`. Si no es el atelier,
  usa el siguiente puerto libre (hasta el 8784).
