# tara

Riego de macetas que decide por el peso. Python 3.11+, solo biblioteca estándar en ejecución.

## Comandos
- Instalar: `python -m pip install --require-hashes -r requisitos-dev.txt`
- Instalar el paquete: `python -m pip install --no-deps --no-build-isolation -e .`
- Pruebas: `python -m pytest`; las de 90 días, `python -m pytest -m larga` (minutos)
- Tipos: `python -m mypy`
- Corridas de la página: `python -m tara grabar`
- Cifras de la comparación: `python -m tara comparar --publicar web/comparacion.json` (minutos)

## Mapa
- `src/tara/decision.py` decide; `control.py` es el ciclo; `registro.py` SQLite.
- `referencia.py` corrige la balanza con la maceta recién drenada.
- `serie.py` habla con la placa; `firmware/main.py` es su programa; `cuidado.py` da las vueltas; `docs/protocolo.md`.
- `modelos.py` datos y validación; `habito.py` consumo y dudas; `estimacion.py`; `fao56.py`.
- `simulador.py`, `corridas.py`, `comparacion.py`, `panel.py`, `cli.py`.
- `web/` la página, sin dependencias: `app.js` estado y controles, `escena.js` la maceta en WebGL 2.
- La página lee `web/corridas/` (formato en `docs/corridas.md`).
- Probar la pantalla (con Playwright, fuera de CI): `python pruebas/recorrer_pantalla.py`.
- `docs/decisiones.md` cada decisión.

## Reglas
- El núcleo no usa reloj, red ni azar propio: la fecha y la semilla son argumentos.
- Ante la duda no se riega. Una entrada mala da un mensaje que dice qué dato y cómo corregirlo.
- Sin comentarios, salvo documentación. Todo en español; identificadores sin ñ ni tildes.
- Si cambia una decisión, publica la comparación otra vez y copia las tablas al README.
- La bomba se apaga en la placa, no en la computadora. Una orden de bombear nunca se reintenta.
- Los pesos anotados a mano no se tocan: las correcciones van aparte en el registro y se pueden deshacer.

Autonomía: 1
