/* nAIhual · esquinas medidas del centro de Antigua (calle, avenida, punto del GPS promediado, foto y rótulo).
   Las miden los agentes caminando (modo campo); quedan privadas hasta revisarlas con Claude («leé la caminata»)
   y solo las aprobadas se cargan aquí (node herramientas/caminata.mjs aprobar …). Con ellas el GPS ubica a la persona sobre el mapa dibujado.
   Campos: calle (número), avenida (número), lat, lng, acc (metros), rotulo (tal como está escrito, o vacío), foto (enlace), fecha, de. */
window.NAIHUAL_ESQUINAS = [];
