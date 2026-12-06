/* Logros y recompensas de nAIhual (5.8, En prueba para agentes; A72 y A73).
   Lista simple para que Diego la complete: cada logro se gana UNA sola vez (no infinitos).
   tipo: metros (caminados con «Caminar») · minutos (caminando, con tope por día) · lugares (cuántos conociste)
         cultura (lugares de cultura o ruinas que conociste) · lugar (uno en particular, por su id del catálogo)
         pin · esquina · calle (dibujada) · calles (calles que se pintaron al caminarlas) · recorrido (mandado a revisar)
   meta: cuánto hace falta. puntos: lo que da. Los niveles son de 100 puntos.
   ❓ Los puntos de distancia y tiempo son una primera propuesta de Claude: Diego los ajusta aquí. */
window.NAIHUAL_LOGROS_REGLAS = {
  puntosNivel: 100,       // cada nivel = 100 puntos
  porLugar: 2,            // cada lugar nuevo que conocés (una vez por lugar)
  culturaVale: 2,         // cultura y ruinas valen doble
  topeMinutosDia: 60      // el tiempo cuenta solo caminando, hasta 60 minutos por día
};
window.NAIHUAL_LOGROS = [
  { id: 'm10', tipo: 'metros', meta: 10, puntos: 2, titulo: 'Primeros 10 metros', en: 'First 10 meters' },
  { id: 'm25', tipo: 'metros', meta: 25, puntos: 2, titulo: '25 metros', en: '25 meters' },
  { id: 'm50', tipo: 'metros', meta: 50, puntos: 3, titulo: '50 metros', en: '50 meters' },
  { id: 'm100', tipo: 'metros', meta: 100, puntos: 5, titulo: '100 metros: una cuadra', en: '100 meters: one block' },
  { id: 'm200', tipo: 'metros', meta: 200, puntos: 5, titulo: '200 metros', en: '200 meters' },
  { id: 'm500', tipo: 'metros', meta: 500, puntos: 10, titulo: 'Medio kilómetro', en: 'Half a kilometer' },
  { id: 'm1000', tipo: 'metros', meta: 1000, puntos: 15, titulo: 'Un kilómetro', en: 'One kilometer' },
  { id: 'm3000', tipo: 'metros', meta: 3000, puntos: 25, titulo: 'Tres kilómetros', en: 'Three kilometers' },
  { id: 'lugar1', tipo: 'lugares', meta: 1, puntos: 2, titulo: 'Tu primer lugar', en: 'Your first place' },
  { id: 'parque', tipo: 'lugar', lugar: 'parque', meta: 1, puntos: 2, titulo: 'Conociste el Parque Central', en: 'You visited Parque Central' },
  { id: 'catedral', tipo: 'lugar', lugar: 'catedral', meta: 1, puntos: 2, titulo: 'Conociste la Catedral', en: 'You visited the Cathedral' },
  { id: 'cultura3', tipo: 'cultura', meta: 3, puntos: 5, titulo: 'Tres lugares de cultura', en: 'Three culture spots' },
  { id: 'pin1', tipo: 'pin', meta: 1, puntos: 2, titulo: 'Tu primer pin', en: 'Your first pin' },
  { id: 'esquina1', tipo: 'esquina', meta: 1, puntos: 2, titulo: 'Tu primera esquina marcada', en: 'Your first marked corner' },
  { id: 'calles1', tipo: 'calles', meta: 1, puntos: 2, titulo: 'Pintaste tu primera calle', en: 'You painted your first street' },
  { id: 'calles10', tipo: 'calles', meta: 10, puntos: 5, titulo: 'Diez calles pintadas', en: 'Ten streets painted' },
  { id: 'dibujo1', tipo: 'calle', meta: 1, puntos: 2, titulo: 'Dibujaste una calle', en: 'You drew a street' },
  { id: 't10', tipo: 'minutos', meta: 10, puntos: 2, titulo: '10 minutos caminando', en: '10 minutes walking' },
  { id: 't30', tipo: 'minutos', meta: 30, puntos: 5, titulo: '30 minutos caminando', en: '30 minutes walking' },
  { id: 't60', tipo: 'minutos', meta: 60, puntos: 10, titulo: 'Una hora caminando', en: 'One hour walking' },
  { id: 'recorrido1', tipo: 'recorrido', meta: 1, puntos: 2, titulo: 'Mandaste tu recorrido', en: 'You sent your walk' }
];
