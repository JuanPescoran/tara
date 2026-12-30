import { crearEscena } from "./escena.js";

const $ = (id) => document.getElementById(id);
const menosMovimiento = matchMedia("(prefers-reduced-motion: reduce)");
const lienzo = $("lienzo"), curva = $("curva"), momento = $("momento");
const numero = new Intl.NumberFormat("es-PE", { maximumFractionDigits: 1 });
const dosDigitos = (n) => String(n).padStart(2, "0");
const HORAS_POR_SEGUNDO = 1.5;

let escena = null;
try {
  escena = crearEscena(lienzo);
} catch {
  escena = null;
}

const estado = {
  corrida: null, t: 0, andando: false, hundido: 0.5, velocidad: 0, gotas: [], lloviendo: 0, charco: 0,
  visible: true, anterior: 0, decision: null, fotograma: -1, pedido: 0, sucio: true, pintado: 0,
};

async function pedir(ruta) {
  let respuesta;
  try {
    respuesta = await fetch(ruta);
  } catch {
    throw new Error(`No pude leer ${ruta}. Revisa que la página esté servida, por ejemplo con python -m tara servir.`);
  }
  if (!respuesta.ok) throw new Error(`Falta ${ruta}. Genérala con: python -m tara grabar`);
  try {
    return await respuesta.json();
  } catch {
    throw new Error(`${ruta} no es JSON válido. Vuelve a generarlo con: python -m tara grabar`);
  }
}

function revisar(c, archivo) {
  const listas = [c?.fotogramas, c?.decisiones, c?.correcciones];
  if (c?.version !== 2 || !listas.every(Array.isArray) || !c.fotogramas.length || !c.decisiones.length || !c.calibracion) {
    throw new Error(`corridas/${archivo} no tiene el formato que entiendo (versión 2). Genéralo de nuevo con: python -m tara grabar`);
  }
  return c;
}

const hora = (t) => `día ${Math.floor(t / 1440) + 1}, ${dosDigitos(Math.floor((t % 1440) / 60))}:${dosDigitos(Math.floor(t % 60))}`;
const parte = (t) => {
  const h = (t % 1440) / 60;
  return h < 6 || h >= 18.5 ? "noche" : h < 11 ? "mañana" : h < 15 ? "mediodía" : "tarde";
};
const fotogramaEn = (c, t) => c.fotogramas[Math.min(c.fotogramas.length - 1, Math.floor(t / c.paso_minutos))];
const decisionEn = (c, t) => c.decisiones.findLast((d) => d.t <= t) ?? c.decisiones[0];
const correccionEn = (c, t) => c.correcciones.findLast((r) => r.t <= t && r.estado !== "rara")?.gramos ?? null;
const fallaEn = (c, t, tipo) => c.fallas.some((f) => f.tipo === tipo && f.desde_min <= t && t < f.hasta_min);
const fin = () => (estado.corrida.fotogramas.length - 1) * estado.corrida.paso_minutos;

function titular(d) {
  if (d.alerta === "FALLA_DE_AGUA") return "El agua no llegó: no riego";
  if (d.alerta === "RIEGO_DUDOSO") return "No sé si regué: no repito";
  if (d.alerta === "REVISAR_BALANZA") return "No me fío de la balanza";
  if (d.accion === "REGAR") return `Riego ${numero.format(d.ml)} mL`;
  if (d.accion === "ESPERAR") return d.codigo === "comprobando" ? "Compruebo que llegó" : "Todavía no riego";
  if (d.accion === "APAGADO") return "Sin luz: apagada";
  return "No sé, así que no riego";
}

function contar() {
  const c = estado.corrida, d = decisionEn(c, estado.t), f = fotogramaEn(c, estado.t);
  const total = c.calibracion.llena - c.calibracion.marchita, corregido = correccionEn(c, estado.t);
  $("hora").textContent = `${hora(estado.t)} · ${parte(estado.t)}`;
  $("pesa").textContent = f.lectura === null ? "balanza sin luz" : `balanza ${numero.format(f.lectura)} g`;
  if (d !== estado.decision) {
    estado.decision = d;
    $("decision").dataset.accion = d.alerta ? "ALERTA" : d.accion;
    $("veredicto").textContent = titular(d);
  }
  $("motivo").textContent = estado.t - d.t < 30 ? d.motivo : `${d.motivo} (Dicho el ${hora(d.t)}.)`;
  const filas = [
    ["Agua real en la maceta", `${numero.format(f.agua)} de ${numero.format(total)} g`],
    ["Riega al bajar de", `${numero.format(c.agua_de_riego)} g de agua`],
    ["Próximo riego estimado", d.proximo_riego ? `${d.proximo_riego.slice(8, 10)}/${d.proximo_riego.slice(5, 7)} ${d.proximo_riego.slice(11, 16)}` : "sin estimar"],
  ];
  if (c.crecimiento_dia) filas.unshift(["La planta creció", `${numero.format(c.crecimiento_dia * estado.t / 1440)} g`]);
  if (c.fallas.some((x) => x.tipo === "deriva") && f.lectura !== null) {
    filas.unshift(["La balanza marca de más", `${numero.format(Math.max(0, f.lectura - f.peso))} g`]);
  }
  if (corregido !== null) {
    filas.splice(filas.length > 3 ? 1 : 3, 0, ["Tara corrige", `${corregido < 0 ? "−" : ""}${numero.format(Math.abs(corregido))} g`]);
  }
  $("numeros").replaceChildren(...filas.map(([nombre, valor]) => {
    const caja = document.createElement("div"), dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = nombre;
    dd.textContent = valor;
    caja.append(dt, dd);
    return caja;
  }));
  momento.value = String(Math.round(estado.t));
  momento.setAttribute("aria-valuetext", `${hora(estado.t)}. ${titular(d)}. ${$("pesa").textContent}.`);
  trazar();
}

function trazar() {
  const c = estado.corrida, r = Math.min(2, devicePixelRatio || 1);
  const w = curva.clientWidth, h = curva.clientHeight;
  if (curva.width !== Math.round(w * r) || curva.height !== Math.round(h * r)) {
    curva.width = Math.round(w * r);
    curva.height = Math.round(h * r);
  }
  const g = curva.getContext("2d");
  g.setTransform(r, 0, 0, r, 0, 0);
  g.fillStyle = "#170d0a";
  g.fillRect(0, 0, w, h);
  const total = fin(), x = (t) => 4 + (w - 8) * t / total;
  g.fillStyle = "#3a2a3f";
  for (let dia = 0; total < 8 * 1440 && dia * 1440 < total; dia++) {
    for (const [a, b] of [[0, 360], [1080, 1440]]) g.fillRect(x(dia * 1440 + a), 0, x(Math.min(total, dia * 1440 + b)) - x(dia * 1440 + a), h);
  }
  const aguas = c.fotogramas.map((f) => f.agua);
  const min = Math.min(c.agua_de_riego, ...aguas) - 10, max = Math.max(...aguas) + 10;
  const y = (p) => h - 6 - (h - 14) * (p - min) / (max - min);
  g.strokeStyle = "#ffd166";
  g.setLineDash([4, 4]);
  g.lineWidth = 1;
  g.beginPath();
  g.moveTo(0, y(c.agua_de_riego));
  g.lineTo(w, y(c.agua_de_riego));
  g.stroke();
  g.setLineDash([]);
  g.strokeStyle = "#b6dc6a";
  g.lineWidth = 2;
  g.beginPath();
  c.fotogramas.forEach((f, i) => g[i ? "lineTo" : "moveTo"](x(f.t), y(f.agua)));
  g.stroke();
  g.fillStyle = "#e0a3ff";
  for (const r of c.correcciones.filter((r) => total > 8 * 1440 && r.estado === "aplicada")) {
    g.beginPath();
    g.arc(x(r.t), h - 20, 2.5, 0, 7);
    g.fill();
  }
  for (const d of c.decisiones) {
    if (d.accion === "REGAR") {
      g.fillStyle = "#8fd0ff";
      g.fillRect(x(d.t) - 1.5, h - 14, 3, 14);
    } else if (d.accion === "NO_SE" || d.alerta) {
      g.fillStyle = d.alerta ? "#ff9a8a" : "#ffd166";
      g.fillRect(x(d.t) - 1, 0, 2, 9);
    }
  }
  g.fillStyle = "#fff1df";
  g.fillRect(x(estado.t) - 1, 0, 2, h);
  g.beginPath();
  g.arc(x(estado.t), y(fotogramaEn(c, estado.t).agua), 5, 0, 7);
  g.fill();
}

function agua() {
  const c = estado.corrida;
  return Math.min(1.05, fotogramaEn(c, estado.t).agua / (c.calibracion.llena - c.calibracion.marchita));
}

function ir(t, seguido = false) {
  const c = estado.corrida;
  const antes = estado.t;
  estado.t = Math.max(0, Math.min(fin(), t));
  const riego = c.decisiones.find((d) => d.accion === "REGAR" && d.t > antes && d.t <= estado.t);
  if (seguido && riego && !fallaEn(c, riego.t, "deposito_vacio")) estado.lloviendo = 2.6;
  if (!seguido) {
    estado.lloviendo = 0;
    estado.gotas = [];
    if (menosMovimiento.matches) estado.hundido = agua();
  }
  estado.charco = c.decisiones.some((d) => d.accion === "REGAR" && d.t <= estado.t && fallaEn(c, d.t, "manguera_suelta")) ? 1 : 0;
  estado.sucio = true;
  contar();
  despertar();
}

function andar(si) {
  estado.andando = si;
  $("andar").textContent = si ? "Pausar" : "Andar";
  despertar();
}

function cuadro(ahora) {
  estado.pedido = 0;
  if (!estado.corrida || document.hidden) return;
  const dt = Math.min(0.1, (ahora - (estado.anterior || ahora)) / 1000);
  estado.anterior = ahora;
  const c = estado.corrida;
  if (estado.andando) {
    ir(estado.t + dt * 60 * HORAS_POR_SEGUNDO * Math.max(1, fin() / 10080) * (estado.lloviendo > 0 ? 0.15 : 1), true);
    if (estado.t >= fin()) andar(false);
  }
  const meta = agua(), quieto = menosMovimiento.matches;
  for (let i = 0; i < 4; i++) {
    const paso = dt / 4;
    estado.velocidad += ((meta - estado.hundido) * 90 - estado.velocidad * 6) * paso;
    estado.hundido += estado.velocidad * paso;
  }
  if (quieto) { estado.hundido = meta; estado.velocidad = 0; }
  const suelta = fallaEn(c, estado.t, "manguera_suelta");
  if (estado.lloviendo > 0 && !quieto) {
    estado.lloviendo -= dt;
    const [x, y, z] = suelta ? [0.97, 0.08, 0.85] : [0.24, 1.37, 0.33];
    estado.gotas.push({ p: [x + (Math.random() - 0.5) * 0.03, y, z], v: [suelta ? -0.5 - Math.random() * 0.4 : -0.15, suelta ? 0.5 : -0.2, 0] });
  }
  const piso = (g) => (suelta ? 0.02 : 1.18 - estado.hundido * 0.15);
  estado.gotas = estado.gotas.filter((g) => {
    g.v[1] -= 3.2 * dt;
    g.p = g.p.map((v, i) => v + g.v[i] * dt);
    return g.p[1] > piso(g);
  });
  const vivo = estado.andando || estado.gotas.length || Math.abs(meta - estado.hundido) > 0.002 || Math.abs(estado.velocidad) > 0.01;
  if (vivo || estado.sucio || ahora - estado.pintado >= 66) {
    estado.pintado = ahora;
    estado.sucio = false;
    pintar(ahora);
  }
  if (estado.visible && (vivo || (!quieto && escena))) despertar();
}

function pintar(ahora) {
  if (!escena) return;
  const c = estado.corrida, f = fotogramaEn(c, estado.t), d = decisionEn(c, estado.t);
  const raro = d.alerta || d.accion === "NO_SE";
  escena.dibujar({
    minuto: estado.t,
    hundido: estado.hundido,
    humedad: Math.min(1, agua()),
    marchito: Math.max(0, 0.6 - agua()),
    suelta: fallaEn(c, estado.t, "manguera_suelta"),
    charco: estado.charco,
    gotas: estado.gotas.map((g) => g.p),
    viento: menosMovimiento.matches ? 0 : ahora / 1000,
    visor: f.lectura === null ? "" : `${numero.format(Math.round(f.lectura))} g`,
    colorVisor: raro ? "#ff9a8a" : "#b6f27a",
  });
}

function despertar() {
  if (!estado.pedido) estado.pedido = requestAnimationFrame(cuadro);
}

function partida(c) {
  const aviso = c.decisiones.find((d) => d.alerta);
  if (aviso && fin() > 8 * 1440) return aviso.t - 180;
  const falla = c.fallas[0];
  const riego = c.decisiones.find((d) => d.accion === "REGAR");
  const corregida = c.correcciones.find((r) => r.estado === "aplicada");
  if (corregida && fin() > 8 * 1440) return corregida.t - 180;
  if (falla && falla.desde_min > 0) return falla.desde_min - 60;
  const alerta = c.decisiones.find((d) => d.alerta);
  if (!riego) return alerta ? alerta.t : 0;
  return riego.t - 30;
}

function activar(si) {
  for (const id of ["fallas", "andar", "riego", "momento"]) $(id).disabled = !si;
}

function fallo(error, reintento) {
  andar(false);
  estado.corrida = null;
  activar(false);
  $("fallas").disabled = !$("opciones").childElementCount;
  $("decision").dataset.accion = "ERROR";
  $("veredicto").textContent = "No pude cargar la simulación";
  $("motivo").textContent = error.message;
  $("numeros").replaceChildren();
  $("descripcion").textContent = "";
  $("reintentar").hidden = false;
  $("reintentar").onclick = reintento;
}

async function cargar(archivo, correr) {
  $("reintentar").hidden = true;
  $("veredicto").textContent = "Cargando la simulación…";
  estado.corrida = null;
  try {
    const c = revisar(await pedir(`corridas/${archivo}`), archivo);
    if (document.querySelector("input[name=falla]:checked")?.value !== archivo) return;
    estado.corrida = c;
    estado.decision = null;
    estado.t = 0;
    estado.anterior = 0;
    momento.max = String(fin());
    $("descripcion").textContent = `${c.descripcion} ${Math.round(c.fotogramas.length * c.paso_minutos / 1440)} días simulados con la semilla ${c.semilla}.`;
    activar(true);
    ir(partida(c));
    estado.hundido = agua();
    andar(correr && !menosMovimiento.matches);
  } catch (error) {
    fallo(error, () => cargar(archivo, correr));
  }
}

async function empezar() {
  $("reintentar").hidden = true;
  try {
    const indice = await pedir("corridas/indice.json");
    if (!Array.isArray(indice)) throw new Error("corridas/indice.json debe ser una lista. Genéralo con: python -m tara grabar");
    if (!indice.length) throw new Error("Todavía no hay corridas grabadas. Genéralas con: python -m tara grabar");
    $("opciones").replaceChildren(...indice.map((i, n) => {
      const etiqueta = document.createElement("label"), radio = document.createElement("input"), texto = document.createElement("span");
      etiqueta.className = "opcion";
      radio.type = "radio";
      radio.name = "falla";
      radio.value = i.archivo;
      radio.checked = n === 0;
      radio.addEventListener("change", () => cargar(i.archivo, true));
      texto.textContent = i.id === "normal" ? "Nada" : i.titulo;
      etiqueta.append(radio, texto);
      return etiqueta;
    }));
    await cargar(indice[0].archivo, true);
  } catch (error) {
    fallo(error, empezar);
  }
}

function llenar(caso) {
  $("c-filas").replaceChildren(...caso.filas.map((f) => {
    const tr = document.createElement("tr"), th = document.createElement("th");
    th.scope = "row";
    th.textContent = f.nombre;
    tr.className = f.regla === "tara" ? "tara" : "";
    tr.append(th, ...[[f.litros, 2], [f.dias_de_sed, 1], [f.horas_con_estres, 1], [f.litros_drenados, 2]].map(([v, n]) => {
      const td = document.createElement("td");
      td.textContent = Number(v).toFixed(n);
      return td;
    }));
    return tr;
  }));
}

async function comparacion() {
  try {
    const c = await pedir("comparacion.json");
    if (!Array.isArray(c?.casos)) throw new Error("comparacion.json no tiene casos. Genéralo con: python -m tara comparar --publicar web/comparacion.json");
    $("c-intro").textContent = `Misma maceta simulada, ${c.dias} días, promedio de ${c.semillas} semillas. Menos es mejor en las tres últimas columnas.`;
    $("casos").replaceChildren(...c.casos.map((caso, n) => {
      const etiqueta = document.createElement("label"), radio = document.createElement("input"), texto = document.createElement("span");
      etiqueta.className = "opcion";
      radio.type = "radio";
      radio.name = "caso";
      radio.checked = n === 1;
      radio.addEventListener("change", () => llenar(caso));
      texto.textContent = caso.titulo;
      etiqueta.append(radio, texto);
      return etiqueta;
    }));
    llenar(c.casos[1]);
  } catch (error) {
    $("c-intro").textContent = error.message;
  }
}

$("andar").addEventListener("click", () => {
  if (!estado.andando && estado.t >= fin()) ir(0);
  estado.anterior = 0;
  andar(!estado.andando);
});
$("riego").addEventListener("click", () => {
  const d = estado.corrida.decisiones.find((x) => x.t > estado.t) ?? estado.corrida.decisiones[0];
  andar(false);
  if (d.accion === "REGAR") {
    ir(d.t - 10);
    ir(d.t, true);
  } else ir(d.t);
});
momento.addEventListener("input", () => {
  andar(false);
  ir(Number(momento.value));
});

let arrastre = null;
lienzo.addEventListener("pointerdown", (e) => {
  if (!estado.corrida) return;
  arrastre = { x: e.clientX, t: estado.t };
  lienzo.setPointerCapture(e.pointerId);
  andar(false);
});
lienzo.addEventListener("pointermove", (e) => {
  if (arrastre && estado.corrida) ir(arrastre.t + (e.clientX - arrastre.x) / lienzo.clientWidth * 1440, true);
});
for (const tipo of ["pointerup", "pointercancel"]) lienzo.addEventListener(tipo, () => { arrastre = null; });

new IntersectionObserver(([e]) => {
  estado.visible = e.isIntersecting;
  estado.anterior = 0;
  if (estado.visible) despertar();
}).observe(lienzo);
new ResizeObserver(() => { if (estado.corrida) { trazar(); despertar(); } }).observe(document.body);
document.addEventListener("visibilitychange", () => { estado.anterior = 0; despertar(); });
menosMovimiento.addEventListener("change", () => { andar(false); despertar(); });
document.fonts.ready.then(() => { escena?.olvidarVisor(); despertar(); });
if (!escena) {
  lienzo.hidden = true;
  const aviso = document.createElement("p");
  aviso.className = "sin";
  aviso.textContent = "Este navegador no puede dibujar la maceta (falta WebGL 2). Las decisiones y la curva funcionan igual.";
  lienzo.after(aviso);
}

empezar();
comparacion();
