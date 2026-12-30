const VS = `#version 300 es
layout(location=0) in vec3 p; layout(location=1) in vec3 n; layout(location=2) in vec4 c;
uniform mat4 vp, luzVP; uniform vec3 mueve; uniform float escala, viento, marchito;
out vec3 P, N; out vec4 C; out vec4 S;
void main() {
  vec3 q = p * escala;
  if (c.a > 9.0) {
    float h = c.a - 10.0;
    q.x += sin(viento * 1.3 + p.y * 3.0 + p.x * 2.0) * 0.025 * h;
    q.z += cos(viento + p.x * 4.0) * 0.018 * h;
    q.y -= marchito * 0.14 * h * length(p.xz);
  }
  q += mueve;
  P = q; N = n; C = c; S = luzVP * vec4(q, 1.0);
  gl_Position = vp * vec4(q, 1.0);
}`;

const FS = `#version 300 es
precision highp float;
precision highp sampler2DShadow;
in vec3 P, N; in vec4 C; in vec4 S;
uniform vec3 sol, colorSol, cieloAmb, sueloAmb, ojo; uniform float humedad;
uniform sampler2DShadow sombra;
out vec4 o;
float azar(vec3 p) { return fract(sin(dot(p, vec3(12.9898, 78.233, 37.719))) * 43758.5453); }
float ruido(vec3 p) {
  vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(azar(i), azar(i + vec3(1,0,0)), f.x), mix(azar(i + vec3(0,1,0)), azar(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(azar(i + vec3(0,0,1)), azar(i + vec3(1,0,1)), f.x), mix(azar(i + vec3(0,1,1)), azar(i + vec3(1,1,1)), f.x), f.y), f.z);
}
void main() {
  int m = int(C.a + 0.5);
  vec3 n = normalize(N) * (gl_FrontFacing || m < 9 ? 1.0 : -1.0);
  vec3 a = C.rgb;
  float brillo = 0.0;
  if (m == 1) {
    float g = ruido(P * 5.0) * 0.6 + ruido(P * 23.0) * 0.4;
    a *= 0.8 + 0.4 * g;
    a = mix(a, a * vec3(0.62, 0.55, 0.55), humedad * smoothstep(0.75, 0.25, P.y - 0.3 + (ruido(P * 7.0) - 0.5) * 0.25));
    brillo = 0.08;
  } else if (m == 2) {
    vec2 u = vec2(P.x + P.z * 0.16, P.z) / 0.82;
    vec2 i = floor(u), f = abs(fract(u) - 0.5);
    float junta = smoothstep(0.475, 0.49, max(f.x, f.y));
    a *= 0.82 + 0.3 * azar(vec3(i, 1.0)) + 0.18 * (ruido(P * 9.0) - 0.5);
    a = mix(a, vec3(0.2, 0.1, 0.07), junta * 0.7);
  } else if (m == 3) {
    a *= 0.86 + 0.2 * ruido(P * 2.2) + 0.1 * ruido(P * 17.0);
  } else if (m == 4) {
    a = mix(a, a * 0.36, humedad) * (0.65 + 0.7 * ruido(P * 28.0));
  } else if (m == 5) {
    brillo = 0.5;
  }
  vec3 s = S.xyz / S.w * 0.5 + 0.5;
  float luz = 0.0;
  vec2 t = 1.0 / vec2(textureSize(sombra, 0));
  if (s.x > 0.0 && s.x < 1.0 && s.y > 0.0 && s.y < 1.0) {
    for (int x = -1; x <= 1; x++) for (int y = -1; y <= 1; y++)
      luz += texture(sombra, vec3(s.xy + vec2(x, y) * t * 1.4, s.z - 0.004));
    luz /= 9.0;
  } else luz = 1.0;
  float d = dot(n, sol);
  float directa = max(d, 0.0) * luz;
  if (m >= 9) directa += max(-d, 0.0) * 0.45 * luz;
  vec3 amb = mix(sueloAmb, cieloAmb, n.y * 0.5 + 0.5);
  float contacto = m == 2 ? 0.45 + 0.55 * smoothstep(0.35, 1.15, length(P.xz * vec2(0.85, 1.2))) : 1.0;
  vec3 v = normalize(ojo - P);
  vec3 col = a * (amb * contacto + colorSol * directa);
  col += colorSol * brillo * pow(max(dot(n, normalize(v + sol)), 0.0), 24.0) * luz;
  col += cieloAmb * pow(1.0 - max(dot(n, v), 0.0), 3.0) * 0.25;
  col = col / (1.0 + col * 0.22);
  o = vec4(pow(col, vec3(1.0 / 2.2)) + (azar(P) - 0.5) / 180.0, 1.0);
}`;

const VS_SOMBRA = VS;
const FS_SOMBRA = `#version 300 es
precision mediump float;
out vec4 o;
void main() { o = vec4(1.0); }`;

const resta = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const suma = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const por = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
const punto = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cruz = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unidad = (a) => por(a, 1 / (Math.hypot(...a) || 1));
const mezcla = (a, b, k) => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];
const lineal = (hex) => [1, 3, 5].map((i) => (parseInt(hex.slice(i, i + 2), 16) / 255) ** 2.2);

function multiplica(a, b) {
  const r = new Float32Array(16);
  for (let c = 0; c < 4; c++) for (let f = 0; f < 4; f++)
    for (let k = 0; k < 4; k++) r[c * 4 + f] += a[k * 4 + f] * b[c * 4 + k];
  return r;
}
function mira(ojo, centro) {
  const z = unidad(resta(ojo, centro)), x = unidad(cruz([0, 1, 0], z)), y = cruz(z, x);
  return new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0,
    -punto(x, ojo), -punto(y, ojo), -punto(z, ojo), 1]);
}
function perspectiva(alto, razon) {
  const f = 1 / Math.tan(alto / 2);
  return new Float32Array([f / razon, 0, 0, 0, 0, f, 0, 0, 0, 0, -1.01, -1, 0, 0, -0.2, 0]);
}
const ortogonal = (r, lejos) => new Float32Array([1 / r, 0, 0, 0, 0, 1 / r, 0, 0, 0, 0, -2 / lejos, 0, 0, 0, -1, 1]);

function malla() {
  const d = [];
  const v = (p, n, color, m) => d.push(...p, ...n, ...color, m);
  const tri = (a, b, c, color, m, na, nb, nc) => {
    const n = na ? null : unidad(cruz(resta(b, a), resta(c, a)));
    v(a, na || n, color, m); v(b, nb || n, color, m); v(c, nc || n, color, m);
  };
  const rejilla = (nu, nv, f, color, m) => {
    for (let i = 0; i < nu; i++) for (let j = 0; j < nv; j++) {
      const a = f(i / nu, j / nv), b = f((i + 1) / nu, j / nv), c = f((i + 1) / nu, (j + 1) / nv), e = f(i / nu, (j + 1) / nv);
      tri(a[0], b[0], c[0], color, m, a[1], b[1], c[1]);
      tri(a[0], c[0], e[0], color, m, a[1], c[1], e[1]);
    }
  };
  return {
    d, tri,
    torno(perfil, color, m, lados = 56) {
      for (let k = 0; k < perfil.length - 1; k++) {
        const [r0, y0] = perfil[k], [r1, y1] = perfil[k + 1];
        const largo = Math.hypot(r1 - r0, y1 - y0) || 1, nr = (y1 - y0) / largo, ny = (r0 - r1) / largo;
        rejilla(lados, 1, (u, w) => {
          const a = u * Math.PI * 2, r = w ? r1 : r0;
          return [[Math.cos(a) * r, w ? y1 : y0, Math.sin(a) * r], [Math.cos(a) * nr, ny, Math.sin(a) * nr]];
        }, color, m);
      }
    },
    caja(centro, medio, radio, color, m) {
      for (let eje = 0; eje < 3; eje++) for (const lado of [-1, 1]) {
        const i = (eje + 1) % 3, j = (eje + 2) % 3;
        rejilla(10, 10, (u, w) => {
          const p = [0, 0, 0];
          p[eje] = lado * medio[eje];
          p[i] = (u * 2 - 1) * medio[i] * (lado > 0 ? 1 : -1);
          p[j] = (w * 2 - 1) * medio[j];
          const dentro = p.map((x, k) => Math.max(-medio[k] + radio, Math.min(medio[k] - radio, x)));
          const n = unidad(resta(p, dentro));
          return [suma(centro, suma(dentro, por(n, radio))), n];
        }, color, m);
      }
    },
    tubo(puntos, r0, r1, color, m, viento = 0) {
      const lados = 8, anillos = puntos.map((p, i) => {
        const t = unidad(resta(puntos[Math.min(i + 1, puntos.length - 1)], puntos[Math.max(i - 1, 0)]));
        const x = unidad(cruz(t, Math.abs(t[1]) > 0.9 ? [1, 0, 0] : [0, 1, 0])), y = cruz(t, x);
        const r = r0 + (r1 - r0) * i / (puntos.length - 1);
        return Array.from({ length: lados + 1 }, (_, k) => {
          const a = k / lados * Math.PI * 2, n = suma(por(x, Math.cos(a)), por(y, Math.sin(a)));
          return [suma(p, por(n, r)), n];
        });
      });
      for (let i = 0; i < anillos.length - 1; i++) for (let k = 0; k < lados; k++) {
        const a = anillos[i][k], b = anillos[i + 1][k], c = anillos[i + 1][k + 1], e = anillos[i][k + 1];
        const mat = viento ? 10 + viento * i / anillos.length : m;
        tri(a[0], b[0], c[0], color, mat, a[1], b[1], c[1]);
        tri(a[0], c[0], e[0], color, mat, a[1], c[1], e[1]);
      }
    },
    hoja(base, dir, largo, ancho, color, m) {
      const x = unidad(dir), z = unidad(cruz(x, [0, 1, 0.01])), y = cruz(z, x);
      const en = (u, w) => suma(base, suma(por(x, u * largo), suma(por(z, w * ancho), por(y, Math.abs(w) * ancho * 0.35 - u * u * largo * 0.12))));
      const orilla = [[0, 0], [0.2, 0.75], [0.55, 1], [0.85, 0.7], [1, 0]];
      for (let i = 0; i < orilla.length - 1; i++) for (const l of [-1, 1]) {
        const [u0, w0] = orilla[i], [u1, w1] = orilla[i + 1];
        tri(en(u0, 0), en(u0, w0 * l), en(u1, w1 * l), color, m);
        tri(en(u0, 0), en(u1, w1 * l), en(u1, 0), color, m);
      }
    },
    bola(centro, r, color, m) {
      rejilla(12, 8, (u, w) => {
        const a = u * Math.PI * 2, b = (w - 0.5) * Math.PI;
        const n = [Math.cos(a) * Math.cos(b), Math.sin(b), Math.sin(a) * Math.cos(b)];
        return [suma(centro, por(n, r)), n];
      }, color, m);
    },
  };
}

const curva = (a, b, c, pasos = 12) => Array.from({ length: pasos + 1 }, (_, i) => {
  const t = i / pasos;
  return mezcla(mezcla(a, b, t), mezcla(b, c, t), t);
});

function semilla(s) {
  return () => (s = (s * 16807) % 2147483647) / 2147483647;
}

function ramaConHojas(g, azar, puntos, grosor, viento, tamano) {
  const tallo = lineal("#6b4a2e");
  g.tubo(puntos, grosor, grosor * 0.4, tallo, 0, viento);
  for (let i = 3; i < puntos.length; i += 2) {
    const p = puntos[i], t = unidad(resta(puntos[i], puntos[i - 1]));
    const h = viento * i / puntos.length;
    for (const lado of [-1, 1]) {
      const fuera = unidad(suma(por(unidad(cruz(t, [0, 1, 0.3])), lado), [0, 0.25 + azar() * 0.3, (azar() - 0.5) * 1.2]));
      const fin = suma(p, por(fuera, tamano * (0.8 + azar() * 0.5)));
      g.tubo([p, fin], 0.006, 0.003, tallo, 0, h);
      for (let k = 1; k <= 5; k++) {
        const q = mezcla(p, fin, k / 5.4);
        for (const s of [-1, 1]) {
          const verde = lineal(["#4f8a2c", "#6fa833", "#8cbc3d", "#3f7a33"][Math.floor(azar() * 4)]);
          const d = suma(por(unidad(cruz(fuera, [0, 1, 0])), s), por(fuera, 0.6));
          g.hoja(q, suma(d, [0, (azar() - 0.4) * 0.6, 0]), tamano * 0.34, tamano * 0.085, verde, 10 + h);
        }
      }
    }
  }
}

function construir() {
  const azar = semilla(11);
  const barro = lineal("#c4603a"), metal = lineal("#3d4a46"), claro = lineal("#d8d0c0");

  const fijo = malla();
  fijo.caja([0, -0.06, 0.4], [5, 0.06, 2.6], 0.01, lineal("#a9532f"), 2);
  fijo.caja([0, 2.4, -1.75], [5, 2.5, 0.08], 0.01, lineal("#d9895a"), 3);
  fijo.caja([0, 0.14, 0.02], [0.86, 0.14, 0.66], 0.07, metal, 5);
  for (const x of [-0.72, 0.72]) fijo.bola([x, 0.02, 0.56], 0.07, lineal("#1d1512"), 0);

  const plato = malla();
  plato.caja([0, 0.37, 0], [0.8, 0.045, 0.62], 0.035, claro, 5);
  plato.caja([0, 0.3, 0], [0.16, 0.06, 0.16], 0.02, metal, 0);

  const maceta = malla();
  maceta.torno([[0, 0.425], [0.36, 0.425], [0.4, 0.45], [0.55, 1.08], [0.62, 1.09], [0.63, 1.23], [0.61, 1.25],
    [0.54, 1.25], [0.52, 1.22], [0.5, 1.1]], barro, 1);
  maceta.torno([[0.51, 1.15], [0.35, 1.17], [0, 1.18]], lineal("#6e4326"), 4);
  for (let i = 0; i < 90; i++) {
    const a = azar() * 6.28, r = Math.sqrt(azar()) * 0.47;
    maceta.bola([Math.cos(a) * r, 1.17, Math.sin(a) * r], 0.008 + azar() * 0.02, lineal("#8a5a34"), 4);
  }
  const ramas = [
    [[0.02, 1.15, 0], [0.05, 1.9, -0.02], [-0.55, 2.22, 0.05], 0.028],
    [[0, 1.15, -0.03], [-0.05, 2.0, -0.1], [0.35, 2.5, -0.15], 0.03],
    [[0.03, 1.15, 0.02], [0.2, 1.7, 0.1], [0.7, 1.82, 0.18], 0.022],
    [[-0.02, 1.15, 0.02], [-0.25, 1.55, 0.15], [-0.62, 1.6, 0.25], 0.018],
  ];
  for (const [a, b, c, gr] of ramas) ramaConHojas(maceta, azar, curva(a, b, c), gr, 1, 0.25);
  for (const [x, y, z] of [[0.52, 1.84, 0.2], [0.6, 1.83, 0.14], [-0.42, 2.15, 0.1], [0.3, 2.4, -0.05]]) {
    for (let k = 0; k < 3; k++) {
      const p = [x + k * 0.04 - 0.04, y, z];
      maceta.tubo(curva(p, [p[0] + 0.05, p[1] - 0.14, p[2] + 0.02], [p[0] + (azar() - 0.5) * 0.1, p[1] - 0.24, p[2] + 0.05], 6),
        0.024, 0.008, lineal(["#e8622c", "#c93a22", "#f0913a"][k]), 0, 0.8);
    }
  }

  const fronda = malla();
  for (let i = 0; i < 4; i++) {
    const x = -2.5 + azar() * 0.5, y = 2.9 + i * 0.22;
    ramaConHojas(fronda, azar, curva([x - 0.6, y + 0.5, -0.9], [x + 0.3, y + 0.4, -0.6], [x + 0.9 + i * 0.25, y - 0.5, -0.3 + azar() * 0.5]), 0.03, 0.8, 0.34);
  }
  for (let i = 0; i < 2; i++) ramaConHojas(fronda, azar, curva([2.9, 2.9 + i * 0.5, -1], [2.2, 3 + i * 0.3, -0.8], [1.6, 2.4 + i * 0.6, -0.6]), 0.025, 0.8, 0.3);

  const goma = lineal("#1f5f55");
  const manguera = malla();
  manguera.tubo([...curva([2.6, 0.05, -0.5], [1.15, 0.0, -0.45], [1.05, 0.8, -0.2], 10), ...curva([1.05, 0.8, -0.2], [0.9, 1.75, 0.15], [0.33, 1.48, 0.28], 14).slice(1)], 0.045, 0.045, goma, 0);
  manguera.tubo([[0.33, 1.48, 0.28], [0.27, 1.4, 0.29]], 0.058, 0.05, lineal("#e8b23c"), 5);
  const suelta = malla();
  suelta.tubo([...curva([2.6, 0.05, -0.5], [1.7, 0.0, -0.2], [1.55, 0.05, 0.4], 10), ...curva([1.55, 0.05, 0.4], [1.42, 0.09, 0.82], [1.08, 0.08, 0.85], 10).slice(1)], 0.045, 0.045, goma, 0);
  suelta.tubo([[1.08, 0.08, 0.85], [0.99, 0.08, 0.85]], 0.058, 0.05, lineal("#e8b23c"), 5);

  const gota = malla();
  gota.bola([0, 0, 0], 1, lineal("#8fd0ff"), 5);
  const charco = malla();
  charco.torno([[1, 0.004], [0, 0.012]], lineal("#4a3a3c"), 5, 40);

  return { fijo, plato, maceta, fronda, manguera, suelta, gota, charco };
}

export function crearEscena(lienzo) {
  const gl = lienzo.getContext("webgl2", { antialias: true });
  if (!gl) return null;
  const programa = (vs, fs) => {
    const p = gl.createProgram();
    for (const [tipo, texto] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(tipo);
      gl.shaderSource(s, texto);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const u = {};
    for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) {
      const { name } = gl.getActiveUniform(p, i);
      u[name] = gl.getUniformLocation(p, name);
    }
    return { p, u };
  };
  const luz = programa(VS, FS), oscuro = programa(VS_SOMBRA, FS_SOMBRA);
  const mallas = {};
  for (const [nombre, g] of Object.entries(construir())) {
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(g.d), gl.STATIC_DRAW);
    [[0, 3, 0], [1, 3, 12], [2, 4, 24]].forEach(([i, n, desde]) => {
      gl.enableVertexAttribArray(i);
      gl.vertexAttribPointer(i, n, gl.FLOAT, false, 40, desde);
    });
    mallas[nombre] = { vao, n: g.d.length / 10 };
  }

  const TAM = 1024;
  const textura = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, textura);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.DEPTH_COMPONENT24, TAM, TAM, 0, gl.DEPTH_COMPONENT, gl.UNSIGNED_INT, null);
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
    [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
    [gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  const marco = gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER, marco);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, textura, 0);
  gl.drawBuffers([gl.NONE]);
  gl.readBuffer(gl.NONE);
  gl.enable(gl.DEPTH_TEST);

  const visor = document.createElement("canvas");
  visor.width = 512;
  visor.height = 128;
  const tinta = visor.getContext("2d");
  const PANT = `#version 300 es
uniform mat4 vp; out vec2 u;
void main() { u = vec2(gl_VertexID & 1, gl_VertexID >> 1);
  gl_Position = vp * vec4(mix(-0.5, 0.5, u.x), mix(0.035, 0.245, u.y), 0.684, 1.0); }`;
  const PANT_F = `#version 300 es
precision mediump float; uniform sampler2D t; in vec2 u; out vec4 o;
void main() { o = texture(t, vec2(u.x, 1.0 - u.y)); }`;
  const pantalla = programa(PANT, PANT_F);
  const texVisor = gl.createTexture();
  const vacio = gl.createVertexArray();
  let textoVisor = null;
  function escribir(texto, color) {
    if (textoVisor === texto + color) return;
    textoVisor = texto + color;
    tinta.fillStyle = "#0e1a14";
    tinta.fillRect(0, 0, 512, 128);
    tinta.fillStyle = color;
    tinta.font = "700 84px Bricolage, system-ui, sans-serif";
    tinta.textAlign = "center";
    tinta.textBaseline = "middle";
    tinta.fillText(texto, 256, 68);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, texVisor);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, visor);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.activeTexture(gl.TEXTURE0);
  }

  function cielo(minuto) {
    const h = (minuto % 1440) / 60;
    const alto = Math.sin(Math.PI * (h - 6) / 12);
    const dia = Math.max(0, Math.min(1, alto * 4 + 0.35));
    const calido = Math.max(0, 1 - Math.max(alto, 0) * 1.5);
    const solDia = unidad([-Math.cos(Math.PI * (h - 6) / 12) * 0.9, 0.3 + Math.max(alto, 0) * 0.8, 0.62]);
    const sol = unidad(mezcla([0.55, 0.75, 0.55], solDia, dia));
    const colorSol = mezcla([0.34, 0.5, 0.95], mezcla([2.15, 2.0, 1.75], [2.5, 1.2, 0.5], calido), dia);
    const cieloAmb = mezcla([0.1, 0.14, 0.34], mezcla([0.42, 0.52, 0.68], [0.46, 0.28, 0.36], calido), dia);
    const sueloAmb = mezcla([0.09, 0.07, 0.11], [0.36, 0.2, 0.13], dia);
    return { sol, colorSol, cieloAmb, sueloAmb };
  }

  function dibujar(e) {
    const razon = Math.min(2, window.devicePixelRatio || 1);
    const ancho = Math.round(lienzo.clientWidth * Math.min(razon, 1.5)), alto = Math.round(lienzo.clientHeight * Math.min(razon, 1.5));
    if (!ancho || !alto) return;
    if (lienzo.width !== ancho || lienzo.height !== alto) { lienzo.width = ancho; lienzo.height = alto; }
    const aspecto = ancho / alto;
    const centro = [0, 1.14, 0];
    const vertical = 2 * Math.atan(Math.max(2.95 / 2, 2.05 / 2 / aspecto) / 5);
    const ojo = [0, 2.45, 4.85];
    const vp = multiplica(perspectiva(vertical, aspecto), mira(ojo, centro));
    const c = cielo(e.minuto);
    const luzVP = multiplica(ortogonal(3.6, 14), mira(suma(centro, por(c.sol, 7)), centro));

    const baja = -e.hundido * 0.15;
    const piezas = [
      ["fijo", [0, 0, 0]], ["fronda", [0, 0, 0]],
      ["plato", [0, baja, 0]], ["maceta", [0, baja, 0]],
      [e.suelta ? "suelta" : "manguera", [0, 0, 0]],
    ];
    if (e.charco > 0.01) piezas.push(["charco", [0.82, 0, 0.88], e.charco * 0.38]);
    for (const g of e.gotas) piezas.push(["gota", g, 0.025]);

    const pintar = (prog, camara) => {
      gl.useProgram(prog.p);
      gl.uniformMatrix4fv(prog.u.vp, false, camara);
      gl.uniformMatrix4fv(prog.u.luzVP, false, luzVP);
      gl.uniform1f(prog.u.viento, e.viento);
      gl.uniform1f(prog.u.marchito, e.marchito);
      for (const [nombre, mueve, escala = 1] of piezas) {
        gl.uniform3fv(prog.u.mueve, mueve);
        gl.uniform1f(prog.u.escala, escala);
        gl.bindVertexArray(mallas[nombre].vao);
        gl.drawArrays(gl.TRIANGLES, 0, mallas[nombre].n);
      }
    };
    gl.bindTexture(gl.TEXTURE_2D, null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, marco);
    gl.viewport(0, 0, TAM, TAM);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    pintar(oscuro, luzVP);

    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, ancho, alto);
    gl.clearColor(0.17, 0.09, 0.07, 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.useProgram(luz.p);
    gl.bindTexture(gl.TEXTURE_2D, textura);
    gl.uniform3fv(luz.u.sol, c.sol);
    gl.uniform3fv(luz.u.colorSol, c.colorSol);
    gl.uniform3fv(luz.u.cieloAmb, c.cieloAmb);
    gl.uniform3fv(luz.u.sueloAmb, c.sueloAmb);
    gl.uniform3fv(luz.u.ojo, ojo);
    gl.uniform1f(luz.u.humedad, e.humedad);
    pintar(luz, vp);

    escribir(e.visor, e.colorVisor);
    gl.useProgram(pantalla.p);
    gl.uniformMatrix4fv(pantalla.u.vp, false, vp);
    gl.uniform1i(pantalla.u.t, 1);
    gl.bindVertexArray(vacio);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }

  return { dibujar, olvidarVisor: () => { textoVisor = null; } };
}
