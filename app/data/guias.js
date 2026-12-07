/* nAIhual · ramas de los guardianes y perfiles del visitante.
   Se edita aquí, no en el programa.

   ramas: de qué habla cada guardián primero y de dónde salen sus ideas en «Hoy te sugiere…».
   - tema: su rama, en pocas palabras (también se la dice a Claude).
   - voz: cómo arranca su idea.
   - cats: categorías del catálogo donde busca primero.
   - consejos: «cultura» (los consejos culturales), «costumbre» (los prácticos) o una lista de ids de consejos.
   - playlists: true = también propone playlists a pie.

   perfiles: los interruptores de «¿Cómo venís a Antigua?». Cambian qué se muestra primero, nunca el trato (B3).
   enfoque: cómo recomienda nAIhual a quien tiene ese perfil (se lo dice a Claude). Desde el 7-dic son 6, en dos grupos: «Estoy de visita» y «Vivo aquí».
   «Agente» no está aquí: necesita permiso y cuenta propia (capa 3). */
window.NAIHUAL_GUIAS = {
  ramas: {
    noj: { tema: { es: 'historia, cultura y el porqué de las cosas', en: 'history, culture and the why of things' }, voz: { es: 'Para entender Antigua:', en: 'To understand Antigua:' }, cats: ['cultura'], consejos: 'cultura' },
    iq: { tema: { es: 'primeros pasos, pausas, cafés, eventos y fiestas', en: 'first steps, breaks, cafés, events and festivities' }, voz: { es: 'Un primer paso:', en: 'A first step:' }, cats: ['cafe', 'parque', 'hospedaje'], consejos: 'costumbre' },
    kej: { tema: { es: 'rutas a pie, naturaleza, mercados y cuidarse', en: 'walking routes, nature, markets and staying safe' }, voz: { es: 'Un camino en orden:', en: 'A path in order:' }, cats: ['parque', 'cultura'], playlists: true },
    e: { tema: { es: 'artesanos, comida con carácter, pan y noche, comunidades', en: 'artisans, food with character, bread and night, communities' }, voz: { es: 'Directo a lo bueno:', en: 'Straight to the good stuff:' }, cats: ['comida', 'postres', 'noche'] }
  },
  perfiles: [
    // 5.13 (Diego, 7-dic): 6 perfiles en dos grupos. «como» = a qué perfil de antes se parece para elegir contenido. Solo cambian qué se muestra primero (B3).
    { id: 'turista', grupo: 'visita', label: { es: 'Turista', en: 'Tourist' }, que: { es: 'de visita unos días, de Guatemala o de otro país', en: 'visiting for a few days, from Guatemala or abroad' },
      enfoque: { es: 'Contexto y respeto: de quién es, desde cuándo, cómo portarse. Que conozca más del país y lo local antes que lo comercial, con hechos (familiar, desde cuándo, si es cadena) y sin juzgar.', en: 'Context and respect: whose it is, since when, how to behave. Local and traditional before commercial, with facts and no judging.' } },
    { id: 'mochilero', grupo: 'visita', label: { es: 'Mochilero', en: 'Backpacker' }, que: { es: 'con poco presupuesto y más tiempo', en: 'on a small budget with more time' },
      enfoque: { es: 'Hostales, fiestas y actividades, lo que cuesta poco o nada. Sin afirmar precios: «confirmalo».', en: 'Hostels, parties and activities, what costs little or nothing. Never state prices: «check it».' } },
    { id: 'seguido', grupo: 'visita', como: ['turista'], label: { es: 'Vengo seguido', en: 'I come often' }, que: { es: 'ya conocés lo básico', en: 'you already know the basics' },
      enfoque: { es: 'Ya conoce lo básico: lo nuevo y lo menos conocido, con hechos. No le repitás lo esencial.', en: 'Knows the basics: what is new and less known, with facts. Skip the essentials.' } },
    { id: 'local', grupo: 'vivo', label: { es: 'Soy de Antigua', en: 'I’m from Antigua' }, que: { es: 'nací aquí o mi familia es de aquí', en: 'born here or my family is from here' },
      enfoque: { es: 'Motivalo a crear experiencias culturales para los visitantes y a apoyar el desarrollo de su comunidad: tours, talleres, artesanía. Dale tips para recibir bien. No le expliqués lo básico.', en: 'Encourage them to create cultural experiences for visitors and support community development: tours, workshops, crafts. Give hosting tips. Skip the basics.' } },
    { id: 'residente_gt', grupo: 'vivo', como: ['local'], label: { es: 'Vivo aquí, soy de Guatemala', en: 'I live here, from Guatemala' }, que: { es: 'de otro lugar del país', en: 'from elsewhere in the country' },
      enfoque: { es: 'Vive en Antigua pero no es de aquí: lo de comunidad, mercados, artesanía y lo que recomiendan los vecinos; invitalo a apoyar lo local y respetar las costumbres. No le expliqués lo básico.', en: 'Lives in Antigua but is not from here: community, markets, crafts and what neighbors recommend; invite them to support local and respect customs. Skip the basics.' } },
    { id: 'residente_int', grupo: 'vivo', como: ['local'], label: { es: 'Vivo aquí, soy de otro país', en: 'I live here, from another country' }, que: { es: 'residente de otro país', en: 'resident from abroad' },
      enfoque: { es: 'Vive en Antigua y viene de otro país: comunidad, mercados, artesanía y costumbres con contexto, sin juzgar; invitalo a apoyar lo local. No le expliqués lo básico.', en: 'Lives in Antigua, from abroad: community, markets, crafts and customs with context, no judging; invite them to support local. Skip the basics.' } }
  ]
};
