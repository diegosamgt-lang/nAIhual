# Curtis — traspaso

> Actualizado: 2026-12-09 · versión 16. Plan para salir de claude.ai: `MIGRACION_APPS_SCRIPT.md`. El estado de cada parte y la bitácora están en `CURTIS_PARTES.md`.

## Qué existe
- **Panel:** https://claude.ai/artifact/E4qZZG4D5jYK85Krv4WyHW — privado, solo el dueño lo lee y escribe.
- **Archivo fuente:** `tablero/curtis.html`. Publicar siempre este mismo archivo en ese mismo link.
- **Fuente de verdad:** el registro propio del panel (se escribe directo desde la página).
- **Capacidades de la página:** registro (`db`), Claude (`sample`, con herramientas e imágenes), conectores del dueño (`mcp`), almacén de archivos (`assets`, miniaturas y archivos sin Drive), permisos (`permissions`).
- **Conectores que usa (con la cuenta del dueño):**
  - Google Drive: `create_file` (carpetas y archivos), `search_files`, `update_file` (mover), `copy_file` (recopilar).
  - Google Calendar: `list_calendars` y `list_events` (por cada calendario activo), solo lectura. Las horas llegan en hora universal; el día se calcula en hora de Guatemala.
  - Zoho Books: `list_contacts`, `create_estimate` (borrador, con descuento), `create_invoice` (borrador), `list_invoices` (leer estado y saldo), `list_estimates` y `get_estimate` (v15, solo lectura: «Actualizar con Zoho»).
- **Librería:** jsPDF 2.5.1 (cdnjs) para el PDF de links, la propuesta de licencia y la cotización.
- **Zoho:** organización «CREATIF» `877643427` (Zoho Invoice, admin, GTQ, hora de Guatemala). Verificada el 2026-10-29: lista clientes y facturas con datos reales. La anterior, «Creatif» `914134862` (Zoho Books), tenía la prueba PREMIUM vencida y ya no se usa.
- **Carpetas que Curtis crea en Drive cuando hace falta:** «Curtis · Ilustraciones», «Curtis · Bandeja», «Curtis · Reuniones / AAAA-MM-DD — cita» y la de cada proyecto.

## Datos
- `items/*`: tipo (tarea | reunion | bitacora | meta-mes | meta-año) · titulo · estado (por hacer, en proceso, esperando, listo) · fecha (AAAA-MM-DD; meta-mes AAAA-MM; meta-año AAAA) · proyecto · seccion · prioridad (''|alta) · etiquetas · con_quien · notas · que_sigue · horas · subtareas[{id,texto,hecho}] · minutosFoco · chat[{rol,texto,at}] (máx 30) · acuerdosEnviados · gcalId (cita de Google Calendar) · padre (tarea dentro de otra) · tam (s|m|l, tamaño en Tarjetas, v14) · orden (orden en Tarjetas, v14) · avances[{fecha, at}] (v15, botón «Avancé») · prio (1-6, prioridad de la semana, v16) · abierto (pendiente que no se olvida, v16) · reunionId (tarea → su reunión) · origen ('curtis' si la creó Curtis, v9) · reunión: tareaId · notasHtml · carpetaId · carpetaUrl · carpetaNombre · adjuntos[{nombre,driveUrl,asset,thumb}] · enviados[pendientes ya pasados a tareas] · creado · actualizado · terminado
- `proyectos/*`: sitioUrl (v10) · contextoMd · contextoAnterior · contextoFecha · contextoUrl · consultas[{fecha,duda,qa[{q,a}],sugerencia}] (máx 10) · area · clienteId · nombre · icono · color · cliente · categoria · precio (cobro final) · entrega · estado (activo|pausa|terminado) · etiquetas · descripcion · driveUrl · driveFolderId · secciones[{id,nombre}] · cotizaciones[{numero,id,total,fecha,cliente}] (las de Zoho) · chat · ilustraciones[ids] · licencia{producto,n,exclusividad,duracion,territorio,tiraje,modelo,base,diseno,disenoMonto,mayorista,regaliaPct,fx,total,unico,fecha} · entregado · entregaUrl · entregaFolderId
- `servicios/*` (v6): titulo · subtitulo · grupo · precio · unidad · formato · tiempo · descripcion · creado · actualizado
- `cotizaciones/*` (v6): titulo · cliente · proyecto · fecha · validez (días) · contexto (de qué se trata) · lineas[{id, tipo: titulo|subtitulo|servicio|nota|descuento, texto, servicioId, nombre, cantidad, precio, unidad, formato, descripcion, modo: monto|pct, valor}] · notas · estado (borrador|enviada|aceptada|rechazada) · total · pdfUrl · creado · actualizado
- `areas/*` (v7): fijada (v9, área principal) · nombre · icono · color · descripcion · cliente · creado · actualizado
- `clientes/*` (v7): nombre · empresa · contacto · correo · telefono · notas · zohoId
- `facturas/*` (v7): numero (F-001…) · concepto · cotizacion · proyecto · cliente · clienteId · fecha · vence · total · moneda · estado (pendiente|pagada|anulada) · pagadoEl · saldo · parte (total|anticipo) · zohoId · zohoNumero · zohoEstado · fel (número FEL de la SAT, v8) · notas
- `suscripciones/*` (v7): nombre · monto · moneda (Q|US$) · frecuencia (mensual|anual) · categoria · desde · activa
- `movimientos/*` (v7): tipo (gasto|ingreso) · concepto · monto · moneda · fecha · categoria · proyecto
- `archivos/*` (v6): reunion (v7) · nombre · tipo · tamano · proyecto ('' = Bandeja) · driveId · driveUrl · asset (si se guardó en Curtis) · thumb · fecha · creado
- `ilustraciones/*`: titulo · thumb · driveId · driveUrl · archivo · ancho · alto · tema · anio · notas · estado
- `etiquetas/*`: nombre · color · icono
- `memoria/*`: tipo (precio|tiempo|horario|error|mejora|motivacion|pasos|cliente|otro) · texto · origen (auto|curtis|yo) · fecha · proyecto
- `ajustes/general`: horasMin · plantillaSecciones · plantillaCarpetas · plantillaEntrega · plantillaLicencia · checklistEntrega · plantillasCat · firma · zohoOrg · ilusFolderId · bandejaFolderId (v6) · factoresLicencia (v6: multiplicadores «de siempre») · tipoCambio (v7) · calendarios {id: true/false} (v8) · ultimaCopia · ultimaCopiaUrl (v8) · limites {yo[], curtis[]} · avisosAutoria (v9) · frasesPropias [{t, a}] (v15) · calc {meta, horasSemana, impuesto, tarifaManual} (v15) · catIgnorar [claves] (v15) · zohoLeido (v15) · prioridades [textos en orden] (v16) · presupuesto {gastos[{nombre, monto, cada: semana|mes|2meses|3meses|año, moneda, parte: 1|0.5}], ingresos[{nombre, monto, moneda, seguro, factura}], deudas[{nombre, saldo, moneda, tasa % mensual, minimo}], pagoDeuda, colchonMes, colchonMeta, impuesto} (v16)
- `zohocot/<estimate_id>` (v15, copia de lectura de Zoho): numero · cliente · clienteZoho · empresa · fecha · total · estado (draft|sent|accepted|invoiced…) · referencia · modificado · lineas[{nombre, descripcion, cantidad, precio, total}] · facturas[invoice_ids] · vence · leido
- `zohofac/<invoice_id>` (v15): numero · cliente · fecha · vence · total · saldo · estado · pagadoEl · leido
- `resumen/dia`, `frase/dia`: {fecha, texto, v15}
- `curtis/chat`: chat general

## Cómo está armado
- **Asana:** Mis tareas por tiempo, proyectos con secciones, lista y tablero, panel de detalle con pasos.
- **Notion:** proyectos en galería con ícono y color, propiedades editables, notas libres, plantillas.
- **TDAH:** resumen primero; «Ahora» muestra una sola cosa; foco con reloj; anotar sin decidir dónde; pasos chicos; festejo; estacionamiento de ardillas; todo se guarda solo.
- **Precios:** catálogo una sola vez → cotizaciones que se suman solas; Curtis escribe las descripciones.
- **Licencias:** base por ilustración × cantidad × multiplicadores editables (volumen, exclusividad, duración, territorio, tiraje), con mínimo y regalía editables. Capas: valores de Curtis ← «de siempre» del dueño ← los de esa propuesta.

## Reglas
- No se decide la fuente de un dato sin preguntarle al dueño.
- Nada se crea ni se mueve en Drive o Zoho sin que el dueño apruebe en la ventana de permiso. Nunca se borran archivos de Drive.
- Google Calendar solo se lee.
- Nada se borra sin confirmación del dueño.
- Probar antes de publicar; auditar el código antes de entregar.

## Pruebas
- Automáticas: `tablero/pruebas/run.js` (guardadas en el repo desde v16; correr desde `tablero/` con `node pruebas/run.js`): v16 22/22. Antes, en carpeta temporal: v15 206/206, v14 178/178, v9 142/142 y la de v4 31/31 sin regresiones.
- Real (de solo lectura, desde esta sesión): Google Calendar devuelve 5 calendarios, incluido el importado de iCloud «Diego - Disart» con sus citas. Drive `search_files` responde como el panel espera. Zoho `list_invoices` responde (todavía sin facturas).
- Falta la primera prueba real con Drive, Calendar y Zoho.

## Historial
- v1: escritura directa, estilo graffiti saturado.
- v2: diseño sobrio, guía, chat con Claude por tarea.
- v3: rehecho como Asana + Notion pensado para TDAH.
- v4: Curtis (estilo NatGeo, memoria, entregas).
- v5: ardilla, Google Calendar, ilustraciones y licencias.
- v6: Precios (catálogo y cotizaciones), multiplicadores de licencia editables, archivos, logo minimalista, frases estilo Jung.
- v7: Áreas, tareas dentro de tareas, reuniones conectadas con notas grandes, clientes, Dinero (facturas, cobros, suscripciones, gastos), jerarquía visual editorial.
- v8: simplificación (Inicio de 4 bloques, 5 pestañas en el celular, una sola forma de pasos y de cotizar), todos los calendarios de Google incluido iCloud, copia de seguridad en Drive, número FEL en facturas.
- v9: Curtis del proyecto (cuestionario y contexto .md), Curtis en Inicio, límites de autoría, área «Mi estudio», más colores y emojis, botón Actualizar.
- v10: diseño calmado (más aire, menos texto, secciones plegadas en el proyecto) y sitio web conectado al proyecto «Página web» (Wix «diegosamgt», id 8f33cf41-5d4e-4aa2-935b-9e8314b0b422).
- v11: Inicio en dos columnas, secciones plegables (se guardan en localStorage «plegados»), íconos de un color, contenido de «Mi estudio» cargado en el panel.
- v12: menú abajo o a la izquierda (localStorage «menuPos»), Inicio en una o dos columnas (localStorage «inicioCols», por defecto una).
- v13: Inicio con widgets (localStorage «widgets»: [{id, t: s|m|l}]), chat de Curtis con tono profesional, modelTier complex, MAX_CHAT 60, herramientas crear_cotizacion y crear_cotizacion_zoho en todos los chats.
- v14: Mis tareas con selección múltiple (estado, mandar a, borrar con confirmación), vista Tarjetas (tamaño chico/mediano/grande y arrastrar para ordenar; localStorage «tareasModo»), clic derecho en tareas, más jerarquía de letra (Atrasadas, Hoy y Próximos 3 días más grandes), tareas estancadas (abiertas sin moverse hace más de 10 días y creadas hace más de 14, o vencidas hace 7+) con aviso en Mis tareas, en Inicio, al Actualizar y en el contexto de Curtis; botón de mensaje positivo en todas las vistas.
- v15: sendero de avance (tareas con pasos) y botón «Avancé»; frases solo con autor verificable (Jung, Dhammapada, Dalai Lama, Thich Nhat Hanh) + tus frases + recordatorios de respirar y naturaleza; barra lateral con títulos y subtítulos; paleta más terrosa; selección tipo Gmail; Atrasadas, Hoy, Próximos 3 días y Tu calendario como bloques movibles (localStorage «bloquesTareas»: [{id, w: full|half, v: lista|tarjetas}]); calendario en Mis tareas y Registro; Dinero lee Zoho (por cobrar con factura final, borradores aparte, alertas de propuestas rápidas); Registro → Lo que cobré; Actualizar catálogo; Calculadora (tiempo y mural); Proyectos con destacados, áreas como títulos y pausados en lista.
- v16: prioridades de la semana (widget arriba en Inicio y bloque arriba en Mis tareas; cada tarea elige su prioridad), pendientes abiertos que no se olvidan, Dinero → Presupuesto (gastos con frecuencia y «a medias», seguro contra posible, impuesto, deuda con tasa, plan de pago con intereses, lecciones 📘), Curtis con rol de asesor y maestro financiero que encarrila con las prioridades.
