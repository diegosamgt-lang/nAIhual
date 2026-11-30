/* nAIhual · calles caminadas y aprobadas (A65, FIJA 30-nov).
   Las camina un agente con el modo campo; Claude arma la página de revisión con «leé la caminata»
   (node herramientas/caminata.mjs pagina …) y solo lo que el agente aprueba se carga aquí
   (node herramientas/caminata.mjs aprobar …). Con estas calles el mapa crece más allá de la cuadrícula.
   Nunca se inventan calles ni se copian de otros mapas (OpenStreetMap no va).
   Campos: id, nombre (como dice el rótulo, o vacío), pts ([lat, lng] en orden), fecha, fuente («caminata»), de («agente», sin nombres). */
window.NAIHUAL_CALLES = [];
