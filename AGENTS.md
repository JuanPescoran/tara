# tara

Riego de macetas que decide por el peso. Python 3.11+, solo biblioteca estándar en ejecución.

## Comandos
- Instalar: `python -m pip install --require-hashes -r requisitos-dev.txt`
- Instalar el paquete: `python -m pip install --no-deps --no-build-isolation -e .`
- Pruebas: `python -m pytest`
- Tipos: `python -m mypy`
- Corridas de la página: `python -m tara grabar`

## Mapa
- `src/tara/decision.py` decide; `control.py` es el ciclo; `registro.py` SQLite.
- `modelos.py` datos y validación; `habito.py` deriva; `estimacion.py`; `fao56.py`.
- `simulador.py`, `corridas.py`, `comparacion.py`, `panel.py`, `cli.py`.
- `web/` la página, sin dependencias: `app.js` estado y controles, `escena.js` la maceta en WebGL 2.
- La página lee `web/corridas/` (formato en `docs/corridas.md`).
- Probar la pantalla (con Playwright, fuera de CI): `python pruebas/recorrer_pantalla.py`.
- `docs/decisiones.md` cada decisión.

## Reglas
- El núcleo no usa reloj, red ni azar propio: la fecha y la semilla son argumentos.
- Ante la duda no se riega. Una entrada mala da un mensaje que dice qué dato y cómo corregirlo.
- Sin comentarios, salvo documentación. Todo en español; identificadores sin ñ ni tildes.
- Si cambia la comparación, actualiza las tablas del README.

Autonomía: 1
