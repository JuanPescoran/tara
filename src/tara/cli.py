import argparse
import json
import sqlite3
import sys
import webbrowser
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import NoReturn

from tara.comparacion import REGLAS, comparar, publicada
from tara.control import calibracion_vigente, deshacer_correccion
from tara.corridas import INICIO, MACETA_DE_EJEMPLO, grabar, simular
from tara.cuidado import cuidar
from tara.modelos import Calibracion, ErrorDeDatos, leer_calibracion
from tara.panel import crear_servidor
from tara.registro import Registro
from tara.serie import ErrorDePlaca, Placa, abrir
from tara.simulador import Falla, TipoFalla


class _Analizador(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        for ingles, castellano in (
            ("the following arguments are required", "faltan estos datos"),
            ("unrecognized arguments", "no conozco"),
            ("invalid choice", "opción no válida"),
            ("choose from", "elige entre"),
            ("expected one argument", "necesita un valor"),
            ("argument ", "dato "),
            ("invalid int value", "debe ser un número entero y llegó"),
            ("invalid float value", "debe ser un número y llegó"),
        ):
            message = message.replace(ingles, castellano)
        self.exit(2, f"Error: {message}\nAyuda: {self.prog} --help\n")


def _falla(texto: str) -> Falla:
    tipo, *horas = texto.split(":")
    try:
        desde, *duracion = [float(h) for h in horas] or [0.0]
        hasta = desde + duracion[0] if duracion else float("inf")
        if len(duracion) > 1 or not (desde >= 0 and hasta > desde):
            raise ValueError
        return Falla(TipoFalla(tipo), desde * 60, hasta * 60)
    except ValueError:
        tipos = ", ".join(TipoFalla)
        raise argparse.ArgumentTypeError(
            f"'{texto}' no es una falla. Escribe tipo o tipo:hora o tipo:hora:duracion, "
            f"con horas positivas. Tipos: {tipos}."
        ) from None


def _semillas(texto: str) -> list[int]:
    try:
        return [int(s) for s in texto.split(",")]
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"'{texto}' no sirve: escribe enteros separados por comas, como 1,2,3."
        ) from None


def _fecha(texto: str) -> datetime:
    try:
        return datetime.fromisoformat(texto)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"'{texto}' no es una fecha: escríbela como 2026-01-05."
        ) from None


def _calibracion(ruta: Path | None) -> Calibracion:
    if ruta is None:
        return MACETA_DE_EJEMPLO
    return leer_calibracion(ruta.read_text(encoding="utf-8-sig"))


def _analizador() -> argparse.ArgumentParser:
    raiz = _Analizador(prog="tara", description="Riego de macetas que decide por el peso.")
    ordenes = raiz.add_subparsers(dest="orden", required=True, metavar="orden")

    s = ordenes.add_parser("simular", help="corre Tara sobre una maceta simulada")
    s.add_argument("--dias", type=int, default=7)
    s.add_argument("--semilla", type=int, default=1)
    s.add_argument("--falla", type=_falla, action="append", default=[], help="tipo[:hora[:duracion]]")
    s.add_argument("--calibracion", type=Path, help="archivo JSON de la maceta")
    s.add_argument(
        "--gramos-deriva", type=float, default=3.0, help="g por día de la falla deriva (o negativo)"
    )
    s.add_argument("--crecimiento", type=float, default=0.0, help="g por día que gana la planta")
    s.add_argument("--registro", default=":memory:", help="archivo SQLite donde guardar")
    s.add_argument("--maceta", default="simulada", help="nombre en el registro")
    s.add_argument("--inicio", type=_fecha, default=INICIO)

    c = ordenes.add_parser("comparar", help="Tara contra su primera versión, horarios y humedad")
    c.add_argument("--dias", type=int, default=30)
    c.add_argument("--semillas", type=_semillas, default=list(range(1, 11)))
    c.add_argument("--calibracion", type=Path)
    c.add_argument("--deriva", type=float, default=0.0, help="g por día que se corre la balanza")
    c.add_argument("--crecimiento", type=float, default=0.0, help="g por día que gana la planta")
    c.add_argument("--solo-tara", action="store_true", help="sin horarios ni humedad")
    c.add_argument("--publicar", type=Path, help="escribe ahí las cifras de la página; tarda minutos")

    g = ordenes.add_parser("grabar", help="escribe las corridas que reproduce la página")
    g.add_argument("--destino", type=Path, default=Path("web/corridas"))
    g.add_argument("--semilla", type=int, default=7)

    v = ordenes.add_parser("servir", help="abre el panel en 127.0.0.1")
    v.add_argument("--puerto", type=int, default=8000)
    v.add_argument("--web", type=Path, default=Path("web"))
    v.add_argument("--abrir", action="store_true", help="abre también el navegador")

    u = ordenes.add_parser("cuidar", help="cuida una maceta de verdad con la placa conectada")
    u.add_argument("maceta")
    u.add_argument("--puerto", required=True, help="COM3 en Windows, /dev/ttyUSB0 en Linux")
    u.add_argument("--calibracion", type=Path, required=True)
    u.add_argument("--registro", required=True)
    u.add_argument("--cada", type=float, default=10, help="minutos entre vueltas")
    u.add_argument("--vueltas", type=int, default=None, help="cuántas dar; sin esto, no para")

    r = ordenes.add_parser("correcciones", help="qué corrigió Tara sola en los pesos de una maceta")
    r.add_argument("maceta")
    r.add_argument("--registro", required=True)
    r.add_argument("--calibracion", type=Path)
    r.add_argument("--deshacer", action="store_true", help="vuelve a tus pesos y deja de corregir")

    f = ordenes.add_parser("confirmar", help="ya revisaste la maceta: vuelve a permitir regar")
    f.add_argument("maceta")
    f.add_argument("--registro", required=True)
    f.add_argument("--ahora", type=_fecha, default=None, help="hora correcta, si no la del equipo")
    return raiz


def _registro_de(ruta: str, maceta: str) -> Registro:
    if not Path(ruta).is_file():
        raise ErrorDeDatos(f"No existe el registro {ruta}.")
    registro = Registro(ruta)
    if maceta not in registro.macetas():
        nombres = ", ".join(registro.macetas()) or "ninguna"
        registro.cerrar()
        raise ErrorDeDatos(f"No hay una maceta '{maceta}'. En el registro: {nombres}.")
    return registro


def _correcciones(registro: Registro, maceta: str, a_mano: Calibracion, deshacer: bool) -> None:
    if deshacer:
        deshacer_correccion(registro, maceta, a_mano, datetime.now())
    for r in registro.referencias(maceta, a_mano):
        print(f"{r.instante:%d/%m/%Y %H:%M}  {r.gramos:+7.1f} g  {r.estado}")
    vigente = calibracion_vigente(registro, maceta, a_mano)
    print(
        f"Pesos a mano: llena {a_mano.llena:g} g, marchita {a_mano.marchita:g} g. "
        f"Tara usa {vigente.llena:g} y {vigente.marchita:g}."
    )


def _ejecutar(a: argparse.Namespace) -> None:
    if a.orden == "simular":
        fallas = [replace(f, gramos_por_dia=a.gramos_deriva) for f in a.falla]
        with Registro(a.registro) as registro:
            corrida = simular(
                _calibracion(a.calibracion), a.semilla, a.dias, fallas, registro, a.inicio, a.maceta,
                a.crecimiento,
            )
        for d in corrida.decisiones:
            dia, resto = divmod(d["t"], 24 * 60)
            alerta = f" [{d['alerta']}]" if d["alerta"] else ""
            hora = f"día {dia + 1} {resto // 60:02d}:{resto % 60:02d}"
            print(f"{hora}  {d['accion']}{alerta}  {d['motivo']}")
        print(
            f"Riegos: {corrida.riegos}. Bombeado: {corrida.bombeado_ml:.0f} mL. "
            f"Drenado: {corrida.drenado_ml:.0f} mL."
        )
        if corrida.proximo_riego:
            print(f"Próximo riego estimado: {corrida.proximo_riego:%d/%m %H:%M}.")
        else:
            print("Próximo riego: sin datos suficientes o con un riego sin resolver.")
    elif a.orden == "comparar" and a.publicar:
        a.publicar.write_text(json.dumps(publicada(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(a.publicar)
    elif a.orden == "comparar":
        reglas = tuple(REGLAS)[: 2 if a.solo_tara else None]
        medidas = comparar(
            _calibracion(a.calibracion), a.semillas, a.dias, a.deriva, a.crecimiento, reglas
        )
        print(f"Maceta simulada, {a.dias} días, promedio de {len(a.semillas)} semillas.")
        print(f"{'regla':<24}{'litros':>8}{'días de sed':>13}{'horas con estrés':>18}{'drenados L':>12}")
        for m in medidas:
            print(
                f"{REGLAS[m.regla]:<24}{m.litros:>8.2f}{m.dias_de_sed:>13.1f}"
                f"{m.horas_con_estres:>18.1f}{m.litros_drenados:>12.2f}"
            )
    elif a.orden == "grabar":
        for ruta in grabar(a.destino, a.semilla):
            print(ruta)
    elif a.orden == "cuidar":
        calibracion = _calibracion(a.calibracion)
        with Registro(a.registro) as registro:
            cuidar(a.maceta, calibracion, Placa(abrir(a.puerto)), registro, a.cada, a.vueltas)
    elif a.orden == "correcciones":
        with _registro_de(a.registro, a.maceta) as registro:
            _correcciones(registro, a.maceta, _calibracion(a.calibracion), a.deshacer)
    elif a.orden == "confirmar":
        with _registro_de(a.registro, a.maceta) as registro:
            print(f"Riegos confirmados: {registro.confirmar(a.maceta, a.ahora or datetime.now())}.")
    else:
        with crear_servidor(a.web, a.puerto) as servidor:
            url = f"http://127.0.0.1:{servidor.server_address[1]}/"
            print(f"Panel en {url} (Ctrl+C para cerrar).", flush=True)
            if a.abrir:
                webbrowser.open(url)
            servidor.serve_forever()


def principal(argumentos: Sequence[str] | None = None) -> int:
    """Punto de entrada del comando tara."""
    for salida in (sys.stdout, sys.stderr):
        if hasattr(salida, "reconfigure"):
            salida.reconfigure(errors="replace")
    a = _analizador().parse_args(argumentos)
    try:
        _ejecutar(a)
    except (ErrorDeDatos, ErrorDePlaca) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    except UnicodeDecodeError:
        print("Error: el archivo de calibración no está en UTF-8: guárdalo así.", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"Error con el archivo o el puerto: {error}", file=sys.stderr)
        return 2
    except sqlite3.Error as error:
        print(f"Error en el registro ({error}): revisa la ruta de --registro.", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0
