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
| Deriva: se avisa por el hábito (doble del intervalo, o medio consumo en 2 días contra la mediana de hasta 8 días antes), solo cuando el peso dice no regar | La balanza sola no puede medirla; así el aviso nunca frena un riego que el peso pide | Comparar contra un peso patrón que no hay |
| El aviso de deriva no queda fijado | Se quita al regar o recalibrar, sin otro estado que guardar | Bloqueo hasta confirmar, que alargaría las falsas alarmas |
| La calibración vencida avisa y no bloquea | Dejar de regar por fecha secaría una maceta sana | `NO_SE` a los 60 días |
| Comando extra `confirmar` | El bloqueo necesita una salida | Borrar el registro |
| Dosis redondeada hacia abajo a 0.1 mL | Nunca pasa el tope y permite 172.5 mL | Redondeo al más cercano |
| El panel sirve archivos estáticos y graba las corridas si faltan | La misma página vale para GitHub Pages | Una API sobre el registro |
| Las corridas se generan y no se suben | Salen iguales con la misma semilla | Guardar los JSON en Git |
| `hypothesis` y `mypy` solo para desarrollo | Propiedades con casos al azar y comprobación de tipos; la biblioteca estándar no los trae | Generar casos a mano |
| `setuptools` para construir, fijado en `requisitos-dev.txt` | Instalar con candado y sin descargar otra cosa | Otro constructor |

## Simulador

- Evapora por día el 20 % del disponible, por un factor de clima de 0.6 a 1.4 sorteado con la semilla, un ciclo de día y noche (de 0.2 a 1.8) y el Ks de FAO-56.
- Lo que pasa de `llena` drena a la mitad cada 5 minutos.
- Ruido de la balanza: desviación de 1 g.
- El Ks usa el mismo `p` de la calibración.
- La falla `deriva` suma a la lectura los gramos por día desde que empieza.

## Comparación

Misma maceta, mismas semillas y mismo clima para las tres reglas. Empiezan con el 80 % del disponible.

- **Horario fijo:** cada día a las 07:00 da el consumo medio diario por (1 + lavado). `--veces-horario` multiplica esa dosis.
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
| Las cifras de la comparación las escribe `grabar` en `comparacion.json` | Que la página no tenga números copiados a mano | Escribirlas en el HTML |
| La corrida `deriva` dura 35 días | El aviso sale cerca del día 29 | 7 días, donde no se vería nada |
| La letra va dentro del repositorio | Cero llamadas a internet | Google Fonts |
| CSP en `<meta>` sin `unsafe-inline` | El texto de un archivo nunca se ejecuta | Sin política |
