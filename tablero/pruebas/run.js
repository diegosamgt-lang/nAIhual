// Pruebas de Curtis en Chromium con conectores simulados. Uso: node pruebas/run.js  (desde tablero/)
const { chromium } = require('/opt/node22/lib/node_modules/playwright');
const fs = require('fs'); const path = require('path');
const D = path.join(require('os').tmpdir(), 'curtis-pruebas'); fs.mkdirSync(D, { recursive: true });
const body = fs.readFileSync(path.join(__dirname, '..', 'curtis.html'), 'utf8');
fs.writeFileSync(D + '/page.html', '<!doctype html><html><head><meta charset=utf8><meta name=viewport content="width=device-width,initial-scale=1"><style>body{margin:0}[hidden]{display:none!important}</style></head><body>' + body + '</body></html>');
const R = []; const ok = (n, c, x = '') => R.push((c ? '✅ ' : '❌ ') + n + (x ? ' — ' + x : ''));
(async () => {
  const b = await chromium.launch({ executablePath: '/opt/pw-browsers/chromium' });
  const ctx = await b.newContext({ viewport: { width: 1280, height: 900 }, timezoneId: 'America/Guatemala' });
  const p = await ctx.newPage(); global.__p = p;
  const errors = []; p.on('pageerror', (e) => errors.push(e.message)); p.on('console', (m) => { if (m.type() === 'error' && !/fonts|ERR_|net::|Failed to load resource/.test(m.text())) errors.push(m.text()); });
  await p.route(/fonts\.|cdnjs/, (r) => r.abort());
  await p.addInitScript({ path: path.join(__dirname, 'mock.js') });
  await p.goto('file://' + D + '/page.html'); await p.waitForSelector('#main'); await p.waitForTimeout(900);
  const W = (ms = 250) => p.waitForTimeout(ms); const txt = (s) => p.locator(s).first().innerText().catch(() => '');
  const store = () => p.evaluate(() => [...window.__store.entries()].map(([k, v]) => ({ k, ...v })));
  let s;
  // prioridades
  ok('Widget de prioridades arriba en Inicio', await p.locator('.wgrid > .wg').first().evaluate((e) => e.classList.contains('wg-prio')));
  await p.click('.wg-prio button:has-text("Elegir prioridades")'); await W();
  await p.fill('.modal textarea', 'Asado del Diablo\nPropuesta El Comalote\nNaipes\nPinkslay'); await p.click('.modal button:has-text("Guardar")'); await W(400);
  ok('Prioridades guardadas en orden', (await p.locator('.wg-prio .prio-i').count()) === 4 && (await txt('.wg-prio .prio-i.primera')).includes('Asado del Diablo'));
  await p.click('.side .nav-btn:has-text("Mis tareas")'); await W(300);
  ok('Bloque de prioridades primero en Mis tareas', await p.evaluate(() => document.querySelector('.tb-grid > .tblk').dataset.blk) === 'prio');
  ok('Recordatorio debajo del título', (await txt('#main .recuerda')).length > 8);
  await p.click('.trow:has-text("Joker") .trow-main'); await W(400);
  await p.selectOption('.drawer select[aria-label="Prioridad de la semana"]', '3'); await W(300);
  await p.click('.drawer button[aria-label^="Pendiente abierto"]'); await W(400);
  s = await store(); { const t = s.find((x) => x.k === 'items/t1'); ok('Asignar prioridad y pendiente abierto desde el detalle', t.prio === 3 && t.abierto === true); }
  ok('Sendero y «Cómo vas» en el detalle', (await txt('.drawer')).includes('Cómo vas'));
  await p.keyboard.press('Escape'); await W(300);
  ok('La prioridad muestra la tarea que sigue y el pendiente abierto', (await txt('.tblk.g-prio')).includes('Sigue: Naipes: Joker') && (await txt('.tblk.g-prio .prio-ab')).includes('Joker'));
  ok('Etiqueta de prioridad y «No olvidar» en la fila', (await txt('.trow:has-text("Joker")')).includes('3 · Naipes') && (await txt('.trow:has-text("Joker")')).includes('No olvidar'));
  ok('Aviso de tarea estancada', (await txt('#main .estancadas')).includes('Tarea vieja olvidada'));
  // presupuesto
  await p.evaluate(() => { const k = 'ajustes/general'; window.__seed(k, Object.assign({}, window.__store.get(k), { presupuesto: { gastos: [{ id: 'g1', nombre: 'Luz', monto: 700, cada: 'mes', moneda: 'Q', parte: 1 }, { id: 'g2', nombre: 'Súper', monto: 400, cada: 'semana', moneda: 'Q', parte: 0.5 }, { id: 'g3', nombre: 'Carro', monto: 400, cada: '3meses', moneda: 'Q', parte: 0.5 }, { id: 'g4', nombre: 'Suscripciones', monto: 100, cada: 'mes', moneda: 'US$', parte: 1 }], ingresos: [{ id: 'i1', nombre: 'Jura', monto: 1200, moneda: 'Q', seguro: true, factura: false }, { id: 'i2', nombre: 'El Comalote', monto: 5000, moneda: 'Q', seguro: false, factura: true }], deudas: [{ id: 'd1', nombre: 'Tarjeta dólares', saldo: 1400, moneda: 'US$', tasa: 3, minimo: 50 }, { id: 'd2', nombre: 'Tarjeta quetzales', saldo: 5000, moneda: 'Q', tasa: '', minimo: 200 }], pagoDeuda: 2000, colchonMes: 500, colchonMeta: 3000, impuesto: 5 } })); });
  await W(400);
  await p.click('.side .nav-btn:has-text("Dinero")'); await W(300); await p.click('.seg >> text=Presupuesto'); await W(400);
  { const t = await txt('#main');
    ok('Gastos al mes, tu parte (700 + 866.67 + 66.67 + 770 = 2,403)', t.includes('Q2,403'));
    ok('Necesitás = gastos + deuda + colchón (4,903)', t.includes('Q4,903'));
    ok('Seguro solo lo firmado; falta 3,703; con Comalote al 95% sobran 1,047', t.includes('Q1,200') && t.includes('Q3,703') && t.includes('Q1,047'));
    ok('Interés mensual por deuda (1,400 × 7.7 × 3% = 323) y aviso de tasa faltante', t.includes('Q323 de interés al mes') && t.includes('falta la tasa'));
    ok('Plan de pago con meses y aviso sin tasa', /terminás en \d+ meses/.test(t) && t.includes('falta la tasa de alguna deuda'));
    ok('Aviso de tipo de cambio sin guardar', t.includes('Q7.70'));
    ok('Lección 📘', (await txt('.leccion')).length > 20); }
  await p.fill('input[aria-label="Monto de Luz"]', '800'); await p.press('input[aria-label="Monto de Luz"]', 'Tab'); await W(500);
  s = await store(); ok('Editar un gasto se guarda', s.find((x) => x.k === 'ajustes/general').presupuesto.gastos[0].monto === 800);
  await p.screenshot({ path: D + '/presupuesto.png', fullPage: true });
  for (const tab of ['Resumen', 'Cotizaciones', 'Facturas', 'Catálogo', 'Calculadora', 'Gastos']) { await p.click('.seg >> text=' + tab); await W(200); }
  ok('Todas las pestañas de Dinero abren', true);
  // Curtis sabe
  await p.click('.side .nav-btn:has-text("Curtis")'); await W(300);
  await p.fill('#ask-c-general textarea', '¿Cómo voy?'); await p.press('#ask-c-general textarea', 'Enter'); await W(800);
  { const pr = JSON.stringify(await p.evaluate(() => window.__prompts.filter((x) => Array.isArray(x.input)).pop())); ok('Curtis conoce prioridades, pendientes abiertos, presupuesto y su rol financiero', /PRIORIDADES DE LA SEMANA/.test(pr) && /PENDIENTES ABIERTOS/.test(pr) && /SU PRESUPUESTO/.test(pr) && /MAESTRO FINANCIERO/.test(pr)); }
  for (const v of ['Proyectos', 'Registro', 'Foco', 'Inicio']) { await p.click('.side .nav-btn:has-text("' + v + '")'); await W(250); }
  await p.screenshot({ path: D + '/inicio.png', fullPage: true });
  ok('Sin palabras rotas', !/\b(null|undefined|NaN)\b|\[object/.test(await p.evaluate(() => document.body.innerText)));
  await p.setViewportSize({ width: 390, height: 844 }); await W(300);
  let ancho = 0; for (const v of ['Inicio', 'Tareas', 'Proyectos', 'Dinero']) { await p.click('.tab-btn >> text=' + v); await W(250); if (v === 'Dinero') { await p.click('.seg >> text=Presupuesto'); await W(250); } const sw = await p.evaluate(() => document.documentElement.scrollWidth); if (sw > 390) console.log('ANCHO', v, sw, await p.evaluate(() => [...document.querySelectorAll('body *')].filter((e) => e.getBoundingClientRect().right > 391 && !e.closest('.scroll-x')).slice(0, 5).map((e) => e.tagName + '.' + (e.getAttribute('class') || '') + '|' + Math.round(e.getBoundingClientRect().right)).join(' ; '))); ancho = Math.max(ancho, sw); }
  ok('Celular sin scroll de lado', ancho <= 390, 'ancho ' + ancho);
  await p.screenshot({ path: D + '/celular.png', fullPage: true });
  ok('Sin errores de código', errors.length === 0, errors.slice(0, 3).join(' | '));
  console.log(R.join('\n')); console.log('Capturas en ' + D); await b.close(); process.exit(R.some((x) => x.startsWith('❌')) ? 1 : 0);
})().catch(async (e) => { try { await global.__p.screenshot({ path: D + '/fallo.png' }); } catch (x) {} console.log(R.join('\n')); console.log('FALLO:', e.message.split('\n').slice(0, 3).join(' | ')); process.exit(1); });
