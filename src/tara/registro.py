"""Registro en SQLite de lecturas y riegos, para sobrevivir a un reinicio."""

import math
import sqlite3
from datetime import UTC, datetime, timedelta
from types import TracebackType

from tara.modelos import Calibracion, Estado, EstadoDeReferencia, Lectura, Referencia, Riego

ESPERA_ENTRE_RIEGOS = timedelta(minutes=30)
SIN_RESOLVER = (Estado.INTENCION, Estado.HECHO, Estado.FALLA, Estado.DUDOSO)

ESQUEMA = """
CREATE TABLE IF NOT EXISTS lecturas (
    maceta TEXT NOT NULL, t REAL NOT NULL, instante TEXT NOT NULL, gramos REAL NOT NULL,
    PRIMARY KEY (maceta, t));
CREATE TABLE IF NOT EXISTS riegos (
    id INTEGER PRIMARY KEY, maceta TEXT NOT NULL, t REAL NOT NULL, instante TEXT NOT NULL,
    ml REAL NOT NULL, estado TEXT NOT NULL, peso_antes REAL, pico REAL);
CREATE TABLE IF NOT EXISTS descartadas (
    maceta TEXT NOT NULL, instante TEXT NOT NULL, gramos REAL NOT NULL);
CREATE TABLE IF NOT EXISTS referencias (
    maceta TEXT NOT NULL, t REAL NOT NULL, instante TEXT NOT NULL, a_mano TEXT NOT NULL,
    gramos REAL NOT NULL, estado TEXT NOT NULL, PRIMARY KEY (maceta, t));
CREATE TABLE IF NOT EXISTS dudas (maceta TEXT PRIMARY KEY, a_mano TEXT NOT NULL, motivo TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS una_intencion ON riegos (maceta) WHERE estado = 'intencion';
"""


def _t(instante: datetime) -> float:
    origen = datetime(1970, 1, 1, tzinfo=UTC if instante.utcoffset() is not None else None)
    return (instante - origen).total_seconds()


def _a_mano(calibracion: Calibracion) -> str:
    return f"{calibracion.llena:g}/{calibracion.marchita:g}/{calibracion.calibrada_el or ''}"


class Registro:
    """Un archivo SQLite (o ':memory:') con una o varias macetas."""

    def __init__(self, ruta: str) -> None:
        self._db = sqlite3.connect(ruta, isolation_level=None, timeout=5)
        self._db.execute("PRAGMA synchronous = FULL")
        self._db.executescript(ESQUEMA)
        if "pico" not in {f[1] for f in self._db.execute("PRAGMA table_info(riegos)")}:
            self._db.execute("ALTER TABLE riegos ADD COLUMN pico REAL")

    def __enter__(self) -> "Registro":
        return self

    def __exit__(
        self,
        tipo: type[BaseException] | None,
        error: BaseException | None,
        traza: TracebackType | None,
    ) -> None:
        self.cerrar()

    def cerrar(self) -> None:
        """Cierra el archivo."""
        self._db.close()

    def guardar_lectura(self, maceta: str, instante: datetime, gramos: float) -> None:
        """Guarda un peso; un valor que no es numero se guarda como -1 (imposible)."""
        self._db.execute(
            "INSERT OR REPLACE INTO lecturas VALUES (?, ?, ?, ?)",
            (maceta, _t(instante), instante.isoformat(), gramos if math.isfinite(gramos) else -1.0),
        )

    def lecturas(self, maceta: str, desde: datetime) -> list[Lectura]:
        """Lecturas a partir de un instante, en orden."""
        filas = self._db.execute(
            "SELECT instante, gramos FROM lecturas WHERE maceta = ? AND t >= ? ORDER BY t",
            (maceta, _t(desde)),
        )
        return [Lectura(datetime.fromisoformat(i), g) for i, g in filas]

    def descartar_futuras(self, maceta: str, ahora: datetime) -> None:
        """Aparta las lecturas con hora posterior a ahora y las deja anotadas."""
        condicion = "FROM lecturas WHERE maceta = ? AND t > ?"
        valores = (maceta, _t(ahora))
        self._db.execute("BEGIN IMMEDIATE")
        try:
            self._db.execute(
                f"INSERT INTO descartadas SELECT maceta, instante, gramos {condicion}", valores
            )
            self._db.execute(f"DELETE {condicion}", valores)
        finally:
            self._db.execute("COMMIT")

    def descartadas(self, maceta: str) -> list[Lectura]:
        """Lecturas apartadas por tener una hora futura cuando se revisaron."""
        filas = self._db.execute(
            "SELECT instante, gramos FROM descartadas WHERE maceta = ?", (maceta,)
        )
        return [Lectura(datetime.fromisoformat(i), g) for i, g in filas]

    def lecturas_por_hora(self, maceta: str, desde: datetime, hasta: datetime) -> list[Lectura]:
        """La primera lectura de cada hora entre desde (incluido) y hasta (excluido)."""
        filas = self._db.execute(
            "SELECT instante, gramos, MIN(t) FROM lecturas WHERE maceta = ? AND t >= ? AND t < ? "
            "GROUP BY CAST(t / 3600 AS INTEGER) ORDER BY 3",
            (maceta, _t(desde), _t(hasta)),
        )
        return [Lectura(datetime.fromisoformat(i), g) for i, g, _ in filas]

    def riegos(self, maceta: str) -> list[Riego]:
        """Todos los riegos de una maceta, en orden."""
        filas = self._db.execute(
            "SELECT instante, ml, estado, peso_antes, pico FROM riegos WHERE maceta = ? ORDER BY t, id",
            (maceta,),
        )
        return [Riego(datetime.fromisoformat(i), ml, Estado(e), p, m) for i, ml, e, p, m in filas]

    def anotar_pico(self, maceta: str, instante: datetime, gramos: float) -> None:
        """Guarda el peso al parar la bomba, antes de que la maceta escurra."""
        self._db.execute(
            "UPDATE riegos SET pico = ? WHERE maceta = ? AND t = ?", (gramos, maceta, _t(instante))
        )

    def anotar_referencia(self, maceta: str, a_mano: Calibracion, referencia: Referencia) -> None:
        """Guarda lo que marco la maceta recien drenada y que se hizo con eso."""
        self._db.execute(
            "INSERT OR REPLACE INTO referencias VALUES (?, ?, ?, ?, ?, ?)",
            (maceta, _t(referencia.instante), referencia.instante.isoformat(), _a_mano(a_mano),
             referencia.gramos, referencia.estado),
        )

    def referencias(self, maceta: str, a_mano: Calibracion | None = None) -> list[Referencia]:
        """Referencias en orden; con a_mano, solo las tomadas desde esa pesada."""
        filas = self._db.execute(
            "SELECT instante, gramos, estado FROM referencias WHERE maceta = ? AND (? IS NULL OR a_mano = ?) "
            "ORDER BY t",
            (maceta, *[None if a_mano is None else _a_mano(a_mano)] * 2),
        )
        return [
            Referencia(datetime.fromisoformat(i), g, EstadoDeReferencia(e)) for i, g, e in filas
        ]

    def abrir_duda(self, maceta: str, a_mano: Calibracion, motivo: str) -> None:
        """Deja anotado por que no se cree a la balanza."""
        self._db.execute("INSERT OR IGNORE INTO dudas VALUES (?, ?, ?)", (maceta, _a_mano(a_mano), motivo))

    def duda(self, maceta: str, a_mano: Calibracion) -> str | None:
        """La duda abierta de esa maceta. Se cierra al regar, al confirmar o al cambiar los pesos."""
        fila = self._db.execute(
            "SELECT motivo FROM dudas WHERE maceta = ? AND a_mano = ?", (maceta, _a_mano(a_mano))
        ).fetchone()
        return fila[0] if fila else None

    def cerrar_duda(self, maceta: str) -> None:
        """Olvida la duda abierta."""
        self._db.execute("DELETE FROM dudas WHERE maceta = ?", (maceta,))

    def macetas(self) -> list[str]:
        """Nombres de las macetas con datos."""
        filas = self._db.execute(
            "SELECT maceta FROM lecturas UNION SELECT maceta FROM riegos ORDER BY maceta"
        )
        return [f[0] for f in filas]

    def anotar_intencion(
        self, maceta: str, instante: datetime, ml: float, peso_antes: float, tope_diario_ml: float
    ) -> bool:
        """Anota que se va a abrir la bomba, antes de abrirla.

        Comprueba y escribe en una sola transaccion: devuelve False si hay un
        riego sin resolver, uno de hace menos de 30 minutos o no cabe en el tope.
        """
        t = _t(instante)
        marcas = ",".join("?" * len(SIN_RESOLVER))
        self._db.execute("BEGIN IMMEDIATE")
        try:
            ocupada = self._db.execute(
                f"SELECT 1 FROM riegos WHERE maceta = ? AND (estado IN ({marcas}) "
                "OR (t > ? AND (t <= ? OR estado != ?)))",
                (maceta, *SIN_RESOLVER, t - ESPERA_ENTRE_RIEGOS.total_seconds(), t,
                 Estado.CONFIRMADO),
            ).fetchone()
            usado = self._db.execute(
                "SELECT total(ml) FROM riegos WHERE maceta = ? AND t >= ? "
                "AND (t <= ? OR estado != ?)",
                (maceta, t - 86400, t, Estado.CONFIRMADO),
            ).fetchone()[0]
            if ocupada or usado + ml > tope_diario_ml + 1e-6:
                return False
            self._db.execute(
                "INSERT INTO riegos (maceta, t, instante, ml, estado, peso_antes) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (maceta, t, instante.isoformat(), ml, Estado.INTENCION, peso_antes),
            )
            return True
        finally:
            self._db.execute("COMMIT")

    def cambiar_estado(self, maceta: str, instante: datetime, antes: Estado, despues: Estado) -> None:
        """Cambia el estado de un riego solo si sigue en el estado esperado."""
        self._db.execute(
            "UPDATE riegos SET estado = ? WHERE maceta = ? AND t = ? AND estado = ?",
            (despues, maceta, _t(instante), antes),
        )

    def confirmar(self, maceta: str, ahora: datetime | None = None) -> int:
        """La persona reviso la maceta: libera riegos con falla o dudosos.

        Con ahora, libera tambien los anotados con una hora posterior. Cierra la duda sobre la balanza.
        """
        self.cerrar_duda(maceta)
        return self._db.execute(
            "UPDATE riegos SET estado = ? WHERE maceta = ? "
            "AND (estado IN (?, ?, ?) OR (t > ? AND estado != ?))",
            (Estado.CONFIRMADO, maceta, Estado.INTENCION, Estado.FALLA, Estado.DUDOSO,
             math.inf if ahora is None else _t(ahora), Estado.CONFIRMADO),
        ).rowcount
