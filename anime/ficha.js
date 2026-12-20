// Al salir de pantalla completa (botón «Completa» del celular): el video se achica arriba a la izquierda,
// al lado van los datos y debajo, filas para elegir (episodios, recomendaciones). Lo usan los tres modos.
// El iframe no se mueve de lugar en la página (se recargaría): solo cambia de tamaño con el CSS.
// Usa lo común de cada app.js (foco, enfocar, filaDe, memoFila…), que le dice qué mostrar.
'use strict';
const Ficha = (() => {
  const rep = document.getElementById('reproductor');
  rep.insertAdjacentHTML('beforeend', `<div id="ficha">
    <div id="f-arriba" data-fila="f-arriba">
      <div id="f-video" data-f data-k="f-video" data-accion="f-completa"></div>
      <div id="f-info"></div>
    </div>
    <div id="f-filas"></div></div>`);
  const ficha = document.getElementById('ficha'), video = document.getElementById('f-video');
  const info = document.getElementById('f-info'), filas = document.getElementById('f-filas');
  let datos = null;   // () => {titulo, etiquetas: [], texto, botones: html, filas: html} de lo que se está viendo
  let abierta = false, textoAbierto = false, htmlFilas = null;

  const boton = (k, accion, texto, { clase = '', attrs = '' } = {}) =>
    `<button class="boton ${clase}" data-f data-k="${esc(k)}" data-accion="${accion}" ${attrs}>${esc(texto)}</button>`;

  function pintar() {
    if (!abierta) return;
    const d = datos();
    const k = foco && ficha.contains(foco) ? foco.dataset.k : null, enFila = k && filaDe(foco).dataset.fila;
    info.innerHTML = `<h1>${esc(d.titulo)}</h1>
      <div class="etiquetas">${d.etiquetas.filter(Boolean).map((x) => `<span>${esc(x)}</span>`).join('')}</div>
      ${d.texto ? `<p class="${textoAbierto ? 'entero' : ''}" data-k="f-texto" data-accion="f-texto">${esc(d.texto)}</p>` : ''}
      <div class="botones">${boton('f-completa', 'f-completa', '⛶ Pantalla completa', { clase: 'principal' })}${d.botones}</div>`;
    const p = info.querySelector('p');
    if (p && (textoAbierto || p.scrollHeight > p.clientHeight + 4)) p.setAttribute('data-f', ''); // no entra: OK lo abre entero
    if (d.filas !== htmlFilas) pintarFilas(htmlFilas = d.filas);
    if (k && !foco.isConnected) {
      enfocar(ficha.querySelector(`[data-fila="${CSS.escape(enFila)}"] [data-f][data-k="${CSS.escape(k)}"]`) || video, { suave: false });
    }
  }
  // Las filas quedan corridas donde estaban; las nuevas, en lo que se está viendo ([data-actual])
  function pintarFilas(html) {
    const clave = (c) => c.dataset.fila + '|' + (c.firstElementChild ? c.firstElementChild.dataset.k : '');
    const antes = new Map([...filas.querySelectorAll('.fila-items, .chips')].map((c) => [clave(c), c.scrollLeft]));
    filas.innerHTML = html;
    filas.querySelectorAll('.fila-items, .chips').forEach((c) => {
      const actual = c.querySelector('[data-actual]');
      if (antes.has(clave(c))) c.scrollLeft = antes.get(clave(c));
      else if (actual) c.scrollLeft += actual.getBoundingClientRect().left - c.getBoundingClientRect().left - c.clientWidth * 0.06;
      if (actual) memoFila.set(c.dataset.fila, actual); // al bajar a la fila se empieza por ahí
    });
  }

  function abrir() {
    abierta = true; textoAbierto = false; htmlFilas = null;
    document.body.classList.add('ficha');
    rep.scrollTop = 0;
    pintar();
    enfocar(video, { suave: false });
  }
  function cerrar() {
    if (!abierta) return;
    abierta = false;
    document.body.classList.remove('ficha');
    rep.scrollTop = 0;
    info.innerHTML = filas.innerHTML = '';
    enfocar(null);
  }
  // Que se vea lo elegido: la fila entera con su título o, en las grillas, la tarjeta
  function mostrar(el, suave) {
    if (!abierta || !ficha.contains(el)) return;
    const behavior = suave ? 'smooth' : 'auto';
    if (filaDe(el).id === 'f-arriba') { rep.scrollTo({ top: 0, behavior }); return; }
    const r = (filaDe(el).hasAttribute('data-grilla') ? el : el.closest('.fila') || filaDe(el)).getBoundingClientRect();
    const margen = innerHeight * 0.04;
    if (r.top < margen || r.height > innerHeight - margen * 2) rep.scrollBy({ top: r.top - margen, behavior });
    else if (r.bottom > innerHeight - margen) rep.scrollBy({ top: r.bottom - innerHeight + margen, behavior });
  }
  // Atrás: primero vuelve arriba, al video
  function subir() {
    if (!abierta || rep.scrollTop < 10) return false;
    enfocar(video);
    return true;
  }

  // ----- Sinopsis largas: las de la ficha y las de las páginas (portada, detalle, canal de YouTube) -----
  // Las que no entran se pueden elegir con la cruceta; OK las abre enteras y OK o Atrás las achica
  const pantalla = document.getElementById('pantalla');
  new MutationObserver(() => {
    pantalla.querySelectorAll('.hero p, .detalle .sinopsis, .canal-cab p').forEach((p) => {
      if (p.dataset.k || p.scrollHeight <= p.clientHeight + 4) return;
      Object.assign(p.dataset, { f: '', k: 'sinopsis', fila: 'sinopsis', accion: 'f-texto' });
    });
  }).observe(pantalla, { childList: true, subtree: true });

  const techo = () => (abierta ? 0 : document.getElementById('barra').offsetHeight) + 20;
  const correr = (top) => (abierta ? rep : window).scrollBy({ top, behavior: 'smooth' });
  const enTexto = () => !!foco && foco.isConnected && foco.dataset.accion === 'f-texto' && foco.classList.contains('entero');
  function alternarTexto() {
    if (abierta) { textoAbierto = !textoAbierto; pintar(); return; }
    if (!foco.classList.toggle('entero')) { enfocar(foco); return; }
    const r = foco.getBoundingClientRect(), falta = r.bottom - innerHeight + 40;
    if (falta > 0) correr(Math.min(falta, r.top - techo())); // que se lea desde el principio
  }
  // Atrás con el texto abierto: achicarlo
  function cerrarTexto() {
    if (!enTexto()) return false;
    alternarTexto();
    return true;
  }
  // ↑/↓ en un texto más alto que la pantalla: primero se corre el texto
  function correrTexto(dir) {
    if (!enTexto() || (dir !== 'up' && dir !== 'down')) return false;
    const r = foco.getBoundingClientRect();
    const falta = dir === 'down' ? r.bottom - innerHeight + 20 : techo() - r.top;
    if (falta < 5) return false;
    correr(Math.min(falta + 20, innerHeight * 0.5) * (dir === 'down' ? 1 : -1));
    return true;
  }

  return { configurar: (fn) => { datos = fn; }, abierta: () => abierta, video, boton, pintar, abrir, cerrar, mostrar, subir, alternarTexto, cerrarTexto, correrTexto };
})();
