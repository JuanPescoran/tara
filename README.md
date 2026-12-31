# Tara

[![CI](https://github.com/JuanPescoran/tara/actions/workflows/ci.yml/badge.svg)](https://github.com/JuanPescoran/tara/actions/workflows/ci.yml)

> **Cerrado el 31 de diciembre de 2026.** Se midió la siguiente idea, usarla con una balanza de cocina, en 200 macetas simuladas durante 90 días. Con balanza, 31 días de sed; con el dedo, 35; con una maceta con depósito, entre 2 y 7. Lo que seca una planta es olvidarse y viajar, y una balanza no arregla eso. El código queda como referencia; [el detalle](docs/decisiones.md#por-qué-se-cerró).

Riego que pesa la maceta: decide cuánto y cuándo regar por el peso, comprueba que el agua llegó, corrige sola una balanza que se corre y, si duda, no riega y lo dice. Es para quien cuida de 1 a 20 macetas y no quiere depender de la nube. El programa de la placa ya está escrito y probado con una placa simulada; **todavía no con una real**.

La tara es el peso del recipiente vacío, y también un árbol del Perú.

Nació de un proyecto universitario en grupo. Esta versión está escrita desde cero.

![La página de Tara: la balanza marca 77 g de más y Tara ya corrigió 69](docs/captura.png)

[Demo](https://juanpescoran.github.io/tara/) · **In English:** plant watering that weighs the pot instead of guessing from air humidity. It decides when and how much, then checks that the water arrived by weight; when it doubts the sensor it does not water and says why. A freshly drained pot always weighs the same, so the pot itself is used as the reference weight: that corrects load-cell drift and plant growth with no manual recalibration. Python standard library, a SQLite log that survives a power cut without watering twice, a simulator checked against FAO-56, and ESP32 firmware tested by running it against simulated pins, clock and scale. Not tested on real hardware yet.

## Cómo probarlo

Necesitas Python 3.11 o superior. Desde la carpeta del repositorio, igual en PowerShell y en Linux:

```
python -m pip install -e .
python -m tara simular --dias 7
python -m tara simular --dias 7 --falla manguera_suelta
python -m tara simular --dias 30 --falla deriva --gramos-deriva 3
python -m tara grabar
python -m tara servir
```

Si en Linux `pip` se niega a instalar, crea antes un entorno virtual con `python -m venv .venv` y actívalo.

`servir` abre en `http://127.0.0.1:8000/` la página, que reproduce las corridas grabadas: una maceta sobre su balanza con la luz del día, el tiempo que se arrastra y las fallas que se eligen (manguera suelta, sensor en cero, sensor pegado, me voy 7 días, la balanza que se corre y la planta que crece). `grabar` escribe las corridas en `web/corridas/` ([formato](docs/corridas.md)). La misma carpeta `web/` es la que se publica en GitHub Pages. La página no usa dependencias ni pide nada a internet.

Las fallas son `deposito_vacio`, `manguera_suelta`, `sensor_pegado`, `sensor_cero`, `corte_de_luz`, `maceta_levantada` y `deriva` (gramos por día con `--gramos-deriva`; la planta que crece va con `--crecimiento`); se escriben `tipo`, `tipo:hora` o `tipo:hora:duracion`.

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
- Dosis = gastado × (1 + lavado) = 150 × 1.1 = 165 mL, sin pasar del tope de las últimas 24 horas. El primer riego, y los que hagan falta para que drene, llevan más.
- Con una bomba de 8 mL/s son 20.62 segundos.
- A los 30 minutos de que la bomba para, el peso debe haber subido al menos el 60 % de 165 g, o sea 99 g. Si no, es `FALLA_DE_AGUA` y no vuelve a regar hasta que alguien confirme.

La respuesta es `REGAR`, `ESPERAR` o `NO_SE`. Es `NO_SE` cuando la última lectura tiene más de 2 horas, hay menos de 3 lecturas útiles, varían demasiado, el peso es imposible para esa maceta, el sensor repite el mismo valor durante 24 horas o quedó un riego a medias. Una lectura con hora futura se aparta, queda anotada en el registro y no bloquea. Un riego anotado con hora futura (reloj adelantado) sí bloquea hasta arreglar el reloj y usar `confirmar`. Antes de abrir la bomba se anota la intención en SQLite: si se apaga a mitad, ese riego queda dudoso y no se repite solo.

## La maceta sirve de pesa

Una balanza barata se corre unos gramos cada día y la planta crece. Las dos cosas engañan igual: el mismo peso ya no es la misma agua. La primera versión de Tara solo podía avisar, y avisaba tarde.

La salida es que **una maceta recién regada y ya escurrida siempre pesa lo mismo**. Si ese día marca 9 g de más, basta con mover 9 g los pesos `llena` y `marchita`. Tara lo hace sola, con estas condiciones:

- Solo si vio drenar: el peso llegó a un máximo al parar la bomba, bajó al menos 12 g y se quedó quieto media hora.
- Si un riego no llega a drenar, el siguiente lleva más agua para lograrlo. En un caso normal casi todos drenan sin ayuda.
- Un salto de más del 15 % del agua disponible (45 g en la maceta de ejemplo) no se corrige: lo dice y pide pesar a mano.
- Tus pesos no se tocan. `tara correcciones` muestra cada cambio y `--deshacer` los quita.

Días de sed en 60 días, maceta de ejemplo, promedio de 10 semillas:

| Qué pasa | Primera versión | Ahora |
|---|---|---|
| La balanza marca 3 g más cada día | 35.8 | 0.0 |
| 6 g más cada día | 47.7 | 13.9 |
| 15 g más cada día | 54.9 | 53.0 |
| 3 g menos cada día | 38.1 | 0.0 |
| 15 g menos cada día | 52.8 | 0.0 |
| La planta crece 5 g al día | 44.9 | 0.0 |

Más allá de unos 5 g al día la maceta ya no alcanza a drenar entre un riego y otro, y la corrección se pierde. Ahí queda el aviso por hábito: si pasó más del doble del intervalo habitual sin regar, o en 2 días se consumió menos de la mitad que antes, responde `NO_SE` con «pésala a mano o recalibra», y no se calla hasta regar, confirmar o cambiar los pesos.

```
python -m tara comparar --dias 60 --deriva 3 --solo-tara
```

## Conectar una de verdad

Un ESP32, una celda de carga con HX711, un relé y una bomba con su propia fuente. Copia [`firmware/main.py`](firmware/main.py) a la placa con MicroPython, ajusta ahí los pines, `CERO` y `CUENTAS_POR_GRAMO`, y en la computadora:

```
python -m pip install -e ".[placa]"
python -m tara cuidar albahaca --puerto COM3 --calibracion maceta.json --registro tara.db
python -m tara correcciones albahaca --registro tara.db --calibracion maceta.json
```

La bomba la apaga la placa, no la computadora: aunque se suelte el cable, para al tiempo pedido. La orden de bombear nunca se repite; si se pierde la respuesta, el riego queda dudoso hasta que alguien mire. El detalle está en [docs/protocolo.md](docs/protocolo.md).

## Comparación

Maceta simulada de ejemplo, 90 días, promedio de las semillas 1 a 10.

**Todo bien**

| Regla | Litros | Días de sed | Horas con estrés | Litros drenados |
|---|---|---|---|---|
| Tara | 5.93 | 0.0 | 4.0 | 0.54 |
| Tara, primera versión | 5.86 | 0.0 | 10.7 | 0.44 |
| Horario perfecto | 5.94 | 0.0 | 0.0 | 0.51 |
| Horario 30 % corto | 4.16 | 80.5 | 1924.0 | 0.00 |
| Horario 30 % largo | 7.72 | 0.0 | 0.0 | 2.29 |
| Humedad del aire | 6.33 | 5.3 | 165.7 | 1.00 |

**La balanza se corre 3 g al día**

| Regla | Litros | Días de sed | Horas con estrés | Litros drenados |
|---|---|---|---|---|
| Tara | 6.06 | 0.0 | 140.1 | 0.64 |
| Tara, primera versión | 2.12 | 65.8 | 1597.5 | 0.01 |
| Horario perfecto | 5.94 | 0.0 | 0.0 | 0.51 |
| Horario 30 % corto | 4.16 | 80.5 | 1924.0 | 0.00 |
| Horario 30 % largo | 7.72 | 0.0 | 0.0 | 2.29 |
| Humedad del aire | 6.33 | 5.3 | 165.7 | 1.00 |

**La planta crece 2 g al día**

| Regla | Litros | Días de sed | Horas con estrés | Litros drenados |
|---|---|---|---|---|
| Tara | 6.17 | 0.0 | 89.3 | 0.75 |
| Tara, primera versión | 3.29 | 52.7 | 1308.6 | 0.01 |
| Horario perfecto | 5.94 | 0.0 | 0.0 | 0.51 |
| Horario 30 % corto | 4.16 | 80.5 | 1924.0 | 0.00 |
| Horario 30 % largo | 7.72 | 0.0 | 0.0 | 2.29 |
| Humedad del aire | 6.33 | 5.3 | 165.7 | 1.00 |

Qué dice:

- **Tara no le gana a un horario perfecto.** Gastan casi lo mismo (5.93 y 5.94 L) y el horario tiene menos horas de estrés. Pero ese horario usa el consumo exacto de la maceta simulada, un dato que en la vida real no se tiene. Con 30 % de error, o deja sed o tira agua.
- **Con la balanza corriéndose, la primera versión dejaba 66 días de sed de 90. Ahora, 0.0**, aunque con 140 horas de estrés leve. Con la planta que crece, 0.0 días y 89 horas.
- A los horarios les da igual lo que le pase a la balanza, porque no pesan.

Las reglas y las medidas están definidas en [docs/decisiones.md](docs/decisiones.md). Las cifras salen de `python -m tara comparar --publicar web/comparacion.json`, y CI las vuelve a calcular.

## Cómo se comprobó

```
python -m pip install --require-hashes -r requisitos-dev.txt
python -m pytest
python -m mypy
```

Las corridas de 90 días van aparte, con `python -m pytest -m larga`, y tardan varios minutos.

- [FAO-56, ejemplo 37](https://www.fao.org/4/x0490e/x0490e0e.htm): 160 mm disponibles, p 0.40, 55 mm agotados y 6 mm/día sin riego dan al día 10 Ks 0.62 y 104.5 mm. El módulo `fao56` da lo mismo, y el simulador queda a menos de 2 mm.
- [Universidad de California, S. Tjosvold, 2015](https://ucnfanews.ucanr.edu/Articles/Regional_Report_Santa_Cruz_Monterey_Cos/Summer_2015_-_A_simple_approach_to_knowing_when_to_irrigate_ornamental_potted_crops/): con 300 mL disponibles se riega al perder la mitad, y se añade a menudo 10 a 15 % para lavar. Tara da 165 mL con 10 % y 172.5 mL con 15 %.
- Propiedades con casos al azar: no se pasa el tope de 24 horas, sin `REGAR` la dosis es cero, un sensor en cero no riega y el agua del simulador se conserva.
- Alguien pone una piedra en la maceta: una de 40 g se corrige sola en el siguiente riego que drena; una de 100 g se avisa el mismo día.
- Corte entre la intención y el final, incluido un proceso matado.
- El firmware se prueba corriendo su propio archivo con pines, reloj y HX711 simulados: una semana entera de riegos pasa por él, y también cables que se sueltan, respuestas que se pierden y una computadora que desaparece con la bomba abierta.

Para comprobar la página hace falta Playwright con Chromium (no corre en CI):

```
python -m tara grabar
python pruebas/recorrer_pantalla.py
```

## Límites

- **No se probó con hardware.** El programa de la placa está probado con un puerto simulado; todavía no con una placa. Un relé pegado o una manguera rota no los detiene ningún programa: usa un depósito que no pueda inundar nada.
- Hace falta una celda de carga por maceta.
- **Una balanza que marca más de unos 5 g de más cada día puede secar la planta antes de que Tara avise.** Los primeros días, sin hábito que comparar, no hay aviso.
- La referencia supone que, al drenar, la tierra quedó llena. Si está tan seca que el agua pasa de largo, o si la maceta se queda parada en un plato con agua, la corrección sale mal.
- Corrige el peso de la planta que crece, pero no que ahora beba más o que las raíces ocupen el sitio del agua. Vuelve a pesar a mano de vez en cuando: el aviso sale a los 60 días.
- Hallar el punto marchito estresa la planta: empieza con un valor prudente.
- La comparación sale de un simulador hecho para este proyecto, que usa el mismo `p` que Tara. No prueba nada sobre macetas reales.
- No distingue una mano apoyada o la maceta levantada a medias si el peso sigue en el rango posible y estable. La lluvia también engaña.
- El tope y los plazos dependen de que el reloj esté bien.
- Tras una falla confirmada, lo pedido a la bomba sigue contando en el tope de esas 24 horas.
- Un solo proceso por maceta. Si dos comparten registro, el segundo puede marcar dudoso el riego del primero.
- El panel reproduce corridas grabadas; no muestra tu registro.
- La maceta en 3D necesita WebGL 2; sin él se ven las decisiones y la curva. La balanza del dibujo baja mucho más de lo real para que se note.
- La página se comprobó con Chromium y un celular simulado, no en un teléfono real.

## Licencia

[MIT](LICENSE). La letra de la página es [Bricolage Grotesque](web/letras/LICENCIA-bricolage.txt), licencia SIL OFL 1.1, del paquete `@fontsource-variable/bricolage-grotesque`.
