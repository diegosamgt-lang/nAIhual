"""Pruebas automáticas de nAIhual (app/index.html + app/data/*.js), en modo vista previa y en modo pública.

Uso (desde la raíz del repositorio):
    python3 pruebas/prueba_piloto.py

Necesita Python 3 y Playwright con Chromium (vienen instalados en el entorno de Claude Code en la nube;
no son dependencias de la app). Levanta un servidor local en 127.0.0.1, abre la app a 390 px de ancho
y usa catálogos y configuraciones de prueba (inventados solo para la prueba, nunca se publican):
0, 1 y 3 cafés, vista interna encendida o apagada, y la beta (en el teléfono y con base de datos simulada).
Las cifras del catálogo (cuántos lugares, cuántos por categoría) se calculan de data/lugares.js: no hay que cambiarlas a mano.
No prueba un celular real ni que Google Maps caiga en el lugar correcto: eso lo tiene que hacer una persona.
"""
import collections
import functools
import http.server
import json
import os
import re
import socketserver
import subprocess
import sys
import threading
import urllib.request
import urllib.error
from urllib.parse import unquote

from playwright.sync_api import sync_playwright
from playwright.sync_api import Browser as _Browser

# 5.13: la bienvenida sale la primera vez. Las pruebas de siempre la dan por vista; la suya usa sin_bienvenida=False.
_nc_orig = _Browser.new_context
def _nc_con_bienvenida(self, *a, **k):
    vista = k.pop('sin_bienvenida', True)
    c = _nc_orig(self, *a, **k)
    if vista:
        c.add_init_script("try { if (!localStorage.getItem('naihual.bienvenida')) localStorage.setItem('naihual.bienvenida', '1'); } catch (e) {}")
    return c
_Browser.new_context = _nc_con_bienvenida

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'app')
EXE = os.environ.get('CHROMIUM_PATH', '/opt/pw-browsers/chromium')
RESULTS = []
HOSTS = {}
# cdnjs: el programa del mapa real (Leaflet), solo al abrir «Mapa»; tile.openstreetmap.org: sus imágenes.
PERMITIDOS = {'127.0.0.1', 'fonts.googleapis.com', 'fonts.gstatic.com', 'file', 'cdnjs.cloudflare.com', 'tile.openstreetmap.org'}


def catalogo_real():
    regs = []
    for linea in open(os.path.join(APP, 'data', 'lugares.js'), encoding='utf-8'):
        linea = linea.strip()
        if linea.startswith('{"id"'):
            regs.append(json.loads(linea.rstrip(',')))
    return [r for r in regs if r.get('estado') not in ('pausado', 'retirado')]


CATALOGO = catalogo_real()
TOTAL = len(CATALOGO)
# Publicados según las mismas reglas de la app (estado, dirección, fuente, fecha y quién verificó).
PUBLICADOS = len([r for r in CATALOGO if r.get('estado') == 'publicado' and r.get('direccion') and r.get('fuente') and r.get('fecha_verificacion') and r.get('verifico')])
N_PLAYLISTS = len(re.findall(r"\{ id: '", open(os.path.join(APP, 'data', 'playlists.js'), encoding='utf-8').read()))
N_REFS = len(re.findall(r"\{ id: '", open(os.path.join(APP, 'data', 'referencias.js'), encoding='utf-8').read()))
N_AFUERA = len(re.findall(r"rumbo: \d", open(os.path.join(APP, 'data', 'referencias.js'), encoding='utf-8').read()))
N_FUENTES = len(re.findall(r"\{ id: '", open(os.path.join(APP, 'data', 'fuentes.js'), encoding='utf-8').read()))
POR_CAT = collections.Counter(r['categoria'] for r in CATALOGO)
# Nombres reales del catálogo: ninguno debe verse en la experiencia del visitante mientras esté en borrador.
# Solo los de 6 letras o más, para no confundirlos con palabras de la app.
NOMBRES_REALES = sorted({r['nombre'] for r in CATALOGO if len(r['nombre']) >= 6})


def abrir_cerca(pg):
    if pg.locator('[data-hoja-toggle][aria-expanded="false"]').count():
        pg.click('[data-hoja-toggle]')


def taller(pg):
    """Abre las herramientas de agente desde el panel del mapa."""
    if pg.locator('#dlg[open] [data-ag-tools]').count() == 0 and pg.locator('[data-ag-panel]').count():
        if pg.locator('[data-cerca-cerrar]').is_visible(): pg.click('[data-cerca-cerrar]')
        pg.click('[data-ag-panel]'); pg.wait_for_selector('[data-ag-tools]')


def acercar(pg, veces=1):
    """Doble toque en el centro del mapa (en el teléfono no hay botones + y −)."""
    for _ in range(veces):
        pg.evaluate("""() => { const sv = document.querySelector('[data-mv-wrap="inicio"] svg'), r = sv.getBoundingClientRect(), x = r.left + r.width * 0.5, y = r.top + r.height * 0.45;
          const ev = (t, id) => sv.dispatchEvent(new PointerEvent(t, { pointerId: id, clientX: x, clientY: y, bubbles: true, pointerType: 'touch', isPrimary: true }));
          ev('pointerdown', 61); ev('pointerup', 61); ev('pointerdown', 62); ev('pointerup', 62); }""")
        pg.wait_for_timeout(450)


def check(name, ok, detail=''):
    RESULTS.append((name, bool(ok), detail))
    print(('PASA ' if ok else 'FALLA') + ' · ' + name + (' · ' + str(detail) if detail else ''))


def lugar(id_, nombre, **kw):
    r = {'id': id_, 'nombre': nombre, 'categoria': 'cafe', 'direccion': '', 'maps_url': '', 'fuente': '', 'fuente_url': '',
         'fecha_verificacion': '', 'verifico': '', 'estado': 'borrador', 'patrocinado': False, 'horario': '', 'fuente_horario': '',
         'precio': '', 'fuente_precio': '', 'guardianes': [], 'frase': {'es': 'Frase de prueba.', 'en': 'Test phrase.'}}
    r.update(kw)
    return r


def completo(id_, nombre, **kw):
    base = dict(direccion='Calle de Prueba ' + id_, fuente='Fuente de prueba', fecha_verificacion='2026-10-20',
                verifico='Persona de prueba', estado='publicado')
    base.update(kw)
    return lugar(id_, nombre, **base)


# Fichas incompletas o no publicables: ninguna debe entrar al recorrido.
INCOMPLETAS = [
    completo('sinfuente', 'Café Sin Fuente', fuente=''),
    completo('sinfecha', 'Café Sin Fecha', fecha_verificacion=''),
    completo('fechamala', 'Café Fecha Mala', fecha_verificacion='2026-02-31'),
    completo('fechafutura', 'Café Fecha Futura', fecha_verificacion='2099-01-01'),
    completo('sinverifico', 'Café Sin Verificó', verifico=''),
    completo('sindireccion', 'Café Sin Dirección', direccion=''),
    completo('mapsmalo', 'Café Maps Malo', maps_url='https://ejemplo.invalid/mapa'),
    completo('borrador', 'Café Borrador', estado='borrador'),
    completo('pausado', 'Café Pausado', estado='pausado'),
    completo('retirado', 'Café Retirado', estado='retirado'),
    completo('horasinfuente', 'Café Horario Sin Fuente', estado='borrador', horario='7:00 a 18:00'),
]
FIX = {
    'cero': INCOMPLETAS,
    'uno': INCOMPLETAS[:3] + [completo('uno', 'Café Uno', horario='7:00 a 18:00', fuente_horario='Letrero del local (prueba)')] + INCOMPLETAS[3:],
    'cuatro': [
        completo('a', 'Café A', fuente_url='https://example.com/fuente-a'),
        completo('b', 'Café B', patrocinado=True),
        INCOMPLETAS[0],
        completo('c', 'Café C', maps_url='https://maps.app.goo.gl/prueba'),
        completo('d', 'Café D'),
    ],
}


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            # Las pruebas no tocan el servidor real de Gemini: se sirve config.js sin servidor_ia (D2 lo simula).
            if self.path.split('?')[0].endswith('/data/config.js'):
                body = re.sub(r"servidor_ia:\s*'[^']*'", "servidor_ia: ''", open(os.path.join(APP, 'data', 'config.js'), encoding='utf-8').read()).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/javascript; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            return super().do_GET()
    handler = functools.partial(Quiet, directory=APP)
    httpd = socketserver.TCPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, 'http://127.0.0.1:%d/index.html' % httpd.server_address[1]


def js(name, value):
    return 'window.%s = %s;' % (name, json.dumps(value, ensure_ascii=False))


def new_page(browser, url, fixture=None, scheme='light', config=None, hash_='', claude=None, abiertos=True):
    """config: dict = configuración de prueba · 'sin' = como si faltara data/config.js · None = la real."""
    ctx = browser.new_context(bypass_csp=True, viewport={'width': 390, 'height': 844}, color_scheme=scheme, has_touch=True)
    page = ctx.new_page()
    errors = []
    hosts = HOSTS.setdefault(id(ctx), set())
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' and 'data/config.js' not in m.text and not (config == 'sin' and '404' in m.text) else None)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: hosts.add(r.url.split('/')[2] if '://' in r.url and not r.url.startswith('data:') else r.url.split(':')[0]))
    def ok(body):
        return lambda r: r.fulfill(status=200, content_type='application/javascript; charset=utf-8', body=body)
    if fixture is not None:
        page.route('**/data/lugares.js', ok(js('NAIHUAL_LUGARES', fixture)))
    if config == 'sin':
        page.route('**/data/config.js', lambda r: r.fulfill(status=404, body=''))
    elif config is not None:
        page.route('**/data/config.js', ok(js('NAIHUAL_CONFIG', config)))
    if abiertos:
        # Desde la 3.14 lo secundario del Inicio empieza cerrado; las pruebas viejas lo abren como lo haría una persona que ya lo usó.
        page.add_init_script("if (!localStorage.getItem('naihual.app1')) localStorage.setItem('naihual.app1', JSON.stringify({ closed: { perfil: false, que: false, brujula: false, guias: false, explorar: false, idea: false } }));")
    if claude is not None:
        # Simula la función del visor de Claude (window.claude.use('sample')). Nunca llama a Claude de verdad.
        page.add_init_script('''(() => { window.__calls = []; window.__reply = %s;
          const fake = function () { return Promise.reject({ code: 'invalid_request' }); };
          fake.json = (input, opts) => { window.__calls.push(input); const r = window.__reply;
            return new Promise((res, rej) => setTimeout(() => r && r.__error ? rej({ code: r.__error, message: 'x' }) : res(r), 120)); };
          window.claude = { use: (n) => Promise.resolve(n === 'sample' ? Object.freeze(fake) : null) }; })();''' % json.dumps(claude, ensure_ascii=False))
    page.goto(url + hash_)
    page.wait_for_selector('main > *')
    return ctx, page, errors


def no_hscroll(page):
    return page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def pedir_cafe(page):
    page.click('#chips [data-chip="cafe"]')
    page.wait_for_timeout(150)
    return page.locator('.msg').last


def contrast(page, sel, propiedad='color'):
    return page.evaluate('''([sel, propiedad]) => {
      const el = document.querySelector(sel); const cs = getComputedStyle(el);
      const rgb = s => s.match(/[\\d.]+/g).slice(0, 3).map(Number);
      const lum = c => { const v = c.map(x => { x /= 255; return x <= .03928 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4); }); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
      let fondo = cs.backgroundColor, padre = el.parentElement;
      while (padre && ['transparent', 'rgba(0, 0, 0, 0)'].includes(fondo)) {
        fondo = getComputedStyle(padre).backgroundColor;
        padre = padre.parentElement;
      }
      const a = lum(rgb(cs[propiedad])), b = lum(rgb(fondo));
      return (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    }''', [sel, propiedad])




def sin_nombres(texto):
    return [n for n in NOMBRES_REALES if n in texto]


PUB = {'modo': 'publica', 'claude_responde': True, 'beta': True}
PREV = {'modo': 'vista_previa', 'claude_responde': True, 'beta': True}
GUARDIANES = ["No'j", "Iq'", 'Kej', "E'"]
FRASES_PROHIBIDAS = ['Caminá con respeto', '¿Cómo me porto', 'reglas fijas, sin IA', '¿En qué te ayudo', "Soy No'j", 'Tips para', 'en revisión: todavía no tengo lugares con fuente']


def ruta_norte_publicada():
    base = [('catedral', 'Catedral de San José', 'cultura', 3.6, 4.5),
            ('arco', 'Arco de Santa Catalina', 'cultura', 5, 2), ('merced', 'Iglesia de La Merced', 'cultura', 6, 1), ('siena', 'Siena Luz', 'cafe', 6, 2.5)]
    return [completo(i, n, categoria=c, mapa={'avenida': a, 'calle': k, 'aprox': False}) for i, n, c, a, k in base]


def cafe_flow_checks(page, name, want, mode):
    m = pedir_cafe(page)
    cards = m.locator('.cards.pilot [data-place]')
    ids = [cards.nth(i).get_attribute('data-place') for i in range(cards.count())]
    check('[%s] «%s»: muestra %d café(s)' % (mode, name, want), len(ids) == want, ids)
    bad = [i for i in ids if i in {r['id'] for r in INCOMPLETAS}]
    check('[%s] «%s»: ninguna ficha incompleta en el recorrido' % (mode, name), not bad, bad)
    for i in range(cards.count()):
        c = cards.nth(i)
        seal = c.locator('details.seal')
        check('[%s] «%s» · %s: sello «Verificado · 20 oct 2026»' % (mode, name, ids[i]), seal.get_attribute('data-seal') == 'ok' and 'Verificado · 20 oct 2026' in seal.inner_text())
        seal.locator('summary').click()
        check('[%s] «%s» · %s: el sello muestra fuente y quién comprobó' % (mode, name, ids[i]), 'Fuente:' in seal.inner_text() and 'Persona de prueba' in seal.inner_text())
        a = c.locator('a.btn[href*="google.com/maps"], a.btn[href*="maps.app.goo.gl"]')
        href = a.get_attribute('href') if a.count() else ''
        ok = href.startswith('https://www.google.com/maps/search/?api=1&query=') and ('Calle de Prueba ' + ids[i]) in unquote(href) or href == 'https://maps.app.goo.gl/prueba'
        check('[%s] «%s» · %s: «Cómo llegar» usable y con nombre accesible' % (mode, name, ids[i]), a.count() == 1 and ok and a.get_attribute('aria-label').startswith('Cómo llegar a '), href)
    return m, ids


def main():
    httpd, url = serve()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=EXE) if os.path.exists(EXE) else pw.chromium.launch()

        # =============== 0. Datos: todo lo que se nombra existe ===============
        ids = {r['id'] for r in CATALOGO}
        code = open(os.path.join(APP, 'index.html'), encoding='utf-8').read()
        pls = open(os.path.join(APP, 'data', 'playlists.js'), encoding='utf-8').read()
        refs = open(os.path.join(APP, 'data', 'referencias.js'), encoding='utf-8').read()
        nombrados = set(re.findall(r"'p:([a-z0-9]+)'", code)) | set(re.findall(r"lugar: '([a-z0-9]+)'", pls + refs)) | set(re.findall(r"paradas: \[([^\]]*)\]", pls) and re.findall(r"'([a-z0-9]+)'", ' '.join(re.findall(r"paradas: \[(.*?)\] \}", pls, re.S))))
        nombrados -= {'cafe', 'comida', 'id'}
        faltan = sorted(n for n in nombrados if n not in ids and not n.startswith('lugar'))
        check('Datos: las respuestas fijas, las playlists y las referencias nombran solo lugares activos del catálogo', not faltan, faltan)

        sw = open(os.path.join(APP, 'sw.js'), encoding='utf-8').read()
        datos = re.findall(r'<script src="(data/[a-z]+\.js)"', code)
        ver = re.search(r"var VERSION = 'nAIhual ([0-9.]+)", code).group(1)
        check('Sin señal: sw.js guarda todos los archivos de datos de la app y lleva la versión de la app (%s)' % ver, datos and all("'./%s'" % d in sw for d in datos) and "'naihual-%s'" % ver in sw, [d for d in datos if "'./%s'" % d not in sw])

        # =============== A. VISTA PREVIA con el catálogo real ===============
        ctx, page, errors = new_page(browser, url, abiertos=False)
        M = '[vista previa]'
        check(M + ' Carga el catálogo (%d), la configuración y las fuentes (%d)' % (TOTAL, N_FUENTES), page.evaluate("n => window.NAIHUAL_LUGARES.filter(r => r.estado !== 'retirado' && r.estado !== 'pausado').length === n[0] && window.NAIHUAL_CONFIG.modo === 'vista_previa' && window.NAIHUAL_FUENTES.length === n[1]", [TOTAL, N_FUENTES]))
        check(M + ' Catálogo: ningún id repetido y ninguna frase con reseñas', len({r['id'] for r in CATALOGO}) == TOTAL and not [r['id'] for r in CATALOGO if any(x in ' '.join((r.get('frase') or {}).values()).lower() for x in ['reseña', 'comentarios de maps', 'calificaci', 'agregador'])])
        # --- Inicio 4.0: ubicarse primero (FIJA 29-nov, B17) ---
        check(M + ' 5.3 Inicio abre el mapa propio y ofrece «Mi ubicación», «Cerca» y «Caminar»', all(page.locator(sel).is_visible() for sel in ('[data-donde]', '[data-hoja-toggle]', '[data-juego-ini]')) and page.locator('iframe, script[src*="openstreetmap"]').count() == 0)
        fc = page.locator('[data-mv-wrap="inicio"] [data-mv^="p:"]')
        check(M + ' 5.3 Solo se dibujan los ocho puntos con ubicación documentada', fc.count() == 8 and page.locator('.geo-nombre').count() >= 3)
        check(M + ' 5.3 Inicio sin cuadrícula, marco ni nombres de calles supuestos', page.locator('[data-mv-wrap="inicio"] rect.block, [data-mv-wrap="inicio"] .edge, [data-mv-wrap="inicio"] .mv-tramo').count() == 0 and page.locator('.mapa-cobertura').is_visible())
        vial = page.locator('[data-mv-wrap="inicio"] .mv-calles-referencia')
        fuente = page.locator('.mapa-cobertura.mapa-fuente')
        check(M + ' 5.5 Al abrir se ven calles por verificar y su fuente', vial.is_visible()
              and vial.get_attribute('d').count('M') > 1000
              and fuente.is_visible() and 'Microsoft (ODbL)' in fuente.inner_text())
        # --- 4.4: Juego y Abierto (el juego se guarda solo en el teléfono) ---
        cj = browser.new_context(bypass_csp=True, viewport={'width': 390, 'height': 844}, has_touch=True)
        cj.grant_permissions(['geolocation']); cj.set_geolocation({'latitude': 14.55679, 'longitude': -90.73402, 'accuracy': 6})
        pj = cj.new_page(); envios = []; pj.on('request', lambda r: envios.append(r.url) if r.method != 'GET' else None)
        pj.goto(url); pj.wait_for_selector('.mapa-app'); pj.wait_for_timeout(400)
        check(M + ' 4.4 El mapa abre en «Abierto», con el botón «Abierto | Juego»', pj.locator('[data-modo="abierto"][aria-pressed="true"]').count() == 1 and pj.locator('[data-modo="juego"]').count() == 1 and pj.locator('.block.gris').count() == 0)
        abrir_cerca(pj); pj.click('[data-modo="juego"]'); pj.wait_for_timeout(200)
        sombras = pj.evaluate("[...document.querySelectorAll('.mvi.sombra')].map(e => e.getAttribute('data-mv').slice(2))")
        visibles = pj.evaluate("[...document.querySelectorAll('.mvi:not(.sombra)[data-mv^=\"p:\"]')].map(e => e.getAttribute('data-mv').slice(2))")
        cat_de = lambda i: pj.evaluate("id => window.NAIHUAL_LUGARES.find(r => r.id === id).categoria", i)
        check(M + ' 5.3 Juego muestra los lugares por descubrir sin numerar cuadras', len(sombras) == 8 and not visibles and 'Lugares descubiertos · 0' in pj.inner_text('[data-juego-cuenta]'))
        pj.click('[data-cerca-cerrar]'); pj.click('[data-juego-ini]'); pj.wait_for_timeout(500)
        for i in range(8):
            cj.set_geolocation({'latitude': 14.55679 + i * 0.00005, 'longitude': -90.73402, 'accuracy': 6}); pj.wait_for_timeout(1000)
        cuenta = pj.locator('[data-juego-cuenta]').text_content()
        check(M + ' 5.3 Al caminar se descubre el Parque y se ve el trazo al instante', 'Lugares descubiertos · 1' in cuenta and pj.locator('#mv-juego').get_attribute('d').count(' L') >= 2)
        pj.click('[data-juego-fin]')
        guardado = pj.evaluate("JSON.parse(localStorage.getItem('naihual.juego') || 'null')")
        pj.reload(); pj.wait_for_selector('.mapa-app'); pj.wait_for_timeout(300)
        check(M + ' 4.4 El juego se guarda solo en este teléfono: sigue al recargar y no se manda nada', guardado and len(guardado.get('pts', [])) >= 3 and pj.locator('[data-modo="juego"][aria-pressed="true"]').count() == 1 and pj.inner_text('[data-juego-cuenta]') == cuenta and not envios, envios)
        abrir_cerca(pj); pj.click('[data-mvfiltro="cultura"]')
        check(M + ' 4.4 Al filtrar «Cultura», sus lugares se destapan', pj.locator('.mvi.sombra').count() == 0 and pj.locator('[data-mv^="p:"]').count() >= 5)
        cj.close()
        # --- 4.5: el mapa crece con lo caminado (herramienta de «leé la caminata» y app/data/calles.js) ---
        import tempfile, shutil
        tmp = tempfile.mkdtemp(prefix='naihual-caminata-')
        try:
            for f in ('lugares.js', 'calles.js', 'esquinas.js'):
                shutil.copy(os.path.join(APP, 'data', f), tmp)
            campo_json = os.path.join(tmp, 'campo.json')
            json.dump({'docs': [
                {'_id': 't1', 'tipo': 'tramo', 'caminata': 'cam-prueba', 'n': 0, 'pts': [[14.5650 + i * 0.0003, -90.7340, 6] for i in range(10)] + [[14.5679, -90.7341, 45]], 'desde': '2026-12-01T08:00:00Z', 'de': 'Ana'},
                {'_id': 'm1', 'tipo': 'marca', 'clase': 'esquina', 'calle': 4, 'avenida': 5, 'lat': 14.5576, 'lng': -90.734, 'acc': 5, 'rotulo': '4a Calle <b>azulejo</b>', 'foto': 'javascript:alert(1)', 'fecha': '2026-12-01T08:05:00Z', 'de': 'Ana'},
                {'_id': 'm2', 'tipo': 'marca', 'clase': 'puerta', 'lat': 14.5655, 'lng': -90.7339, 'acc': 8, 'nombre': 'Tienda', 'fecha': '2026-12-01T08:06:00Z', 'de': 'Ana'}]}, open(campo_json, 'w'))
            herr = os.path.join(ROOT, 'herramientas', 'caminata.mjs')
            html_rev = os.path.join(tmp, 'revision.html')
            subprocess.run(['node', herr, 'pagina', campo_json, html_rev, '--datos', tmp], check=True, capture_output=True, timeout=60)
            rev = open(html_rev, encoding='utf-8').read()
            check('[Caminata] La página de revisión muestra la ruta C1 y las marcas numeradas, sin dejar pasar código ni enlaces raros', 'class="ruta"' in rev and '>C1<' in rev and 'M1' in rev and 'M2' in rev and '<b>azulejo' not in rev and 'javascript:' not in rev)
            r1 = json.loads(subprocess.run(['node', herr, 'aprobar', campo_json, '--caminata', 'C1=9a Calle de prueba', '--esquina', 'M1', '--esquina', 'M2', '--datos', tmp], check=True, capture_output=True, text=True, timeout=60).stdout)
            subprocess.run(['node', herr, 'aprobar', campo_json, '--caminata', 'C1=9a Calle de prueba', '--esquina', 'M1', '--datos', tmp], check=True, capture_output=True, timeout=60)
            calles_js = open(os.path.join(tmp, 'calles.js'), encoding='utf-8').read(); esq_js = open(os.path.join(tmp, 'esquinas.js'), encoding='utf-8').read()
            check('[Caminata] Solo se carga lo aprobado (la puerta M2 no es esquina), sin repetir y sin nombres de personas', r1['calles'] == ['C1'] and r1['esquinas'] == ['M1'] and len(r1['dudas']) == 1 and calles_js.count('cam-prueba') == 1 and esq_js.count('"calle":4') == 1 and 'Ana' not in calles_js + esq_js and '"de":"agente"' in calles_js and 'javascript' not in esq_js and calles_js.startswith('/* nAIhual'), r1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        cc = browser.new_context(bypass_csp=True, viewport={'width': 390, 'height': 844}, has_touch=True)
        pc = cc.new_page(); pc.goto(url); pc.wait_for_selector('.mapa-app'); pc.wait_for_timeout(300)
        check(M + ' 4.5 Sin aprobar una calle, el mapa no dibuja su trazo', pc.locator('.mv-tramo').count() == 0)
        cc.close()
        cc = browser.new_context(bypass_csp=True, viewport={'width': 390, 'height': 844}, has_touch=True)
        cc.grant_permissions(['geolocation']); cc.set_geolocation({'latitude': 14.5662, 'longitude': -90.7340, 'accuracy': 6})
        pc = cc.new_page()
        pc.route('**/data/calles.js', lambda r: r.fulfill(status=200, content_type='application/javascript; charset=utf-8', body=calles_js))
        pc.goto(url); pc.wait_for_selector('.mapa-app'); pc.wait_for_timeout(300)
        check(M + ' 5.3 Una calle aprobada se dibuja con sus propios puntos', pc.locator('.mv-tramo').count() == 1 and pc.locator('.mv-tramo').evaluate('e => e.getBBox().y < -800'))
        pc.click('[data-donde]'); pc.wait_for_function("() => !document.querySelector('[data-donde][aria-busy]')", timeout=12000)
        dtc = pc.inner_text('[data-donde-txt]')
        check(M + ' 4.5 Parado en esa calle, «¿Dónde estoy?» la nombra (ya no dice «fuera del mapa»)', 'Estás sobre 9a Calle de prueba' in dtc and pc.locator('.donde-txt.fuera').count() == 0, dtc)
        abrir_cerca(pc); pc.click('[data-modo="juego"]')
        check(M + ' 5.3 En Juego la calle aprobada se distingue antes de recorrerla', pc.locator('.mv-tramo.gris').count() == 1)
        pc.click('[data-cerca-cerrar]'); pc.click('[data-juego-ini]'); pc.wait_for_timeout(400)
        for i in range(4):
            cc.set_geolocation({'latitude': 14.5662 + i * 0.00005, 'longitude': -90.7340, 'accuracy': 6}); pc.wait_for_timeout(1000)
        check(M + ' 4.5 Al caminarla, la calle se destapa', pc.locator('.mv-tramo.gris').count() == 0 and pc.locator('.mv-tramo').count() == 1, pc.inner_text('[data-juego-cuenta]'))
        pc.click('[data-juego-fin]'); cc.close()
        # --- 4.2: el Mapa como app ---
        alto = page.evaluate("() => [document.documentElement.scrollHeight, innerHeight, Math.round(document.querySelector('[data-mv-wrap=\"inicio\"] svg').getBoundingClientRect().height)]")
        check(M + ' Mapa 4.2: llena la pantalla del teléfono sin bajar la página (los botones flotan encima)', alto[0] <= alto[1] + 1 and page.locator('.mapa-zona [data-donde]').is_visible() and page.locator('[data-hoja]').bounding_box()['y'] >= alto[1]*0.5, alto)
        check(M + ' 5.16 Versión disponible sin ocupar el encabezado', not page.locator('#ver').is_visible() and page.locator('#ver').text_content() == ver, page.locator('#ver').inner_text())
        check(M + ' 5.15 Las herramientas de agente van detrás de una sola estrella sobre el mapa (cerrada al abrir)', page.locator('[data-ag-panel]').count() == 1 and page.locator('[data-ag-tools]').count() == 0 and page.locator('[data-pin-bar]').count() == 0)
        taller(page)
        check(M + ' Mapa 4.2: al abrirlo, «Modo campo» sale una sola vez, con pin, «Estoy aquí», «Agregar lugar» y la beta', page.locator('[data-ir-campo]').count() == 1 and page.locator('[data-ag-tools] [data-pin-modo]').count() == 1 and page.locator('[data-ag-tools] [data-beta-card]').count() == 1 and page.locator('#dlg [data-publish]').count() == 1)
        page.click('#dlg [data-close]'); abrir_cerca(page)
        lista = page.locator('[data-cerca-lista]')
        check(M + ' Lista al lado del mapa: «Cerca del Parque» (sin ubicarte) con «Muy cerca» y «Cerca»', lista.count() == 1 and 'Desde Parque Central' in lista.inner_text() and 'MUY CERCA' in lista.inner_text().upper() and lista.locator('[data-cerca]').count() >= 5, lista.inner_text()[:200] if lista.count() else '')
        d_lista = page.evaluate("[...document.querySelectorAll('[data-cerca] small')].map(e => e.textContent)")
        check(M + ' 5.3 Cerca muestra distancias en línea recta', d_lista and all('del origen' in x or x.endswith('m en línea recta') for x in d_lista), d_lista)
        k2 = page.locator('[data-cerca]').nth(1).get_attribute('data-cerca'); n2 = page.locator('[data-cerca]').nth(1).locator('b').inner_text()
        page.locator('[data-cerca]').nth(1).click()
        check(M + ' Tocar un nombre de la lista enciende su punto en el mapa y abre su tarjeta', page.locator('[data-mv="%s"]' % k2).get_attribute('class').split().count('sel') == 1 and page.locator('[data-mv].sel').count() == 1 and n2 in page.locator('[data-mv-card]').inner_text(), [k2, n2])
        page.click('[data-mv-cerrar]')
        check(M + ' Cerrar la tarjeta apaga el punto', page.locator('[data-mv].sel').count() == 0 and page.locator('[data-cerca].sel').count() == 0)
        abrir_cerca(page); page.click('[data-mvfiltro="cultura"]')
        cats = page.evaluate("[...document.querySelectorAll('[data-mv^=\"p:\"]')].map(e => e.getAttribute('data-mv').slice(2))")
        check(M + ' 5.16 Conserva las referencias del mapa al filtrar', 'tanque' in cats and 'parque' in cats, cats)
        lc = page.evaluate("[...document.querySelectorAll('[data-cerca^=\"p:\"]')].map(e => e.getAttribute('data-cerca').slice(2))")
        check(M + ' La lista también respeta el filtro', lc and all(page.evaluate("id => window.NAIHUAL_LUGARES.find(r => r.id === id).categoria", c) == 'cultura' for c in lc), lc)
        page.click('[data-mvfiltro="all"]')
        abierta = lista.is_visible()
        centro = lambda: page.evaluate('() => { const b=document.querySelector("[data-mv-svg]").viewBox.baseVal;return [b.x+b.width/2,b.y+b.height/2] }')
        antes_de_cerrar = centro()
        page.click('[data-cerca-cerrar]')
        check(M + ' 5.2 Cerrar Cerca retira toda la lista y conserva el encuadre', abierta and not lista.is_visible() and page.locator('[data-hoja-toggle][aria-expanded="false"]').count() == 1 and max(abs(a-b) for a,b in zip(centro(),antes_de_cerrar)) < .1)
        page.locator('[data-mv="p:catedral"]').click()
        check(M + ' Tocar un punto lo enciende y abre su tarjeta: nombre, «Vamos» (Google Maps) e «Info»', 'sel' in page.locator('[data-mv="p:catedral"]').get_attribute('class').split() and 'Catedral de San José' in page.locator('[data-mv-card]').inner_text() and page.locator('[data-mv-card] a[href*="google.com/maps"]').count() == 1 and page.locator('[data-mv-card] [data-open="p:catedral"]').count() == 1)
        page.click('[data-mv-cerrar]')
        # --- 5.0: tocar una esquina del mapa para ubicarse; «Estoy aquí» la guarda y suma a tu camino ---
        punto = page.evaluate("""() => { const z = document.querySelector('.mapa-zona').getBoundingClientRect(), h = document.querySelector('[data-hoja]').getBoundingClientRect(); for (let y = z.top + 110; y < h.top - 30; y += 14) for (let x = z.left + 32; x < z.right - 70; x += 14) { const e = document.elementFromPoint(x, y); if (!e || !e.closest('[data-mv-svg]') || e.closest('[data-mv]')) continue; let ok = true; document.querySelectorAll('[data-mv-wrap="inicio"] [data-mv] .punto').forEach(d => { const r = d.getBoundingClientRect(); if (Math.hypot(r.left + r.width / 2 - x, r.top + r.height / 2 - y) < 35) ok = false; }); if (ok) return [x, y]; } return null; }""")
        page.mouse.click(punto[0], punto[1]); page.wait_for_timeout(200)
        m1 = page.inner_text('[data-donde-txt]')
        check(M + ' 5.3 Un punto manual se puede marcar donde faltan calles sin afirmar un nombre', 'Calle sin nombre todavía' in m1 and 'Punto marcado' in page.inner_text('.hoja-tit') and page.locator('[data-marca-aqui]').is_visible(), m1)
        page.click('[data-marca-aqui]'); page.wait_for_timeout(200)
        traz = page.evaluate("JSON.parse(localStorage.getItem('naihual.trazo') || '[]').length")
        check(M + ' 5.0 «Estoy aquí» deja tu punto ahí y lo suma a tu camino (guardado solo en el teléfono)', page.inner_text('[data-donde-txt]') == m1 and page.locator('#mv-yo').count() == 1 and traz == 1 and page.locator('.mv-trazo-p').count() == 1, [page.inner_text('[data-donde-txt]'), traz])
        check(M + ' 5.14 Sin franja de volcanes: queda el botón «Volcán de Agua» y el norte arriba (sin «N» si no gira)', page.locator('[data-hz-cinta]').count() == 0 and page.locator('[data-volcan]').count() == 1 and page.locator('[data-norte]').is_hidden() and page.locator('[data-br-fijar], [data-br-bloquear]').count() == 0)
        # --- 5.1: el mapa sin caja cerrada y «Dibujar calle» con el dedo ---
        check(M + ' 5.3 El fondo no dibuja calles sin datos', page.locator('.mapa-app .mv-niebla, .mapa-app .mv-tramo').count() == 0 and page.locator('.mapa-cobertura').is_visible())
        taller(page); page.click('#dlg [data-dibujar]'); page.wait_for_timeout(150)
        zb = page.locator('.mapa-zona').bounding_box(); hb = page.locator('[data-hoja]').bounding_box()
        y0 = min(zb['y'] + zb['height'] * 0.55, hb['y'] - 40); x0 = zb['x'] + 30
        vb0 = page.get_attribute('[data-mv-svg]', 'viewBox')
        page.mouse.move(x0, y0); page.mouse.down()
        for i in range(1, 16): page.mouse.move(x0 + i * 12, y0 - i * 3)
        page.mouse.up(); page.wait_for_timeout(200)
        dib = page.evaluate("JSON.parse(localStorage.getItem('naihual.dibujo') || '[]')")
        check(M + ' 5.1 «Dibujar calle»: trazar con el dedo guarda la calle en tu mapa (solo en el teléfono) y el mapa no se mueve mientras dibujás', len(dib) == 1 and len(dib[0]['pts']) >= 2 and page.locator('.mv-dibujo:not(.vivo)').count() == 1 and page.get_attribute('[data-mv-svg]', 'viewBox') == vb0 and page.locator('[data-dibujo-bar]').count() == 1, dib)
        page.mouse.move(x0, y0); page.mouse.down(); page.mouse.move(x0 + 3, y0 + 1); page.mouse.up(); page.wait_for_timeout(150)
        check(M + ' 5.1 Un trazo muy corto no se guarda', len(page.evaluate("JSON.parse(localStorage.getItem('naihual.dibujo') || '[]')")) == 1)
        page.click('[data-dibujo-bar] [data-dibujar]'); page.wait_for_timeout(150)
        check(M + ' 5.1 «Listo» cierra el lápiz y la calle se queda', page.locator('[data-dibujo-bar]').count() == 0 and page.locator('[data-pastilla]').count() == 1 and page.locator('.mv-dibujo').count() == 1)
        page.click('[data-hoja-toggle]')
        check(M + ' 5.1 Tus calles dibujadas se pueden borrar desde «Ver más»', page.locator('[data-dibujo-borrar]').count() == 1)
        page.once('dialog', lambda d: d.accept()); page.click('[data-dibujo-borrar]'); page.wait_for_timeout(150)
        check(M + ' 5.1 Borrar mis calles las quita', page.locator('.mv-dibujo').count() == 0 and page.evaluate("JSON.parse(localStorage.getItem('naihual.dibujo') || '[]').length") == 0)
        page.click('[data-cerca-cerrar]')
        check(M + ' 5.13 Al visitante nuevo el círculo no le muestra la letra de nadie', page.locator('#perfil-btn svg').count() == 1 and page.locator('#perfil-btn').inner_text().strip() == '')
        page.click('[data-perfil-abrir]')
        mp = page.inner_text('[data-menu-perfil]') if page.locator('[data-menu-perfil]').count() else ''
        check(M + ' 5.13 El círculo del perfil abre el menú: cómo estás en Antigua, colores, «Soy agente» explicado, bienvenida y perfiles', 'Cómo estás en Antigua' in mp and page.locator('[data-tema-usar]').count() == 3 and page.locator('[data-bienv-otra]').count() == 1, mp[:200])
        page.click('[data-tema-usar="dark"]')
        check(M + ' 5.13 Colores: elegir «Oscuro» lo pone y se recuerda', page.evaluate("document.documentElement.getAttribute('data-theme')") == 'dark' and page.evaluate("localStorage.getItem('naihual.tema')") == 'dark')
        page.click('[data-tema-usar="auto"]')
        page.click('[data-pf-perfiles]')
        nombres = [page.locator('[data-perfil-usar]').nth(i).inner_text() for i in range(page.locator('[data-perfil-usar]').count())]
        check(M + ' 5.13 Perfiles de este teléfono: Visitante, Diego, Gaby, Agente 1 y Agente 2', page.locator('[data-perfil-usar]').count() == 5 and page.locator('[data-perfil-usar][aria-pressed="true"]').count() == 1 and all(any(n in x for x in nombres) for n in ('Visitante', 'Diego', 'Gaby', 'Agente 1', 'Agente 2')), nombres)
        page.fill('[data-bform="perfil"] input[name="nombre"]', 'Diego prueba'); page.click('[data-bform="perfil"] button[type="submit"]'); page.wait_for_timeout(150)
        check(M + ' 5.0 El perfil se puede renombrar en el teléfono', page.locator('#perfil-btn').get_attribute('title') == 'Diego prueba')
        abrir_cerca(page)
        check(M + ' 5.15 Cerca sin repetidos: sin «Tengo hambre», sin «Quiero caminar», sin la segunda lista de lugares ni el botón de agente', page.locator('[data-hambre], [data-caminar], [data-donde-ref], .hoja [data-ag-panel]').count() == 0 and page.locator('[data-modo="juego"]').inner_text() == 'Mis calles')
        cat_geo = page.evaluate("(() => { const c = window.NAIHUAL_LUGARES.find(r => r.id === 'catedral').coords; return { latitude: c.lat, longitude: c.lng, accuracy: 5 }; })()")
        page.context.grant_permissions(['geolocation']); page.context.set_geolocation(cat_geo)
        page.click('[data-cerca-cerrar]'); page.click('[data-donde]'); page.wait_for_timeout(1500); page.context.clear_permissions(); abrir_cerca(page)
        lt = page.inner_text('[data-cerca-lista]')
        check(M + ' GPS con precisión y distancia al origen', 'GPS ±' in lt and 'del origen' in page.locator('[data-cerca="p:catedral"] small').inner_text(),lt)
        page.click('[data-cerca-cerrar]')
        vb0 = page.locator('[data-mv-svg]').get_attribute('viewBox'); page.click('[data-mv-zoom="1"]'); vb1 = page.locator('[data-mv-svg]').get_attribute('viewBox')
        check(M + ' Mapa: «+» acerca (la vista se achica alrededor de tu punto)', float(vb1.split()[2]) < float(vb0.split()[2]), [vb0, vb1])
        page.click('[data-mv-zoom="-1"]'); page.click('[data-mv-zoom="-1"]'); page.click('[data-mv-zoom="-1"]')
        pinza = page.evaluate("""() => { const sv = document.querySelector('[data-mv-svg]'), r = sv.getBoundingClientRect(), cx = r.left + r.width * 0.3, cy = r.top + r.height * 0.55, a = sv.getAttribute('viewBox');
          const ev = (t, id, x, y) => sv.dispatchEvent(new PointerEvent(t, { pointerId: id, clientX: x, clientY: y, bubbles: true, pointerType: 'touch', isPrimary: id === 1 }));
          ev('pointerdown', 11, cx - 20, cy); ev('pointerdown', 12, cx + 20, cy);
          for (let k = 1; k <= 5; k++) { ev('pointermove', 11, cx - 20 - k * 8, cy); ev('pointermove', 12, cx + 20 + k * 8, cy); }
          ev('pointerup', 11, cx - 60, cy); ev('pointerup', 12, cx + 60, cy); const b = sv.getAttribute('viewBox');
          ev('pointerdown', 13, cx, cy); ev('pointerup', 13, cx, cy); ev('pointerdown', 14, cx + 2, cy); ev('pointerup', 14, cx + 2, cy);
          return [a, b, sv.getAttribute('viewBox')]; }""")
        check(M + ' 4.3 Pellizcar con dos dedos acerca, y el doble toque también', float(pinza[1].split()[2]) < float(pinza[0].split()[2]) and float(pinza[2].split()[2]) < float(pinza[1].split()[2]), pinza)
        page.click('[data-marca-cancelar]') if page.locator('[data-marca-cancelar]').count() else None
        page.click('[data-mv-zoom="-1"]'); page.click('[data-mv-zoom="-1"]'); page.click('[data-mv-zoom="-1"]')
        etiquetas = page.evaluate("[...document.querySelectorAll('[data-mvfiltro]')].map(e => e.textContent.trim())")
        check(M + ' 5.15 Los filtros son las 5 categorías de Diego con nombres cortos, cada una con su color', etiquetas == ['Todo', 'Dormir', 'Comer', 'Noche', 'Cultura', 'Paisajes'] and page.locator('[data-mvfiltro] .chip-dot').count() == 5, etiquetas)
        abrir_cerca(page); page.click('[data-mvfiltro="paisajes"]')
        cats = page.evaluate("[...document.querySelectorAll('[data-mv^=\"p:\"]')].map(e => e.getAttribute('data-mv').slice(2))")
        check(M + ' 5.16 Paisajes conserva referencias y filtra la lista', 'tanque' in cats and 'parque' in cats and page.locator('[data-cerca="p:parque"]').count()==0 and 'Paisajes/foto/postales' in page.inner_text('.cerca-head'))
        page.click('[data-mvfiltro="all"]')
        page.click('[data-cerca="p:arco"]') if page.locator('[data-cerca="p:arco"]').count() else page.locator('[data-cerca]').first.click()
        k_card = page.locator('[data-mv-card]').get_attribute('data-mv-card'); n_card = page.locator('[data-mv-card] h3').inner_text()
        check(M + ' 5.15 La ficha de un lugar queda en lo justo: «Vamos», «Info» y guardar (sin «Estoy aquí» repetido)', page.locator('[data-mv-card] [data-estoy-en]').count() == 0 and page.locator('[data-mv-card] [data-vamos], [data-mv-card] a[href*="google.com/maps"]').count() >= 1 and page.locator('[data-mv-card] [data-open]').count() == 1, k_card)
        page.click('[data-mv-cerrar]')
        # --- 5.2: volver a tu punto, incluso donde todavía faltan calles ---
        cm = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True,
                                 geolocation={'latitude': 14.55649, 'longitude': -90.74670, 'accuracy': 6},
                                 permissions=['geolocation'])
        pm = cm.new_page()
        pm.goto(url); pm.wait_for_selector('[data-donde]')
        check(M + ' 5.2 Mi ubicación está a la vista y Cerca abre cerrado',
              pm.locator('[data-donde]').inner_text() == 'Mi ubicación' and not pm.locator('[data-cerca-lista]').is_visible())
        pm.locator('[data-donde]').tap()
        pm.wait_for_selector('#mv-yo[transform]')
        def punto_visible():
            return pm.locator('#mv-yo').evaluate("""e => {
              const r = e.getBoundingClientRect(), a = e.closest('.mapa-zona').getBoundingClientRect();
              return Math.abs(r.left + r.width / 2 - (a.left + a.width / 2)) < 1
                && r.top > a.top && r.bottom < document.querySelector('.hoja').getBoundingClientRect().top;
            }""")
        check(M + ' 5.3 Tu punto se centra fuera de las calles conocidas y sin contar cuadras',
              'Calle sin nombre todavía' in pm.locator('[data-donde-txt]').inner_text() and punto_visible()
              and pm.locator('[data-donde-txt] .donde-acc').inner_text() == '±6 m')
        abrir_cerca(pm)
        check(M + ' 5.3 Cerca conserva tu ubicación fuera del centro',
              'faltan lugares con ubicación comprobada' in pm.locator('[data-cerca-lista]').inner_text() and pm.locator('[data-cerca]').count() == 0)
        pm.locator('[data-cerca-cerrar]').tap()
        cdp = cm.new_cdp_session(pm)
        def tocar(tipo, puntos):
            cdp.send('Input.dispatchTouchEvent', {'type': tipo, 'touchPoints': [
                {'id': i, 'x': x, 'y': y} for i, (x, y) in enumerate(puntos)
            ]})
        def en_el_mapa(x, y):
            return pm.locator('[data-mv-svg]').evaluate("""(sv, [x, y]) => {
                const q = new DOMPoint(x, y).matrixTransform(sv.getScreenCTM().inverse());
                return [q.x, q.y];
            }""", [x, y])
        x, y = 195, 340
        antes = en_el_mapa(x, y)
        tocar('touchStart', [(x - 35, y), (x + 35, y)])
        for paso in range(1, 9):
            tocar('touchMove', [(x - 35 - paso * 3, y), (x + 35 + paso * 3, y)])
        tocar('touchEnd', [])
        despues = en_el_mapa(x, y)
        check(M + ' 5.2 El pellizco conserva el punto bajo los dos dedos',
              max(abs(a - b) for a, b in zip(antes, despues)) < 0.25, [antes, despues])
        tocar('touchStart', [(x, y)])
        for paso in range(1, 9):
            tocar('touchMove', [(x + paso * 8, y + paso * 3)])
        tocar('touchEnd', [])
        pm.wait_for_timeout(250)
        traslado = en_el_mapa(x + 64, y + 24)
        check(M + ' 5.2 El arrastre sigue al dedo',
              max(abs(a - b) for a, b in zip(despues, traslado)) < 0.25 and not punto_visible(), traslado)
        # Dale tiempo a Chromium para terminar de despachar el gesto táctil del CDP.
        pm.wait_for_timeout(350)
        pm.locator('[data-donde]').tap(); pm.wait_for_function("() => !document.querySelector('[data-donde][aria-busy]')")
        check(M + ' 5.2 Después de explorar, volvés a tu punto con un toque', punto_visible())
        cm.close()
        # --- Descubrir: las fotos grandes, lo que hay y las playlists ---
        page.click('[data-tab="descubrir"]')
        a0 = page.locator('[data-ahora]').get_attribute('data-ahora'); page.click('[data-ahora-go="1"]'); a1 = page.locator('[data-ahora]').get_attribute('data-ahora')
        check(M + ' Descubrir: «Ahorita en Antigua» con su foto o escena, un botón y flechas que traen otra', page.locator('[data-ahora] h2').count() == 1 and page.locator('[data-ahora] .btn').count() >= 1 and a0 != a1, [a0, a1])
        page.click('[data-feedcat="none"]')
        check(M + ' Descubrir: el filtro «Nada» deja sin lista', page.locator('[data-feed]').count() == 0)
        page.click('[data-feedcat="all"]')
        fq = page.locator('[data-feed^="p:"] .fquote').first.inner_text() if page.locator('[data-feed^="p:"] .fquote').count() else ''
        check(M + ' Descubrir: los lugares traen el porqué en palabras de quien recomienda', '«' in fq and '— Diego' in fq, fq)
        page.click('[data-feedcat="postres"]')
        cats = page.evaluate("[...document.querySelectorAll('[data-feed^=\"p:\"]')].map(e => e.dataset.place)")
        check(M + ' Descubrir: el filtro «Pan y postres» deja solo pan y postres y quita las playlists', len(cats) >= 3 and page.locator('[data-feed^="r:"]').count() == 0 and all(page.evaluate("id => window.NAIHUAL_LUGARES.find(r => r.id === id).categoria", c) == 'postres' for c in cats), cats)
        page.click('[data-feedcat="all"]')
        check(M + ' Descubrir: %d playlists como experiencia: escena, paradas y autor' % N_PLAYLISTS, page.locator('.route-card').count() == N_PLAYLISTS and page.locator('.fplay .fstops li').count() >= N_PLAYLISTS * 2 and page.locator('.fplay [data-autor]').count() == N_PLAYLISTS)
        n_geo = page.evaluate("window.NAIHUAL_LUGARES.filter(r => r.coords && r.estado !== 'retirado' && r.estado !== 'pausado').length")
        check(M + ' Catálogo: la mayoría de lugares con su punto real (para ubicarlos en el mapa dibujado)', n_geo >= 30, n_geo)
        # --- Guía: el chat y «Conocé Antigua» ---
        page.click('[data-tab="guia"]')
        check(M + ' Guía: «Conocé Antigua» con guardianes, cultura, costumbres, frases, brújula, qué es nAIhual y lugares', page.locator('[data-conoce] [data-go]').count() == 7)
        g = page.evaluate("[...document.querySelectorAll('.guide-head .minis [data-g]')].map(b => b.getAttribute('data-g'))")
        check(M + " Guía: exactamente 4 guardianes, en orden No'j, Iq', Kej, E', con retratos", g == ['noj', 'iq', 'kej', 'e'] and page.locator('.guide-head .minis svg.portrait').count() == 4, g)
        page.click('[data-conoce] [data-go="quees"]')
        intro = page.locator('[data-intro]')
        check(M + ' «Qué es nAIhual» con la frase del fundador', intro.count() == 1 and 'gracias a su gente' in intro.inner_text())
        check(M + ' Sin Aliados Fundadores ni Q250', 'Q250' not in page.inner_text('main') and 'Aliados' not in page.inner_text('main'))
        # --- Mío: perfil y guardados ---
        page.click('[data-tab="guardados"]')
        page.click('.n-profile summary')
        check(M + ' Mío: «¿Cómo venís a Antigua?» con los 6 perfiles, sin agente', page.locator('[data-perfil]').count() == 6 and 'Agente' not in page.inner_text('[data-perfil-pick]'))
        page.click('[data-perfil="mochilero"]'); page.click('[data-tab="descubrir"]')
        check(M + ' Perfil «Viajo con poco»: primero su playlist, marcada «Para vos», sin esconder las otras', page.locator('.route-card').first.get_attribute('data-route') == 'tanque' and page.locator('.route-card').count() == N_PLAYLISTS and page.locator('.fplay').first.locator('[data-para-vos]').count() == 1)
        page.click('[data-tab="guardados"]'); page.click('[data-perfil="mochilero"]'); page.click('[data-perfil="local"]')
        check(M + ' Perfil «Local»: invita a ofrecer una experiencia', page.locator('[data-local-cta]').count() == 1)
        page.click('[data-local-cta] [data-publish]')
        check(M + ' «Ofrecé una experiencia» abre Publicar con «Ofrezco una experiencia» elegido', page.locator('#dlg input[name="tema"][value="ofrezco"]:checked').count() == 1)
        page.click('#dlg [data-close]')
        page.click('[data-perfil="turista"]'); page.click('[data-perfil="mochilero"]')
        on = page.evaluate("[...document.querySelectorAll('[data-perfil][aria-checked=\"true\"]')].map(b => b.dataset.perfil)")
        check(M + ' Perfiles como interruptores: hasta 2 encendidos (el tercero apaga el primero)', sorted(on) == ['mochilero', 'turista'], on)
        page.reload(); page.wait_for_selector('main > *'); page.click('[data-tab="guardados"]')
        page.click('.n-profile summary')
        check(M + ' Los perfiles se quedan en el teléfono', page.locator('[data-perfil][aria-checked="true"]').count() == 2)
        page.click('[data-perfil="turista"]'); page.click('[data-perfil="mochilero"]'); page.click('[data-tab="descubrir"]')
        check(M + ' Apagados, vuelve el orden de siempre', page.locator('.route-card').first.get_attribute('data-route') == 'centro')
        # --- La brújula del paisaje, dentro de Guía ---
        page.click('[data-tab="guia"]'); page.click('[data-conoce] [data-go="brujula"]')
        bru = page.locator('[data-brujula]')
        bt = bru.inner_text() if bru.count() else ''
        check(M + ' Brújula del paisaje con sus 4 puntos y fuentes', bru.count() == 1 and all(x in bru.locator('.art > svg').inner_html() for x in ['Cerro de la Cruz', 'Volcán de Agua', 'Fuego', 'Acatenango', 'Sale el sol']) and 'Wikipedia' in bt and bru.locator('svg.portrait').count() == 4)
        check(M + ' La brújula no nombra puntos sin fuente', not any(x in bru.inner_html() for x in ['Cucurucho', 'Chipilapa', 'Calvario', 'Tanque', 'Pueblos Mágicos']))
        heading = lambda: float(page.locator('#bru-art > svg').get_attribute('data-heading'))
        page.click('[data-bru-land="agua"]')
        check(M + ' Brújula: «Volcán de Agua» enfrente gira a 185.6° (calculado de las coordenadas)', abs(heading() - 185.6) < 0.05, heading())
        page.click('[data-bru-land="fuego"]')
        check(M + ' Brújula: «Fuego» enfrente gira a 240°', abs(heading() - 240.0) < 0.05, heading())
        page.click('[data-bru-north]')
        check(M + ' Brújula: «Norte arriba» vuelve a 0° y su botón tiene nombre', heading() == 0 and page.inner_text('[data-bru-north]').strip() == 'Norte arriba')
        orient = lambda a: page.evaluate("a => { window.dispatchEvent(new DeviceOrientationEvent('deviceorientation', {alpha: a, beta: 80, gamma: 0, absolute: false})); }", a)
        page.click('[data-bru-sensor]')
        page.wait_for_timeout(150)  # el permiso del sensor tarda un instante
        orient(100)
        page.wait_for_timeout(120)
        check(M + ' Brújula con sensor: pide calibrar con un volcán', 'Apuntá la parte de arriba del teléfono' in page.inner_text('#bru-status'))
        page.click('[data-bru-land="agua"]')
        orient(100 - 54.4)
        page.wait_for_timeout(120)
        check(M + ' Brújula con sensor: calibrada con Agua, al girar 54.4° queda Fuego enfrente', abs(heading() - 240.0) < 0.2, heading())
        page.locator('[data-bru-test] summary').click()
        orient(100)
        page.wait_for_timeout(60)
        page.click('[data-bru-test-at="agua"]')
        orient(100 - 54.4)
        page.wait_for_timeout(60)
        page.click('[data-bru-test-at="fuego"]')
        orient(100 - 62.3)
        page.wait_for_timeout(60)
        page.click('[data-bru-test-at="acate"]')
        orient(100 + 175.6)
        page.wait_for_timeout(60)
        page.click('[data-bru-test-at="cerro"]')
        rows = page.locator('[data-test-row]')
        check(M + ' Prueba de la brújula: compara esperado y medido (Fuego, Acatenango)', rows.count() == 2 and '54.4°' in rows.nth(0).inner_text() and '62.3°' in rows.nth(1).inner_text(), [rows.nth(i).inner_text() for i in range(rows.count())])
        check(M + ' Prueba de la brújula: mide el Cerro de la Cruz', page.locator('[data-test-cerro]').count() == 1 and '10.0°' in page.inner_text('[data-test-cerro]'), page.inner_text('[data-test-cerro]') if page.locator('[data-test-cerro]').count() else '')
        page.click('[data-bru-fb="si"]')
        page.click('[data-bru-save]')
        res = page.evaluate('(JSON.parse(localStorage.getItem("naihual.beta") || "[]").filter(x => x.tipo === "brujula")[0]) || null')
        check(M + ' Prueba de la brújula: se guarda en la beta para que Claude la lea', res is not None and res['fuego_esperado'] == 54.4 and abs(res['fuego_medido'] - 54.4) < 0.05 and res['coincide'] == 'si' and abs(res['cerro_medido'] - 10.0) < 0.05, res)
        page.evaluate('localStorage.removeItem("naihual.beta")')
        page.click('[data-bru-sensor]')
        check(M + ' 390 px sin desplazamiento horizontal (brújula)', no_hscroll(page))
        page.goto(url + '#brujula'); page.reload()
        page.wait_for_selector('[data-bru-sensor]')
        page.click('[data-bru-sensor]')
        page.wait_for_function("document.getElementById('bru-status').textContent.indexOf('no deja usar el sensor') >= 0", timeout=6000)
        check(M + ' Brújula: si el teléfono no manda el sensor, lo dice y se puede tocar el volcán', 'no deja usar el sensor' in page.inner_text('#bru-status'))
        page.click('[data-tab="inicio"]')
        taller(page)
        check(M + ' Inicio: tarjeta de la beta', page.locator('[data-beta-card]').count() == 1 and '0 anotaciones' in page.locator('[data-beta-card]').inner_text().lower())
        page.click('#dlg [data-close]')
        check(M + ' Botón de emergencias visible', page.locator('#sos').is_visible())
        page.click('#sos')
        check(M + ' Emergencias (3.18): 110, 122, 123 y 1500, cada uno se puede marcar, con su fuente', [a.get_attribute('href') for a in page.locator('#dlg [data-sos-list] a').all()] == ['tel:110', 'tel:122', 'tel:123', 'tel:1500'] and 'INGUAT' in page.inner_text('#dlg [data-sos-src]'), page.inner_text('#dlg'))
        page.keyboard.press('Escape')
        check(M + ' 390 px sin desplazamiento horizontal (Inicio)', no_hscroll(page))
        tabs = page.locator('#tabs button').all_inner_texts()
        check(M + ' Barra (4.0): Mapa, Descubrir, «+ Publicar» al centro, Guía, Mío', [x.split('\n')[0].strip() for x in tabs] == ['Mapa', 'Descubrir', 'Agregar', 'Guía', 'Mío'], tabs)
        page.click('#tabs [data-n-add]'); page.click('#dlg [data-n-post]')
        page.click('[data-bform="post"] label.chip:has(input[value="evento"])')
        page.fill('[data-bform="post"] textarea[name="texto"]', 'Hay concierto en el Tanque el sábado')
        page.click('[data-bform="post"] button[type="submit"]')
        post = page.evaluate('(JSON.parse(localStorage.getItem("naihual.beta") || "[]").filter(x => x.tipo === "post")[0]) || null')
        check(M + ' «+ Publicar»: en 3 toques queda publicado, sin esperar confirmación (FIJA 10-nov)', post is not None and post['tema'] == 'evento' and post['estado'] == 'confirmado' and 'Publicado' in page.inner_text('#toast'), post)
        page.evaluate('localStorage.removeItem("naihual.beta")')
        page.reload()
        page.wait_for_selector('main > *')

        # Café en 2 toques: Guía → «Quiero un café»
        page.click('[data-tab="guia"]'); page.click('#chips [data-chip="cafe"]')
        page.wait_for_timeout(200)
        m = page.locator('.msg').last
        cards = m.locator('.cards.pilot [data-place]')
        check(M + ' Guía: los cafés siguen en tarjetas aunque falte verificar sus pines', page.locator('.msg').last.locator('[data-results-map]').count() == 0 and page.locator('.msg').last.locator('.lcard').count() == 3)
        check(M + ' «Quiero un café» en 1 toque: abre la Guía con 3 cafés', page.locator('.guide-head').count() == 1 and cards.count() == 3)
        check(M + ' Cafés sin «Por verificar»: cada uno con su «Referencia web»', m.locator('details.seal[data-seal="ref"]').count() == 3 and 'Por verificar' not in m.inner_text())
        hrefs = [cards.nth(i).locator('a.btn').get_attribute('href') for i in range(3)]
        check(M + ' «Cómo llegar» de cada café es un enlace de Google Maps', all(h.startswith('https://www.google.com/maps/search/?api=1&query=') for h in hrefs), hrefs)
        check(M + " La bienvenida la da No'j, sin autopresentación", "No'j · te cuenta el porqué" in page.locator('.msg').first.inner_text() and '¿Qué tenés ganas de hacer en Antigua?' in page.locator('.msg').first.inner_text())
        for chip in ['empezar', 'horas', 'comida', 'dia', 'cultura', 'costumbres']:
            page.click('#chips [data-chip="%s"]' % chip)
            page.wait_for_timeout(60)
        chat = page.inner_text('main')
        check(M + ' Guía: respuestas con tarjetas visuales (fotos provisionales, mapas, costumbres)', page.locator('main [data-place]').count() >= 3 and page.locator('main .rcard').count() >= 1 and page.locator('main .tipcard').count() >= 1)
        check(M + ' Guía: sin frases de sermón ni de sistema', not [f for f in FRASES_PROHIBIDAS if f in chat], [f for f in FRASES_PROHIBIDAS if f in chat])
        check(M + ' «Otro guía» se ve como las otras opciones del chat (no como interruptor)', page.evaluate("getComputedStyle(document.querySelector('#chips [data-next]')).borderRadius") == page.evaluate("getComputedStyle(document.querySelector('#chips [data-chip=\"cafe\"]')).borderRadius"))
        check(M + ' Guía: sin asteriscos dentro de las burbujas', all('*' not in b for b in page.locator('.bubble').all_inner_texts()))
        check(M + ' Guía: lo cultural lleva ⓘ', page.locator('main .tipcard details.info').count() >= 1)
        page.fill('#q', 'xyz qwerty')
        page.press('#q', 'Enter')
        page.wait_for_timeout(80)
        opts = page.locator('.msg').last.locator('.chip').all_inner_texts()
        check(M + ' Pregunta no entendida: aclaración breve con 4 opciones', opts == ['Un café', 'Por dónde empiezo', 'Cultura maya', 'Costumbres de aquí'], opts)
        page.locator('.msg').last.locator('.chip').nth(2).click()
        page.wait_for_timeout(80)
        check(M + ' Elegir una opción de la aclaración la responde', page.locator('.msg').last.locator('.tipcard').count() >= 1)
        seq = []
        for _ in range(4):
            page.click('#chips [data-next]')
            page.wait_for_timeout(40)
            seq.append(page.locator('.guide-head b').inner_text())
        check(M + " «Otro guía» recorre Iq' → Kej → E' → No'j", seq == ["Iq'", 'Kej', "E'", "No'j"], seq)
        for txt, want in [("quiero hablar con E'", "E'"), ("Iq'", "Iq'"), ('kej por favor', 'Kej'), ("No'j", "No'j")]:
            page.fill('#q', txt)
            page.press('#q', 'Enter')
            page.wait_for_timeout(40)
            got = page.locator('.guide-head b').inner_text()
            check(M + ' Pedir por nombre: «%s»' % txt, got == want, got)
        page.fill('#q', 'quiero hablar con batz')
        page.press('#q', 'Enter')
        check(M + " Pedir a B'atz' no lo vuelve guardián", page.locator('.guide-head b').inner_text() == "No'j")
        page.locator('.guide-head .minis button').nth(3).click()
        check(M + ' Tocar un retrato cambia de guardián', page.locator('.guide-head b').inner_text() == "E'")
        check(M + ' 390 px sin desplazamiento horizontal (Guía)', no_hscroll(page))

        # Rutas
        page.click('[data-tab="descubrir"]'); page.click('[data-desc-playlists]')
        check(M + ' 5.3 La playlist conserva las seis paradas y muestra solo las ubicadas', page.locator('.stops li').count() == 6 and page.locator('.mapframe .stop').count() >= 1)
        check(M + ' 5.3 La playlist conserva indicaciones externas y evita líneas de rutas supuestas', page.locator('.mapframe svg path.route, .mapframe rect.block').count() == 0 and page.locator('[data-route-detail] a[href*="google.com/maps/dir"]').count() == 1)
        page.click('[data-selroute="conventos"]')
        check(M + ' Rutas: elegir otra conserva sus cuatro paradas y muestra las ubicadas', page.locator('.mapframe .stop').count() <= 4 and page.locator('.stops li').count() == 4)
        check(M + ' Rutas: un lugar temporalmente cerrado (Once Once) no entra a la ruta', 'Once Once' not in page.inner_text('main'))
        h = page.locator('[data-route-detail] a.btn.anil').get_attribute('href')
        check(M + ' «Abrir ruta a pie» arma un enlace de Google Maps con origen, destino y paradas', h.startswith('https://www.google.com/maps/dir/?api=1&travelmode=walking&origin=') and '&destination=' in h and '&waypoints=' in h, h[:90])
        check(M + ' 390 px sin desplazamiento horizontal (Rutas)', no_hscroll(page))
        page.locator('.stops li button').first.click()
        d = page.inner_text('main')
        check(M + ' Ficha desde la ruta: foto provisional y «Referencia web», sin «Por verificar» ni «Le falta»', page.locator('.d-hero .ph').count() == 1 and page.locator('details.seal[data-seal="ref"]').count() == 1 and 'Le falta:' not in d and 'Por verificar' not in d)
        check(M + ' Ficha: mapa chico con el lugar y «Cómo llegar»', page.locator('.minimap .pin').count() == 1 and page.locator('main a.btn[href*="google.com/maps"]').count() >= 1)
        check(M + ' 390 px sin desplazamiento horizontal (Ficha)', no_hscroll(page))
        page.click('[data-back]')
        check(M + ' «Volver» regresa a la ruta', page.locator('.mapframe').count() == 1)

        # Explorar
        page.click('[data-tab=\"guia\"]'); page.click('[data-conoce] [data-go=\"explorar\"]')
        filtros = page.evaluate("[...document.querySelectorAll('[data-filter]')].map(b => [b.dataset.filter, b.textContent.trim()]).filter(f => !['all', 'route', 'tip'].includes(f[0]))")
        check(M + ' Explorar: un filtro por cada categoría del catálogo', sorted(f[0] for f in filtros) == sorted(POR_CAT), filtros)
        for cat, nombre in filtros:
            page.click('[data-filter="%s"]' % cat)
            n_pins = page.locator('.grid [data-pin^="p:"]').count()
            n_art = page.locator('.grid svg.art[data-scene="%s"]' % cat).count()
            check(M + ' Explorar: filtro «%s» con %d lugares, cada uno con su dibujo y su color' % (nombre, POR_CAT[cat]), n_pins == POR_CAT[cat] and n_art == POR_CAT[cat], (n_pins, n_art))
        page.click('[data-filter="all"]')
        check(M + ' Explorar: muro visual con lugares, rutas y costumbres', page.locator('.grid [data-pin^="p:"]').count() == TOTAL and page.locator('.grid [data-pin^="r:"]').count() == N_PLAYLISTS)
        page.click('[data-filter="all"]')
        page.fill('#fq', 'matcha')
        page.wait_for_timeout(80)
        check(M + ' Buscar «matcha» encuentra Komori', page.locator('.grid [data-open="p:komori"]').count() == 1)
        page.locator('.grid [data-open="p:komori"]').click()
        check(M + ' Ficha sin dirección: sin «Cómo llegar» y sin mapa', page.locator('main a[href*="maps"]').count() == 0 and page.locator('.minimap').count() == 0)
        check(M + ' Ficha: la frase de Diego va firmada («— Diego»), no como verdad', page.locator('.lead [data-frase-de]').count() == 1 and '— Diego' in page.inner_text('.lead') and '«Literal el mejor matcha.»' in page.inner_text('.lead'))
        page.click('[data-back]')
        page.fill('#fq', '')
        check(M + ' 390 px sin desplazamiento horizontal (Explorar)', no_hscroll(page))

        # Guardados
        page.locator('.pin-wrap:has([data-pin="r:norte"]) .heart').click()
        page.click('[data-tab="guardados"]')
        check(M + ' Guardados: arma un plan con las paradas ubicadas y conserva el enlace a pie', page.locator('.minimap .stop').count() <= 4 and page.locator('main a.btn.anil[href*="/maps/dir/"]').count() == 1)
        check(M + ' La pestaña Guardados cuenta lo guardado', '1' in page.locator('[data-tab="guardados"]').inner_text())
        check(M + ' 390 px sin desplazamiento horizontal (Guardados)', no_hscroll(page))

        # Cultura, nawales, costumbres, guardianes
        page.click('[data-tab=\"guia\"]')
        page.click('[data-conoce] [data-go=\"cultura\"]')
        check(M + ' Cultura maya: consejos con ⓘ y acceso a los nawales', page.locator('.tipcard').count() == 9 and page.locator('.tipcard details.info').count() == 9)
        check(M + ' Cultura maya: la imagen de los 260 días (13 × 20)', page.locator('[data-art="cholqij"] > svg circle').count() == 260)
        page.click('[data-go="nawales"]')
        check(M + ' Los 20 nawales, con los 4 guardianes resaltados', page.locator('.nawal').count() == 20 and page.locator('.nawal.guard').count() == 4)
        check(M + ' Aviso: nAIhual no calcula tu nawal', 'no calcula tu nawal' in page.inner_text('main'))
        page.click('[data-nawal="iq"]')
        check(M + " Nawal Iq': ficha y «Hablar con Iq'»", page.locator('.facts div').count() == 2 and page.locator('main [data-guide="iq"]').count() == 1)
        check(M + ' Nawal: sin «Luz» ni «Sombra» (describen personas; B8)', 'Sombra' not in page.inner_text('main') and 'Luz' not in page.inner_text('.facts'))
        page.click('[data-tab=\"guia\"]')
        page.click('[data-conoce] [data-go=\"costumbres\"]')
        cos = page.inner_text('main')
        check(M + ' Costumbres de aquí: 2, sin sermones', page.locator('.tipcard').count() == 2 and not [f for f in FRASES_PROHIBIDAS if f in cos])
        page.click('[data-tab=\"guia\"]')
        page.click('[data-conoce] [data-go=\"guardianes\"]')
        gs = page.locator('.gfull h2').all_inner_texts()
        check(M + ' Guardianes: 4 en orden, con rumbo y ⓘ', gs == GUARDIANES and 'Oriente · rojo' in page.inner_text('main') and page.locator('details.info[data-info="guard"]').count() == 1, gs)
        check(M + ' Guardianes: la rueda de rumbos con los 4 retratos', page.locator('[data-art="rumbos"] svg.portrait').count() == 4)
        check(M + ' 390 px sin desplazamiento horizontal (Guardianes)', no_hscroll(page))

        # Beta del fundador (sin visor: se guarda en este teléfono)
        page.click('[data-tab="inicio"]')
        taller(page); page.click('[data-beta-card] [data-go="beta"]')
        b = page.inner_text('main')
        check(M + ' Beta: dice dónde se guarda (este teléfono)', page.locator('[data-beta-where="local"]').count() == 1 and 'solo en este teléfono' in b)
        page.locator('[data-beta-new] summary').click()
        page.fill('[data-bform="nuevo"] input[name="nombre"]', 'Lugar de prueba')
        page.fill('[data-bform="nuevo"] input[name="maps"]', 'http://no-seguro')
        page.click('[data-bform="nuevo"] button[type="submit"]')
        check(M + ' Beta: rechaza un enlace que no empieza con https://', page.locator('[data-beta-msg="badLink"]').count() == 1 and page.locator('[data-beta-item]').count() == 0)
        page.fill('[data-bform="nuevo"] input[name="nombre"]', 'Lugar de prueba')
        page.fill('[data-bform="nuevo"] input[name="maps"]', 'https://maps.app.goo.gl/prueba')
        page.select_option('[data-bform="nuevo"] select[name="momento"]', 'comida')
        page.check('[data-bform="nuevo"] input[name="gusta"]')
        page.fill('[data-bform="nuevo"] textarea[name="texto"]', 'Nota de prueba')
        page.click('[data-bform="nuevo"] button[type="submit"]')
        it = page.locator('[data-beta-item="nuevo"]')
        check(M + ' Beta: «Agregar un lugar» queda en la lista con momento, me gustó y nota', it.count() == 1 and all(x in it.inner_text() for x in ['Lugar de prueba', 'Comida', 'Me gustó', 'Nota de prueba']))
        check(M + ' Beta: cada anotación dice si Claude ya la revisó', page.locator('[data-beta-item="nuevo"] [data-rev="sin"]').count() == 1)
        check(M + ' Beta: explica qué pasa con lo que anotás', page.locator('[data-beta-how]').count() == 1 and 'leé la beta' in page.locator('[data-beta-how]').text_content())
        check(M + ' Sin la palabra «fundador» en pantalla', 'fundador' not in page.inner_text('body').lower())
        check(M + ' Beta: se guardó en el teléfono', page.evaluate('JSON.parse(localStorage.getItem("naihual.beta")).length') == 1)
        page.fill('#bq', 'pizz')
        page.wait_for_timeout(80)
        check(M + ' Beta: «Anotar rápido» encuentra lugares mientras escribís', page.locator('#bq-out [data-visit]').count() >= 1)
        page.locator('#bq-out [data-visit]').first.click()
        check(M + ' Beta: tocar un lugar abre «Tu visita» con el número de 0 a 10 y el comentario', page.locator('#dlg [data-bform="visita"] input[type=range]').count() == 1 and page.locator('#dlg textarea').count() == 1)
        page.locator('#dlg input[type=range]').fill('10')
        check(M + ' Visita: con 10 avisa que es lo mejor que has probado', page.locator('#dlg [data-score-warn]').is_visible() and page.inner_text('#dlg [data-score-out]') == '10')
        page.locator('#dlg input[type=range]').fill('8')
        page.fill('#dlg textarea', 'Buena masa')
        page.click('#dlg button[type="submit"]')
        v = page.evaluate('JSON.parse(localStorage.getItem("naihual.beta")).filter(x => x.tipo === "visita")')
        check(M + ' Visita: se guarda con su número (privado) y el comentario', len(v) == 1 and v[0]['puntaje'] == 8 and v[0]['texto'] == 'Buena masa' and v[0]['fui'] is True, v)
        check(M + ' Beta: el número privado no se muestra; solo dice «Con número privado»', '8/10' not in page.inner_text('main') and page.locator('[data-puntaje-privado]').count() == 1)
        nb = page.locator('[data-beta-item]').count()
        page.locator('[data-beta-list] [data-del-ask]').first.click()
        check(M + ' Beta: «Borrar» primero pregunta y no borra', page.locator('[data-beta-item]').count() == nb and page.locator('[data-del-yes]').count() == 1)
        page.click('[data-del-no]')
        check(M + ' Beta: «No» cancela', page.locator('[data-del-yes]').count() == 0 and page.locator('[data-beta-item]').count() == nb)
        page.locator('[data-beta-list] [data-del-ask]').first.click()
        page.click('[data-del-yes]')
        check(M + ' Beta: «Sí, borrar» la borra', page.locator('[data-beta-item]').count() == nb - 1)
        # Lo que escribe una persona nunca se ejecuta como código.
        page.evaluate("document.querySelector('[data-beta-new]').open = true")
        page.fill('[data-bform="nuevo"] input[name="nombre"]', '<img src=x onerror="window.__xss=1">')
        page.fill('[data-bform="nuevo"] textarea[name="texto"]', '<script>window.__xss=2</script>')
        page.click('[data-bform="nuevo"] button[type="submit"]')
        page.evaluate("document.querySelector('[data-beta-new]').open = false")
        page.click('[data-wall] [data-publish]')
        page.click('[data-bform="post"] button[type="submit"]')
        check(M + ' Publicar sin texto: lo dice y no cierra', 'Escribí algo' in page.inner_text('[data-post-msg]') and page.locator('#dlg[open]').count() == 1)
        page.fill('[data-bform="post"] textarea[name="texto"]', 'Hola')
        page.fill('[data-bform="post"] input[name="maps"]', 'https://evil.example/x')
        page.click('[data-bform="post"] button[type="submit"]')
        check(M + ' Publicar: el enlace tiene que ser de Google Maps', 'Google Maps' in page.inner_text('[data-post-msg]') and page.locator('#dlg[open]').count() == 1)
        page.click('#dlg [data-close]')
        rotos = [{'_id': 'local-roto', 'tipo': 'post', 'tema': 'lugar', 'texto': 'Viejo', 'estado': 'confirmado', 'fecha': '2026-10-01', 'orden': {'lugar': 'ag001', 'guardian': 'zzz', 'tema': 'xx'}}]
        prev = page.evaluate('localStorage.getItem("naihual.beta")')
        page.evaluate('r => { const a = JSON.parse(localStorage.getItem("naihual.beta") || "[]"); localStorage.setItem("naihual.beta", JSON.stringify(a.concat(r))); }', rotos)
        page.goto(url + '#beta')
        page.reload()
        page.wait_for_selector('[data-wall]')
        check(M + ' Muro: una publicación con un lugar o un guía que ya no existen no rompe la pantalla', page.locator('[data-wall] .post').count() >= 1 and 'Viejo' in page.inner_text('[data-wall]') and not errors, errors[-2:])
        page.evaluate('p => localStorage.setItem("naihual.beta", p || "[]")', prev)
        page.goto(url + '#beta')
        page.reload()
        page.wait_for_selector('[data-wall]')
        # Registro: todos los lugares, A–Z, con filtros y quién lo trajo
        page.click('[data-wall] ~ .row [data-go="registro"]')
        names = page.evaluate("[...document.querySelectorAll('[data-reg] b')].map(b => b.textContent)")
        check(M + ' Registro: todos los lugares en orden A–Z', len(names) == TOTAL and names == sorted(names, key=lambda n: n.lower()), names[:3])
        page.click('[data-rorigen="ia"]')
        check(M + ' Registro: filtro «IA · 20» (lo que trajo la IA)', 0 < page.locator('[data-reg]').count() < TOTAL and page.locator('[data-reg] [data-origen="diego"]').count() == 0)
        page.click('[data-rorigen="all"]')
        page.click('[data-rcat="hospedaje"]')
        check(M + ' Registro: filtro por categoría', page.locator('[data-reg]').count() == POR_CAT['hospedaje'])
        page.click('[data-back]')
        # Galería y memoria
        page.click('[data-wall] ~ .row [data-go="galeria"]')
        check(M + ' Galería: dice dónde se suben las fotos (sin visor, no se suben)', page.locator('[data-galeria]').count() == 1 and 'visor de Claude' in page.inner_text('main'))
        page.click('[data-back]')
        page.fill('[data-bform="memoria"] input[name="titulo"]', 'Notas de NotebookLM')
        page.fill('[data-bform="memoria"] textarea[name="texto"]', 'El tanque La Unión era lavadero público.\n\nLos mercados abren temprano los lunes, jueves y sábados.')
        page.click('[data-bform="memoria"] button[type="submit"]')
        check(M + ' Memoria: guarda textos grandes para el chat', page.locator('[data-mem]').count() == 1 and 'Notas de NotebookLM' in page.inner_text('[data-memoria]'))
        page.locator('[data-mem] [data-del-ask]').click()
        page.click('[data-del-yes]')
        check(M + ' Seguridad: lo que se anota se muestra como texto, no como código', page.evaluate('window.__xss === undefined') and page.locator('main img[src="x"]').count() == 0 and '<img src=x' in page.inner_text('main'))
        check(M + ' 390 px sin desplazamiento horizontal (Beta)', no_hscroll(page))
        page.click('[data-tab=\"guia\"]'); page.click('[data-conoce] [data-go=\"explorar\"]')
        page.locator('[data-open="p:siena"]').first.click()
        page.click('[data-beta-like="siena"]')
        page.locator('[data-vamos="siena"]').first.evaluate("a => { a.removeAttribute('target'); a.setAttribute('href', '#'); }")
        page.locator('[data-vamos="siena"]').first.click()
        page.wait_for_timeout(500)
        check(M + ' «Vamos» deja la pregunta «¿Fuiste a Siena Luz?» con «Sí, fui» y «Todavía no»', page.locator('#fui-bar:not([hidden])').count() == 1 and 'Fuiste a Siena Luz' in page.inner_text('#fui-bar'))
        page.click('[data-fui-yes]')
        check(M + ' «Sí, fui» abre «Tu visita»', page.locator('#dlg [data-bform="visita"][data-lugar="siena"]').count() == 1)
        page.click('#dlg [data-close]')
        page.click('[data-fui-no]')
        check(M + ' «Todavía no» quita la pregunta', page.locator('#fui-bar:not([hidden])').count() == 0)
        check(M + ' Ficha: sello «Referencia web» con su fuente', page.locator('details.seal[data-seal="ref"]').count() == 1 and 'Por verificar' not in page.inner_text('main'))
        check(M + ' Ficha: «Me gustó» marca el lugar', page.locator('[data-beta-like="siena"][aria-pressed="true"]').count() == 1 and page.locator('[data-liked]').count() == 1)
        check(M + ' Ficha: el formulario arranca en «Nota»', page.locator('[data-bform="ficha"] select[name="tipo"]').input_value() == 'nota')
        page.select_option('[data-bform="ficha"] select[name="tipo"]', 'dato')
        page.fill('[data-bform="ficha"] textarea[name="texto"]', 'La dirección cambió')
        page.click('[data-bform="ficha"] button[type="submit"]')
        check(M + ' Al guardar aparece el aviso «Guardado en tu beta» con «Ver»', page.locator('#toast:not([hidden])').count() == 1 and 'Guardado en tu beta' in page.inner_text('#toast') and page.locator('#toast [data-go="beta"]').count() == 1)
        check(M + ' Ficha: «Dato mal» se guarda', page.evaluate('JSON.parse(localStorage.getItem("naihual.beta")).some(x => x.tipo === "dato" && x.lugar === "siena" && x.texto === "La dirección cambió")'))
        page.click('[data-beta-like="siena"]')
        check(M + ' Ficha: tocar otra vez quita el «Me gustó»', page.locator('[data-beta-like="siena"][aria-pressed="false"]').count() == 1)
        page.evaluate('localStorage.removeItem("naihual.beta")')

        # Vista interna (antes, una pregunta para que haya registro de la última respuesta)
        page.click('[data-tab="guia"]')
        page.fill('#q', 'cultura maya')
        page.press('#q', 'Enter')
        page.click('[data-tab="inicio"]')
        taller(page); page.click('[data-ag-tools] [data-go="taller"]')
        t = page.inner_text('main')
        check(M + ' Vista interna: aviso y revisión de las %d fichas' % TOTAL, 'no la ve el visitante' in t and ('Publicadas hoy: %d de %d' % (PUBLICADOS, TOTAL)) in t and page.locator('[data-review]').count() == TOTAL)
        check(M + ' Revisión: Coffea sin la frase sin fuente', 'Afirmación retirada hasta tener fuente' in t and 'Entre las 100 mejores coffee shops del mundo.' not in page.inner_text('body').replace('«Entre las 100 mejores coffee shops del mundo».', ''))
        for sec, sel, n in [('textos', '[data-copy]', 13), ('modelo', '[data-capa]', 6), ('aprendizaje', '.flow li', 7), ('arquitectura', '.layer', 9), ('sistema', '.sw', 18)]:
            page.click('[data-sec="%s"]' % sec)
            check(M + ' Vista interna · %s' % sec, page.locator(sel).count() >= n and no_hscroll(page), page.locator(sel).count())
        page.click('[data-sec="modelo"]')
        mo = page.inner_text('main')
        check(M + ' Modelo: monetización primaria = hotel socio con QR, pendiente; Q250 fuera', 'Hotel socio con QR' in mo and 'Pendiente de evolución y planificación' in mo and 'Pro existe solo así' in mo and 'fue solo una idea' in mo)
        page.click('[data-sec="aprendizaje"]')
        a = page.inner_text('main')
        check(M + ' Aprendizaje: «Diseño futuro / no activo» y «Datos ficticios de demostración»', 'Diseño futuro / no activo' in a and 'Datos ficticios de demostración' in a)
        page.click('[data-demo-fb="si"]')
        check(M + ' La demo «¿Te sirvió?» no guarda nada', 'no se guardó ni se envió nada' in page.inner_text('main') and page.evaluate('Object.keys(localStorage).every(k => k === "naihual.app1" || k === "naihual.beta" || k === "naihual.aprendido" || k === "naihual.fuiste" || k === "naihual.widgets" || k === "naihual.home" || k === "naihual.trazo" || k === "naihual.dibujo" || k === "naihual.perfil.nombres" || k === "naihual.bienvenida" || k === "naihual.tema" || k === "naihual.modo" || k === "naihual.juego")'))
        page.click('[data-sec="arquitectura"]')
        r = page.inner_text('main')
        check(M + ' Arquitectura: registro de la última respuesta y fuentes del mapa', 'reglas-fijas 3.9' in r and 'Beta' in r and 'Wikivoyage' in r and 'NotebookLM Enterprise' in r)
        page.evaluate('localStorage.setItem("naihual.fuiste", JSON.stringify({lugar: "siena", nombre: "Siena Luz"}))')
        page.goto(url + '#guia')
        page.reload()
        page.wait_for_selector('#fui-bar:not([hidden])')
        r = page.evaluate("() => [document.getElementById('fui-bar').getBoundingClientRect().bottom, document.getElementById('q').getBoundingClientRect().top]")
        check(M + ' Guía: la pregunta «¿Fuiste?» no tapa la caja para escribir', r[0] <= r[1], r)
        page.click('[data-fui-no]')
        code = open(os.path.join(APP, 'index.html'), encoding='utf-8').read()
        check(M + ' App instalable: manifiesto, ícono y funciona sin señal', page.locator('link[rel="manifest"]').count() == 1 and os.path.exists(os.path.join(APP, 'sw.js')) and os.path.exists(os.path.join(APP, 'icon-512.png')))
        check(M + ' Sin llaves de API ni conexiones a servicios en el código', not any(x in code for x in ['AIza', 'generativelanguage.googleapis', 'apiKey', 'api_key=']))
        check(M + ' Sin datos de lugares escritos dentro del programa', 'Coffea Cafés Especiales' not in code.split('<script>')[1].split('// ===================== CLAUDE')[0] and "name: '12 Onzas'" not in code)
        check(M + ' La reserva del directorio no se carga', page.evaluate('window.NAIHUAL_RESERVA === undefined'))
        check(M + ' Red: solo archivos propios y la letra de Google Fonts', {h.split(':')[0] for h in HOSTS[id(ctx)]} <= PERMITIDOS, sorted(HOSTS[id(ctx)]))
        check(M + ' Consola sin errores', not errors, errors)
        ctx.close()

        # =============== B. PÚBLICA con el catálogo real ===============
        M = '[pública]'
        ctx, page, errors = new_page(browser, url, None, 'light', PUB, '', {'texto': 'hola', 'lugares': [], 'consejos': [], 'opciones': []})
        body = page.inner_text('main')
        page.click('[data-tab="guia"]'); page.click('[data-conoce] [data-go="cultura"]')
        aviso_cult = page.locator('main details.info').first.text_content() or ''
        check(M + ' Cultura maya: lo maya sale con su aviso (falta que lo valide un Ajq\'ij), también aquí', page.locator('main details.info').count() >= 1 and ('Ajq' in aviso_cult or 'tata' in aviso_cult.lower()), aviso_cult[:120])
        page.click('[data-tab="descubrir"]'); body = page.inner_text('main')
        check(M + ' Sin «+ Publicar» para el visitante', page.locator('[data-publish]').count() == 0)
        check(M + ' Sin emergencias, sin vista interna y sin Claude', not page.locator('#sos').is_visible() and page.locator('[data-go="taller"]').count() == 0 and page.locator('[data-ai]').count() == 0)
        check(M + ' Descubrir: ninguna ruta ni lugar por verificar; avisa que las rutas vienen en camino', page.locator('.route-card').count() == 0 and 'Las rutas vienen en camino' in body and not sin_nombres(body))
        page.click('[data-tab="guia"]'); page.click('#chips [data-chip="cafe"]')
        page.wait_for_timeout(150)
        m = page.locator('.msg').last
        check(M + ' Café sin cafés publicados: «Estoy probando los cafés uno por uno», sin enlaces', 'Estoy probando los cafés uno por uno.' in m.inner_text() and m.locator('a').count() == 0 and m.locator('[data-place]').count() == 0)
        for chip in ['empezar', 'horas', 'comida', 'dia', 'cultura', 'costumbres']:
            page.click('#chips [data-chip="%s"]' % chip)
            page.wait_for_timeout(60)
        page.fill('#q', 'Recomendame algo bonito')
        page.press('#q', 'Enter')
        page.wait_for_timeout(300)
        chat = page.inner_text('main')
        check(M + ' Guía: ningún lugar por verificar, ni por nombre', page.locator('main [data-place]').count() == 0 and not sin_nombres(chat), sin_nombres(chat))
        check(M + ' Guía: dice «Esta parte la estoy terminando de probar» y ofrece cultura', 'Esta parte la estoy terminando de probar.' in chat and page.locator('main .tipcard').count() >= 1)
        check(M + ' Guía: sin frases de sermón ni de sistema', not [f for f in FRASES_PROHIBIDAS if f in chat] and 'Por verificar' not in chat)
        check(M + ' Claude no responde en modo pública', page.evaluate('window.__calls.length') == 0)
        page.click('[data-tab="descubrir"]'); page.click('[data-desc-playlists]')
        check(M + ' Rutas: estado vacío diseñado', 'Las rutas vienen en camino' in page.inner_text('main') and page.locator('.empty .map svg').count() == 1)
        page.click('[data-tab=\"guia\"]'); page.click('[data-conoce] [data-go=\"explorar\"]')
        ex = page.inner_text('main')
        check(M + ' Explorar: solo cultura y costumbres, sin lugares', page.locator('.grid [data-pin^="p:"]').count() == PUBLICADOS and page.locator('.grid [data-pin^="t:"]').count() == 11 and (PUBLICADOS or not sin_nombres(ex)))
        page.click('[data-filter="cafe"]')
        check(M + ' Explorar · Cafés: estado vacío diseñado', 'Esta parte todavía la estoy probando.' in page.inner_text('main'))
        page.click('[data-filter="all"]')
        page.locator('.pin-wrap:has([data-pin="t:foto"]) .heart').click()
        page.click('[data-tab="guardados"]')
        check(M + ' Guardados con un consejo: avisa que el plan espera lugares', 'Todavía no hay.' in page.inner_text('main') and page.locator('.grid [data-pin]').count() == 1)
        check(M + ' Consola sin errores', not errors, errors)
        ctx.close()
        ctx, page, errors = new_page(browser, url, None, 'light', PUB, '#constructor')
        check('[pública] Un enlace raro (#constructor) abre Inicio sin romperse', page.locator('.home-top').count() == 1 and '[object' not in page.inner_text('main'))
        ctx.close()
        for h in ['#taller', '#revision']:
            ctx, page, errors = new_page(browser, url, None, 'light', PUB, h)
            check(M + ' El enlace %s no abre la vista interna' % h, page.locator('[id^="taller-"]').count() == 0 and page.locator('.home-top').count() == 1)
            ctx.close()
        ctx, page, errors = new_page(browser, url, None, 'light', 'sin')
        check('[sin config] Sin archivo de configuración = modo pública', not page.locator('#sos').is_visible() and page.locator('.route-card').count() == 0 and page.locator('[data-go="taller"]').count() == 0)
        ctx.close()

        # =============== C. Catálogos de prueba ===============
        for name, want in [('cero', 0), ('uno', 1), ('cuatro', 3)]:
            ctx, page, errors = new_page(browser, url, FIX[name], 'light', PUB)
            page.click('[data-tab="guia"]')
            m, ids = cafe_flow_checks(page, name, want, 'pública')
            if name == 'uno':
                c = m.locator('.cards.pilot details.seal').first
                check('[pública] Horario solo con su fuente (dentro del sello)', 'Horario: 7:00 a 18:00' in c.inner_text())
            if name == 'cuatro':
                check('[pública] Orden = orden del catálogo (el patrocinio no lo cambia)', ids == ['a', 'b', 'c'], ids)
                cards = m.locator('.cards.pilot [data-place]')
                check('[pública] El patrocinado se identifica', 'Patrocinado' in cards.nth(1).inner_text() and 'Patrocinado' not in cards.nth(0).inner_text())
                check('[pública] La fuente con enlace se puede abrir', cards.nth(0).locator('details.seal a[href="https://example.com/fuente-a"]').count() == 1)
                check('[pública] 390 px sin desplazamiento horizontal (3 cafés)', no_hscroll(page))
                page.click('#lang-btn[data-lang="en"]')
                check('[pública] Inglés: «Verified · Oct 20, 2026»', 'Verified · Oct 20, 2026' in page.locator('.cards.pilot').last.inner_text())
                page.click('#lang-btn[data-lang="es"]')
            page.click('[data-tab=\"guia\"]'); page.click('[data-conoce] [data-go=\"explorar\"]')
            feed = page.inner_text('main')
            n_pub = {'cero': 0, 'uno': 1, 'cuatro': 4}[name]
            check('[pública] «%s»: Explorar muestra solo los publicados (%d)' % (name, n_pub), page.locator('.grid [data-pin^="p:"]').count() == n_pub and 'Café Sin Fuente' not in feed and 'Café Borrador' not in feed and 'Café Pausado' not in feed and 'Café Retirado' not in feed)
            check('[pública] «%s»: consola sin errores' % name, not errors, errors)
            ctx.close()
        con_aviso = [dict(r, aviso='Temporalmente cerrado (prueba)') if r['id'] == 'arco' else r for r in ruta_norte_publicada()]
        ctx, page, errors = new_page(browser, url, con_aviso + [completo('cerrado', 'Café Cerrado', aviso='Cerrado (prueba)'), completo('abierto', 'Café Abierto')], 'light', PUB)
        check('[pública] Una ruta con un lugar cerrado no se ofrece', page.locator('.route-card').count() == 0)
        page.click('[data-tab="guia"]')
        m = pedir_cafe(page)
        ids = [m.locator('.cards.pilot [data-place]').nth(i).get_attribute('data-place') for i in range(m.locator('.cards.pilot [data-place]').count())]
        check('[pública] Un café cerrado no sale en «Quiero un café»', 'cerrado' not in ids and 'abierto' in ids, ids)
        ctx.close()
        ctx, page, errors = new_page(browser, url, ruta_norte_publicada(), 'light', PUB)
        page.click('[data-tab="descubrir"]')
        check('[pública] Ruta completa publicada: aparece en Descubrir con su mapa', page.locator('.route-card').count() == 1)
        page.click('[data-tab="guia"]')
        m = pedir_cafe(page)
        check('[pública] Siena publicada sale como café; la ruta lista también se puede ver', m.locator('.cards.pilot [data-place="siena"]').count() == 1)
        ctx.close()
        solo_ruta = [r for r in ruta_norte_publicada() if r['id'] != 'siena'] + [completo('siena', 'Siena Luz', categoria='comida', mapa={'avenida': 6, 'calle': 2.5, 'aprox': False})]
        ctx, page, errors = new_page(browser, url, solo_ruta, 'light', PUB)
        page.click('[data-tab="guia"]')
        m = pedir_cafe(page)
        check('[pública] Sin cafés pero con una ruta lista: «Mientras, esta ruta ya está lista»', 'Mientras, esta ruta ya está lista:' in m.inner_text() and m.locator('.rcard').count() == 1)
        ctx.close()
        ctx, page, errors = new_page(browser, url, [completo('p1', 'Café Curado', para=['mochilero', 'inventado'])], 'light', PREV)
        page.click('[data-tab="guia"]')
        m = pedir_cafe(page)
        check('[vista previa] Lo que Diego cura en su hoja («para») sale firmado en la tarjeta', 'Diego lo recomienda para: Mochilero' in m.inner_text() and 'inventado' not in m.inner_text())
        ctx.close()
        mezcla = [lugar('b1', 'Café Borrador Uno', direccion='Calle B1'), completo('p1', 'Café Publicado'), lugar('b2', 'Café Borrador Dos', direccion='Calle B2'), lugar('b3', 'Café Sin Dirección')]
        ctx, page, errors = new_page(browser, url, mezcla, 'light', PREV)
        page.click('[data-tab="guia"]')
        m = pedir_cafe(page)
        ids = [m.locator('.cards.pilot [data-place]').nth(i).get_attribute('data-place') for i in range(m.locator('.cards.pilot [data-place]').count())]
        check('[vista previa] Café: primero lo publicado, después lo por verificar con dirección', ids == ['p1', 'b1', 'b2'], ids)
        check('[vista previa] Sin fuente no hay sello; el publicado, «Verificado»', m.locator('details.seal[data-seal="ok"]').count() == 1 and m.locator('details.seal').count() == 1)
        ctx.close()

        # =============== D. Claude responde (vista previa, simulado) · orden de búsqueda en 3 pasos ===============
        ok_reply = {'texto': 'Te cuento algo para empezar con calma.', 'consejos': ['foto', 'inventado'], 'lugares': ['doce', 'inventado'],
                    'otros': [{'nombre': 'Lugar que conoce la IA', 'porque': 'Lo que se sabe de él.'}], 'buscar': 'café tranquilo', 'cultural': False, 'suficiente': True,
                    'opciones': ['Contame más'], 'aprendido': ['La gente quiere empezar con calma.']}
        ctx, page, errors = new_page(browser, url, None, 'light', None, '', ok_reply)
        page.click('[data-tab="guia"]')  # 4.2: el aviso de la IA vive en la Guía (el Mapa no tiene pie)
        page.wait_for_selector('[data-ai="listo"]')
        check('[Claude] Avisa que responde una IA, que no pongan datos personales y que la pregunta no se guarda', 'Responde una IA' in page.inner_text('main') and 'no pongás datos personales' in page.inner_text('main') and 'no se guarda' in page.inner_text('main'))
        page.click('[data-tab="guia"]')
        page.fill('#q', '¿Qué me recomendás hacer hoy?')
        page.press('#q', 'Enter')
        check('[Claude] Muestra «pensando» y un botón para detener', page.locator('[data-kind="thinking"]').count() == 1 and page.locator('[data-stop]').count() == 1)
        page.wait_for_selector('[data-kind="ai"]')
        last = page.locator('.msg').last
        check('[Claude] Responde el guardián de turno, marcado «con Claude»', 'Te cuento algo para empezar con calma.' in last.inner_text() and 'con Claude' in last.inner_text())
        check('[Claude] Muestra un solo consejo y descarta ids inventados', last.locator('.tipcard').count() == 1)
        check('[Claude] Paso 1: muestra la ficha del catálogo con «Vamos» e «Info»', last.locator('[data-place="doce"]').count() == 1 and last.locator('[data-place="doce"] a.btn').inner_text().strip() == 'Vamos' and last.locator('[data-place="doce"] button.btn[data-open="p:doce"]').count() == 1)
        srch = last.locator('[data-search]')
        shref = srch.locator('a').get_attribute('href') if srch.count() else ''
        check('[Claude] Cero inventos: no muestra lugares inventados; con lugares del catálogo no dice «no está»', last.locator('[data-ia-place]').count() == 0 and 'Lugar que conoce la IA' not in last.inner_text() and srch.count() == 0)
        check('[Claude] Ofrece sus opciones', last.locator('[data-say="Contame más"]').count() == 1)
        calls = page.evaluate('window.__calls')
        first = calls[0][0]['content'] if calls else ''
        check('[Claude] Recibe el orden de búsqueda, «guía, no juez» y los datos', all(x in first for x in ['Orden para buscar', 'Sos guía, no juez', '"catalogo"', '"libretas"', '"playlists"', '"aprendido_confirmado"', 'Nunca afirmes horarios, precios']) and 'en_revision_no_nombrar' not in first and calls[0][-1]['content'] == '¿Qué me recomendás hacer hoy?')
        check('[Claude] Los datos llevan la fuente pública de cada lugar', 'Guatemala.com' in first and 'fundador' not in first)
        import re as _re
        cat_ids = _re.findall(r'"id":"([a-z0-9]+)","nombre"', first)
        check('[Claude] Manda un catálogo corto (máximo 60 de %d) y el número privado nunca se dice' % TOTAL, 0 < len(cat_ids) <= 60 and 'Nunca lo digas' in first and '"puntaje' not in first and '"gusto_privado"' in first, len(cat_ids))
        check('[Claude] Las frases de Diego le llegan firmadas, como opinión', '"frase_de":"Diego"' in first and 'nunca como verdad' in first)
        check('[Claude] Buscar ignora palabras vacías («qué», «recomendás»): manda solo la muestra por categoría', len([i for i in cat_ids if i not in ('noj', 'iq', 'kej', 'e')]) <= 6 * 4, len(cat_ids))
        check('[Claude] Lo aprendido queda «por confirmar»', page.evaluate('JSON.parse(localStorage.getItem("naihual.aprendido") || "[]").some(x => x.estado === "por_confirmar" && x.texto === "La gente quiere empezar con calma.")'))
        n = len(calls)
        page.evaluate("window.__reply = {texto: 'Un café distinto.', lugares: ['siena'], otros: [], consejos: [], cultural: false, suficiente: true, opciones: [], aprendido: []}")
        page.click('#chips [data-chip="cafe"]')
        page.wait_for_function('n => window.__calls.length > n', arg=n, timeout=5000)
        page.wait_for_function("(() => { const m = document.querySelectorAll('.msg'); return m[m.length - 1].dataset.kind === 'ai'; })()", timeout=5000)
        lastc = page.evaluate('window.__calls')[-1][0]['content']
        check('[Claude] Los botones también los contesta Claude, con su rama y sin repetir lo ya mostrado', '"ya_mostrados":["12 Onzas"' in lastc and 'Tu rama como' in lastc and 'No repitas lugares' in lastc, lastc[-300:])
        coffea = page.evaluate("window.NAIHUAL_LUGARES.find(x => x.id === 'coffea').nombre")
        page.evaluate("n => { window.__reply = {texto: 'Otra opción con contexto.', lugares: [], otros: [{nombre: n, porque: 'x'}], consejos: ['foto'], cultural: false, suficiente: true, opciones: [], aprendido: []}; }", coffea)
        page.fill('#q', 'Recomendame algo bonito para visitar')
        page.press('#q', 'Enter')
        page.wait_for_timeout(500)
        last = page.locator('.msg').last
        check('[Claude] Si la IA nombra un lugar del catálogo, sale su ficha (no una tarjeta suelta)', last.locator('[data-place="coffea"]').count() == 1 and last.locator('[data-ia-place]').count() == 0)
        check('[Claude] Un consejo que ya salió no se repite', last.locator('.tipcard').count() == 0)
        page.click('[data-tab="inicio"]')
        taller(page); page.click('[data-beta-card] [data-go="beta"]')
        check('[Claude] La beta muestra lo aprendido por confirmar', page.locator('[data-learn="por_confirmar"]').count() == 1)
        page.click('[data-learn-ok]')
        check('[Claude] Confirmar lo pasa a «Confirmado»', page.locator('[data-learn="confirmado"]').count() == 1)
        page.click('[data-tab="guia"]')
        page.fill('#q', 'Contame qué aprendiste')
        page.press('#q', 'Enter')
        page.wait_for_timeout(500)
        calls = page.evaluate('window.__calls')
        check('[Claude] Lo confirmado entra en el paso 1 de la siguiente respuesta', 'La gente quiere empezar con calma.' in calls[-1][0]['content'])
        page.evaluate("window.__reply = {tema: 'evento', guardian: 'iq', lugar_id: 'doce', titulo: 'Catación los jueves', resumen: 'Diego cuenta que hay catación.'}")
        page.click('#tabs [data-n-add]'); page.click('#dlg [data-n-post]')
        page.fill('[data-bform="post"] textarea[name="texto"]', 'En 12 Onzas hacen catación los jueves')
        page.click('[data-bform="post"] button[type="submit"]')
        page.wait_for_function('(JSON.parse(localStorage.getItem("naihual.beta") || "[]").filter(x => x.tipo === "post")[0] || {}).orden', timeout=5000)
        po = page.evaluate('JSON.parse(localStorage.getItem("naihual.beta")).filter(x => x.tipo === "post")[0]')
        check('[Claude] «+ Publicar»: Claude lo ordena solo (tema, guardián y lugar del catálogo)', po['orden']['guardian'] == 'iq' and po['orden']['lugar'] == 'doce' and po['orden']['tema'] == 'evento', po)
        page.click('[data-tab="inicio"]')
        taller(page); page.click('[data-beta-card] [data-go="beta"]')
        check('[Claude] Tu muro muestra la publicación ordenada, con su guía', page.locator('[data-wall] [data-post-guia="iq"]').count() == 1 and 'Catación los jueves' in page.inner_text('[data-wall]'))
        check('[Claude] Sale publicada al momento («Confirmado»), sin botón de confirmar', page.locator('[data-wall] [data-post="confirmado"]').count() == 1 and page.locator('[data-wall] [data-post-ok]').count() == 0)
        page.evaluate("window.__reply = {texto: 'Ok.', lugares: [], otros: [], consejos: [], cultural: false, suficiente: true, opciones: [], aprendido: []}")
        page.click('[data-tab="guia"]')
        page.fill('#q', '¿Qué hay los jueves?')
        page.press('#q', 'Enter')
        page.wait_for_function('n => window.__calls.length > n', arg=len(calls) + 1, timeout=5000)
        check('[Claude] Lo publicado y confirmado ya lo usa el chat (paso 1)', 'catación los jueves' in page.evaluate('window.__calls')[-1][0]['content'])
        page.wait_for_function("(() => { const m = document.querySelectorAll('.msg'); return m[m.length - 1].dataset.kind === 'ai'; })()", timeout=5000)
        page.evaluate("window.__reply = {texto: 'No tengo eso todavía.', lugares: [], otros: [], buscar: 'galerías de pintura', consejos: [], cultural: false, suficiente: false, opciones: [], aprendido: [], no_se: true, falta: 'galerías de pintores de Comalapa'}")
        page.fill('#q', '¿Dónde venden cuadros de mi tío Juan, pintor de Comalapa?')
        page.press('#q', 'Enter')
        page.wait_for_function('JSON.parse(localStorage.getItem("naihual.aprendido") || "[]").some(x => x.estado === "por_investigar")', timeout=5000)
        apr = page.evaluate('JSON.parse(localStorage.getItem("naihual.aprendido") || "[]")')
        check('[Claude] Si no sabe, queda «para investigar» qué faltaba', any(x['estado'] == 'por_investigar' and 'galerías de pintores de Comalapa' in x['texto'] for x in apr), apr)
        sh = page.locator('.msg').last.locator('[data-search] a')
        check('[Claude] Cero inventos: si no hay nada cargado, pone «Buscalo en Google Maps» con lo que se pidió', sh.count() == 1 and sh.get_attribute('href').startswith('https://www.google.com/maps/search/?api=1&query=') and 'pintura' in sh.get_attribute('href'))
        check('[Claude] La pregunta tal cual no se guarda', not any('pregunta' in x or 'tío Juan' in x['texto'] for x in apr), apr)
        page.evaluate("window.__reply = {texto: '<img src=x onerror=\"window.__xss=3\">Hola', lugares: [], otros: [{nombre: '<b onmouseover=x>Raro</b>', porque: '<script>window.__xss=4</script>'}], buscar: '<b onmouseover=x>Raro</b>', consejos: [], cultural: false, suficiente: true, opciones: ['<i>uno</i>'], aprendido: []}")
        page.fill('#q', 'algo raro para probar')
        page.press('#q', 'Enter')
        page.wait_for_function("document.querySelectorAll('[data-kind=\"ai\"]').length >= 7", timeout=5000)
        last = page.locator('.msg').last
        check('[Claude] Seguridad: lo que responde Claude se muestra como texto, no como código', page.evaluate('window.__xss === undefined') and last.locator('script, [onerror], [onmouseover]').count() == 0 and last.locator('[data-search]').count() == 1 and '<img src=x' in last.inner_text())
        page.evaluate("window.__reply = {__error: 'not_granted'}")
        page.fill('#q', 'hola de nuevo, contame algo')
        page.press('#q', 'Enter')
        page.wait_for_timeout(500)
        check('[Claude] Si no está permitido, responden las reglas y el pie lo dice', 'no está permitido' in page.locator('.msg').last.inner_text() and page.locator('[data-ai="no-disponible"]').count() == 1)
        check('[Claude] Consola sin errores', not errors, errors)
        ctx.close()

        # =============== D2. Afuera del visor: Gemini por el servidor propio (simulado) ===============
        ctx = browser.new_context(bypass_csp=True, viewport={'width': 390, 'height': 844})
        ctx.add_init_script("if (!localStorage.getItem('naihual.agente')) localStorage.setItem('naihual.agente', JSON.stringify({ alias: 'Ana', agente: true }));")
        page = ctx.new_page()
        errs = []
        page.on('pageerror', lambda e: errs.append(str(e)))
        sent = []
        page.route('**/data/config.js', lambda r: r.fulfill(status=200, content_type='application/javascript; charset=utf-8', body=js('NAIHUAL_CONFIG', dict(PREV, servidor_ia='https://ia.example.test/'))))
        buz = {}
        def gem(r):
            # Buzón de agentes simulado (mismo servidor): una lista por colección.
            path = r.request.url.split('ia.example.test/')[1]
            if path.startswith('buzon'):
                parts = path.split('/'); m = r.request.method
                if len(parts) < 2:
                    return r.fulfill(status=400, content_type='application/json', body=json.dumps({'error': 'invalid_request'}))
                col = parts[1]; docs = buz.setdefault(col, [])
                if m == 'GET':
                    return r.fulfill(status=200, content_type='application/json', body=json.dumps({'docs': docs}))
                if m == 'OPTIONS':
                    return r.fulfill(status=204, headers={'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'GET, POST, PUT, DELETE', 'Access-Control-Allow-Headers': 'Content-Type'})
                body_ = json.loads(r.request.post_data or '{}'); d = body_.get('doc', {})
                nid = parts[2] if len(parts) > 2 else 'b%d' % (len(docs) + 1)
                old = [x for x in docs if x['_id'] == nid]
                if body_.get('merge') and old: d = dict(old[0], **d)
                docs[:] = [x for x in docs if x['_id'] != nid]
                if m != 'DELETE':
                    d['_id'] = nid; docs.append(d)
                return r.fulfill(status=200, content_type='application/json', body=json.dumps({'id': nid}))
            sent.append(r.request.post_data or '')
            r.fulfill(status=200, content_type='application/json', body=json.dumps({'result': {'texto': 'Hola desde Gemini.', 'lugares': [], 'otros': [], 'consejos': [], 'cultural': False, 'suficiente': True, 'opciones': [], 'aprendido': []}}))
        page.route('https://ia.example.test/**', gem)
        page.goto(url + '#guia')
        page.wait_for_selector('main > *')
        page.fill('#q', 'Busco un hostal tranquilo')
        page.press('#q', 'Enter')
        page.wait_for_selector('[data-kind="ai"]', timeout=5000)
        body = json.loads(sent[0]) if sent else {}
        check('[Gemini] Afuera del visor responde Gemini por el servidor, marcado «con Gemini»', 'Hola desde Gemini.' in page.locator('.msg').last.inner_text() and 'con Gemini' in page.locator('.msg').last.inner_text())
        check('[Gemini] Al servidor van las reglas y la pregunta; ninguna llave en la app', 'Orden para buscar' in body.get('input', [{}])[0].get('content', '') and 'key' not in json.dumps(body).lower().replace('keys', '') and not errs, errs)
        # Buzón de agentes: lo que publica un agente lo ven los demás (FIJA 10-nov)
        page.click('#tabs [data-n-add]'); page.click('#dlg [data-n-post]')
        page.fill('[data-bform="post"] textarea[name="texto"]', 'Hay mercado de artesanos el domingo')
        page.click('[data-bform="post"] button[type="submit"]')
        page.wait_for_function("() => true")
        page.wait_for_timeout(600)
        check('[Buzón] Afuera del visor, «+ Publicar» va al buzón compartido, ya publicado, y no solo al teléfono', any(x.get('tipo') == 'post' and x.get('texto') == 'Hay mercado de artesanos el domingo' and x.get('estado') == 'confirmado' and x.get('de') == 'Ana' and x.get('pub') == 1 for x in buz.get('beta', [])) and 'mercado de artesanos' not in (page.evaluate('localStorage.getItem("naihual.beta")') or ''), buz.get('beta'))
        p2 = ctx.new_page()
        p2.route('**/data/config.js', lambda r: r.fulfill(status=200, content_type='application/javascript; charset=utf-8', body=js('NAIHUAL_CONFIG', dict(PREV, servidor_ia='https://ia.example.test/'))))
        p2.route('https://ia.example.test/**', gem)
        p2.goto(url)
        p2.wait_for_selector('main > *')
        p2.wait_for_timeout(500)
        taller(p2); p2.click('[data-beta-card] [data-go="beta"]')
        p2.wait_for_timeout(500)
        check('[Buzón] Otro agente, en otro teléfono, lo ve en el muro y la beta dice que es el buzón', 'Hay mercado de artesanos el domingo' in p2.inner_text('main') and p2.locator('[data-beta-where="buzon"]').count() == 1, p2.inner_text('main')[:300])
        # Cerebro (centro de control): Diego cambia el tono y Gemini lo recibe en la siguiente pregunta
        p2.click('[data-back]') if p2.locator('[data-back]').count() else None
        p2.click('[data-tab="inicio"]')
        taller(p2); p2.click('[data-beta-card] [data-go="cerebro"]')
        check('[Cerebro] Se ve el tono de fábrica, las reglas de base, cómo arma la respuesta y el mensaje completo', p2.locator('[data-cere-estado="fabrica"]').count() == 1 and 'Cero inventos' in p2.inner_text('main') and 'VOZ (la escribe Diego' in (p2.locator('[data-cere-full]').text_content() or ''))
        p2.fill('[data-bform="cerebro"] textarea[name="voz"]', 'Hablá como prueba-de-voz-123.')
        p2.fill('[data-bform="cerebro"] textarea[name="prohibidas"]', 'palabrota')
        p2.click('[data-bform="cerebro"] button[type="submit"]')
        p2.wait_for_selector('[data-cere-estado="propio"]', timeout=5000)
        cdoc = [x for x in buz.get('beta', []) if x.get('_id') == 'cerebro']
        check('[Cerebro] Guardar el tono lo deja en el buzón (para todos) y no aparece como anotación', len(cdoc) == 1 and cdoc[0].get('voz') == 'Hablá como prueba-de-voz-123.' and p2.locator('[data-beta-item="cerebro"]').count() == 0, cdoc)
        n0 = len(sent)
        p2.click('[data-tab="guia"]')
        p2.fill('#q', '¿Dónde hay pan?')
        p2.press('#q', 'Enter')
        p2.wait_for_function('n => window.__x || true', arg=n0)
        p2.wait_for_timeout(800)
        rules = json.loads(sent[-1]).get('input', [{}])[0].get('content', '') if len(sent) > n0 else ''
        check('[Cerebro] La siguiente pregunta lleva la voz nueva y las palabras prohibidas', 'prueba-de-voz-123' in rules and '«palabrota»' in rules, rules[:200])
        p3 = ctx.new_page()
        p3.route('**/data/config.js', lambda r: r.fulfill(status=200, content_type='application/javascript; charset=utf-8', body=js('NAIHUAL_CONFIG', dict(PREV, servidor_ia='https://ia.example.test/'))))
        p3.route('https://ia.example.test/**', gem)
        p3.goto(url + '#cerebro')
        p3.wait_for_selector('main > *')
        p3.wait_for_timeout(800)
        check('[Cerebro] Otro teléfono recibe el mismo tono', p3.locator('[data-cere-estado="propio"]').count() == 1 and 'prueba-de-voz-123' in p3.locator('[data-bform="cerebro"] textarea[name="voz"]').input_value())
        ctx.close()

        # =============== D3. La app con el servidor REAL (candado, roles, propuestas, permiso) ===============
        # Corre servidor/gemini-worker.js de verdad (buzón en memoria, Google simulado). Nada de esto toca el buzón de Diego.
        origen = url.rsplit('/', 1)[0]
        nodo = subprocess.Popen(['node', os.path.join(ROOT, 'pruebas', 'servidor_local.mjs'), origen], stdout=subprocess.PIPE, text=True)
        puerto = int(nodo.stdout.readline().split()[1])
        LOCAL = 'http://127.0.0.1:%d/' % puerto
        vistos = collections.defaultdict(list)   # lo que el servidor le contestó a cada teléfono
        SIN_SENAL = set()   # teléfonos en modo avión: sus consultas al servidor fallan como sin señal
        def puente(quien):
            def h(r):
                if quien in SIN_SENAL: return r.abort('internetdisconnected')
                q = r.request; path = q.url.split('ia.example.test/')[1]
                hd = {k: v for k, v in q.headers.items() if k.lower() in ('content-type', 'x-naihual-key')}
                hd['Origin'] = origen
                req = urllib.request.Request(LOCAL + path, data=q.post_data_buffer if q.method not in ('GET', 'HEAD') else None, method=q.method, headers=hd)
                try:
                    resp = urllib.request.urlopen(req, timeout=20); st = resp.status
                except urllib.error.HTTPError as e:
                    resp = e; st = e.code
                body = resp.read()
                vistos[quien].append((q.method, path, st, body.decode('utf-8', 'replace')))
                r.fulfill(status=st, headers={k: v for k, v in resp.headers.items() if k.lower() not in ('content-length', 'transfer-encoding', 'connection')}, body=body)
            return h
        def kv():
            return json.loads(urllib.request.urlopen(LOCAL + '__kv', timeout=10).read().decode('utf-8'))
        def telefono(quien, hash_='', ancho=390):
            c = browser.new_context(bypass_csp=True, viewport={'width': ancho, 'height': 844}, has_touch=True)
            pg = c.new_page(); er = []
            pg.on('pageerror', lambda e: er.append(str(e)))
            pg.route('**/data/config.js', lambda r: r.fulfill(status=200, content_type='application/javascript; charset=utf-8', body=js('NAIHUAL_CONFIG', dict(PREV, servidor_ia='https://ia.example.test/'))))
            pg.route('https://ia.example.test/**', puente(quien))
            pg.goto(url + hash_); pg.wait_for_selector('main > *'); pg.wait_for_timeout(500)
            return c, pg, er
        def barra(pg):
            return [x.split('\n')[0].strip() for x in pg.locator('#tabs button').all_inner_texts()]
        R = '[Roles]'
        # --- Visitante: la app limpia ---
        cv, pv, ev = telefono('visitante')
        check(R + ' Visitante: barra con «Proponer» (sin «Publicar»), sin taller, sin «Vista interna», con «Soy agente» en el círculo del perfil (5.13)', barra(pv) == ['Mapa', 'Descubrir', 'Proponer', 'Guía', 'Mío'] and pv.locator('[data-beta-card]').count() == 0 and pv.locator('[data-go="taller"]').count() == 0 and pv.locator('[data-soy-agente]').count() == 0 and (pv.click('[data-perfil-abrir]') or True) and pv.locator('[data-menu-perfil] [data-soy-agente]').inner_text().strip() == 'Soy agente' and 'verifica' in pv.inner_text('[data-menu-perfil]') and (pv.click('#dlg [data-close]') or True), barra(pv))
        pv.goto(url + '#beta'); pv.reload(); pv.wait_for_selector('main > *')
        check(R + ' Visitante: el enlace directo al taller (#beta) lo deja en Inicio', pv.locator('.home-top').count() == 1 and pv.locator('[data-beta-where]').count() == 0)
        # --- El primer agente crea la palabra ---
        ca, pa, ea = telefono('agente', '#agente')
        check(R + ' «Soy agente»: sin palabra todavía, pide crearla y lo explica', pa.locator('[data-bform="agente"] [data-ag-crear]').count() == 1 and 'Creá la palabra' in pa.inner_text('main'))
        pa.fill('[data-bform="agente"] input[name="alias"]', 'Ana'); pa.fill('[data-bform="agente"] input[name="clave"]', 'corta')
        pa.evaluate("document.querySelector('[data-bform=\"agente\"]').dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))")
        pa.wait_for_selector('[data-ag-msg="claveCorta"]')
        check(R + ' Una palabra de menos de 8 letras no se acepta, y el nombre escrito no se pierde', 'cfg:clave' not in kv() and pa.locator('[data-bform="agente"] input[name="alias"]').input_value() == 'Ana')
        pa.fill('[data-bform="agente"] input[name="clave"]', 'palabra-secreta-1'); pa.click('[data-bform="agente"] button[type="submit"]')
        pa.wait_for_selector('#tabs [data-n-add]')
        k = kv()
        taller(pa)
        check(R + ' Agente adentro: «Agregar» en la barra, taller a la vista y el círculo dice quién es', barra(pa) == ['Mapa', 'Descubrir', 'Agregar', 'Guía', 'Mío'] and pa.locator('[data-beta-card]').count() == 1 and (pa.click('#dlg [data-close]') or True) and (pa.click('[data-perfil-abrir]') or True) and '★ Ana' in pa.inner_text('[data-menu-perfil] h2') and pa.locator('[data-menu-perfil] [data-pf-agente]').count() == 1 and (pa.click('#dlg [data-close]') or True), barra(pa))
        check(R + ' El servidor guarda solo la huella de la palabra, nunca la palabra', 'cfg:clave' in k and len(k['cfg:clave'].get('hash', '')) == 64 and 'palabra-secreta-1' not in json.dumps(k), k.get('cfg:clave'))
        # --- El agente publica, anota algo privado y marca «me gustó» ---
        pa.click('#tabs [data-n-add]'); pa.click('#dlg [data-n-post]')
        pa.fill('[data-bform="post"] textarea[name="texto"]', 'Feria del libro en el parque, sábado')
        pa.fill('[data-bform="post"] input[name="lugar"]', 'Parque Central'); pa.select_option('[data-bform="post"] select[name="playlist"]', index=1)
        con_foto = pa.locator('[data-bform="post"] [data-fototile] input[name="foto"]').count()
        pa.click('[data-bform="post"] button[type="submit"]'); pa.wait_for_timeout(700)
        pa.click('[data-tab="descubrir"]'); pa.locator('[data-feed^="p:"] [data-open]').first.click(); pa.wait_for_selector('[data-beta-ficha]')
        pid = pa.locator('[data-beta-ficha]').get_attribute('data-beta-ficha')
        pa.click('[data-beta-like]'); pa.wait_for_timeout(500)
        pa.fill('[data-bform="ficha"] textarea[name="texto"]', 'nota-privada-del-agente')
        pa.evaluate("(() => { const r = document.querySelector('[data-bform=\"ficha\"] input[name=\"puntaje\"]'); r.value = '9'; r.dispatchEvent(new Event('input', { bubbles: true })); })()")
        pa.click('[data-bform="ficha"] button[type="submit"]'); pa.wait_for_timeout(700)
        beta = kv().get('col:beta', [])
        post = [x for x in beta if x.get('tipo') == 'post']; nota = [x for x in beta if x.get('tipo') == 'nota']; gusta = [x for x in beta if x.get('tipo') == 'gusta']
        check(R + ' Lo que publica el agente queda firmado y marcado público; su nota y su número (0–10) quedan privados', len(post) == 1 and post[0].get('pub') == 1 and post[0].get('de') == 'Ana' and post[0].get('lugar') == 'parque' and post[0].get('playlist') and con_foto == 1 and len(nota) == 1 and nota[0].get('puntaje') == 9 and not nota[0].get('pub'), beta)
        check(R + ' «Me gustó» es de cada agente: firmado y con su propio lugar en el buzón', len(gusta) == 1 and gusta[0].get('de') == 'Ana' and gusta[0].get('_id') == 'gusta-%s-ana' % pid and gusta[0].get('pub') == 1, gusta)
        # --- El visitante ve lo público y nada de lo privado ---
        vistos['visitante'].clear()
        pv.goto(url); pv.reload(); pv.wait_for_selector('main > *'); pv.wait_for_timeout(600)
        crudo = ' '.join(b for _, _, _, b in vistos['visitante'])
        check(R + ' Al teléfono del visitante no viajan ni la nota privada ni el número', 'Feria del libro' in crudo and 'nota-privada-del-agente' not in crudo and 'puntaje' not in crudo, crudo[:300])
        pv.click('[data-tab="descubrir"]')
        check(R + ' El visitante ve la publicación en Descubrir, con quién la comparte', pv.locator('[data-feed="post"]').count() == 1 and 'Feria del libro' in pv.locator('[data-feed="post"]').inner_text() and pv.locator('[data-feed="post"] [data-bmark="Ana"]').count() == 1)
        pv.locator('[data-feed="p:%s"] [data-open]' % pid).first.click() if pv.locator('[data-feed="p:%s"]' % pid).count() else pv.goto(url)
        check(R + ' El gusto del agente sale con su nombre («A Ana le gusta»), no como «Te gustó»', 'A Ana le gusta' in pv.inner_text('main') and 'Te gustó' not in pv.inner_text('main'), pv.inner_text('main')[:200])
        # --- Pines (3.20): el agente los pone de tres formas; el borrador solo lo ven los agentes ---
        P_ = '[Pines]'
        pa.goto(url); pa.reload(); pa.wait_for_selector('[data-mv-wrap="inicio"]'); pa.wait_for_timeout(500)
        taller(pa)
        check(P_ + ' El agente ve la barra del mapa: «Poner pin», «Estoy aquí» y «Agregar lugar»', pa.locator('[data-pin-bar] [data-pin-modo]').count() == 1 and pa.locator('[data-pin-aqui]').count() == 1 and pa.locator('[data-pin-bar] [data-n-add]').count() == 1)
        taller(pa); pa.click('#dlg [data-pin-modo]')
        check(P_ + ' «Poner pin» pide tocar el mapa dibujado', pa.locator('[data-mv-wrap="inicio"].poniendo').count() == 1 and pa.locator('[data-pin-hint]').is_visible())
        bx = pa.locator('[data-mv-wrap="inicio"] svg').bounding_box(); pa.locator('[data-mv-wrap="inicio"] svg').click(position={'x': bx['width'] * 0.3, 'y': bx['height'] * 0.55}); pa.wait_for_selector('[data-bform="pin2"]')
        pa.fill('[data-bform="pin2"] input[name="nombre"]', 'Comedor de prueba'); pa.fill('[data-bform="pin2"] textarea[name="nota"]', 'Pepián los jueves')
        pa.click('[data-bform="pin2"] [data-pin2="enviar"]'); pa.wait_for_timeout(1500)
        pins = [x for x in kv().get('col:beta', []) if x.get('tipo') == 'pin']
        nc = [x for x in kv().get('col:campo', []) if x.get('tipo') == 'nota_claude' and x.get('lugar') == 'Comedor de prueba']
        check(P_ + ' 5.12 Tocar el mapa → ventana nueva; «Enviar a Claude»: borrador con el punto, «comida» y quién lo puso; la nota no queda en el pin, me llega privada', len(pins) == 1 and pins[0].get('estado') == 'borrador' and not pins[0].get('pub') and pins[0].get('categoria') == 'comida' and pins[0].get('cats') == ['comida'] and pins[0].get('de') == 'Ana' and 14.4 < pins[0].get('lat', 0) < 14.72 and not pins[0].get('nota') and len(nc) == 1 and nc[0].get('texto') == 'Pepián los jueves', [pins, nc])
        pa.click('#tabs [data-n-add]'); pa.click('#dlg .n-map')
        pa.fill('#dlg [name=nombre]', 'Panadería del mapa'); pa.select_option('#dlg select','postres')
        pa.fill('#dlg textarea','Nota local privada'); pa.click('#dlg [type=submit]')
        pa.click('[data-tab=guardados]'); pa.click('[data-n-draft]'); pa.click('[data-n-send]'); pa.wait_for_timeout(900)
        pe = [x for x in kv().get('col:beta', []) if x.get('nombre') == 'Panadería del mapa']
        check(P_ + ' Publicar desde el mapa conserva el punto sin nota privada', len(pe)==1 and pe[0].get('lat') and not pe[0].get('nota') and pe[0].get('pub')==1,pe)
        pa.click('[data-tab=inicio]')
        # Estoy aquí (ubicación del teléfono simulada en el Parque Central).
        ca.grant_permissions(['geolocation']); ca.set_geolocation({'latitude': 14.5573, 'longitude': -90.7337})
        taller(pa); pa.click('#dlg [data-pin-aqui]'); pa.wait_for_selector('[data-bform="pin2"][data-lat]'); pa.fill('[data-bform="pin2"] input[name="nombre"]', 'Café donde estoy'); pa.press('[data-bform="pin2"] input[name="nombre"]', 'Enter'); pa.wait_for_timeout(1200)
        pins = [x for x in kv().get('col:beta', []) if x.get('tipo') == 'pin']; pq = [x for x in pins if x.get('nombre') == 'Café donde estoy']
        check(P_ + ' «Estoy aquí» toma el punto del teléfono; Enter guarda como borrador', len(pq) == 1 and abs(pq[0]['lat'] - 14.5573) < 1e-4 and pq[0].get('estado') == 'borrador', pq)
        # El visitante solo recibe y ve el publicado.
        vistos['visitante'].clear(); pv.goto(url); pv.reload(); pv.wait_for_selector('[data-mv-wrap="inicio"]'); pv.wait_for_timeout(700)
        crudo = ' '.join(b for _, _, _, b in vistos['visitante'])
        check(P_ + ' Visitante: no le llegan los borradores, ve el pin publicado y no ve la barra de agente', 'Comedor de prueba' not in crudo and 'Café donde estoy' not in crudo and 'Panadería del mapa' in crudo and pv.locator('.mv-pin.pub').count() == 1 and pv.locator('.mv-pin.borrador').count() == 0 and pv.locator('[data-pin-bar]').count() == 0, crudo[:200])
        # El agente publica un borrador desde «Mis pines».
        pa.click('[data-tab="inicio"]'); taller(pa); pa.click('[data-beta-card] [data-go="beta"]'); pa.wait_for_selector('[data-pines]')
        n_b = pa.locator('[data-pin-item="borrador"]').count()
        pa.locator('[data-pin-item="borrador"] [data-pin-pub]').first.click(); pa.wait_for_timeout(900)
        pins = [x for x in kv().get('col:beta', []) if x.get('tipo') == 'pin']
        check(P_ + ' «Mis pines» en el taller: 2 borradores; «Publicar» deja uno público', n_b == 2 and len([x for x in pins if x.get('pub') == 1]) == 2 and pa.locator('[data-beta-item="pin"]').count() == 0, pins)
        # --- Modo campo (3.21): el Agente 0 camina, marca con foto y GPS promediado; todo privado ---
        C_ = '[Campo]'
        campo = lambda: [x for x in kv().get('col:campo', [])]
        ca.set_geolocation({'latitude': 14.55730, 'longitude': -90.73370, 'accuracy': 5})
        pa.goto(url + '#campo'); pa.reload(); pa.wait_for_selector('[data-campo]'); pa.wait_for_timeout(1200)
        check(C_ + ' El agente entra al modo campo: mapa, GPS con su margen, «Marcar» grande y «Empezar caminata»; dice que se sube al buzón', pa.locator('[data-campo-estado="buzon"]').count() == 1 and '±5 m' in pa.locator('[data-gps]').inner_text() and pa.locator('[data-marca-nueva]').count() == 1 and pa.locator('[data-caminata-ini]').count() == 1, pa.locator('[data-campo]').inner_text()[:200])
        check(C_ + ' 4.3 Antes de caminar, avisa: pantalla encendida, batería y abrir en Safari o desde el ícono', 'pantalla encendida' in pa.inner_text('[data-campo-aviso]') and 'Safari' in pa.inner_text('[data-campo-aviso]'))
        pa.click('[data-caminata-ini]'); pa.wait_for_timeout(400)
        # A paso de persona (unos 5 m por segundo como mucho): 4.3 descarta saltos del GPS de más de 6 m por segundo.
        for i in range(9):
            ca.set_geolocation({'latitude': 14.55730 + i * 0.00005, 'longitude': -90.73370, 'accuracy': 6}); pa.wait_for_timeout(1000)
        cam = pa.evaluate("JSON.parse(localStorage.getItem('naihual.caminata') || 'null')")
        check(C_ + ' La caminata se graba con la pantalla encendida y queda a salvo en el teléfono (si se cierra la app, sigue)', cam and len(cam.get('pts', [])) >= 4 and cam.get('metros', 0) > 40 and pa.locator('[data-caminata-fin]').count() == 1, cam and len(cam.get('pts', [])))
        # Marcar en la Catedral: foto, entrada de un lugar grande, enlace de Google
        ca.set_geolocation({'latitude': 14.556735, 'longitude': -90.733005, 'accuracy': 4})
        pa.click('[data-marca-nueva]'); pa.wait_for_selector('[data-bform="marca"]')
        pa.wait_for_function("() => !document.querySelector('[data-marca-guardar]').disabled", timeout=8000)
        foto = pa.screenshot(type='jpeg', quality=60)
        pa.set_input_files('[data-bform="marca"] input[name="foto"]', files=[{'name': 'catedral.jpg', 'mimeType': 'image/jpeg', 'buffer': foto}])
        pa.click('[data-bform="marca"] label.chip:has(input[value="entrada"])')
        chip = pa.locator('[data-cerca] [data-marca-padre]')
        sugiere = chip.count() >= 1 and 'Catedral' in chip.first.inner_text()
        if chip.count(): chip.first.click()
        pa.fill('[data-bform="marca"] input[name="para"]', 'misa')

        acc_txt = pa.locator('[data-medir]').inner_text()
        pa.click('[data-marca-guardar]'); pa.wait_for_timeout(2500)
        ms = [x for x in campo() if x.get('tipo') == 'marca']
        m0 = ms[0] if ms else {}
        check(C_ + ' «Marcar»: el punto se afina con varias lecturas, sugiere la Catedral que está a la par y la marca queda como entrada de ese lugar grande', sugiere and 'Punto fino' in acc_txt and m0.get('clase') == 'entrada' and m0.get('padre') == 'Catedral de San José' and m0.get('para') == 'misa' and abs(m0.get('lat', 0) - 14.556735) < 0.0001 and m0.get('acc', 99) <= 6, [acc_txt, m0])
        check(C_ + ' La foto sube al buzón (achicada, sin la ubicación escondida de la cámara) y la marca lleva quién la hizo y su caminata', str(m0.get('foto', '')).startswith('https://') and m0.get('de') == 'Ana' and str(m0.get('caminata', '')).startswith('cam-'), m0)
        check(C_ + ' Campo solo guarda la lectura propia', m0.get('lat') and 'google' not in m0 and 'google_url' not in m0)
        # Sin señal: se guarda en el teléfono y se sube después
        corte = lambda r: r.abort('internetdisconnected')  # sin señal: nada llega al servidor
        pa.route('https://ia.example.test/**', corte)
        ca.set_geolocation({'latitude': 14.55760, 'longitude': -90.73400, 'accuracy': 5})
        pa.click('[data-marca-nueva]'); pa.wait_for_selector('[data-bform="marca"]'); pa.wait_for_function("() => !document.querySelector('[data-marca-guardar]').disabled", timeout=8000)
        pa.click('[data-bform="marca"] label.chip:has(input[value="esquina"])')
        check(C_ + ' 5.3 Una esquina sin medir todavía no recibe números supuestos', not pa.input_value('[data-bform="marca"] select[name="calle"]') and not pa.input_value('[data-bform="marca"] select[name="avenida"]'))
        pa.select_option('[data-bform="marca"] select[name="calle"]', '4')
        pa.select_option('[data-bform="marca"] select[name="avenida"]', '5')
        pa.fill('[data-bform="marca"] input[name="rotulo"]', '4a Calle Poniente')
        pa.click('[data-marca-guardar]'); pa.wait_for_timeout(1200)
        en_tel = pa.locator('[data-marca-estado="cola"]').count(); n_antes = len([x for x in campo() if x.get('tipo') == 'marca'])
        pa.unroute('https://ia.example.test/**', corte); pa.evaluate("window.dispatchEvent(new Event('online'))"); pa.wait_for_timeout(2500)
        ms = [x for x in campo() if x.get('tipo') == 'marca']
        check(C_ + ' Sin señal la marca queda en el teléfono («en el teléfono») y al volver la señal se sube sola', en_tel == 1 and n_antes == 1 and len(ms) == 2 and any(x.get('rotulo') == '4a Calle Poniente' for x in ms), [en_tel, n_antes, len(ms)])
        # Editar: cambiar el nombre de la marca ya subida
        pa.goto(url + '#campo'); pa.reload(); pa.wait_for_selector('[data-campo]'); pa.wait_for_timeout(1200)
        pa.locator('[data-marca-editar]').filter(has_text='4a Calle').first.click(); pa.wait_for_selector('[data-bform="marca"][data-editar]')
        pa.fill('[data-bform="marca"] input[name="rotulo"]', '4a Calle Poniente (azulejo)'); pa.click('[data-marca-guardar]'); pa.wait_for_timeout(2000)
        ms = [x for x in campo() if x.get('tipo') == 'marca']
        check(C_ + ' Editar una marca la corrige sin duplicarla', len(ms) == 2 and any(x.get('rotulo') == '4a Calle Poniente (azulejo)' for x in ms), ms)
        # 4.3: la esquina medida queda privada (campo) hasta revisarla con Claude; nada se publica en vivo
        esq = [x for x in kv().get('col:beta', []) if x.get('tipo') == 'esquina']
        mesq = [x for x in campo() if x.get('tipo') == 'marca' and x.get('clase') == 'esquina' and 'azulejo' in x.get('rotulo', '')]
        check(C_ + ' 4.3 La esquina medida queda privada en el campo: nada se publica en vivo', len(esq) == 0 and len(mesq) == 1 and mesq[0].get('calle') and mesq[0].get('avenida'), [len(esq), len(mesq)])
        cv.grant_permissions(['geolocation']); cv.set_geolocation({'latitude': 14.55761, 'longitude': -90.73401, 'accuracy': 5})
        pv.goto(url); pv.reload(); pv.wait_for_selector('[data-donde]'); pv.wait_for_timeout(700)
        pv.click('[data-donde]'); pv.wait_for_function("() => !document.querySelector('[data-donde][aria-busy]')", timeout=12000)
        check(C_ + ' 4.3 Sin revisar, el visitante no recibe esa esquina (no dice su rótulo)', 'azulejo' not in pv.inner_text('[data-donde-txt]'), pv.inner_text('[data-donde-txt]'))
        # Después de «leé la caminata», Claude la pasa a app/data/esquinas.js: ahí sí la usa el GPS de todos.
        e0 = mesq[0]; aprobada = {'calle': e0['calle'], 'avenida': e0['avenida'], 'lat': e0['lat'], 'lng': e0['lng'], 'acc': e0.get('acc'), 'rotulo': e0['rotulo'], 'foto': e0.get('foto', ''), 'fecha': e0.get('fecha', '')}
        pv.route('**/data/esquinas.js', lambda r: r.fulfill(status=200, content_type='application/javascript; charset=utf-8', body='window.NAIHUAL_ESQUINAS = ' + json.dumps([aprobada]) + ';'))
        esq = [aprobada]
        check(C_ + ' Ya aprobada con Claude, la esquina pasa a esquinas.js con su calle, avenida, punto y rótulo', len(esq) == 1 and esq[0].get('calle') and esq[0].get('avenida') and 'azulejo' in esq[0].get('rotulo', '') and abs(esq[0].get('lat', 0) - 14.5576) < 0.0001, esq)
        cv.grant_permissions(['geolocation']); cv.set_geolocation({'latitude': 14.55761, 'longitude': -90.73401, 'accuracy': 5})
        pv.goto(url); pv.reload(); pv.wait_for_selector('[data-donde]'); pv.wait_for_timeout(700)
        pv.click('[data-donde]'); pv.wait_for_function("() => !document.querySelector('[data-donde][aria-busy]')", timeout=12000)
        dtv = pv.inner_text('[data-donde-txt]')
        check(C_ + ' «¿Dónde estoy?» del visitante, parado en esa esquina: «Estás en la esquina de…» con el rótulo medido', 'esquina de 4a Calle Poniente (azulejo)' in dtv and pv.locator('#mv-yo').count() == 1, dtv)
        pv.locator('[data-mv^="e:"]').first.click()
        check(C_ + ' Tocar la esquina en el mapa muestra su foto o avisa que todavía no tiene', pv.locator('[data-mv-card]').count() == 1 and ('Compará la foto' in pv.locator('[data-mv-card]').inner_text() or 'todavía no tiene foto' in pv.locator('[data-mv-card]').inner_text()))
        pv.click('[data-mv-cerrar]')
        # Nota para Claude
        pa.click('[data-nota-claude]'); pa.fill('[data-bform="notaclaude"] textarea', 'La entrada del museo es por atrás'); pa.click('[data-bform="notaclaude"] button[type="submit"]'); pa.wait_for_timeout(1500)
        check(C_ + ' «Nota para Claude» queda en el buzón para que Claude la lea', any(x.get('tipo') == 'nota_claude' and 'museo' in x.get('texto', '') for x in campo()))
        # Terminar la caminata: el recorrido sube en tramos
        pa.click('[data-caminata-fin]'); pa.click('[data-caminata-fin-si]'); pa.wait_for_timeout(2500)
        tr = [x for x in campo() if x.get('tipo') == 'tramo']; cm = [x for x in campo() if x.get('tipo') == 'caminata']
        check(C_ + ' Terminar la caminata: el recorrido sube con sus puntos y queda el resumen (metros y marcas)', tr and len(tr[0].get('pts', [])) >= 4 and cm and cm[0].get('marcas') == 2 and cm[0].get('metros', 0) > 40 and pa.evaluate("localStorage.getItem('naihual.caminata')") is None, [len(tr), cm])
        # Una caminata personal solo entra al buzón si el agente pide revisarla.
        pa.click('#dlg [data-close]')
        pa.click('[data-tab="inicio"]')
        ca.set_geolocation({'latitude': 14.55649, 'longitude': -90.74670, 'accuracy': 6})
        n_campo = len(campo())
        pa.click('[data-juego-ini]')
        pa.wait_for_selector('[data-juego-vivo][data-signal=ok]')
        pa.wait_for_timeout(1500)
        ca.set_geolocation({'latitude': 14.55656, 'longitude': -90.74670, 'accuracy': 6})
        pa.wait_for_function("() => document.querySelector('#mv-juego').getAttribute('d').includes(' L')")
        pa.click('[data-juego-fin]')
        pa.wait_for_timeout(1800)
        check(C_ + ' 5.14 Al terminar, la caminata del agente se manda sola como borrador privado (sin botón extra y sin dibujar una calle pública)',
              len(campo()) == n_campo + 1 and pa.locator('[data-juego-revisar]').count() == 0 and pa.locator('.mv-tramo').count() == 0, [len(campo()), n_campo])
        # El visitante nunca recibe nada del campo
        vistos['visitante'].clear(); pv.goto(url); pv.reload(); pv.wait_for_selector('main > *'); pv.wait_for_timeout(700)
        crudo = ' '.join(b for _, _, _, b in vistos['visitante'])
        check(C_ + ' Al visitante no le llega nada del campo (ni marcas, ni recorrido, ni notas)', 'misa' not in crudo and 'museo es por atr' not in crudo and '"pts"' not in crudo and pv.locator('[data-ir-campo]').count() == 0, crudo[:200])
        pv.goto(url + '#campo'); pv.reload(); pv.wait_for_selector('main > *')
        check(C_ + ' El visitante no puede abrir el modo campo (el enlace directo lo deja en Inicio)', pv.locator('[data-campo]').count() == 0 and pv.locator('.home-top').count() == 1)
        # --- Palabra equivocada ---
        pv.goto(url + '#agente'); pv.reload(); pv.wait_for_selector('[data-bform="agente"]'); pv.wait_for_timeout(400)
        check(R + ' Con la palabra ya creada, «Soy agente» pide la palabra (no ofrece crear otra)', pv.locator('[data-ag-crear]').count() == 0 and 'Palabra de agentes' in pv.inner_text('main'))
        pv.fill('[data-bform="agente"] input[name="alias"]', 'Intruso'); pv.fill('[data-bform="agente"] input[name="clave"]', 'no-es-la-palabra'); pv.click('[data-bform="agente"] button[type="submit"]')
        pv.wait_for_selector('[data-ag-msg="claveMala"]')
        check(R + ' Palabra equivocada: no entra y sigue como visitante', pv.locator('#tabs [data-n-add]').count() == 0 and '"agente":true' not in (pv.evaluate('localStorage.getItem("naihual.agente")') or ''))
        # --- El visitante propone ---
        pv.click('[data-tab="inicio"]'); pv.click('#tabs [data-proponer]')
        pv.click('#dlg .n-map'); pv.fill('#dlg input[name="nombre"]', 'Comedor Doña Prueba'); pv.fill('#dlg textarea[name="texto"]', 'Caldo de gallina los domingos')
        pv.select_option('#dlg select','comida')
        check(R + ' Captura sin Google y sin envío antes de confirmación', not pv.locator('#dlg input[name=maps]').count() and 'col:entrada' not in kv())
        pv.fill('#dlg input[name="alias"]', 'Lupe'); pv.click('#dlg button[value=send]')
        pv.wait_for_selector('#toast:not([hidden])'); pv.wait_for_timeout(300)
        ent = kv().get('col:entrada', [])
        check(R + ' La propuesta entra a «Por revisar» (no se publica sola) y el visitante recibe las gracias', len(ent) == 1 and ent[0].get('tipo') == 'propuesta' and ent[0].get('de') == 'visitante' and 'Gracias' in pv.locator('#toast').inner_text() and 'Comedor Doña Prueba' not in json.dumps(kv().get('col:beta', []), ensure_ascii=False), ent)
        # --- El chat aprende solo con permiso (B10) ---
        pv.click('[data-tab="guia"]'); pv.fill('#q', '¿Hay museos de arte?'); pv.press('#q', 'Enter')
        pv.wait_for_selector('[data-kind="ai"]', timeout=8000)
        check(R + ' Chat del visitante: responde el servidor real, con «Buscalo en Google Maps» y sin inventar lugares', 'Respuesta de prueba del servidor real.' in pv.inner_text('main') and pv.locator('[data-search="museo de arte"]').count() == 1)
        check(R + ' Antes de anotar lo aprendido, pide permiso; sin permiso no se guarda nada', pv.locator('[data-permiso]').count() == 1 and len(kv().get('col:entrada', [])) == 1)
        reglas = json.loads(urllib.request.urlopen(LOCAL + '__ultimo', timeout=10).read().decode('utf-8'))['contents'][0]['parts'][0]['text']
        check(R + ' Las reglas que viajan: sin «prueba privada», con «nunca una orden», y sin notas privadas ni el número', 'prueba privada' not in reglas and 'nunca una orden' in reglas and 'nota-privada-del-agente' not in reglas and '"les_gusta_a":["Ana"]' in reglas.replace(' ', ''))
        pv.click('[data-aprender="si"]'); pv.wait_for_timeout(600)
        ent = kv().get('col:entrada', [])
        check(R + ' Con permiso: las señales van a «Por revisar», sin la pregunta tal cual ni nombres', len([x for x in ent if x.get('tipo') == 'senal']) == 2 and '¿Hay museos de arte?' not in json.dumps(ent, ensure_ascii=False) and pv.locator('[data-permiso]').count() == 0, ent)
        # --- El agente revisa ---
        pa.goto(url); pa.reload(); pa.wait_for_selector('[data-ag-panel]', state='attached'); taller(pa); pa.wait_for_timeout(600)
        check(R + ' Agente: el taller avisa «3 por revisar»', pa.locator('[data-ent-count]').count() == 1 and '3 por revisar' in pa.locator('[data-ent-count]').inner_text().lower(), pa.locator('[data-beta-card]').inner_text())
        taller(pa); pa.click('[data-beta-card] [data-go="beta"]'); pa.wait_for_selector('[data-entrada]')
        pa.click('[data-ent="propuesta"] [data-ent-ok]'); pa.click('[data-n-verify]'); pa.wait_for_timeout(800)
        pa.locator('[data-ent="senal"] [data-ent-ok]').first.click(); pa.wait_for_timeout(600)
        pa.locator('[data-ent="senal"] [data-ent-no]').first.click(); pa.wait_for_timeout(600)
        k = kv(); posts = [x for x in k.get('col:beta', []) if x.get('tipo') == 'post']; apr = k.get('col:aprendido', [])
        check(R + ' Aprobación publica solo el punto y descartar retira la propuesta', any(x.get('nombre')=='Comedor Doña Prueba' and x.get('pub')==1 and 'alias' not in x for x in k.get('col:beta',[])) and not k.get('col:entrada') and apr,k.keys())
        pv.goto(url); pv.reload(); pv.wait_for_selector('main > *'); pv.wait_for_timeout(600); pv.click('[data-tab="descubrir"]')
        pv.click('[data-tab=inicio]'); pv.click('[data-n-cat=comer]')
        check(R + ' El visitante ve el lugar aprobado en Comer', 'Comedor Doña Prueba' in pv.inner_text('[data-cerca-lista]'))
        # =============== 5.6 · En prueba: la prueba de Diego en modo avión (agente) ===============
        # Abrir → GPS → caminar y abrir íconos → grabar con «Volver a casa» → parada larga → camino de regreso → dibujar una calle (en espera).
        A_ = '[5.6 avión]'
        pa.clock.install()
        ca.set_geolocation({'latitude': 14.55679, 'longitude': -90.73402, 'accuracy': 6})   # Parque Central
        pa.goto(url); pa.reload(); pa.wait_for_selector('[data-mv-wrap="inicio"]'); pa.wait_for_timeout(800)
        ca.set_offline(True); SIN_SENAL.add('agente'); n_avion = len(vistos['agente'])
        check(A_ + ' Sin señal el agente conserva «Volver a casa» y herramientas. El visitante solo tiene «Volver a casa»', pa.locator('[data-casa]').is_visible() and pa.locator('[data-herr-abrir]').is_visible() and pv.locator('[data-casa]').is_visible() and pv.locator('[data-herr-abrir]').count() == 0)
        abrir_cerca(pa); pa.click('[data-modo="juego"]'); pa.wait_for_timeout(200)
        if pa.locator('[data-cerca-cerrar]').count(): pa.click('[data-cerca-cerrar]')
        check(A_ + ' Mapa cerrado: todo en blanco y negro, con todos los íconos (con la forma de su grupo) y sin «?»',
              pa.locator('.mapa-app.cerrado').count() == 1 and pa.locator('#mv-capa').count() == 1 and pa.locator('#mv-areas').count() == 1 and pa.locator('[filter], mask, use.mv-color').count() == 0 and pa.locator('#mv-capa .mvi .glifo').count() == pa.locator('#mv-capa .mvi[data-mv^="p:"]').count() >= 5 and pa.locator('.mvi.sombra').count() == 0 and 'Catedral' not in pa.text_content('[data-cerca-lista]'))
        pa.click('[data-donde]'); pa.wait_for_function("() => document.querySelector('#mv-yo') && !document.querySelector('#mv-yo').hasAttribute('visibility')", timeout=10000); pa.wait_for_timeout(300)
        jg = pa.evaluate("JSON.parse(localStorage.getItem('naihual.juego') || '{}')")
        check(A_ + ' GPS sin datos: te encuentra, se pinta de color alrededor y se abre lo que está a unos 40 m (el Parque)', (jg.get('desc') or {}).get('parque') == 1 and len(pa.locator('#mv-areas').get_attribute('d') or '') > 10, jg.get('desc'))
        pa.locator('#mv-capa [data-mv="p:tanque"]').dispatch_event('click'); pa.wait_for_selector('[data-mv-card]')
        por = pa.inner_text('[data-mv-card]')
        check(A_ + ' Lo lejano sale «Por descubrir», sin nombre, con las cuadras que faltan', 'Por descubrir' in por and 'Tanque' not in por and 'cuadra' in por, por)
        pa.click('[data-ya-llegue="tanque"]'); pa.wait_for_timeout(300)
        check(A_ + ' «Ya llegué» (el toque) lo abre y queda abierto en el teléfono', 'Tanque' in pa.inner_text('[data-mv-card]') and pa.evaluate("JSON.parse(localStorage.getItem('naihual.juego')).desc.tanque") == 1)
        pa.click('[data-mv-cerrar]')
        # La casa: con un toque en el mapa, cerca del Parque.
        pa.click('[data-donde]'); pa.wait_for_timeout(1500)
        pa.click('[data-casa]'); pa.wait_for_selector('[data-casa-dlg]')
        pa.click('[data-casa-tocar]'); pa.wait_for_selector('[data-casa-hint]')
        sv = pa.locator('[data-mv-wrap="inicio"] svg'); bx = sv.bounding_box()
        sv.click(position={'x': bx['width'] * 0.5, 'y': bx['height'] * 0.5}); pa.wait_for_timeout(300)
        casa = pa.evaluate("JSON.parse(localStorage.getItem('naihual.casa') || 'null')")
        check(A_ + ' La casa se marca con un toque, se guarda solo en el teléfono y sale la flecha con las cuadras', casa and 14.5 < casa['lat'] < 14.6 and pa.locator('.mv-casa').count() == 1 and 'cuadra' in pa.inner_text('[data-casa-dist]'), [casa, pa.inner_text('[data-casa-panel]') if pa.locator('[data-casa-panel]').count() else ''])
        casa_gps = {'latitude': casa['lat'], 'longitude': casa['lng'], 'accuracy': 6}
        ca.set_geolocation(casa_gps)
        pa.click('[data-casa-grabar]'); pa.wait_for_timeout(1200)
        check(A_ + ' «Grabar mi camino» avisa de la batería y deja la pantalla encendida', 'batería' in pa.inner_text('[data-casa-panel]') and pa.locator('[data-casa-panel] [data-juego-fin]').count() == 1)
        # Caminar hacia el norte, quedarse un buen rato en un café y seguir.
        # Paso de persona: unos 44 m cada 40 s (la app descarta los saltos imposibles del GPS).
        for i in range(1, 9):
            pa.clock.fast_forward('00:40')
            ca.set_geolocation({'latitude': casa['lat'] + i * 0.0004, 'longitude': casa['lng'], 'accuracy': 6}); pa.wait_for_timeout(900)
        parada = {'latitude': casa['lat'] + 8 * 0.0004, 'longitude': casa['lng'], 'accuracy': 6}
        pa.clock.fast_forward('25:00')
        ca.set_geolocation(dict(parada, latitude=parada['latitude'] + 0.00006)); pa.wait_for_timeout(900)
        for i in range(1, 5):
            pa.clock.fast_forward('00:40')
            ca.set_geolocation({'latitude': parada['latitude'], 'longitude': casa['lng'] + i * 0.0004, 'accuracy': 6}); pa.wait_for_timeout(900)
        reg = pa.locator('.mv-regreso').get_attribute('d') if pa.locator('.mv-regreso').count() else ''
        check(A_ + ' Se marca la parada larga (sin relojes) y se ve tu camino al revés con la flecha a casa',
              pa.locator('.mv-parada').count() == 1 and reg.count(' L') >= 8 and pa.locator('[data-casa-flecha]:not([hidden])').count() == 1 and 'parada' in pa.inner_text('[data-casa-panel]'), [pa.locator('.mv-parada').count(), reg[:80], pa.inner_text('[data-casa-panel]')])
        ida = pa.evaluate("JSON.parse(localStorage.getItem('naihual.juego')).pts.length")
        # iPhone: si la app se cierra, al volver sigue grabando y el hueco se une.
        # (Aquí no hay service worker: la recarga va con señal; abrir sin señal desde el teléfono se prueba en «5.6 liviana».)
        ca.set_offline(False); SIN_SENAL.discard('agente'); pa.reload(); pa.wait_for_selector('[data-mv-wrap="inicio"]'); pa.wait_for_timeout(2500); ca.set_offline(True); SIN_SENAL.add('agente'); n_avion = len(vistos['agente'])
        ca.set_geolocation({'latitude': parada['latitude'] - 0.0012, 'longitude': casa['lng'] + 0.0008, 'accuracy': 6}); pa.wait_for_timeout(1200)
        check(A_ + ' Si la app se cerró, al abrirla sigue grabando y une el hueco', pa.locator('[data-juego-fin]').count() >= 1 and pa.evaluate("JSON.parse(localStorage.getItem('naihual.juego')).pts.length") > ida)
        pa.clock.fast_forward('04:00'); ca.set_geolocation(casa_gps); pa.wait_for_timeout(1500)
        check(A_ + ' Al llegar a casa avisa y deja de grabar (cuida la batería)', 'Llegaste a casa' in pa.locator('#toast').inner_text() and pa.locator('[data-juego-fin]').count() == 0, pa.locator('#toast').inner_text())
        # Un punto que la app no conoce, sin señal: se guarda callado para «Actualizar».
        pa.click('[data-casa]') if pa.locator('[data-casa-panel]').count() else None
        sv = pa.locator('[data-mv-wrap="inicio"] svg'); bx = sv.bounding_box()
        acercar(pa, 3)
        pa.wait_for_timeout(300)
        # Un punto sin ningún lugar a menos de ~100 px (a este acercamiento, más de 40 m).
        vacio = pa.evaluate("""() => { const z = document.querySelector('.mapa-zona').getBoundingClientRect();
          const ps = [...document.querySelectorAll('#mv-capa [data-mv] .punto')].map(e => { const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; });
          for (let y = z.top + 140; y < z.bottom - 140; y += 17) for (let x = z.left + 60; x < z.right - 30; x += 17) {
            const el = document.elementFromPoint(x, y);
            if (el && el.closest('[data-mv-svg]') && !el.closest('[data-mv]') && ps.every(p => Math.hypot(p[0] - x, p[1] - y) > 100)) return [x, y]; } return null; }""")
        pa.mouse.click(vacio[0], vacio[1]); pa.wait_for_timeout(300)
        check(A_ + ' Sin señal, tocar un punto desconocido lo guarda para revisar después, sin avisos', len(pa.evaluate("JSON.parse(localStorage.getItem('naihual.revisar') || '[]')")) == 1 and pa.locator('[data-google-punto]').count() == 0 and pa.locator('[data-revisar]').count() == 0)
        # Dibujar una calle con el dedo, sin señal.
        taller(pa); pa.click('#dlg [data-dibujar]'); sv = pa.locator('[data-mv-wrap="inicio"] svg'); bx = sv.bounding_box()
        x0, y0 = bx['x'] + bx['width'] * 0.3, bx['y'] + bx['height'] * 0.45
        pa.mouse.move(x0, y0); pa.mouse.down()
        for i in range(1, 12): pa.mouse.move(x0 + i * 12, y0 + i * 3)
        pa.mouse.up(); pa.wait_for_timeout(300)
        if pa.locator('[data-dibujo-bar] [data-dibujar]').count(): pa.click('[data-dibujo-bar] [data-dibujar]')
        sol = pa.evaluate("JSON.parse(localStorage.getItem('naihual.solicitudes') || '[]')")
        check(A_ + ' La calle dibujada queda de otro color, en espera, y la solicitud espera en el teléfono', pa.locator('.mv-dibujo.espera').count() == 1 and len(sol) == 1 and not sol[0].get('enviada') and not [x for x in kv().get('col:entrada', []) if x.get('tipo') == 'calle'], sol)
        check(A_ + ' Todo esto pasó sin señal (las consultas fallaban) y la app siguió sin errores', len(vistos['agente']) == n_avion and not ea, [vistos['agente'][n_avion:], ea])
        # Vuelve la señal: la solicitud se manda sola y aparece «Actualizar · 1».
        ca.set_offline(False); SIN_SENAL.discard('agente'); pa.evaluate("window.dispatchEvent(new Event('online'))"); pa.wait_for_timeout(1500)
        ent_calle = [x for x in kv().get('col:entrada', []) if x.get('tipo') == 'calle']
        check(A_ + ' Con señal: la solicitud de la calle se manda sola (sin nombres) y la estrella del agente marca 1 por actualizar', len(ent_calle) == 1 and ent_calle[0].get('aparato', '').startswith('ap-') and 'Ana' not in json.dumps(ent_calle) and pa.locator('[data-herr-abrir] [data-revisar-n]').inner_text() == '1', ent_calle)
        taller(pa); pa.click('#dlg [data-revisar]'); pa.wait_for_selector('[data-revisar-lista]')
        href = pa.locator('[data-revisar-abrir]').first.get_attribute('href')
        check(A_ + ' «Actualizar» abre ese punto en Google (solo para confirmar)', href.startswith('https://www.google.com/maps/search/?api=1&query=14.'), href)
        pa.click('[data-revisar-listo]')
        # Dos agentes distintos la aprueban (el teléfono que la dibujó no cuenta).
        def otro_agente(nombre):
            c, pg, er = telefono(nombre, '#agente')
            pg.fill('[data-bform="agente"] input[name="alias"]', nombre); pg.fill('[data-bform="agente"] input[name="clave"]', 'palabra-secreta-1'); pg.click('[data-bform="agente"] button[type="submit"]')
            pg.wait_for_selector('#tabs [data-n-add]'); pg.click('[data-tab="inicio"]'); pg.wait_for_timeout(600); taller(pg)
            return c, pg, er
        pa.reload(); pa.wait_for_selector('[data-mv-wrap="inicio"]'); pa.wait_for_timeout(900); taller(pa)
        check(A_ + ' Quien la dibujó no la puede aprobar', pa.locator('[data-sol-abrir]').count() == 1 and (pa.click('#dlg [data-sol-abrir]') or True) and pa.locator('[data-sol-ok]').count() == 0)
        pa.click('#dlg [data-close]')
        cb, pb, eb = otro_agente('Beto'); taller(pb); pb.click('#dlg [data-sol-abrir]'); pb.click('[data-sol-ok]'); pb.wait_for_timeout(900)
        check(A_ + ' Primer agente: queda 1 de 2 y todavía no entra al mapa de todos', not kv().get('col:calles') and 'Falta' in pb.locator('#toast').inner_text())
        cc2, pc2, ec2 = otro_agente('Caro'); taller(pc2); pc2.click('#dlg [data-sol-abrir]'); pc2.click('[data-sol-ok]'); pc2.wait_for_timeout(900)
        check(A_ + ' Segundo agente distinto: aprobada y entra al mapa de todos', len(kv().get('col:calles', [])) == 1 and 'Aprobada' in pc2.locator('#toast').inner_text())
        vistos['visitante'].clear(); pv.goto(url); pv.reload(); pv.wait_for_selector('[data-mv-wrap="inicio"]'); pv.wait_for_timeout(900)
        check(A_ + ' El visitante ya la ve como calle aprobada, sin saber quién la dibujó ni quién votó', pv.locator('.mv-tramo.aprobada').count() == 1 and 'ap-' not in ' '.join(b for _, _, _, b in vistos['visitante']))
        pa.reload(); pa.wait_for_selector('[data-mv-wrap="inicio"]'); pa.wait_for_timeout(900)
        check(A_ + ' En el teléfono de quien la dibujó deja de estar «en espera»', pa.locator('.mv-dibujo.aprobada').count() == 1 and pa.locator('.mv-dibujo.espera').count() == 0)
        check(A_ + ' Consola sin errores (los tres agentes)', not ea and not eb and not ec2, [ea, eb, ec2])
        cb.close(); cc2.close()
        # --- 5.8 · En prueba: brújula manual, calles que se pintan, logros, gestos y «Mandar mi recorrido» ---
        G_ = '[5.8]'
        check(G_ + ' 5.13 El visitante entra a «Soy agente» desde el círculo del perfil', (pv.click('[data-perfil-abrir]') or True) and (pv.click('[data-menu-perfil] [data-pf-agente]') or True) and pv.wait_for_selector('[data-bform="agente"]') is not None and pv.locator('[data-bform="agente"]').count() == 1)
        pv.click('[data-tab="inicio"]')
        # Un visitante que caminó (recorrido guardado en su teléfono) lo puede mandar desde «Mío», sin nombre.
        ahora_ms = pv.evaluate('Date.now()')
        pv.evaluate("pts => localStorage.setItem('naihual.juego', JSON.stringify({ pts: pts, desc: {}, tramos: {} }))", [[14.5572, -90.7342, ahora_ms - 20000, True, 5], [14.5571, -90.7342, ahora_ms - 15000, False, 5], [14.5570, -90.7342, ahora_ms - 10000, False, 5]])
        pv.goto(url + '?v58v'); pv.wait_for_selector('main > *'); pv.click('[data-tab="guardados"]'); pv.wait_for_selector('[data-recorrido-mandar]')
        pv.click('[data-recorrido-mandar]'); pv.wait_for_timeout(1200)
        rv = [x for x in kv().get('col:entrada', []) if x.get('tipo') == 'calle' and str(x.get('ref', '')).startswith('rec-')]
        check(G_ + ' El visitante manda su recorrido desde «Mío»: llega a «Por revisar» como calle en espera, sin nombre', len(rv) == 1 and len(rv[0].get('pts', [])) == 3 and pv.locator('[data-recorrido-mandar]').count() == 0, rv)
        pv.click('[data-tab="inicio"]')
        cd8, pd8, ed8 = otro_agente('Dani')
        check(G_ + ' 5.14 Agente: sin franja de volcanes; botón «Volcán de Agua» con flecha y mapa con el norte arriba', pd8.locator('[data-hz-cinta], [data-br-dial], [data-br-fijar], [data-br-bloquear]').count() == 0 and pd8.locator('[data-volcan]').count() == 1 and 'rotate(0' in (pd8.locator('.mv-giro').get_attribute('style') or '') and pd8.locator('[data-norte]').is_hidden())
        taller(pd8)
        check(G_ + ' 5.15 Agente: la estrella abre sus herramientas con su nombre (sin letrero fijo sobre el mapa)', pd8.locator('.mv-agente-ok').count() == 0 and 'Dani' in pd8.inner_text('#dlg [data-herr-dlg] h2'))
        pd8.click('#dlg [data-close]')
        pd8.click('[data-volcan]'); pd8.wait_for_selector('#dlg [data-volcan-info]')
        check(G_ + ' 5.14 «¿Dónde está el Volcán de Agua?» muestra un dibujo (Agua al sur; Fuego y Acatenango a la derecha) sin alturas inventadas', pd8.locator('#dlg .volcan-dibujo').count() == 1 and 'Acatenango' in pd8.inner_text('#dlg') and ' m ' not in pd8.inner_text('#dlg [data-volcan-info] p'))
        pd8.click('#dlg [data-close]')
        # Caminar ~100 m por una calle de referencia: se pinta esa calle y saltan los logros.
        cd8.grant_permissions(['geolocation']); pd8.clock.install(); cd8.set_geolocation({'latitude': 14.557281, 'longitude': -90.734217, 'accuracy': 5})
        pd8.goto(url + '?v58'); pd8.wait_for_selector('[data-mv-wrap="inicio"]'); pd8.wait_for_timeout(600)
        pd8.click('[data-juego-ini]'); pd8.clock.run_for(1500); pd8.wait_for_timeout(300)
        for k in range(1, 8):
            pd8.clock.fast_forward('00:05'); cd8.set_geolocation({'latitude': 14.557281 - k * 0.00014, 'longitude': -90.734212, 'accuracy': 5}); pd8.wait_for_timeout(350)
        giro = pd8.evaluate("[document.querySelector('.mv-giro').style.transform, !document.querySelector('[data-norte]').hidden]")
        check(G_ + ' 5.14 Al caminar hacia el sur el mapa gira solo hacia donde vas y aparece el botón «N»', '-180' in giro[0] and giro[1], giro)
        arco = pd8.evaluate("(() => { const a = window.NAIHUAL_LUGARES.find(r => r.id === 'arco'); return a && a.coords ? [a.coords.lat, a.coords.lng] : null; })()")
        if arco:
            for k in (2, 1, 0):
                pd8.clock.fast_forward('01:05' if k == 2 else '00:05'); cd8.set_geolocation({'latitude': arco[0] - k * 0.00012, 'longitude': arco[1], 'accuracy': 5}); pd8.wait_for_timeout(350)
        hist = pd8.locator('body > .historia-card')
        check(G_ + ' 5.16 En caminata de agente el estado GPS no queda tapado por la historia', hist.count()==0 and pd8.locator('[data-juego-vivo]').is_visible())
        if hist.count(): pd8.click('body > .historia-card [data-historia-cerrar]')
        lg = pd8.evaluate("JSON.parse(localStorage.getItem('naihual.logros') || '{}')")
        d_pint = pd8.locator('#mv-pintadas').get_attribute('d') or ''
        check(G_ + ' Al caminar se pinta la calle de referencia (de esquina a esquina)', d_pint.count('M') >= 1 and len(d_pint) > 40, d_pint[:80])
        check(G_ + ' Logros: primeros 10, 25 y 50 metros, con «+puntos» sobre el mapa y aviso', all(k in (lg.get('hechos') or {}) for k in ('m10', 'm25', 'm50')) and pd8.locator('#toast').count() == 1 and '★' in pd8.locator('#toast').inner_text(timeout=3000), lg)
        # 5.12: dejar el dedo apretado = pin en ese punto (ventana nueva), sin cortar el recorrido.
        toques = """(modo) => { const sv = document.querySelector('[data-mv-wrap="inicio"] svg'), r = sv.getBoundingClientRect(), x = r.left + r.width * 0.42, y = r.top + r.height * 0.4;
          const ev = (t, id) => sv.dispatchEvent(new PointerEvent(t, { pointerId: id, clientX: x, clientY: y, bubbles: true, pointerType: 'touch', isPrimary: true }));
          if (modo === 'doble') { ev('pointerdown', 51); ev('pointerup', 51); ev('pointerdown', 52); ev('pointerup', 52); } else ev('pointerdown', 52); return true; }"""
        pd8.evaluate(toques, 'sostenido'); pd8.clock.run_for(900); pd8.wait_for_timeout(200)
        pin_ok = pd8.locator('#dlg [data-bform="pin2"][data-lat]').count() == 1
        pd8.evaluate("document.querySelector('[data-mv-wrap=\"inicio\"] svg').dispatchEvent(new PointerEvent('pointerup', { pointerId: 52, bubbles: true }))")
        check(G_ + ' 5.12 Dedo apretado abre el pin en ese punto: categorías en cajitas (con las 4 nuevas), varios adentro, foto, notas, «Enviar a Claude» y «Confirmar»; el recorrido sigue', pin_ok and pd8.locator('#dlg input[name="cats"]').count() == 11 and pd8.locator('#dlg input[name="cats"][value="mirador"]').count() == 1 and pd8.locator('#dlg input[name="grupo"]').count() == 1 and pd8.locator('#dlg input[type="file"][name="foto"]').count() == 1 and pd8.locator('#dlg [data-pin2="enviar"]').count() == 1 and pd8.locator('#dlg [data-pin2="confirmar"]').count() == 1 and pd8.locator('[data-juego-fin]').count() >= 1)
        pd8.click('#dlg [data-vineta]'); pd8.keyboard.type('Hay patio'); pd8.keyboard.press('Enter'); pd8.keyboard.type('Cambian los locales')
        vin = pd8.input_value('#dlg textarea[name="nota"]')
        check(G_ + ' 5.12 Las notas llevan viñetas: el botón pone «• » y Enter sigue con otra', vin == '• Hay patio\n• Cambian los locales', vin)
        pd8.fill('#dlg input[name="nombre"]', 'Casa de varios'); pd8.check('#dlg input[name="cats"][value="tienda"]'); pd8.check('#dlg input[name="grupo"]')
        pd8.click('#dlg [data-pin2="confirmar"]'); pd8.clock.run_for(2000); pd8.wait_for_timeout(1200)
        pc = [x for x in kv().get('col:beta', []) if x.get('tipo') == 'pin' and x.get('nombre') == 'Casa de varios']
        check(G_ + ' 5.12 «Confirmar» publica el pin con varias categorías, «varios adentro» y conserva la nota en campo privado', len(pc) == 1 and pc[0].get('pub') == 1 and 'tienda' in (pc[0].get('cats') or []) and pc[0].get('grupo') is True and not pc[0].get('nota') and any('Hay patio' in x.get('texto','') for x in kv().get('col:campo',[])), pc)
        pd8.wait_for_timeout(800)
        check(G_ + ' 5.12 El pin de «varios adentro» se dibuja grande', pd8.locator('.mv-pin.grande').count() >= 1)
        if pd8.locator('#dlg[open] [data-close]').count(): pd8.click('#dlg [data-close]')
        vb0 = pd8.locator('[data-mv-wrap="inicio"] svg').get_attribute('viewBox')
        lg_a = pd8.evaluate("JSON.parse(localStorage.getItem('naihual.logros') || '{}')")
        pd8.clock.run_for(1000); pd8.evaluate(toques, 'doble'); pd8.wait_for_timeout(300)
        lg2 = pd8.evaluate("JSON.parse(localStorage.getItem('naihual.logros') || '{}')")
        check(G_ + ' Cada logro se gana una sola vez (no infinitos): seguir caminando no lo repite', (lg2.get('hechos') or {}).get('m10') == (lg.get('hechos') or {}).get('m10') and (lg2.get('pts') or {}).get('m10') == 20)
        check(G_ + ' 5.12 El doble toque ya no marca esquina: vuelve a acercar el mapa', (lg2.get('c') or {}).get('esquina', 0) == (lg_a.get('c') or {}).get('esquina', 0) and pd8.locator('[data-mv-wrap="inicio"] svg').get_attribute('viewBox') != vb0, [lg2.get('c'), vb0])
        check(G_ + ' 5.12 Formas de casas (Microsoft, ODbL) en gris, y se llenan donde caminaste', pd8.locator('.mv-formas').count() == 1 and len(pd8.locator('#mv-formas-on').get_attribute('d') or '') > 20)
        pas = pd8.locator('[data-pastilla] button').count()
        check(G_ + ' 5.15 Sobre el mapa, una sola columna de íconos: volcán, casa y estrella (sin «Ocultar», sin «?» ni «Dibujar calle» sueltos)', pas == 3 and pd8.locator('[data-herr-min], .mapa-zona [data-gestos], .mapa-zona > [data-dibujar], .mv-herr').count() == 0, pas)
        pd8.click('[data-perfil-abrir]'); pd8.click('[data-menu-perfil] [data-gestos]'); pd8.wait_for_selector('#dlg [data-gestos-lista]')
        check(G_ + ' 5.15 Los gestos se explican desde el menú del perfil', 'Dejar el dedo apretado' in pd8.inner_text('#dlg [data-gestos-lista]') and 'Doble toque' in pd8.inner_text('#dlg [data-gestos-lista]'))
        pd8.click('#dlg [data-close]')
        pd8.click('[data-juego-fin]') if pd8.locator('[data-juego-fin]').count() else None
        pd8.wait_for_timeout(300)
        tiempo = pd8.inner_text('[data-resumen-tiempo]') if pd8.locator('[data-resumen-tiempo]').count() else ''
        check(G_ + ' El resumen dice el tiempo caminado y los metros', 'min' in tiempo and ' m' in tiempo, tiempo)
        if pd8.locator('#dlg [data-close]').count(): pd8.click('#dlg [data-close]')
        sv8 = pd8.locator('[data-mv-wrap="inicio"] svg'); b8 = sv8.bounding_box()
        sv8.click(position={'x': b8['width'] * 0.5, 'y': b8['height'] * 0.45}); pd8.wait_for_timeout(300)
        x_ok = pd8.locator('[data-toque-cerrar]').count() == 1
        chips_calle = pd8.locator('[data-calle-marca]').all_inner_texts()
        pd8.click('[data-calle-marca="bici"]'); pd8.clock.run_for(2000); pd8.wait_for_timeout(900)
        mc = [x for x in kv().get('col:campo', []) if x.get('clase') == 'calle' and x.get('etiqueta') == 'bici']
        check(G_ + ' 5.14 Agente: al tocar una calle puede marcar «Ruta de bici», «Sin banqueta» o «Calle irregular»; va al buzón privado con su lugar', chips_calle == ['Ruta de bici', 'Sin banqueta', 'Calle irregular'] and len(mc) == 1 and mc[0].get('lat') and 'Ruta de bici' in pd8.inner_text('#toast'), [chips_calle, mc])
        pd8.click('[data-toque-cerrar]'); pd8.wait_for_timeout(200)
        x_ok = x_ok and pd8.locator('[data-marca-aqui]:visible').count() == 0
        sv8.click(position={'x': b8['width'] * 0.5, 'y': b8['height'] * 0.45}); pd8.wait_for_timeout(300); pd8.click('[data-marca-aqui]'); pd8.clock.run_for(2000); pd8.wait_for_timeout(1200)
        lg3 = pd8.evaluate("JSON.parse(localStorage.getItem('naihual.logros') || '{}')")
        mq = [x for x in kv().get('col:campo', []) if x.get('tipo') == 'marca' and x.get('origen') == 'toque']
        check(G_ + ' 5.12 Tocar el mapa: la × quita el punto; «Estoy aquí» marca la esquina, da su logro y llega al buzón privado', x_ok and (lg3.get('c') or {}).get('esquina', 0) >= 1 and 'esquina1' in (lg3.get('hechos') or {}) and len(mq) >= 1, [x_ok, lg3.get('c'), len(mq)])
        pd8.click('#tabs [data-n-add]'); pd8.click('#dlg [data-n-post]'); pd8.fill('[data-bform="post"] textarea[name="texto"]', 'Aquí no hay banqueta (prueba)')
        pd8.click('[data-bform="post"] button[type="submit"]'); pd8.clock.run_for(3000); pd8.wait_for_timeout(1500)
        nl = [x for x in kv().get('col:beta', []) if x.get('tipo') == 'post' and 'banqueta (prueba)' in (x.get('texto') or '')]
        check(G_ + ' 5.14 Una nota guarda sola dónde estabas (lo último del GPS)', len(nl) == 1 and abs((nl[0].get('lat') or 0) - 14.5) < 0.2 and nl[0].get('lng'), nl)
        if pd8.locator('#dlg[open] [data-close]').count(): pd8.click('#dlg [data-close]')
        pd8.click('[data-tab="guardados"]'); pd8.click('.n-log:has([data-logros]) summary'); pd8.wait_for_selector('[data-logros]')
        check(G_ + ' «Mío» muestra el nivel, los puntos y la lista de logros (hechos con ★)', 'Nivel ' in pd8.inner_text('[data-logros]') and pd8.locator('.logro-lista li.hecho').count() >= 4 and pd8.locator('.logro-lista li').count() >= 15)
        niv = pd8.locator('[data-logros] .nivel-fig').get_attribute('data-nivel') if pd8.locator('[data-logros] .nivel-fig').count() else ''
        tot8 = sum((pd8.evaluate("JSON.parse(localStorage.getItem('naihual.logros')).pts") or {}).values())
        check(G_ + ' 5.17 El nivel y su figura de jade están en Mis logros y dejan libre el perfil', niv == str(tot8 // 100 + 1) and tot8 >= 100 and pd8.locator('[data-logros] .nivel-fig[data-fig="jade"]').count() == 1 and pd8.evaluate("document.documentElement.getAttribute('data-rango')") == '1' and pd8.locator('[data-figuras] .fig').count() == 6 and pd8.locator('[data-figuras] .fig.on[data-fig-k="jade"]').count() == 1 and pd8.locator("[data-logros] .nivel-fig").is_visible() and pd8.locator("#perfil-btn .nivel-fig").count()==0, [niv, tot8])
        rec = [x for x in kv().get('col:campo', []) if x.get('tipo') == 'tramo' and x.get('de') == 'Dani']
        check(G_ + ' 5.14 El recorrido del agente ya subió solo al terminar: en «Mío» no queda nada por mandar (nada atrapado en el teléfono)', len(rec) >= 1 and pd8.locator('[data-recorrido-mandar]').count() == 0, len(rec))
        check(G_ + ' Consola sin errores', not ed8, ed8)
        cd8.close()
        # --- Cambian la palabra: el teléfono con la palabra vieja deja de poder escribir ---
        urllib.request.urlopen(urllib.request.Request(LOCAL + 'buzon-clave', data=json.dumps({'nueva': 'otra-palabra-nueva', 'actual': 'palabra-secreta-1'}).encode('utf-8'), method='POST', headers={'Origin': origen, 'Content-Type': 'text/plain'}), timeout=10).read()
        pa.goto(url); pa.reload(); pa.wait_for_selector('main > *'); pa.wait_for_timeout(700)
        check(R + ' Si cambian la palabra, quien tenía la vieja sale del modo agente y se le pide entrar de nuevo', pa.locator('#tabs [data-n-add]').count() == 0 and pa.locator('[data-beta-card]').count() == 0 and 'palabra-secreta-1' not in (pa.evaluate('localStorage.getItem("naihual.agente")') or ''), barra(pa))
        check(R + ' Consola sin errores (visitante y agente)', not ev and not ea, [ev, ea])
        cv.close(); ca.close()
        # --- Pantalla ancha (compu o dentro de un sitio) ---
        cw, pw_, ew = telefono('ancho', ancho=1280); pw_.click('[data-tab="descubrir"]')
        xs = sorted({round(b['x']) for b in pw_.evaluate("[...document.querySelectorAll('[data-feed-list] > .fcard')].map(e => e.getBoundingClientRect())")})
        ancho_app = pw_.evaluate("document.querySelector('.app').getBoundingClientRect().width")
        check('[Ancho] En una pantalla de 1280 la app usa el ancho (antes 560) y el feed va en 3 columnas o más, sin barra horizontal', ancho_app >= 1000 and len(xs) >= 3 and pw_.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), [ancho_app, xs])
        n1 = pw_.locator('[data-feed-list] > .fcard').count(); total = int(pw_.locator('[data-feed-list]').get_attribute('data-feed-total'))
        pw_.click('[data-feedmore]')
        n2 = pw_.locator('[data-feed-list] > .fcard').count()
        check('[Feed] Llega por partes: 12 tarjetas y «Ver más» trae las siguientes', n1 == 12 and n2 == min(24, total) and total > 12, [n1, n2, total])
        cw.close()
        nodo.terminate()
        # --- 5.6 Liviana y sin señal: menos de 1 MB, letras guardadas adentro y abre en modo avión ---
        L_ = '[5.6 liviana]'
        sw_txt = open(os.path.join(APP, 'sw.js'), encoding='utf-8').read()
        archivos = sorted({f for f in re.findall(r"'\./([^']*)'", sw_txt) if f})
        peso = sum(os.path.getsize(os.path.join(APP, f)) for f in archivos)
        check(L_ + ' Toda la app (lo que se guarda en el teléfono) pesa menos de 1 MB', peso < 1000000 and {f for f in archivos if f.startswith('fonts/')} == {'fonts/'+f for f in os.listdir(os.path.join(APP,'fonts')) if f.endswith('.woff2')}, peso)
        check(L_ + ' Las letras salen de la app misma, no de Google', 'fonts.googleapis' not in code and "font-src 'self'" in code and all(os.path.exists(os.path.join(APP, f)) for f in archivos))
        cs = browser.new_context(viewport={'width': 390, 'height': 844}); ps = cs.new_page(); es_ = []
        ps.on('pageerror', lambda e: es_.append(str(e)))
        ps.goto(url); ps.wait_for_selector('main > *')
        ps.evaluate("navigator.serviceWorker.register('sw.js').then(() => navigator.serviceWorker.ready)")
        ps.wait_for_function("async () => { const k = await caches.keys(); if (!k.length) return false; const c = await caches.open(k[0]); return (await c.keys()).length >= 20; }", timeout=20000)
        cs.set_offline(True); ps.reload(); ps.wait_for_selector('[data-mv-wrap="inicio"]', timeout=15000)
        letras = ps.evaluate('''async () => {
          await document.fonts.ready;
          const familias = ['400 16px Inter', '700 16px Inter', '500 16px "IBM Plex Mono"'];
          const fuentes = await Promise.all(familias.map(f => document.fonts.load(f)));
          return fuentes.every((lista,i) => lista.length > 0 && lista.every(f => f.status === 'loaded') && document.fonts.check(familias[i]));
        }''')
        check(L_ + ' Modo avión: abre entera desde el teléfono, con sus letras', letras and ps.locator('.mv-calles-referencia').count() == 1 and not es_, es_)
        cs.close()
        # --- La política de seguridad de la página (CSP) no rompe la app ---
        cs = browser.new_context(viewport={'width': 390, 'height': 844}); ps = cs.new_page(); es = []
        ps.on('console', lambda m: es.append(m.text) if m.type == 'error' else None); ps.on('pageerror', lambda e: es.append(str(e)))
        ps.goto(url); ps.wait_for_selector('.home-top'); ps.click('[data-tab="guia"]'); ps.wait_for_selector('.guide-head')
        csp = ps.locator('meta[http-equiv="Content-Security-Policy"]').get_attribute('content') or ''
        servidor = re.search(r"servidor_ia:\s*'(https://[^'/]+)", open(os.path.join(APP, 'data', 'config.js'), encoding='utf-8').read())
        check('[Seguridad] La página trae su política (CSP): solo habla con su servidor, sin complementos, y la app funciona con ella puesta', "object-src 'none'" in csp and "base-uri 'none'" in csp and servidor and servidor.group(1) in csp and not [e for e in es if 'Content Security' in e or 'Refused' in e], [csp[:80], es])
        cs.close()

        # --- 5.7: sin revisar el buzón cada minuto, «Soy agente» en «Mío» y #agente con la app abierta ---
        V_ = '[5.7]'
        cs = browser.new_context(bypass_csp=True, viewport={'width': 390, 'height': 844}); ps = cs.new_page(); es7 = []; buzon_get = []
        ps.on('pageerror', lambda e: es7.append(str(e)))
        ps.route('**/data/config.js', lambda r: r.fulfill(status=200, content_type='application/javascript; charset=utf-8', body=js('NAIHUAL_CONFIG', dict(PREV, servidor_ia='https://ia.example.test/'))))
        def falso7(r):
            if r.request.method == 'GET' and r.request.url.rstrip('/').endswith('/buzon'): buzon_get.append(1)
            r.fulfill(status=200, content_type='application/json', body=json.dumps({'v': 2, 'candado': True, 'agente': False, 'cols': {'beta': [], 'galeria': [], 'memoria': [], 'aprendido': [], 'calles': []}}))
        ps.route('https://ia.example.test/**', falso7)
        ps.clock.install(); ps.goto(url); ps.wait_for_selector('.home-top'); ps.clock.run_for(5000); ps.wait_for_timeout(1500)
        n0 = len(buzon_get); ps.clock.fast_forward('05:00'); ps.wait_for_timeout(800)
        check(V_ + ' Con la app abierta no revisa el buzón cada minuto (solo al abrir)', n0 >= 1 and len(buzon_get) == n0, [n0, len(buzon_get)])
        ps.click('[data-perfil-abrir]'); ps.wait_for_selector('[data-menu-perfil] [data-soy-agente]')
        check(V_ + ' 5.13 «Soy agente» está en el círculo del perfil, a un toque', ps.locator('[data-menu-perfil] [data-soy-agente]').is_visible())
        ps.click('#dlg [data-close]')
        ps.click('[data-tab="inicio"]'); ps.wait_for_selector('.home-top')
        ps.evaluate("location.hash = 'agente'"); ps.wait_for_timeout(600)
        check(V_ + ' El enlace #agente abre la entrada aunque la app ya esté abierta', ps.locator('input[type=password]').count() == 1 and not es7, es7)
        cs.close()

        # --- 5.13: la primera vez sale la bienvenida, «¿Cómo estás en Antigua?», la casa y el tutorial de 4 pasos ---
        B_ = '[5.13 bienvenida]'
        cw = browser.new_context(bypass_csp=True, viewport={'width': 390, 'height': 844}, has_touch=True, sin_bienvenida=False); pw13 = cw.new_page(); ew = []
        pw13.on('pageerror', lambda e: ew.append(str(e)))
        pw13.route('**/data/config.js', lambda r: r.fulfill(status=200, content_type='application/javascript; charset=utf-8', body=js('NAIHUAL_CONFIG', dict(PREV, servidor_ia='https://ia.example.test/'))))
        pw13.route('https://ia.example.test/**', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'v': 2, 'candado': True, 'agente': False, 'cols': {}})))
        pw13.goto(url); pw13.wait_for_timeout(950)
        check(B_ + ' Inicio directo, sin tutorial obligatorio', pw13.locator('[data-n-cat=comer]').is_visible() and not pw13.locator('dialog[open]').count())
        pw13.click('[data-perfil-abrir]'); pw13.click('[data-bienv-otra]'); pw13.wait_for_selector('#dlg [data-bienv="0"]', timeout=8000)
        b1 = pw13.inner_text('#dlg [data-bienv]')
        check(B_ + ' Primera vez: bienvenida con la raíz, el puente consciente y el respeto, con idioma', 'directo a la raíz' in b1 and 'puente consciente' in b1 and 'Comé y comprá local' in b1 and pw13.locator('#dlg [data-bienv-lang]').count() == 2 and 'es el puente' in b1 and 'kaqchikel*' in b1, b1[:120])
        pw13.click('#dlg [data-bienv-lang="en"]'); en1 = pw13.inner_text('#dlg [data-bienv]'); pw13.click('#dlg [data-bienv-lang="es"]')
        check(B_ + ' La bienvenida cambia a inglés ahí mismo', 'straight to the root' in en1, en1[:80])
        pw13.click('#dlg [data-bienv-sig="1"]')
        bv = pw13.inner_text('#dlg [data-bienv]')
        check(B_ + ' 5.13 Visión: IA con respeto, lo local, lo que viene (sastres, agricultores…) y el botón de emergencia', all(x in bv for x in ('tejer comunidad', 'no inventa', 'sastres', 'agricultores', 'Emergencias')), bv[:200])
        pw13.click('#dlg [data-bienv-sig="2"]')
        b2 = pw13.inner_text('#dlg [data-bienv]')
        check(B_ + ' «¿Cómo estás en Antigua?» en dos grupos, con «Prefiero no decir» y que no se comparte con nadie', pw13.locator('#dlg [data-bienv-grupo]').count() == 2 and 'Prefiero no decir' in b2 and 'no lo compartimos con nadie' in b2, b2[:200])
        pw13.click('#dlg [data-bienv-grupo="vivo"]')
        ops = pw13.inner_text('#dlg .bv-ops')
        check(B_ + ' «Vivo aquí»: soy de Antigua, de Guatemala o de otro país', all(x in ops for x in ('Soy de Antigua', 'Vivo aquí, soy de Guatemala', 'Vivo aquí, soy de otro país')), ops)
        pw13.click('#dlg [data-bienv-perfil="residente_gt"]')
        check(B_ + ' Después pregunta dónde te quedás (se puede saltar)', '¿Dónde te quedás?' in pw13.inner_text('#dlg [data-bienv]'))
        pw13.click('#dlg [data-bienv="3"] [data-bienv-saltar]')
        pw13.wait_for_selector('.tuto')
        pasos = []
        for i in range(5):
            pasos.append([pw13.inner_text('.tuto'), pw13.evaluate("document.documentElement.getAttribute('data-tuto')")])
            pw13.click('.tuto [data-tuto-fin]' if i == 4 else '.tuto [data-tuto-sig]'); pw13.wait_for_timeout(250)
        st = pw13.evaluate("JSON.parse(localStorage.getItem('naihual.app1') || '{}').perfiles")
        check(B_ + ' Tutorial de 5 pasos: ubicación, íconos, caminar (aro), emergencias y la Guía (IA con lo verificado, aún no al 100 %)', len(pasos) == 5 and 'Mi ubicación' in pasos[0][0] and pasos[0][1] == '1' and 'Caminar' in pasos[2][0] and 'aro' in pasos[2][0] and '1500' in pasos[3][0] and pasos[3][1] == '4' and 'IA' in pasos[4][0] and 'verificado' in pasos[4][0] and '100 %' in pasos[4][0] and pw13.locator('.tuto').count() == 0 and pw13.evaluate("document.documentElement.getAttribute('data-tuto')") is None, pasos)
        check(B_ + ' El perfil elegido queda guardado (solo en el teléfono) y se ve en «Mío»', st == ['residente_gt'] and (pw13.click('[data-tab="guardados"]') or True) and pw13.locator('[data-perfil="residente_gt"][aria-checked="true"]').count() == 1, st)
        pw13.reload(); pw13.wait_for_selector('main > *'); pw13.wait_for_timeout(1200)
        check(B_ + ' No vuelve a salir; se puede ver otra vez desde el círculo del perfil', pw13.locator('#dlg [data-bienv]').count() == 0 and (pw13.click('[data-perfil-abrir]') or True) and (pw13.click('[data-bienv-otra]') or True) and pw13.locator('#dlg [data-bienv="0"]').count() == 1)
        pw13.keyboard.press('Escape'); pw13.click('[data-tab="guia"]'); pw13.wait_for_selector('[data-faq]')
        pw13.click('[data-ia-nota] summary')
        nfaq = pw13.locator('[data-faq-q]').count(); nota = pw13.inner_text('[data-ia-nota]')
        pw13.click('[data-faq] summary'); pw13.click('[data-faq-q="sos"]'); pw13.wait_for_timeout(300)
        rsos = pw13.locator('.msg').last.inner_text()
        pw13.click('[data-faq-q="patrimonio"]'); pw13.wait_for_timeout(300); rhor = pw13.locator('.msg').last.inner_text()
        pw13.click('[data-faq-q="sirenas"]'); pw13.wait_for_timeout(300); rsir = pw13.locator('.msg').last.inner_text()
        check(B_ + ' 5.13 Guía: nota «no conectada al 100 %» y 10–20 preguntas de historia de Antigua con su fuente (UNESCO 1979; lo sin fuente oficial con †; emergencias)', 'no está conectada al 100 %' in nota and 10 <= nfaq <= 20 and '1500' in rsos and 'INGUAT' in rsos and '1979' in rhor and 'UNESCO' in rhor and '†' in rsir, [nfaq, rsos[:80], rhor[:80], rsir[-60:]])
        check(B_ + ' Consola sin errores', not ew, ew)
        cw.close()
        # 5.13 · Las calles sin caminar bajan 35 % al mes; el nivel no baja; tope 100 con el círculo de oro
        cz = browser.new_context(bypass_csp=True, viewport={'width': 390, 'height': 844}); pz = cz.new_page()
        pz.route('**/data/config.js', lambda r: r.fulfill(status=200, content_type='application/javascript; charset=utf-8', body=js('NAIHUAL_CONFIG', dict(PREV, servidor_ia='https://ia.example.test/'))))
        pz.route('https://ia.example.test/**', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'v': 2, 'candado': True, 'agente': False, 'cols': {}})))
        pz.goto(url); pz.wait_for_selector('main > *')
        pz.evaluate("""() => { const L = window.NAIHUAL_CALLES_REFERENCIA[0], t = Date.now() - 65 * 864e5;
          localStorage.setItem('naihual.juego', JSON.stringify({ pts: L.map((p, i) => [p[0], p[1], t + i * 1000, i === 0, 5]), desc: {}, tramos: {} }));
          localStorage.setItem('naihual.logros', JSON.stringify({ hechos: {}, pts: { x: 99999 }, c: {} })); }""")
        pz.reload(); pz.wait_for_selector('#mv-pintadas-viejas', state='attached'); pz.wait_for_timeout(500)
        vj = pz.evaluate("[...document.querySelectorAll('#mv-pintadas-viejas path')].map(e => [e.getAttribute('data-meses'), e.style.opacity, (e.getAttribute('d') || '').length > 10])")
        sin_pintar=(pz.locator('#mv-pintadas').get_attribute('d') or '') == ''
        pz.click('[data-tab=guardados]'); pz.click('details:has([data-logros]) summary')
        fz = pz.evaluate("[document.querySelector('[data-logros] .nivel-fig') && document.querySelector('[data-logros] .nivel-fig').getAttribute('data-fig'), document.querySelector('[data-logros] .nivel-fig') && document.querySelector('[data-logros] .nivel-fig').getAttribute('data-nivel'), document.documentElement.getAttribute('data-rango')]")
        check(G_ + ' 5.13 Calles de hace 2 meses se ven al 42 %; el nivel tope es 100 con el círculo de oro (no baja)', vj == [['2', '0.42', True]] and sin_pintar and fz == ['sol', '100', '6'], [vj, fz])
        # 5.13 · «¿Sigue siendo este lugar?»: un lugar conocido sin visitar hace 2 meses pide confirmación; «Sí, sigue» lo quita y la calle vuelve a brillar
        pz.evaluate("""() => { const J = JSON.parse(localStorage.getItem('naihual.juego')); J.desc = { parque: 1 }; J.pts.push([14.556786, -90.734022, Date.now() - 65 * 864e5, true, 5]); localStorage.setItem('naihual.juego', JSON.stringify(J)); }""")
        pz.reload(); pz.wait_for_selector('main > *'); pz.click('[data-tab="guardados"]'); pz.wait_for_timeout(400)
        rv = pz.locator('[data-revisar]').count() and pz.inner_text('[data-revisar]') or ''
        if rv: pz.click('[data-rev^="si:"]'); pz.wait_for_timeout(300)
        rv2 = pz.locator('[data-revisar]').count(); rvs = pz.evaluate("JSON.parse(localStorage.getItem('naihual.revisa') || '{}')")
        check(G_ + ' 5.13 «¿Sigue siendo este lugar?» sale en Mío con Sí, sigue · Cambió · No sé; al confirmar se quita y queda guardado', '¿Sigue siendo este lugar?' in rv and 'Sí, sigue' in rv and 'Cambió' in rv and rv2 == 0 and any(v.get('r') == 'si' for v in rvs.values()), [rv[:120], rv2, rvs])
        cz.close()

        # =============== E. Beta con la base de datos del visor (simulada) ===============
        ctx = browser.new_context(bypass_csp=True, viewport={'width': 390, 'height': 844}, has_touch=True)
        page = ctx.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.route('**/data/config.js', lambda r: r.fulfill(status=200, content_type='application/javascript; charset=utf-8', body=js('NAIHUAL_CONFIG', PREV)))
        page.add_init_script('''(() => { const store = {}; const subs = [];
          const snap = () => ({ docs: Object.keys(store).map(id => ({ id, exists: true, data: () => Object.assign({}, store[id]), metadata: {} })), size: Object.keys(store).length, empty: !Object.keys(store).length, docChanges: () => [], metadata: {} });
          const emit = () => setTimeout(() => subs.forEach(f => f(snap())), 30);
          const db = { collection: (path) => ({ path, onSnapshot: (f) => { subs.push(f); emit(); return () => {}; },
                         add: (d) => { const id = 'd' + Object.keys(store).length; store[id] = d; emit(); return Promise.resolve({ id }); } }),
                       doc: (path) => { const id = path.split('/')[1]; return { id, path, set: (d) => { store[id] = d; emit(); return Promise.resolve(); }, update: (d) => { store[id] = Object.assign({}, store[id], d); emit(); return Promise.resolve(); }, delete: () => { delete store[id]; emit(); return Promise.resolve(); } }; } };
          window.__store = store; window.__db = db; window.__assetsDeleted = [];
          const assets = { upload: () => Promise.reject(new Error('sin subir')), delete: (id) => { window.__assetsDeleted.push(id); return Promise.resolve(); } };
          window.claude = { use: (n) => Promise.resolve(n === 'db' ? Object.freeze(db) : n === 'assets' ? Object.freeze(assets) : null) }; })();''')
        page.goto(url + '#beta')
        page.wait_for_selector('[data-beta-where="db"]', timeout=5000)
        check('[beta · visor] Dice que se guarda en la base de datos del visor', 'Claude la puede leer' in page.inner_text('main'))
        page.locator('[data-beta-new] summary').click()
        page.fill('[data-bform="nuevo"] input[name="nombre"]', 'Lugar del visor')
        page.click('[data-bform="nuevo"] button[type="submit"]')
        page.wait_for_selector('[data-beta-item="nuevo"]', timeout=5000)
        check('[beta · visor] El lugar nuevo llega a la base de datos y vuelve a la lista', page.evaluate('Object.values(window.__store).some(x => x.tipo === "nuevo" && x.nombre === "Lugar del visor")') and not page.evaluate('localStorage.getItem("naihual.beta")'))
        page.click('#tabs [data-n-add]'); page.click('#dlg [data-n-post]')
        page.fill('[data-bform="post"] textarea[name="texto"]', 'Publicado en el visor')
        page.click('[data-bform="post"] button[type="submit"]')
        page.wait_for_selector('[data-wall] [data-post="confirmado"]', timeout=5000)
        check('[beta · visor] «+ Publicar» llega a la base de datos, ya publicada', page.evaluate('Object.values(window.__store).some(x => x.tipo === "post" && x.texto === "Publicado en el visor" && x.estado === "confirmado")'))
        page.evaluate("Object.keys(window.__store).filter(k => window.__store[k].tipo === 'post').forEach(k => window.__db.doc('beta/' + k).delete())")
        page.wait_for_function("document.querySelectorAll('[data-wall] .post').length === 0", timeout=5000)
        page.evaluate("window.__db.collection('beta').add({tipo: 'nota', lugar: 'siena', nombre: 'Siena Luz', texto: 'Con foto', foto: 'https://example.invalid/f.jpg', foto_id: 'foto123', fecha: '2026-10-28T10:00:00Z'})")
        page.wait_for_function("document.querySelectorAll('[data-beta-item]').length === 2", timeout=5000)
        page.locator('[data-beta-item="nota"] [data-del-ask]').click()
        page.click('[data-del-yes]')
        page.wait_for_function("document.querySelectorAll('[data-beta-item]').length === 1", timeout=5000)
        check('[beta · visor] Borrar una anotación borra también su foto', page.evaluate('window.__assetsDeleted') == ['foto123'] and not page.evaluate('Object.values(window.__store).some(x => x.foto_id === "foto123")'))
        page.click('[data-tab=\"guia\"]'); page.click('[data-conoce] [data-go=\"explorar\"]')
        page.locator('[data-open="p:siena"]').first.click()
        page.click('[data-beta-like="siena"]')
        page.wait_for_selector('[data-beta-like="siena"][aria-pressed="true"]', timeout=5000)
        check('[beta · visor] «Me gustó» se guarda como un solo documento por lugar', page.evaluate('window.__store["gusta-siena"] && window.__store["gusta-siena"].lugar === "siena"'))
        check('[beta · visor] Consola sin errores', not errors, errors)
        ctx.close()
        ctx, page, errors = new_page(browser, url, None, 'light', PUB, '#beta')
        check('[pública] Sin beta: ni tarjeta, ni pantalla, ni botones', page.locator('[data-beta-card], [data-beta-ficha], [data-bform]').count() == 0 and page.locator('[data-donde]').count() == 1)
        ctx.close()
        ctx, page, errors = new_page(browser, url, None, 'light', dict(PREV, mapas=[{'titulo': 'Cafés', 'url': 'https://www.google.com/maps/d/edit?mid=abc123_X'}, {'titulo': 'Malo', 'url': 'https://evil.example/x'}]), '#rutas')
        fr = page.locator('[data-mymaps] iframe')
        check('5.3 Rutas mantiene Google como enlace y no incrusta sus mapas', fr.count() == 0 and page.locator('[data-route-detail] a[href*="google.com/maps/dir"]').count() == 1)
        ctx.close()
        for apagada in [{'beta': False}, {'beta_fundador': False}]:
            ctx, page, errors = new_page(browser, url, None, 'light', dict(PREV, **apagada))
            check('«%s: false»: sin tarjeta de la beta' % list(apagada)[0], page.locator('[data-beta-card]').count() == 0)
            ctx.close()

        # =============== F. Teclado, accesibilidad básica y contraste ===============
        ctx, page, errors = new_page(browser, url, FIX['cuatro'], 'light', PUB)
        reached = False
        for _ in range(12):
            page.keyboard.press('Tab')
            if page.evaluate('document.activeElement && document.activeElement.id') == 'donde-btn':
                reached = True
                break
        check('Teclado: Tab llega a «¿Dónde estoy?» en Inicio', reached)
        page.keyboard.press('Enter')
        page.wait_for_timeout(300)
        check('Teclado: Enter en «¿Dónde estoy?» funciona: busca (o avisa) y «Marcar dónde estoy» queda a mano', page.locator('[data-donde][aria-busy], .donde-txt:not(.vacio)').count() >= 1 and page.locator('.hoja [data-marca-aqui]').count() == 1)
        page.click('[data-tab="guia"]'); page.click('#chips [data-chip="cafe"]'); page.wait_for_timeout(200)
        check('Teclado: los cafés salen en la Guía', page.locator('.cards.pilot [data-place]').count() == 3)
        def unnamed():
            return page.evaluate('''() => [...document.querySelectorAll('button, a[href], input, summary')].filter(e => e.offsetParent !== null || e.closest('dialog[open]'))
              .filter(e => e.tagName === 'SUMMARY' || !e.closest('details:not([open])'))
              .filter(e => !((e.getAttribute('aria-label') || '').trim() || (e.innerText || '').trim() || (e.placeholder || '').trim())).map(e => e.outerHTML.slice(0, 90))''')
        check('Accesibilidad básica: controles con nombre (Guía)', not unnamed(), unnamed())
        page.locator('.cards.pilot details.seal summary').first.focus()
        page.keyboard.press('Enter')
        check('Teclado: el sello se abre con Enter', page.evaluate('document.querySelector(".cards.pilot details.seal").open') is True)
        for v in ['inicio', 'descubrir', 'guardados']:
            page.click('[data-tab="%s"]' % v)
            check('Accesibilidad básica: controles con nombre (%s)' % v, not unnamed(), unnamed())
        chicos = []
        for v in ['inicio', 'descubrir', 'guia', 'guardados']:
            page.click('[data-tab="%s"]' % v)
            page.wait_for_timeout(100)
            chicos += page.evaluate("""() => [...document.querySelectorAll('button, a[href], summary')].filter(e => e.offsetParent !== null && !(e.tagName !== 'SUMMARY' && e.closest('details:not([open])')))
              .map(e => { const r = e.getBoundingClientRect(); return [e.outerHTML.slice(0, 50), Math.round(r.width), Math.round(r.height)]; }).filter(x => x[1] < 44 || x[2] < 44)""")
        check('Tamaño táctil: todos los controles visibles miden al menos 44 px', not chicos, chicos[:5])
        dup = page.evaluate('() => { const ids = [...document.querySelectorAll("[id]")].map(e => e.id); return ids.filter((x, i) => ids.indexOf(x) !== i); }')
        check('Accesibilidad básica: sin id duplicados', not dup, dup)
        check('Accesibilidad básica: idioma del documento', page.evaluate('document.documentElement.lang') == 'es')
        ctx.close()
        for scheme in ['light', 'dark']:
            c2, p2, e2 = new_page(browser, url, FIX['cuatro'], scheme, PREV)
            p2.click('#perfil-btn');p2.click('[data-tema-usar="'+scheme+'"]');p2.click('#dlg [data-close]')
            taller(p2)
            vals = {'¿Dónde estoy?': contrast(p2, '#donde-btn'), 'pestaña activa': contrast(p2, '#tabs [aria-current="page"]'), 'beta': contrast(p2, '[data-beta-card] .btn.primary')}
            p2.evaluate('''document.querySelector('.hoja').insertAdjacentHTML('beforeend', '<div class="hoja-tit"><p class="donde-txt" id="m-pos">Punto marcado</p></div>')''')
            vals['estado de ubicación'] = contrast(p2, '#m-pos')
            p2.click('#dlg [data-close]'); p2.click('[data-tab="guia"]'); p2.click('#chips [data-chip="cafe"]')
            p2.wait_for_timeout(150)
            vals['sello verificado'] = contrast(p2, 'details.seal.ok summary')
            vals['patrocinado'] = contrast(p2, '.tag.sp')
            # Etiquetas que no siempre están en pantalla: se agregan para medirlas («Según la IA» y «Temporalmente cerrado»).
            p2.evaluate("document.querySelector('main').insertAdjacentHTML('beforeend', '<span class=\"tag check\" id=\"m-check\">Según la IA</span><span class=\"tag warn\" id=\"m-warn\">Cerrado</span>')")
            vals['según la IA'] = contrast(p2, '#m-check')
            vals['aviso'] = contrast(p2, '#m-warn')
            vals['chip café'] = contrast(p2, '#chips .chip.pilot')
            check('Contraste ≥ 4.5 en botones y etiquetas (%s)' % scheme, all(v >= 4.5 for v in vals.values()), {k: round(v, 2) for k, v in vals.items()})
            c2.close()

        for scheme in ['light', 'dark']:
            c2, p2, e2 = new_page(browser, url, scheme=scheme)
            p2.click('#perfil-btn');p2.click('[data-tema-usar="'+scheme+'"]');p2.click('#dlg [data-close]')
            valor = contrast(p2, '[data-mv-wrap="inicio"] .geo-nombre', 'fill')
            check('5.4 Contraste ≥ 4.5 en los nombres del mapa (%s)' % scheme, valor >= 4.5, round(valor, 2))
            c2.close()

        # =============== H. Recorridos de turista (toques desde Inicio) y enlaces ===============
        ctx, page, errors = new_page(browser, url)
        check('Recorrido 1 · llegar: Mi ubicación está a mano y el plano muestra referencias con fuente', page.locator('[data-donde]').count() == 1 and page.locator('[data-mv-wrap="inicio"] [data-mv^="p:"]').count() == 8 and page.locator('#tabs [data-tab]').count() == 4)
        page.click('[data-tab="guia"]'); page.click('#chips [data-chip="cafe"]')
        check('Recorrido 2 · café en 2 toques (Guía → «Quiero un café»)', page.locator('.cards.pilot [data-place]').count() >= 1)
        page.click('[data-tab="descubrir"]')
        page.locator('.route-card').first.click()
        link = page.locator('[data-route-detail] a.btn.anil')
        check('Recorrido 3 · ruta y Google Maps en 2 toques', link.count() == 1 and '/maps/dir/' in link.get_attribute('href'))
        page.click('[data-tab="guia"]')
        page.fill('#q', '¿Qué hago hoy?')
        page.press('#q', 'Enter')
        page.wait_for_timeout(100)
        check('Recorrido 4 · pregunta libre en 2 toques (pestaña y enviar)', page.locator('.msg').count() >= 3)
        page.click('[data-tab="descubrir"]')
        page.locator('.route-card').first.click()
        page.click('[data-route-detail] [data-toggle]')
        page.click('[data-tab="guardados"]')
        check('Recorrido 5 · guardar y ver el plan en 3 toques', page.locator('.minimap .stop').count() >= 2)
        # Cada «Cómo llegar» y cada «Abrir ruta» se arma con el nombre, la dirección y Antigua Guatemala.
        datos = page.evaluate("window.NAIHUAL_LUGARES.filter(p => p.estado !== 'pausado' && p.estado !== 'retirado').map(p => [p.id, p.nombre, p.direccion, p.maps_url || ''])")
        page.click('[data-tab=\"guia\"]'); page.click('[data-conoce] [data-go=\"explorar\"]')
        # Abre cada ficha y lee su botón dentro de la página, en una sola pasada (los clics dibujan al instante).
        hrefs = page.evaluate('''(ids) => ids.map(id => {
            document.querySelector('.grid [data-open="p:' + id + '"]').click();
            const a = document.querySelector('.actions a.btn[href*="maps"]'); const h = a ? a.getAttribute('href') : null;
            document.querySelector('[data-back]').click(); return h; })''', [d[0] for d in datos])
        malos = []
        for (pid, nombre, dire, murl), h in zip(datos, hrefs):
            if dire:
                href = unquote(h or '')
                if not ((murl and href == unquote(murl)) or (nombre in href and dire in href and 'Antigua Guatemala' in href)):
                    malos.append(pid)
            elif h:
                malos.append(pid + ' (sin dirección y con botón)')
        check('Enlaces · los «Cómo llegar» de los %d lugares: el enlace de Google Maps del lugar o nombre + dirección; sin dirección, sin botón' % TOTAL, len(hrefs) == TOTAL and not malos, malos)
        page.click('[data-tab="descubrir"]'); page.click('[data-desc-playlists]')
        bad = []
        for rid, n in [('centro', 6), ('conventos', 4), ('norte', 4), ('tanque', 3)]:
            page.click('[data-selroute="%s"]' % rid)
            h = unquote(page.locator('[data-route-detail] a.btn.anil').get_attribute('href'))
            if h.count('Antigua Guatemala') != n or h.split('waypoints=')[1].count('|') != n - 3:
                bad.append(rid)
        check('Enlaces · las %d playlists llevan origen, destino y todas sus paradas' % N_PLAYLISTS, not bad, bad)
        check('Recorridos · consola sin errores', not errors, errors)
        ctx.close()

        # =============== G. Abrir el archivo directo ===============
        ctx = browser.new_context(bypass_csp=True, viewport={'width': 390, 'height': 844})
        page = ctx.new_page()
        errs = []
        page.on('pageerror', lambda e: errs.append(str(e)))
        page.goto('file://' + os.path.join(APP, 'index.html'))
        page.wait_for_selector('.home-top')
        check('Abre directo desde el archivo (file://) con los datos', page.evaluate("window.NAIHUAL_LUGARES.filter(r => r.estado !== 'retirado' && r.estado !== 'pausado').length") == TOTAL and not errs, errs)
        ctx.close()
        browser.close()
    httpd.shutdown()
    fails = [r for r in RESULTS if not r[1]]
    print('\nResultado: %d de %d pruebas pasan.' % (len(RESULTS) - len(fails), len(RESULTS)))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
