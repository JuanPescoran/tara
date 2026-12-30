# Tara

[![CI](https://github.com/JuanPescoran/tara/actions/workflows/ci.yml/badge.svg)](https://github.com/JuanPescoran/tara/actions/workflows/ci.yml)

Riego que pesa la maceta: decide cuánto y cuándo regar por el peso, comprueba que el agua llegó y, si duda del sensor, no riega y lo dice. Es para quien cuida de 1 a 20 macetas y no quiere depender de la nube. Hoy funciona solo con una maceta simulada.

La tara es el peso del recipiente vacío, y también un árbol del Perú.

Nació de un proyecto universitario en grupo. Esta versión está escrita desde cero.

![La página de Tara: la maceta sobre su balanza y el aviso de que el agua no llegó](docs/captura.png)

[Demo](https://juanpescoran.github.io/tara/) · **In English:** plant watering that weighs the pot instead of guessing from air humidity. It decides when and how much, then checks that the water arrived by weight; when it doubts the sensor it does not water and says why. Python standard library, SQLite log that survives a power cut without watering twice, and a simulator checked against FAO-56. Not tested on hardware yet.

## Cómo probarlo

Necesitas Python 3.11 o superior. Desde la carpeta del repositorio, igual en PowerShell y en Linux:

```
python -m pip install -e .
python -m tara simular --dias 7
python -m tara simular --dias 7 --falla manguera_suelta
python -m tara comparar
python -m tara grabar
python -m tara servir
```

Si en Linux `pip` se niega a instalar, crea antes un entorno virtual con `python -m venv .venv` y actívalo.

`servir` abre en `http://127.0.0.1:8000/` la página, que reproduce las corridas grabadas: una maceta sobre su balanza con la luz del día, el tiempo que se arrastra y las fallas que se eligen (manguera suelta, sensor en cero, sensor pegado, me voy 7 días y la balanza que se corre). `grabar` escribe las corridas en `web/corridas/` ([formato](docs/corridas.md)); la primera vez tarda cerca de un minuto porque calcula la comparación. La misma carpeta `web/` es la que se publica en GitHub Pages. La página no usa dependencias ni pide nada a internet.

Las fallas son `deposito_vacio`, `manguera_suelta`, `sensor_pegado`, `sensor_cero`, `corte_de_luz`, `maceta_levantada` y `deriva` (gramos por día con `--gramos-deriva`); se escriben `tipo`, `tipo:hora` o `tipo:hora:duracion`.

Para guardar el registro y confirmar después de una falla:

```
python -m tara simular --registro tara.db --falla deposito_vacio
python -m tara confirmar simulada --registro tara.db
```

Para tu maceta, guarda esto como `maceta.json` y pásalo con `--calibracion maceta.json`:

```json
{"llena": 1500, "marchita": 1200, "p": 0.5, "lavado": 0.1, "tope_diario_ml": 400, "caudal_ml_s": 8, "calibrada_el": "2026-12-30"}
```

| Dato | Qué es | Límites |
|---|---|---|
| `calibrada_el` | Día en que pesaste `llena` y `marchita`. A los 60 días avisa `RECALIBRAR` y sigue regando | Obligatorio en el archivo |
| `llena` | Gramos con la tierra regada y ya drenada | Al menos 20 g más que `marchita` |
| `marchita` | Gramos en el límite seco que aceptas. Empieza con un valor prudente | Mayor que 0 |
| `p` | Fracción del agua que dejas gastar antes de regar (0.5 si no la pones) | 0.1 a 0.9 |
| `lavado` | Agua de más para arrastrar sales (0.1 si no lo pones) | 0 a 0.3 |
| `tope_diario_ml` | Máximo en 24 horas | Al menos la dosis mínima: 10 mL o el 5 % del disponible |
| `caudal_ml_s` | mL por segundo de la bomba, medido | 0.01 a 500, y la mayor dosis posible (hasta `tope_diario_ml`) debe salir en 30 minutos o menos |

## El cálculo

Se toma 1 g de agua como 1 mL.

- Disponible = llena − marchita = 1500 − 1200 = 300 g.
- Gastado = llena − peso = 1500 − 1350 = 150 g.
- Se riega si gastado ≥ p × disponible = 0.5 × 300 = 150 g. Toca regar.
- Dosis = gastado × (1 + lavado) = 150 × 1.1 = 165 mL, sin pasar del tope de las últimas 24 horas.
- Con una bomba de 8 mL/s son 20.62 segundos.
- A los 30 minutos de que la bomba para, el peso debe haber subido al menos el 60 % de 165 g, o sea 99 g. Si no, es `FALLA_DE_AGUA` y no vuelve a regar hasta que alguien confirme.

La respuesta es `REGAR`, `ESPERAR` o `NO_SE`. Es `NO_SE` cuando la última lectura tiene más de 2 horas, hay menos de 3 lecturas útiles, varían demasiado, el peso es imposible para esa maceta, el sensor repite el mismo valor durante 24 horas o quedó un riego a medias. Una lectura con hora futura se aparta, queda anotada en el registro y no bloquea. Un riego anotado con hora futura (reloj adelantado) sí bloquea hasta arreglar el reloj y usar `confirmar`. Antes de abrir la bomba se anota la intención en SQLite: si se apaga a mitad, ese riego queda dudoso y no se repite solo.

## Si la balanza se descalibra

Con la balanza sola no se puede medir la deriva. Tara avisa por lo que sí ve: cuando el peso dice que no toca regar, pero pasó más del doble del intervalo habitual entre riegos, o en 2 días se consumió menos de la mitad que antes, responde `NO_SE` con «pésala a mano o recalibra». Se calla al regar o al cambiar `calibrada_el`.

Medido en la maceta de ejemplo, 90 días, semillas 1 a 10, con la deriva empezando el día 15:

| Deriva | Cuándo avisa | Cuándo empieza la sed de verdad |
|---|---|---|
| +3 g por día | 25 a 40 días después, con `NO_SE` | 10 a 12 días después: **avisa tarde** |
| +15 g por día | 1 a 9 días después, con `NO_SE` | 2 a 5 días después: a veces tarde |

Sed de verdad quiere decir que el peso real baja de 1320 g. Con deriva negativa (−3 y −15 g por día, semillas 1 a 3) no sale ese aviso: unos 19 y 4 días después de empezar aparece `FALLA_DE_AGUA`, que pide revisar también la balanza.

Falsas alarmas sin fallas: en 9 de las 10 semillas, ninguna; en la semilla 10, una el día 5 que dura medio día. Con `p` 0.1 (riega varias veces al día) la semilla 1 tuvo avisos cortos desde el día 15.

```
python -m tara simular --dias 90 --semilla 1 --falla deriva:336 --gramos-deriva 3
python -m tara simular --dias 90 --semilla 10
```

## Comparación

`python -m tara comparar`: maceta simulada de ejemplo, 30 días, promedio de las semillas 1 a 10.

| Regla | Litros | Días de sed | Horas con estrés | Litros drenados |
|---|---|---|---|---|
| Tara | 1.95 | 0.0 | 3.6 | 0.15 |
| Horario fijo | 1.98 | 0.0 | 0.0 | 0.16 |
| Humedad del aire | 2.19 | 0.7 | 21.4 | 0.38 |

Con estos datos **Tara no le gana al horario fijo bien ajustado**: gastan casi lo mismo y el horario tiene menos horas de estrés. Pero ese horario usa el consumo medio exacto de la maceta simulada, un dato que en la vida real no se tiene. Si se equivoca en 30 %:

| Horario fijo | Litros | Días de sed | Horas con estrés | Litros drenados |
|---|---|---|---|---|
| `--veces-horario 0.7` | 1.39 | 21.2 | 521.3 | 0.00 |
| `--veces-horario 1.3` | 2.57 | 0.0 | 0.0 | 0.75 |

Las reglas y las medidas están definidas en [docs/decisiones.md](docs/decisiones.md).

## Cómo se comprobó

```
python -m pip install --require-hashes -r requisitos-dev.txt
python -m pytest
python -m mypy
```

- [FAO-56, ejemplo 37](https://www.fao.org/4/x0490e/x0490e0e.htm): 160 mm disponibles, p 0.40, 55 mm agotados y 6 mm/día sin riego dan al día 10 Ks 0.62 y 104.5 mm. El módulo `fao56` da lo mismo, y el simulador queda a menos de 2 mm.
- [Universidad de California, S. Tjosvold, 2015](https://ucnfanews.ucanr.edu/Articles/Regional_Report_Santa_Cruz_Monterey_Cos/Summer_2015_-_A_simple_approach_to_knowing_when_to_irrigate_ornamental_potted_crops/): con 300 mL disponibles se riega al perder la mitad, y se añade a menudo 10 a 15 % para lavar. Tara da 165 mL con 10 % y 172.5 mL con 15 %.
- Propiedades con casos al azar: no se pasa el tope de 24 horas, sin `REGAR` la dosis es cero, un sensor en cero no riega y el agua del simulador se conserva.
- Corte entre la intención y el final, incluido un proceso matado.

Para comprobar la página hace falta Playwright con Chromium (no corre en CI):

```
python -m tara grabar
python pruebas/recorrer_pantalla.py
```

## Límites

- **No se probó con hardware.** Solo hay balanza y bomba simuladas; para usar unas reales hay que escribir los adaptadores `Balanza` y `Bomba`, y el programa que llame a `ciclo` cada pocos minutos.
- Hace falta una celda de carga por maceta.
- La planta crece y cambia el peso: hay que recalibrar. El aviso sale a los 60 días, haya crecido o no.
- **Una balanza que deriva puede secar la planta antes de que Tara avise** (ver «Si la balanza se descalibra»). Pesa a mano de vez en cuando. Los primeros días, sin hábito que comparar, no hay aviso.
- Hallar el punto marchito estresa la planta: empieza con un valor prudente.
- La comparación sale de un simulador hecho para este proyecto, que usa el mismo `p` que Tara. No prueba nada sobre macetas reales.
- No distingue una mano apoyada o la maceta levantada a medias si el peso sigue en el rango posible y estable. Lluvia o un plato con agua también engañan.
- El tope y los plazos dependen de que el reloj esté bien.
- Tras una falla confirmada, lo pedido a la bomba sigue contando en el tope de esas 24 horas.
- Un solo proceso por maceta. Si dos comparten registro, el segundo puede marcar dudoso el riego del primero.
- El panel reproduce corridas grabadas; no muestra tu registro.
- La maceta en 3D necesita WebGL 2; sin él se ven las decisiones y la curva. La balanza del dibujo baja mucho más de lo real para que se note.
- La página se comprobó con Chromium y un celular simulado, no en un teléfono real.

## Licencia

[MIT](LICENSE). La letra de la página es [Bricolage Grotesque](web/letras/LICENCIA-bricolage.txt), licencia SIL OFL 1.1, del paquete `@fontsource-variable/bricolage-grotesque`.
