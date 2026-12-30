# Formato de las corridas

`python -m tara grabar [--destino web/corridas] [--semilla 7]` escribe 7 días simulados por escenario (35 en `deriva` y `crecimiento`). Con la misma semilla salen los mismos archivos. No se suben al repositorio: se generan.

`indice.json` es una lista de `{"id", "titulo", "archivo"}`. Los escenarios son `normal`, `manguera_suelta`, `sensor_cero`, `sensor_pegado`, `viaje`, `deriva` y `crecimiento`.

Las cifras de la comparación no salen de aquí: están en `web/comparacion.json`, que sí se sube.

## Cada corrida

| Campo | Contenido |
|---|---|
| `version` | 2 |
| `id`, `titulo`, `descripcion` | Textos del escenario |
| `semilla` | La usada |
| `inicio` | Fecha ISO del minuto 0, sin zona |
| `paso_minutos` | 10 |
| `calibracion` | `llena`, `marchita`, `p`, `lavado`, `tope_diario_ml`, `caudal_ml_s` |
| `agua_de_riego` | Gramos de agua a los que toca regar |
| `crecimiento_dia` | Gramos que gana la planta cada día |
| `fallas` | `[{tipo, desde_min, hasta_min}]` |
| `resumen` | `riegos`, `bombeado_ml`, `drenado_ml` |
| `fotogramas` | Uno cada 10 minutos (1008 en 7 días) |
| `correcciones` | `[{t, gramos, estado}]`: cuánto mueve Tara los pesos desde ese minuto. `estado` es `aplicada`, `rara` (salto grande, no se aplica) o `deshecha` |
| `decisiones` | Solo cuando cambia la decisión, y en cada riego |

## Fotograma

`{"t": 2050, "agua": 314.6, "peso": 1514.6, "lectura": 1349.8, "luz": 0.887}`

- `t`: minutos desde `inicio`. El fotograma de una decisión es `t / paso_minutos`.
- `agua`: agua real en la maceta, en gramos, después de regar si en ese paso se regó.
- `peso`: peso real en gramos, con lo que creció la planta.
- `lectura`: lo que marcó la balanza antes de regar, con ruido y fallas. `null` si no hay luz eléctrica.
- `luz`: de 0 (noche) a 1 (mediodía).

## Decisión

Vale desde su `t` hasta la siguiente. El motivo y los números son los de ese primer momento.

| Campo | Contenido |
|---|---|
| `t` | Minuto |
| `accion` | `REGAR`, `ESPERAR`, `NO_SE` o `APAGADO` (corte de luz) |
| `codigo` | `regar`, `humedad_suficiente`, `comprobando`, `falla_de_agua`, `riego_dudoso`, `tope_diario`, `dosis_minima`, `deriva`, `sin_lecturas`, `lectura_vieja`, `pocas_lecturas`, `peso_imposible`, `sensor_pegado`, `dispersion`, `reloj`, `ocupada`, `sin_luz` |
| `alerta` | `null`, `FALLA_DE_AGUA`, `RIEGO_DUDOSO`, `REVISAR_BALANZA` o `RECALIBRAR` |
| `motivo` | Frase para mostrar |
| `ml`, `segundos` | 0 salvo en `REGAR` |
| `numeros` | Según el caso: `disponible_g`, `umbral_gastado_g`, `usado_24h_ml`, `tope_diario_ml`, `lecturas`, `dispersion_g`, `peso_g`, `gastado_g`, `adelanto_g`, `dosis_sin_tope_ml`, `lecturas_descartadas`. Puede venir vacío |
| `proximo_riego` | Fecha ISO estimada o `null` si no hay datos suficientes |
