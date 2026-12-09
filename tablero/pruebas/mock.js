// Simula claude.use(...) para probar Curtis fuera de claude.ai: registro (db), Claude (sample), conectores (mcp) y permisos.
(() => {
  const store = new Map(); const subs = []; let n = 0;
  const day = (k) => { const d = new Date(Date.now() + k * 864e5); return d.toLocaleDateString('en-CA'); };
  const T = Date.now(); const viejo = T - 20 * 864e5;
  const seed = {
    'proyectos/p-naipes': { nombre: 'Tienda aeropuerto · Naipes', icono: '🃏', color: 'earth', estado: 'activo', entrega: day(3), secciones: [{ id: 'diseno', nombre: 'Diseño del naipe' }], creado: T },
    'proyectos/p-pink': { nombre: 'Pinkslay - web', icono: '💻', color: 'clay', estado: 'activo', secciones: [{ id: 'dis', nombre: 'Diseño' }], creado: T },
    'items/t1': { tipo: 'tarea', titulo: 'Naipes: Joker y adaptación vectorial de 3 cartas', estado: 'en proceso', fecha: day(0), proyecto: 'p-naipes', seccion: 'diseno', prioridad: 'alta', subtareas: [{ id: 's1', texto: 'Los 4 palos', hecho: true }, { id: 's2', texto: 'Joker', hecho: false }, { id: 's3', texto: '3 cartas', hecho: false }], creado: T, actualizado: T },
    'items/t2': { tipo: 'tarea', titulo: 'Asado del Diablo: terminar pósters', estado: 'por hacer', fecha: day(0), proyecto: '', creado: T, actualizado: T },
    'items/t3': { tipo: 'tarea', titulo: 'Pinkslay: realizar todos los artes', estado: 'por hacer', fecha: day(2), proyecto: 'p-pink', seccion: 'dis', creado: T, actualizado: T },
    'items/t4': { tipo: 'tarea', titulo: 'Tarea vieja olvidada', estado: 'por hacer', fecha: '', proyecto: '', creado: viejo, actualizado: viejo },
    'ajustes/general': { tipoCambio: '' },
  };
  Object.entries(seed).forEach(([k, v]) => store.set(k, v));
  const snapDoc = (p) => ({ id: p.split('/').pop(), exists: store.has(p), data: () => store.get(p), metadata: {} });
  const notify = () => setTimeout(() => subs.forEach((s) => s()), 0);
  const clone = (d) => JSON.parse(JSON.stringify(d));
  const docRef = (p) => ({ id: p.split('/').pop(), path: p,
    get: async () => snapDoc(p),
    set: async (d) => { store.set(p, clone(d)); notify(); },
    update: async (d) => { if (!store.has(p)) throw { code: 'invalid_argument' }; store.set(p, Object.assign({}, store.get(p), clone(d))); notify(); },
    delete: async () => { store.delete(p); notify(); },
    onSnapshot: (next) => { const f = () => next(snapDoc(p)); subs.push(f); setTimeout(f, 0); return () => {}; } });
  const colRef = (c) => ({ path: c, doc: (id) => docRef(c + '/' + (id || ('x' + (++n)))),
    add: async (d) => { const r = docRef(c + '/' + ('x' + String(++n).padStart(4, '0'))); await r.set(d); return r; },
    onSnapshot: (next) => { const f = () => { const docs = [...store.keys()].filter((k) => k.startsWith(c + '/') && k.split('/').length === 2).sort().map(snapDoc); next({ docs, size: docs.length, empty: !docs.length, docChanges: () => [], metadata: {} }); }; subs.push(f); setTimeout(f, 0); return () => {}; } });
  window.__store = store; window.__seed = (k, v) => { store.set(k, v); notify(); }; window.__prompts = []; window.__mcp = [];
  const db = { collection: colRef, doc: docRef };
  const sample = async (input, opts) => { window.__prompts.push({ input, tools: ((opts && opts.tools) || []).map((t) => t.name) }); const text = 'Respuesta de prueba.'; if (opts && opts.onText) opts.onText({ text, delta: text }); return { text, truncated: false }; };
  sample.limits = async () => ({ tools: { maxCount: 16 }, images: null });
  sample.json = async () => ({});
  const ev = () => { const a = new Date(Date.now() + 2 * 3600e3); const b = new Date(+a + 3600e3); return { id: 'ev1', summary: 'Reunión de prueba', start: { dateTime: a.toISOString() }, end: { dateTime: b.toISOString() } }; };
  const mcp = { listTools: async () => ({ servers: [], fileArgs: true }), callTool: async (server, tool, input) => {
    window.__mcp.push({ server, tool, input });
    if (tool === 'list_calendars') return { payload: { calendars: [{ id: 'yo@x.com', summary: 'yo@x.com' }] } };
    if (tool === 'list_events') return { payload: { events: [ev()] } };
    if (tool === 'list_estimates') return { payload: { data: { code: 0, estimates: [], page_context: { has_more_page: false } } } };
    if (tool === 'list_invoices') return { payload: { data: { code: 0, invoices: [] } } };
    return { payload: {} };
  } };
  const perms = { state: async () => 'granted', request: async () => ({}), manage: async () => {} };
  const caps = { db, sample, mcp, permissions: perms, assets: null };
  window.claude = { use: (name) => new Promise((r) => setTimeout(() => r(caps[name] === undefined ? null : caps[name]), 30)) };
})();
