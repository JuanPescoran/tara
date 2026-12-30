import machine
import select
import sys
import time

BOMBA, DATO, RELOJ = 26, 32, 33
ENCENDIDA = 1
CERO, CUENTAS_POR_GRAMO = 0, 420.0
MAXIMO_MS = 120000

bomba = machine.Pin(BOMBA, machine.Pin.OUT, value=1 - ENCENDIDA)
dato = machine.Pin(DATO, machine.Pin.IN)
reloj = machine.Pin(RELOJ, machine.Pin.OUT, value=0)
apagador = machine.Timer(0)
en_curso = [0]


def suma(texto):
    total = 0
    for letra in texto.encode():
        total ^= letra
    return "%02X" % total


def decir(texto):
    print("%s*%s" % (texto, suma(texto)))


def apagar(_=None):
    bomba.value(1 - ENCENDIDA)


def cuentas():
    limite = time.ticks_add(time.ticks_ms(), 500)
    while dato.value():
        if time.ticks_diff(limite, time.ticks_ms()) <= 0:
            return None
    valor = 0
    for _ in range(24):
        reloj.value(1)
        reloj.value(0)
        valor = valor << 1 | dato.value()
    reloj.value(1)
    reloj.value(0)
    return valor - (1 << 24) if valor & 0x800000 else valor


def pesar():
    muestras = sorted(m for m in [cuentas() for _ in range(5)] if m is not None)
    if len(muestras) < 3:
        return "E balanza"
    return "P %.1f" % ((muestras[len(muestras) // 2] - CERO) / CUENTAS_POR_GRAMO)


def atender(linea):
    contenido, _, recibida = linea.strip().rpartition("*")
    if not contenido or recibida != suma(contenido):
        return "E orden"
    if contenido == "P":
        return pesar()
    orden, _, ms = contenido.partition(" ")
    if orden != "B" or not ms.isdigit() or not int(ms):
        return "E orden"
    if en_curso[0]:
        return "E ocupada"
    if int(ms) > MAXIMO_MS:
        return "E largo"
    en_curso[0] = int(ms)
    apagador.init(mode=machine.Timer.ONE_SHOT, period=en_curso[0], callback=apagar)
    bomba.value(ENCENDIDA)
    return "I " + ms


def vuelta(entrada, guardian):
    guardian.feed()
    if entrada.poll(100):
        decir(atender(sys.stdin.readline()))
    if en_curso[0] and bomba.value() != ENCENDIDA:
        decir("F %d" % en_curso[0])
        en_curso[0] = 0


def principal():
    entrada = select.poll()
    entrada.register(sys.stdin, select.POLLIN)
    guardian = machine.WDT(timeout=8000)
    while True:
        vuelta(entrada, guardian)


if __name__ == "__main__":
    principal()
