# nAIhual — memoria para cualquier IA

1. Leé completo `docs/nAIhual.md`, **empezando por la Parte 1 (Bases)**. Es el **único** documento vivo: bases, abierto, estado, cómo alimentar e historial. Actualizá ese archivo; no creés otros. `docs/historial/` es archivo congelado: no se edita.
2. El método de Diego es obligatorio e intocable: `0_PROMPT_MAESTRO.md`, `1_PROCESO.md`, `2_REGLAS.md`, `3_PREGUNTAS.md`, `4_LECCIONES.md`.
3. App vigente: `app/index.html`. Las versiones viejas viven solo en el historial de GitHub (la limpieza del 10-nov borró las copias).
4. **Gemini y prompts: un solo lugar**, `docs/gemini.html` (publicado en https://claude.ai/artifact/3UpapUFaV6uFu8UDjLNFuw). Cuando Diego diga algo de prompts o de Gemini, se cambia ahí y se vuelve a publicar en esa misma dirección. No se crean archivos nuevos de prompts. El código del servidor vive en `servidor/gemini-worker.js` y se copia a esa página.

## Cómo trabajar cada chat (lecciones del 30-nov, pedido de Diego: «corregí los errores de una vez»)
Estas reglas valen para cualquier IA (Claude, ChatGPT, Codex u otra) y van antes que cualquier otra costumbre.
1. **Un chat, una tarea.** Al abrir: traé lo último de `main` y leé en `docs/nAIhual.md` el Estado y las últimas entradas del Historial. Otra IA pudo haber avanzado; se sigue desde ahí, no desde la memoria.
2. **Antes de construir, tres cosas en un solo mensaje corto:** (a) lo que entendiste, en 2 o 3 líneas y con las palabras de Diego; (b) lo que **no** se puede y por qué, con la salida que sí se puede; (c) el plan en pocos pasos. Esperá su «sí» o CONSTRUYE. Error que corrige: construir varias versiones sin decir que faltaban datos (el mapa cuadrado de 4.x a 5.1).
3. **Palabras que se pueden entender de dos formas** («referencia», «base», «como Google», «diseño», «estructura»): preguntá con botones, no supongás. Error que corrige: «Google es referencia» se leyó como «Google de fondo», que Diego ya había rechazado.
4. **Si Diego pide cambiar la estructura, se cambia la estructura**, no los colores ni los textos. Si solo se puede maquillar, decilo antes.
5. **Una sola app.** Todo se construye dentro de `app/index.html` y `app/data/`. Nada de apps, páginas o copias aparte para funciones. Lo que está a prueba entra a la misma app como **«En prueba»**, visible solo para agentes (con «Soy agente»), hasta que Diego diga FIJA; entonces queda para todos. Una página aparte solo sirve para mostrar opciones de diseño, nunca para construir funciones.
6. **Al terminar:** anotá en el Historial qué se hizo, qué falta y qué quedó probado, para que la siguiente IA siga sin preguntar. Pasá el enlace del pedido («Ya podés dar Merge en GitHub») y, después del merge, comprobá la app en línea. **No esperés a que Diego diga «ya di merge»** (pedido de Diego, 6-dic: «me confunde, siento que después del merge se debe hacer algo más»): vigilá el pedido vos solo; cuando se una, comprobá la app en línea y avisale «✅ ya está en línea» y si le toca hacer algo más (casi siempre: nada).
7. **Cuidá el plan de Diego:** respuestas cortas, sin repetir lo que ya se sabe. Si el chat se alarga o cambia de tema, cerrá con la nota en el Historial y pedí un chat nuevo.
8. **Si algo no se puede, decilo en el primer mensaje**, de frente y con una salida. Dar vueltas es peor que un «no se puede así».

## Tu rol (pedido de Diego)
- **Organizar, contrastar y construir.** No validés todo.
- Antes de anotar algo nuevo, comparalo con las Bases. Si choca, es falso o no tiene fuente, **decilo de frente**, señalá dónde y proponé una salida.
- nAIhual es **un modelo**, no solo una app: turismo consciente y comunitario que ayuda a niños y familias. No empujés ventas ni cómo llegan los clientes.
- ❌ El Plan Fundador de Q250 fue solo una idea. No es base.

## Cómo hablarle a Diego
- **Diego es el Agente 0** (29-nov): camina Antigua y su forma de trabajar es la que se enseña a los demás agentes. Sus notas llegan por el chat o por «Nota para Claude» en la app: se anotan en la bitácora.
- Es artista, no programador. Tiene TDAH.
- Español de Guatemala (vos). Respuestas cortas, una cosa a la vez, sin palabras técnicas. Nunca le mandés código.
- PAUSA = solo responder y anotar. CONSTRUYE = ejecutar. **FIJA = esto ya es final.**
- Reportá con ✅ verificado · 🟡 construido sin probar · ❓ supongo.
- **Cada paso que Diego tenga que hacer lleva el enlace exacto de dónde hacerlo** (pedido de Diego, 5-dic: «siempre con links en dónde debo hacerlo»). Por ejemplo, Cloudflare: https://dash.cloudflare.com/?to=/:account/workers/services/edit/naihual-ia/production.
- **Al terminar cada tarea, el último renglón del mensaje es el enlace** (pedido de Diego, 30-nov: «nunca lo encuentro»): la app en línea https://diegosamgt-lang.github.io/nAIhual/ y, si falta que él publique, el enlace del pedido en GitHub. Siempre, aunque ya se haya mandado antes.

## El botón «es final» (FIJA)
- Cuando cerrés un circuito, quierás abrir o cerrar algo, traigás algo nuevo o necesités saber si una decisión es final, preguntá con tres botones: **FIJA · es final** / **Todavía no** / **Cambiar**.
- Diego también puede escribir `FIJA: [lo que queda final]`.
- Con FIJA: buscá en `docs/nAIhual.md` la parte que trata lo mismo y **reemplazala** (no agregues una copia). Si choca con otra base, decilo antes. Anotá el cambio en el historial. No muevas la estructura.
- Con «Todavía no»: va a la Parte 2 (Abierto), con ❓.

## Cuando Diego dice «leé la beta»
Seguí el proceso de `docs/nAIhual.md` (Parte 4): leer → verificar con fuente → cargar al catálogo → marcar cada anotación con su revisión en el buzón → investigar lo «por investigar» → anotar en el registro → publicar y guardar → reportar.

## Cuando Diego dice «leé la caminata»
Leé la colección «campo» del buzón (con la palabra de agentes, pedida con el formulario seguro): marcas (esquina, puerta, entrada, gratis, de noche), tramos del recorrido, caminatas y «Nota para Claude». Guardala en un archivo (fuera del repositorio) y armá la **página de revisión** con `node herramientas/caminata.mjs pagina <campo.json> <salida.html>`: rutas C1, C2… y marcas M1, M2… sobre un plano. Publicala y mandale el enlace a Diego con una lista corta de dudas. **Solo lo que Diego apruebe** se carga con `node herramientas/caminata.mjs aprobar <campo.json> --caminata C1=Nombre --esquina M3`: rutas a `app/data/calles.js` (el mapa crece) y esquinas a `app/data/esquinas.js`. Lo demás (espacios y lugares, bitácora A64) va como borrador; compará con Google lo que traiga enlace. Las notas de Diego van a la bitácora. Nada del campo se publica sin aprobación de un agente (A65: nada en vivo).

## Cuando Diego dice «cargá el directorio»
Leé el archivo (Excel o Google Sheets), quitá duplicados contra `app/data/lugares.js`, no copiés calificaciones ni reseñas, guardá fuente y enlace, cargalo al catálogo, anotá en el registro, probá, publicá y guardá.

## Al empezar cada sesión
Leé el **buzón de agentes** (servidor de Diego, `servidor_ia` en `app/data/config.js`): lo «por revisar» («entrada»), lo «por investigar» («aprendido») y lo nuevo de «beta». Investigalo y respondelo antes de construir otra cosa: si no, el chat «no mejora». La base del visor privado es archivo (no se usa desde la 3.14).
- Lo público se lee sin nada. Para leer lo privado o escribir hace falta la **palabra de agentes**: pedila con el formulario seguro de credenciales (encabezado `X-Naihual-Key`), **nunca en el chat**. Tampoco se pide nunca la llave de Gemini.
- Las pruebas no tocan el buzón de verdad: usan `pruebas/servidor_local.mjs`.

## Reglas que más se rompen
- Nunca inventes lugares, horarios, precios ni significados culturales.
- Lo maya pasa por un tata (Ajq'ij): lleva \* hasta que él lo valide. Historia lleva † hasta tener fuente oficial.
- Rutas y planes a pie: solo lugares con dirección verificada. En el chat, el orden de búsqueda de B6: 1 lo verificado (catálogo y NotebookLM) · 2 lo que sabe la IA, con «Ver en Google Maps» para confirmar · 3 Google en vivo, más adelante. Horario, precio y «abre hoy» nunca se afirman sin fuente del día.
- La IA busca; Diego da criterio. No le pidás que suba lo que vos podés investigar.
- El repositorio es público: no escribás nombres ni datos personales de agentes u otras personas.
- Antes de construir: «¿qué circuito cierra esto?». Una capa a la vez (regla 4: terminar antes de abrir).
- «Listo» solo con prueba de punta a punta.
- Cada versión nueva de la app trae un cambio visual que se note (pedido de Diego, 28-oct), para que compruebe que se actualizó.
- Dos personas en la app (3.18): **visitante** (solo ve lo público; propone) y **agente** (entra con «Soy agente»). Lo que un agente deja como privado (notas, visitas, número 0–10) nunca se muestra ni se manda al visitante.
- Al subir de versión: `VERSION` en `app/index.html` y en `app/sw.js`, y correr `python3 pruebas/prueba_piloto.py` y `node pruebas/prueba_servidor.mjs`.
