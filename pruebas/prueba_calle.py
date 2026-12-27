"""Recorridos de 5.17 con la app y el Worker locales. No escribe en producción.
CHROMIUM_PATH=/ruta/a/chrome python3 pruebas/prueba_calle.py
"""
import os
import json
import subprocess
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from prueba_piloto import serve, EXE, PREV, js

def probar(browser, url, api):
    def telefono():
        c=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,
            has_touch=True,bypass_csp=True,permissions=['geolocation'],
            geolocation={'latitude':14.55678,'longitude':-90.73402,'accuracy':6})
        p=c.new_page()
        p.set_default_timeout(6000)
        p.on('pageerror',lambda e: errors.append(str(e)))
        p.route('**/data/config.js',lambda r:r.fulfill(body=js('NAIHUAL_CONFIG',dict(PREV,servidor_ia='https://ia.example.test')),content_type='application/javascript'))
        def proxy(r):
            if not connected[0]:
                return r.abort('internetdisconnected')
            req=r.request
            h={k:v for k,v in req.headers.items() if k.lower() in ('content-type','x-naihual-key')}
            h['Origin']=url.rsplit('/',1)[0]
            res=p.request.fetch(api+req.url.split('ia.example.test/')[1],method=req.method,headers=h,data=req.post_data_buffer)
            r.fulfill(response=res)
        p.route('https://ia.example.test/**',proxy)
        p.goto(url)
        p.wait_for_selector('[data-n-cat=comer]')
        p.wait_for_timeout(600)
        return p
    def agente(name):
        p=telefono()
        p.click('#perfil-btn')
        p.click('[data-soy-agente]')
        p.fill('[data-bform=agente] [name=alias]',name)
        p.fill('[data-bform=agente] [name=clave]','solo-prueba-local')
        p.click('[data-bform=agente] [type=submit]')
        p.wait_for_selector('#tabs [data-n-add]')
        p.wait_for_timeout(400)
        return p
    def datos():
        return json.load(urllib.request.urlopen(api+'__kv',timeout=5))
    def shot(p,name):
        if os.getenv('CAPTURAS'):
            p.evaluate('''() => Promise.all(document.getAnimations().filter(a =>
                a.effect.getTiming().iterations !== Infinity).map(a => a.finished.catch(() => {})))''')
            p.screenshot(path=os.path.join(os.environ['CAPTURAS'],name+'.png'))
    errors=[]
    connected=[True]
    a=agente('Prueba A')
    v=telefono()
    # La 5.16 cambiaba de aspecto con el sistema y la pantalla de escritorio.
    # Verificamos la disposición real en la ventana de Diego y dos teléfonos.
    for w,h in [(320,600),(390,844),(862,854)]:
        v.set_viewport_size({'width':w,'height':h})
        v.emulate_media(color_scheme='dark')
        v.wait_for_selector('[data-ubicar17]')
        v.wait_for_function("document.fonts.status === 'loaded'")
        assert v.locator('html').get_attribute('data-theme')=='light'
        assert v.evaluate("""() => {
            const rect=s=>document.querySelector(s).getBoundingClientRect();
            const panel=rect('.hoja'), mapa=rect('.mapa-zona'), barra=rect('#tabs');
            const caminar=rect('[data-juego-ini]'), buscar=rect('[data-n-search]');
            return document.documentElement.scrollWidth<=innerWidth && Math.abs(panel.width-mapa.width)<2
              && Math.abs(panel.width-barra.width)<2 && panel.width<=510 && panel.top>=mapa.bottom-24
              && caminar.bottom<=barra.top+1 && buscar.width>mapa.width*.85;
        }"""), (w,h)
        shot(v,'inicio-'+str(w))
    v.set_viewport_size({'width':390,'height':844})
    v.click('[data-ubicar17]')
    v.click('[data-centro17="parque"]')
    assert 'Parque' in v.inner_text('[data-ubicar17]')
    print('OK · inicio en 320, 390 y 862 px y elección manual del origen')
    v.click('[data-n-cat=comer]')
    assert 'Doña Luisa' in v.inner_text('main')
    assert v.locator('[data-mv="p:parque"]').count()
    connected[0]=False
    v.context.set_offline(True)
    v.click('#tabs [data-proponer]')
    v.wait_for_function("document.querySelector('#dlg[open]').getBoundingClientRect().height >= innerHeight-1")
    shot(v,'agregar-visitante')
    vista=v.locator('.n-map svg').first.get_attribute('viewBox')
    v.click('[data-zoom17="1"]')
    assert vista!=v.locator('.n-map svg').first.get_attribute('viewBox')
    v.click('.n-map')
    v.fill('#dlg [name=nombre]','Local visitante')
    v.fill('#dlg [name=texto]','Prueba privada de integración')
    v.select_option('#dlg select','comida')
    v.click('#dlg [type=submit]')
    connected[0]=True
    v.context.set_offline(False)
    v.reload()
    v.wait_for_timeout(600)
    v.click('[data-tab=guardados]')
    v.click('[data-n-draft]')
    v.click('[data-n-send]')
    v.wait_for_selector('dialog',state='hidden')
    assert len(datos()['col:entrada'])==1 and 'col:beta' not in datos()
    a.reload()
    a.click('[data-tab=guardados]')
    a.click('main [data-go=beta]')
    a.click('[data-ent-ok]')
    a.click('[data-n-verify]')
    a.wait_for_selector('dialog',state='hidden')
    assert not datos()['col:entrada']
    assert 'Prueba privada' not in str(datos()['col:beta'])
    print('OK · propuesta sin red, reabrir, enviar, verificar y publicar')
    a.click('[data-tab=inicio]')
    a.click('[data-juego-ini]')
    a.wait_for_selector('[data-signal=ok]')
    a.click('[data-n-corner]')
    for i in range(1,4):
        a.wait_for_timeout(1100)
        a.context.set_geolocation({'latitude':14.55678+i*.00006,'longitude':-90.73402,'accuracy':5})
    a.wait_for_timeout(500)
    assert a.inner_text('[data-tiempo17]')!='00:00'
    shot(a,'walk')
    a.click('.n-walk [data-n-add]')
    shot(a,'agregar-agente')
    a.fill('#dlg [name=nombre]','Local agente')
    a.select_option('#dlg select','comida')
    a.fill('#dlg [name=texto]','nota privada XYZ')
    a.click('#dlg [type=submit]')
    a.click('[data-juego-fin]')
    a.click('#dlg [data-n-tracks]')
    a.click('[data-n-track]')
    shot(a,'track')
    a.check('[data-n-street]')
    a.click('[data-n-request]')
    a.wait_for_timeout(900)
    d=datos()
    assert any(i.get('clase')=='esquina' for i in d['col:campo'])
    assert d['col:entrada'][0]['tipo']=='calle' and not d.get('col:calles')
    assert all(len(pt)==2 for pt in d['col:entrada'][0]['pts'])
    a.click('[data-tab=guardados]')
    a.click('[data-n-draft]')
    a.click('[data-n-send]')
    a.wait_for_selector('dialog',state='hidden')
    assert 'nota privada XYZ' not in str(datos())
    print('OK · caminata, esquina, nota privada, revisión y lugar')
    for name in ['Prueba B','Prueba C']:
        p=agente(name)
        p.click('[data-tab=guardados]')
        p.click('[data-sol-abrir]')
        p.click('[data-sol-ok]')
        p.wait_for_selector('dialog',state='hidden')
        assert len(datos().get('col:calles',[]))==int(name=='Prueba C')
    v.reload()
    v.wait_for_selector('.mv-tramo.aprobada',state='attached')
    v.click('[data-n-cat=comer]')
    for name in ['Local agente','Local visitante']:
        assert name in v.inner_text('[data-cerca-lista]')
    assert 'nota privada XYZ' not in v.inner_text('body')
    print('OK · dos aprobaciones independientes y calle en el mapa del visitante')
    assert not errors,errors

if __name__=='__main__':
    httpd,url=serve()
    worker=Path(__file__).with_name('servidor_local.mjs')
    node=subprocess.Popen(['node',str(worker),url.rsplit('/',1)[0]],stdout=subprocess.PIPE,text=True)
    try:
        api='http://127.0.0.1:'+node.stdout.readline().split()[1]+'/'
        with sync_playwright() as w:
            browser=w.chromium.launch(executable_path=EXE if os.path.isfile(EXE) else None)
            probar(browser,url,api)
            browser.close()
    finally:
        node.terminate()
        httpd.shutdown()
