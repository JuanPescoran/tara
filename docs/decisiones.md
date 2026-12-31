# Decisiones

Propuestas de Claude al construir el núcleo; se pueden cambiar.

| Qué | Por qué | Descartado |
|---|---|---|
| «Tope diario» son las últimas 24 horas | Con día de calendario se podría regar el doble alrededor de medianoche | Reiniciar a las 00:00 |
| Se usa la mediana de hasta 5 lecturas de las últimas 2 horas, posteriores al último riego | Un valor suelto no decide y no se mezclan pesos de antes del riego | La última lectura; el promedio |
| Dispersión alta: diferencia mayor que 10 g o que el 5 % del disponible | Por encima del ruido y de la evaporación entre lecturas | Desviación estándar, menos fácil de explicar |
| Peso posible: desde max(marchita − 0.5·disponible, 0.5·marchita) hasta llena + 0.5·disponible | Deja pasar una planta muy seca o recién regada y rechaza el cero y la maceta levantada | Rechazar todo lo menor que `marchita` |
| Sensor pegado: 3 o más lecturas idénticas que cubren 24 horas | Es la definición del encargo | Detectarlo antes, con falsas alarmas en básculas de poca resolución |
| El agua llegó si la mediana de las últimas 3 lecturas de los 30 minutos sube el 60 % de lo pedido; el plazo corre desde que la bomba debió parar (ml / caudal), y se rechaza un caudal que tarde más de 30 minutos en la mayor dosis | El ruido de una lectura no basta | Aceptar la primera lectura que suba |
| Dosis mínima: 10 mL o el 5 % del disponible | Menos que eso se confunde con ruido y evaporación y daría falsas fallas | Regar cualquier resto del tope |
| Un riego a medias o sin lecturas para comprobarlo queda dudoso hasta que alguien confirme | No se sabe cuánta agua entró | Deducirlo del peso al volver |
| Un riego fallido o dudoso cuenta en el tope | Puede que parte del agua haya llegado | Descontarlo al confirmar |
| Una lectura futura se aparta; un riego futuro bloquea hasta `confirmar` | Una lectura mala no debe parar el riego; un riego mal fechado puede haber sido reciente | Borrar el registro; reescribir su fecha |
| La maceta recién drenada es la pesa de referencia | Llena y escurrida siempre pesa lo mismo; sirve para la balanza que se corre y para la planta que crece | Una pesa patrón que no hay; recalibrar a mano cada mes |
| Solo se corrige si se vio drenar: un máximo al parar la bomba, una bajada de 12 g o más (4 % del disponible) y 30 minutos quieta | Sin esa firma no se sabe si la maceta estaba llena | Deducirlo de la dosis: una manguera que salpica daría lo mismo |
| El agua de más para drenar es 0 si los riegos normales alcanzan; si uno no drena, el siguiente lleva 25 % más, luego 50 % y 75 %; el primero de todos lleva 25 % | En un caso normal casi todos los riegos ya drenan: cuesta 2 % de agua. Con un valor fijo de 20 % la corrección se perdía y había 22 días de sed en 60 | Forzarla cada N riegos |
| Se corrige hasta el 15 % del disponible por vez | Con 10 %, una balanza que bajaba 15 g al día se pasaba del tope y dejaba de corregirse | Sin tope: una piedra o una mano se tomarían por deriva |
| Al corregir más de la mitad del disponible pide pesar a mano, y sigue corrigiendo | Tanto cambio merece una mirada, pero parar secaría la planta | Detenerse |
| La corrección no toca los pesos anotados a mano; vive en el registro y se deshace con `correcciones --deshacer` | La persona puede ver y revertir lo que Tara decidió sola | Reescribir el archivo de calibración |
| Riega antes si el límite se cruza antes de la próxima lectura, con el ritmo de los últimos 3 días | Baja las horas de estrés sin gastar más: cada riego es un poco menor | Regar siempre 5 g antes |
| Duda por hábito: doble del intervalo, o medio consumo en 2 días contra la mediana de hasta 8 días antes, solo cuando el peso dice no regar | Es lo que queda cuando la corrección no alcanza; nunca frena un riego que el peso pide | Bloquear |
| La duda queda abierta hasta que riegue, alguien confirme o cambien los pesos | Con +15 g al día el aviso se apagaba solo a los 8 días, porque la sed se volvía lo habitual | Recalcularla en cada vuelta, como en la primera versión |
| La calibración vencida avisa y no bloquea | Dejar de regar por fecha secaría una maceta sana | `NO_SE` a los 60 días |
| Comando extra `confirmar` | El bloqueo necesita una salida | Borrar el registro |
| Dosis redondeada hacia abajo a 0.1 mL | Nunca pasa el tope y permite 172.5 mL | Redondeo al más cercano |
| El panel sirve archivos estáticos y graba las corridas si faltan | La misma página vale para GitHub Pages | Una API sobre el registro |
| La orden de bombear nunca se reintenta | Si se pierde la respuesta, pudo salir agua: el riego queda dudoso | Reintentar, como con el peso |
| La placa apaga la bomba con su temporizador y tiene un máximo propio | La computadora puede colgarse o soltarse el cable | Mandar «encender» y «apagar» desde la computadora |
| Protocolo de texto con comprobación XOR | Se lee en cualquier terminal serie y detecta una línea alterada | Binario; JSON |
| La placa se prueba corriendo su mismo programa con pines, reloj y HX711 simulados | Un doble escrito aparte puede comportarse distinto que el firmware | Solo simular las respuestas |
| `pyserial` es opcional | Simular y ver la página no lo necesita | Dependencia fija |
| Las cifras de la comparación se suben en `web/comparacion.json` y CI las vuelve a calcular aparte | Tardan minutos y la página no debe esperar | Calcularlas en cada publicación |
| Las corridas se generan y no se suben | Salen iguales con la misma semilla | Guardar los JSON en Git |
| `hypothesis` y `mypy` solo para desarrollo | Propiedades con casos al azar y comprobación de tipos; la biblioteca estándar no los trae | Generar casos a mano |
| `setuptools` para construir, fijado en `requisitos-dev.txt` | Instalar con candado y sin descargar otra cosa | Otro constructor |

## Simulador

- Evapora por día el 20 % del disponible, por un factor de clima de 0.6 a 1.4 sorteado con la semilla, un ciclo de día y noche (de 0.2 a 1.8) y el Ks de FAO-56.
- Lo que pasa de `llena` drena a la mitad cada 5 minutos.
- Ruido de la balanza: desviación de 1 g.
- El Ks usa el mismo `p` de la calibración.
- La falla `deriva` suma a la lectura los gramos por día desde que empieza.
- El crecimiento suma gramos al peso real; no cambia cuánta agua cabe ni cuánta gasta la planta.

## Comparación

Misma maceta, mismas semillas y mismo clima para todas las reglas. Empiezan con el 80 % del disponible. A los horarios y a la humedad les da igual que la balanza se corra o que la planta pese más.

- **Horario fijo:** cada día a las 07:00 da el consumo medio diario por (1 + lavado). El corto y el largo dan 30 % menos y 30 % más.
- **Tara, primera versión:** decide solo con los pesos anotados a mano, sin corregirse ni adelantarse.
- **Humedad del aire:** a las 12:00, si la humedad relativa simulada está bajo 50 %, da 1.5 veces esa dosis.
- **Días de sed:** días con Ks medio menor que 0.9.
- **Horas con estrés:** tiempo con Ks menor que 1.

El umbral de 50 % y la dosis de 1.5 veces son elecciones de este proyecto, no de una norma. Otros valores darían otros resultados.

## Pantalla

| Qué | Por qué | Descartado |
|---|---|---|
| HTML, CSS y JavaScript sin dependencias ni compilación | La página es una sola pantalla | React y Vite; three.js |
| La maceta se calcula en WebGL 2 con sombras, escrito a mano | La luz cambia con la hora de la corrida; una foto fija no sirve | Fotos de Blender; dibujo en SVG |
| La balanza del dibujo baja mucho más de lo real | 150 g no se verían; la página lo dice | Escala real |
| La página y el README leen las cifras de `comparacion.json` | Que la página no tenga números copiados a mano | Escribirlas en el HTML |
| Las corridas `deriva` y `crecimiento` duran 35 días | Se ven varias correcciones seguidas | 7 días, donde no se vería nada |
| La curva dibuja el agua real y no el peso | Si la planta crece, el mismo peso ya no es la misma agua | El peso |
| La letra va dentro del repositorio | Cero llamadas a internet | Google Fonts |
| CSP en `<meta>` sin `unsafe-inline` | El texto de un archivo nunca se ejecuta | Sin política |

## Por qué se cerró

La regla se escribió antes de medir: acertar 1.5 veces lo que ya se puede hacer gratis, o fallar un tercio menos, y que no exista ya. Se midió la siguiente idea, usarla con una balanza de cocina, en 200 macetas simuladas durante 90 días. Con balanza, 31 días de sed; con el dedo, 35; con una maceta con depósito, entre 2 y 7. Lo que seca una planta es olvidarse y viajar, y una balanza no arregla eso.

Se mira cada 3 días, se olvida 1 de cada 5 veces y hay un viaje de 10 días. El dedo se equivoca en ±20 %; con ±40 % son 38 días. El depósito guarda una o dos veces el agua de la maceta. Límite: es un simulador, y no se midió la versión con bomba, que sí riega sola. Una sola corrida.
