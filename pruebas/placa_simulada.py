import importlib.util
import sys
import types
from pathlib import Path

FIRMWARE = Path(__file__).parent.parent / "firmware" / "main.py"


class PlacaSimulada:
    """Corre firmware/main.py con un reloj, pines y HX711 simulados, y se deja usar como un puerto serie."""

    def __init__(self, gramos=lambda: 1350.0, al_apagar=lambda ms: None):
        self.ms = 0
        self.gramos = gramos
        self.al_apagar = al_apagar
        self.alarma = None
        self.encendida_desde = None
        self.encendidas = 0
        self.responde_hx711 = True
        self.bits = []
        self.recibidas = []
        self.entregadas = []
        self.timeout = 0.0
        self.fw = self._cargar()

    def _cargar(self):
        placa = self

        class Pin:
            OUT, IN = "out", "in"

            def __init__(self, numero, modo, value=None):
                self.numero = numero
                self.nivel = 0
                if value is not None:
                    self.value(value)

            def value(self, nivel=None):
                if nivel is not None:
                    placa.al_escribir(self.numero, self.nivel, nivel)
                    self.nivel = nivel
                    return None
                return placa.al_leer(self.numero, self.nivel)

        class Timer:
            ONE_SHOT = 1

            def __init__(self, numero):
                pass

            def init(self, mode, period, callback):
                placa.alarma = (placa.ms + period, callback)

        machine = types.SimpleNamespace(Pin=Pin, Timer=Timer, WDT=None)
        tiempo = types.SimpleNamespace(
            ticks_ms=self.un_ms, ticks_add=lambda a, b: a + b, ticks_diff=lambda a, b: a - b
        )
        reemplazos = {"machine": machine, "time": tiempo, "select": types.SimpleNamespace()}
        antes = {n: sys.modules.get(n) for n in reemplazos}
        sys.modules.update(reemplazos)
        try:
            especificacion = importlib.util.spec_from_file_location("firmware_main", FIRMWARE)
            modulo = importlib.util.module_from_spec(especificacion)
            especificacion.loader.exec_module(modulo)
        finally:
            for nombre, valor in antes.items():
                if valor is None:
                    del sys.modules[nombre]
                else:
                    sys.modules[nombre] = valor
        modulo.sys = types.SimpleNamespace(
            stdin=types.SimpleNamespace(readline=lambda: self.recibidas.pop(0))
        )
        modulo.print = lambda texto: self.entregadas.append(texto.encode() + b"\r\n")
        return modulo

    def un_ms(self):
        self.pasar(1)
        return self.ms

    def pasar(self, ms):
        self.ms += ms
        if self.alarma and self.ms >= self.alarma[0]:
            cuando, llamar = self.alarma
            self.alarma = None
            ahora, self.ms = self.ms, cuando
            llamar(None)
            self.ms = ahora

    def al_escribir(self, pin, antes, nivel):
        if pin == 26 and nivel != antes:
            if nivel:
                self.encendidas += 1
                self.encendida_desde = self.ms
            elif self.encendida_desde is not None:
                self.al_apagar(self.ms - self.encendida_desde)
                self.encendida_desde = None
        if pin == 33 and nivel and self.bits:
            self.bits.pop(0)

    def al_leer(self, pin, nivel):
        if pin != 32:
            return nivel
        if not self.responde_hx711:
            return 1
        if not self.bits:
            cuentas = round(self.gramos() * self.fw.CUENTAS_POR_GRAMO + self.fw.CERO) & 0xFFFFFF
            self.bits = [0, *(cuentas >> i & 1 for i in range(23, -1, -1))]
        return self.bits[0]

    @property
    def bombeando(self):
        return self.encendida_desde is not None

    def write(self, datos):
        self.recibidas.append(datos.decode())

    def reset_input_buffer(self):
        self.entregadas.clear()

    def poll(self, ms):
        if not self.recibidas:
            self.pasar(ms)
        return self.recibidas

    def feed(self):
        pass

    def readline(self):
        limite = self.ms + self.timeout * 1000
        while not self.entregadas and self.ms < limite:
            self.fw.vuelta(self, self)
        return self.entregadas.pop(0) if self.entregadas else b""
