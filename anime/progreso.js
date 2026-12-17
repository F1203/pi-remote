// Progreso de los videos; lo usan los modos anime y pelis. El reproductor (en un iframe) informa cómo va
// por la extensión (content.js): una vez por segundo y enseguida al pausar, saltar o terminar.
'use strict';
const Progreso = (() => {
  const REINTENTOS = 6;

  // Vista: solo falta lo que no se mira. En un episodio, el ending (2½ min; en los cortos, el último
  // 10 %); en una película (1 h o más), los créditos (de 7 a 8 min según lo que dure)
  function terminado(t, d) {
    if (!(d > 0)) return false;
    const margen = d < 900 ? d * 0.1 : d < 3600 ? 150 : Math.max(420, Math.min(480, d * 0.07));
    return d - t <= margen;
  }

  // Antes de cargar un iframe: desde qué segundo tiene que seguir
  function preparar(v, desde) {
    Object.assign(v, { desde: desde || 0, enLugar: !desde, intentos: 0, pedido: 0, cargado: performance.now(), ultimo: null });
  }

  // Un aviso del reproductor. Devuelve si cuenta: mientras no se llegó a donde había quedado, el
  // 0:00 del arranque (o una publicidad) no puede pisar lo guardado
  function recibir(v, p, irA) {
    const ahora = performance.now();
    if (!v.cargado || ahora - v.cargado < 300 || !(p.d > 0)) return false; // del iframe anterior, o sin video
    if (!v.enLugar) {
      if (p.d < v.desde) return false;
      if (p.t < v.desde - 5 && v.intentos < REINTENTOS) {
        if (ahora - v.pedido > 2000) { v.pedido = ahora; irA(v.desde, !v.intentos++); }
        return false;
      }
      v.enLugar = true;
    }
    v.ultimo = { t: p.t, d: p.d, quieto: p.quieto ?? p.paused, cuando: ahora };
    return true;
  }

  // El segundo exacto de ahora: el último aviso más lo que pasó desde entonces
  function posicion(v) {
    const u = v.ultimo;
    if (!u) return null;
    const t = u.quieto ? u.t : Math.min(u.d, u.t + Math.min(1.5, (performance.now() - u.cuando) / 1000));
    return { t: Math.floor(t), d: Math.round(u.d) };
  }

  // Guardados de a uno y en orden: que una respuesta vieja no pise a una nueva
  function cola(api, alLlegar) {
    let cadena = Promise.resolve(), pendientes = 0, cerrando = false;
    const guardar = (q) => {
      if (cerrando) { // se cierra la página: mandarlo ya, aunque no se vea la respuesta
        fetch('api/guardar?' + new URLSearchParams(q), { keepalive: true }).catch(() => {});
        return Promise.resolve();
      }
      pendientes++;
      cadena = cadena.then(async () => {
        try {
          const r = await api('guardar', q, { signal: AbortSignal.timeout(8000) });
          if (r.estado && pendientes === 1) alLlegar(r.estado);
        } catch (e) { console.warn('guardar', e); }
        pendientes--;
      });
      return cadena;
    };
    // Esperar a que esté guardado lo pendiente (sin demorar la pantalla si el servidor no contesta)
    const listo = () => Promise.race([cadena, new Promise((r) => setTimeout(r, 1000))]);
    const alCerrar = (fn) => {
      window.addEventListener('pagehide', () => { cerrando = true; fn(); });
      window.addEventListener('pageshow', () => { cerrando = false; });
      document.addEventListener('visibilitychange', () => { if (document.hidden) fn(); });
    };
    return { guardar, listo, alCerrar };
  }

  return { terminado, preparar, recibir, posicion, cola };
})();
