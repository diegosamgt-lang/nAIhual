// nAIhual · herramienta de «leé la caminata» (A65, FIJA 30-nov). La usa Claude, no la app.
//
//   node herramientas/caminata.mjs pagina  <campo.json> <salida.html>
//       Arma la página de revisión: las rutas (C1, C2…) y las marcas (M1, M2…) sobre un plano sencillo,
//       con los lugares del catálogo y lo ya aprobado de referencia. Claude la publica y el agente dice qué se aprueba.
//
//   node herramientas/caminata.mjs aprobar <campo.json> [--caminata C1=Nombre de la calle] [--esquina M3] [--datos app/data]
//       Carga SOLO lo aprobado: rutas a app/data/calles.js y esquinas a app/data/esquinas.js. No repite: reemplaza lo que ya estaba.
//       No guarda nombres de personas (el repositorio es público): «de» queda como «agente».
//
// <campo.json> es lo que devuelve el buzón (colección «campo»): una lista de documentos o { docs: [...] }.
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';

const RAIZ = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..');

function leerJSON(f) { const j = JSON.parse(fs.readFileSync(f, 'utf8')); return Array.isArray(j) ? j : (j.docs || []); }
function leerDatos(f, nombre) {
  if (!fs.existsSync(f)) return [];
  const ctx = { window: {} }; vm.createContext(ctx); vm.runInContext(fs.readFileSync(f, 'utf8'), ctx);
  return Array.isArray(ctx.window[nombre]) ? ctx.window[nombre] : [];
}
function metros(a, b, c, d) { const k = Math.PI / 180, x = (d - b) * k * Math.cos((a + c) / 2 * k), y = (c - a) * k; return Math.sqrt(x * x + y * y) * 6371000; }
const esc = (t) => String(t == null ? '' : t).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const https = (u) => (/^https:\/\//.test(String(u || '')) ? String(u) : '');

// Las caminatas (con sus tramos en orden) y las marcas, numeradas siempre igual para el mismo archivo.
export function ordenar(docs) {
  const tramos = docs.filter((d) => d && d.tipo === 'tramo' && Array.isArray(d.pts));
  const ids = [...new Set(tramos.map((t) => t.caminata || 'sin-caminata'))].sort();
  const caminatas = ids.map((id, i) => {
    const ts = tramos.filter((t) => (t.caminata || 'sin-caminata') === id).sort((a, b) => (a.n || 0) - (b.n || 0));
    const pts = [];
    ts.forEach((t) => t.pts.forEach((p) => { if (isFinite(p[0]) && isFinite(p[1])) pts.push([+p[0], +p[1], p[2] == null ? 10 : +p[2]]); }));
    const resumen = docs.find((d) => d && d.tipo === 'caminata' && d.caminata === id) || {};
    return { clave: 'C' + (i + 1), id, pts, desde: (ts[0] && ts[0].desde) || resumen.inicio || '', metros: resumen.metros || null, origen: ts.some((t) => t.origen === 'dibujo') ? 'dibujo' : 'caminata' };
  });
  const marcas = docs.filter((d) => d && d.tipo === 'marca' && isFinite(d.lat) && isFinite(d.lng))
    .sort((a, b) => String(a.fecha || '').localeCompare(String(b.fecha || '')) || String(a._id || '').localeCompare(String(b._id || '')))
    .map((m, i) => Object.assign({ clave: 'M' + (i + 1) }, m));
  const notas = docs.filter((d) => d && d.tipo === 'nota_claude');
  return { caminatas, marcas, notas };
}

// Puntos limpios para guardar: sin lecturas malas y uno cada 8 m como mínimo.
export function limpiar(pts) {
  const out = [];
  pts.filter((p) => (p[2] == null ? 10 : p[2]) <= 30).forEach((p) => { const u = out[out.length - 1]; if (!u || metros(u[0], u[1], p[0], p[1]) >= 8) out.push([+(+p[0]).toFixed(6), +(+p[1]).toFixed(6)]); });
  const ult = pts[pts.length - 1];
  if (ult && out.length && (out[out.length - 1][0] !== +(+ult[0]).toFixed(6) || out[out.length - 1][1] !== +(+ult[1]).toFixed(6))) out.push([+(+ult[0]).toFixed(6), +(+ult[1]).toFixed(6)]);
  return out;
}

export function pagina(docs, datos) {
  const { caminatas, marcas, notas } = ordenar(docs);
  // Lugares del catálogo con su punto (solo los que no son aproximados), de referencia.
  const lugares = leerDatos(path.join(datos, 'lugares.js'), 'NAIHUAL_LUGARES').map((l) => Object.assign({}, l, { geo: l && l.coords && !l.coords.aprox ? l.coords : null })).filter((l) => l.geo && isFinite(l.geo.lat) && isFinite(l.geo.lng));
  const calles = leerDatos(path.join(datos, 'calles.js'), 'NAIHUAL_CALLES');
  const esquinas = leerDatos(path.join(datos, 'esquinas.js'), 'NAIHUAL_ESQUINAS');
  // Plano sencillo (latitud y longitud, sin mapa de nadie): se encuadra en lo caminado y lo que ya existe.
  const todos = [].concat(...caminatas.map((c) => c.pts), marcas.map((m) => [m.lat, m.lng]), ...calles.map((c) => c.pts || []), esquinas.map((e) => [e.lat, e.lng]));
  const base = todos.length ? todos : lugares.map((l) => [l.geo.lat, l.geo.lng]);
  let la0 = Math.min(...base.map((p) => p[0])), la1 = Math.max(...base.map((p) => p[0])), ln0 = Math.min(...base.map((p) => p[1])), ln1 = Math.max(...base.map((p) => p[1]));
  const pad = 0.0006; la0 -= pad; la1 += pad; ln0 -= pad; ln1 += pad;
  // Que el plano no salga ni muy alto ni muy ancho (una ruta recta lo estiraría).
  const kx0 = Math.cos(((la0 + la1) / 2) * Math.PI / 180), anchoM = (ln1 - ln0) * kx0, altoM = la1 - la0;
  if (altoM > 1.3 * anchoM) { const extra = (altoM / 1.3 / kx0 - (ln1 - ln0)) / 2; ln0 -= extra; ln1 += extra; }
  else if (anchoM > 1.6 * altoM) { const extra = (anchoM / 1.6 - altoM) / 2; la0 -= extra; la1 += extra; }
  const kx = kx0, W = 900, H = Math.max(300, Math.round(W * (la1 - la0) / ((ln1 - ln0) * kx)));
  const X = (ln) => ((ln - ln0) / (ln1 - ln0) * W).toFixed(1), Y = (la) => ((la1 - la) / (la1 - la0) * H).toFixed(1);
  const linea = (pts, cls) => `<polyline class="${cls}" points="${pts.map((p) => X(p[1]) + ',' + Y(p[0])).join(' ')}"/>`;
  const dentro = (la, ln) => la >= la0 && la <= la1 && ln >= ln0 && ln <= ln1;
  let svg = '';
  calles.forEach((c) => { if ((c.pts || []).length > 1) svg += linea(c.pts, 'aprobada'); });
  lugares.forEach((l) => { if (dentro(l.geo.lat, l.geo.lng)) svg += `<circle class="lugar" cx="${X(l.geo.lng)}" cy="${Y(l.geo.lat)}" r="3"><title>${esc(l.nombre || l.id)}</title></circle>`; });
  esquinas.forEach((e) => { svg += `<rect class="esq" x="${(+X(e.lng) - 3).toFixed(1)}" y="${(+Y(e.lat) - 3).toFixed(1)}" width="6" height="6"><title>${esc(e.calle + 'a Calle y ' + e.avenida + 'a Avenida (aprobada)')}</title></rect>`; });
  caminatas.forEach((c) => { if (c.pts.length > 1) { svg += linea(c.pts, 'ruta'); const p = c.pts[0]; svg += `<text class="et ruta-et" x="${X(p[1])}" y="${Y(p[0])}" dy="-8">${c.clave}</text>`; } });
  marcas.forEach((m) => { svg += `<g class="marca"><circle cx="${X(m.lng)}" cy="${Y(m.lat)}" r="9"/><text class="et" x="${X(m.lng)}" y="${Y(m.lat)}" dy="3.5" text-anchor="middle">${m.clave.slice(1)}</text></g>`; });
  const filasC = caminatas.map((c) => `<tr><td><b>${c.clave}</b>${c.origen === 'dibujo' ? ' (dibujada)' : ''}</td><td>${esc(String(c.desde).slice(0, 16).replace('T', ' '))}</td><td>${c.pts.length}</td><td>${c.metros ? Math.round(c.metros) + ' m' : ''}</td></tr>`).join('');
  const filasM = marcas.map((m) => {
    const f = https(m.foto);
    const que = m.clase === 'esquina' && m.calle && m.avenida ? `${m.calle}a Calle y ${m.avenida}a Avenida` : '';
    return `<tr><td><b>${m.clave}</b></td><td>${esc(m.clase || '')}</td><td>${esc(m.rotulo || m.nombre || '')}${que ? '<br><small>' + esc(que) + '</small>' : ''}${m.nota ? '<br><small>' + esc(m.nota) + '</small>' : ''}</td><td>±${esc(m.acc || '?')} m</td><td>${f ? `<a href="${esc(f)}">foto</a>` : ''}</td></tr>`;
  }).join('');
  const filasN = notas.map((n) => `<li>${esc(n.texto || '')}</li>`).join('');
  return `<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Caminata para revisar</title>
<style>
:root { --fondo: #f3f1ec; --papel: #fff; --tinta: #1d2125; --tenue: #62676d; --linea: rgba(29,33,37,.14); --ruta: #e0a800; --aprobada: #9a8f78; --marca: #2f4b7c; --lugar: #b9b2a6; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --fondo: #121518; --papel: #1b1f23; --tinta: #eceae4; --tenue: #9c9a93; --linea: rgba(236,234,228,.16); --ruta: #f2c200; --aprobada: #8a8270; --marca: #93acdb; --lugar: #4a4f55; } }
:root[data-theme="dark"] { --fondo: #121518; --papel: #1b1f23; --tinta: #eceae4; --tenue: #9c9a93; --linea: rgba(236,234,228,.16); --ruta: #f2c200; --aprobada: #8a8270; --marca: #93acdb; --lugar: #4a4f55; }
* { box-sizing: border-box; } body { margin: 0; background: var(--fondo); color: var(--tinta); font: 16px/1.5 system-ui, -apple-system, sans-serif; }
main { max-width: 960px; margin: 0 auto; padding: 16px; } h1 { font-size: 24px; margin: 8px 0; } p { color: var(--tenue); }
.plano { width: 100%; height: auto; background: var(--papel); border: 1px solid var(--linea); border-radius: 16px; }
.ruta { fill: none; stroke: var(--ruta); stroke-width: 5; stroke-linecap: round; stroke-linejoin: round; }
.aprobada { fill: none; stroke: var(--aprobada); stroke-width: 7; stroke-linecap: round; stroke-linejoin: round; opacity: .7; }
.lugar { fill: var(--lugar); } .esq { fill: var(--tinta); }
.marca circle { fill: var(--marca); stroke: #fff; stroke-width: 2; } .marca .et { fill: #fff; font-size: 10px; }
.et { font: 700 12px system-ui, sans-serif; fill: var(--tinta); } .ruta-et { paint-order: stroke; stroke: var(--papel); stroke-width: 3px; }
.tabla { width: 100%; overflow-x: auto; } table { border-collapse: collapse; width: 100%; background: var(--papel); border-radius: 12px; overflow: hidden; }
td, th { padding: 8px 10px; border-bottom: 1px solid var(--linea); text-align: left; vertical-align: top; } small { color: var(--tenue); }
a { color: var(--marca); } .ley { display: flex; flex-wrap: wrap; gap: 12px; font-size: 14px; color: var(--tenue); }
</style></head><body><main>
<h1>Caminata para revisar</h1>
<p>En amarillo, las rutas caminadas (C1, C2…); en azul, las marcas numeradas. En gris, lo que ya está aprobado y los lugares del catálogo, de referencia. Nada de esto está publicado todavía.</p>
<div class="ley"><span>${caminatas.length} rutas</span><span>${marcas.length} marcas</span><span>${notas.length} notas</span></div>
<svg class="plano" viewBox="0 0 ${W} ${H}" role="img" aria-label="Plano de la caminata">${svg}</svg>
<h2>Rutas</h2><div class="tabla"><table><tr><th></th><th>Inicio</th><th>Puntos</th><th>Largo</th></tr>${filasC || '<tr><td colspan="4">Sin rutas</td></tr>'}</table></div>
<h2>Marcas</h2><div class="tabla"><table><tr><th></th><th>Tipo</th><th>Qué dice</th><th>Margen</th><th></th></tr>${filasM || '<tr><td colspan="5">Sin marcas</td></tr>'}</table></div>
${filasN ? '<h2>Notas para Claude</h2><ul>' + filasN + '</ul>' : ''}
<p>Para aprobar, decile a Claude, por ejemplo: «C1 es la 9a Calle Oriente; aprobá las esquinas M2 y M5». Solo eso se carga al mapa.</p>
</main></body></html>`;
}

function escribirDatos(f, nombre, lista) {
  const viejo = fs.existsSync(f) ? fs.readFileSync(f, 'utf8') : '';
  const i = viejo.indexOf('window.' + nombre);
  const cabeza = i > 0 ? viejo.slice(0, i) : '';
  const cuerpo = lista.length ? '[\n' + lista.map((x) => '  ' + JSON.stringify(x)).join(',\n') + '\n]' : '[]';
  fs.writeFileSync(f, cabeza + 'window.' + nombre + ' = ' + cuerpo + ';\n');
}

export function aprobar(docs, datos, pedido) {
  const { caminatas, marcas } = ordenar(docs);
  const fCalles = path.join(datos, 'calles.js'), fEsq = path.join(datos, 'esquinas.js');
  const calles = leerDatos(fCalles, 'NAIHUAL_CALLES'), esquinas = leerDatos(fEsq, 'NAIHUAL_ESQUINAS');
  const hecho = { calles: [], esquinas: [], dudas: [] };
  (pedido.caminatas || []).forEach(({ clave, nombre }) => {
    const c = caminatas.find((x) => x.clave === clave || x.id === clave); if (!c) { hecho.dudas.push(clave + ': no existe'); return; }
    const pts = limpiar(c.pts); if (pts.length < 2) { hecho.dudas.push(clave + ': muy pocos puntos buenos'); return; }
    const nueva = { id: c.id, nombre: String(nombre || ''), pts, fecha: String(c.desde || '').slice(0, 10), fuente: c.origen === 'dibujo' ? 'dibujo' : 'caminata', de: 'agente' };
    const k = calles.findIndex((x) => x.id === c.id); if (k >= 0) calles[k] = nueva; else calles.push(nueva);
    hecho.calles.push(c.clave);
  });
  (pedido.esquinas || []).forEach((clave) => {
    const m = marcas.find((x) => x.clave === clave || x._id === clave); if (!m) { hecho.dudas.push(clave + ': no existe'); return; }
    if (m.clase !== 'esquina' || !(+m.calle >= 1) || !(+m.avenida >= 1)) { hecho.dudas.push(clave + ': no es una esquina con calle y avenida'); return; }
    const nueva = { calle: +m.calle, avenida: +m.avenida, lat: +m.lat, lng: +m.lng, acc: m.acc || null, rotulo: String(m.rotulo || ''), foto: https(m.foto), fecha: String(m.fecha || '').slice(0, 10), de: 'agente' };
    const k = esquinas.findIndex((x) => +x.calle === nueva.calle && +x.avenida === nueva.avenida); if (k >= 0) esquinas[k] = nueva; else esquinas.push(nueva);
    hecho.esquinas.push(m.clave);
  });
  if (hecho.calles.length) escribirDatos(fCalles, 'NAIHUAL_CALLES', calles);
  if (hecho.esquinas.length) escribirDatos(fEsq, 'NAIHUAL_ESQUINAS', esquinas);
  return hecho;
}

const [, , orden, entrada, ...resto] = process.argv;
if (orden === 'pagina' || orden === 'aprobar') {
  const datosI = resto.indexOf('--datos'), datos = datosI >= 0 ? path.resolve(resto[datosI + 1]) : path.join(RAIZ, 'app', 'data');
  const docs = leerJSON(entrada);
  if (orden === 'pagina') {
    const salida = resto[0]; fs.writeFileSync(salida, pagina(docs, datos)); console.log('Página de revisión: ' + salida);
  } else {
    const pedido = { caminatas: [], esquinas: [] };
    for (let i = 0; i < resto.length; i++) {
      if (resto[i] === '--caminata') { const [clave, ...n] = String(resto[++i]).split('='); pedido.caminatas.push({ clave, nombre: n.join('=') }); }
      if (resto[i] === '--esquina') pedido.esquinas.push(String(resto[++i]));
    }
    console.log(JSON.stringify(aprobar(docs, datos, pedido)));
  }
} else if (orden) {
  console.log('Uso: node herramientas/caminata.mjs pagina <campo.json> <salida.html> | aprobar <campo.json> [--caminata C1=Nombre] [--esquina M3] [--datos app/data]');
  process.exitCode = 1;
}
