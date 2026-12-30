# Protocolo del puerto serie

La computadora habla con la placa por USB a 115200 baudios. Cada mensaje es una línea de texto: el contenido, un asterisco, dos cifras hexadecimales de comprobación y un salto de línea.

```
P*50
P 1350.4*6D
```

La comprobación es el XOR de los bytes que van antes del asterisco. Una línea que no cuadra se descarta.

| La computadora manda | La placa contesta | Qué significa |
|---|---|---|
| `P` | `P 1350.4` | Peso en gramos |
| `B 20620` | `I 20620` y, al parar, `F 20620` | Bombea esos milisegundos. `I`: empezó. `F`: terminó |
| | `E ocupada` | Ya está bombeando |
| | `E largo` | Pide más del máximo de la placa |
| | `E balanza` | El HX711 no contesta |
| | `E orden` | No entendió la línea |

## Reglas

- **La orden de bombear se manda una sola vez.** Si la respuesta se pierde, no se sabe si salió agua: Tara deja ese riego dudoso y no lo repite hasta que alguien confirme. El peso sí se vuelve a pedir, hasta tres veces.
- **La placa apaga la bomba sola**, con un temporizador propio, a los milisegundos pedidos y nunca después de `MAXIMO_MS`, aunque la computadora se cuelgue o se suelte el cable. Si el que se cuelga es el programa de la placa, el perro guardián la reinicia a los 8 segundos, y al arrancar la bomba queda apagada.
- `MAXIMO_MS` en la placa debe ser mayor que tu mayor dosis entre el caudal: 400 mL a 8 mL/s son 50 segundos.

## Conexiones

| Pin del ESP32 | A dónde va |
|---|---|
| 26 | IN del relé de la bomba |
| 32 | DT del HX711 |
| 33 | SCK del HX711 |

Son los de `firmware/main.py` y se cambian ahí. La bomba lleva su propia fuente: el ESP32 solo mueve el relé. `CERO` y `CUENTAS_POR_GRAMO` salen de leer la balanza vacía y con un peso conocido.
