// Listas personalizadas («Viendo», «Pendientes» y las que se creen); lo usan los modos anime y pelis.
// Usa lo común de cada app.js (estado, guardar, el menú de opciones, refrescar…), que le dice cómo se
// dibuja una tarjeta y cuál es su página de listas.
'use strict';
const Listas = (() => {
  let cfg = {};        // {tarjeta(s), base: '#/lista'}
  let escribiendo = null; // el cuadro del nombre: {con: título a agregar} o {id: lista a renombrar}
  let cambios = false; // en el menú se tocó algo: redibujar la página al cerrarlo

  const todas = () => estado.listas || [];
  const una = (id) => todas().find((l) => l.id === id);
  const items = (l) => Object.entries(l.items).sort((a, b) => b[1].fecha - a[1].fecha).map(([slug, v]) => ({ ...v, slug }));
  const cuantos = (l) => Object.keys(l.items).length;
  const datos = (d) => ({ slug: d.slug, id: d.id || '', title: d.title || '', img: d.img || '', url: d.url || '' });
  const dir = (l) => '#/listas/' + encodeURIComponent(l.id);

  // ---------- Páginas ----------
  // Una fila por lista (en el inicio, solo las que tienen algo)
  const filas = ({ vacias = false } = {}) => todas().filter((l) => vacias || cuantos(l)).map((l) =>
    `<section class="fila"><h2>${esc(l.nombre)}<small>${cuantos(l)}</small></h2>${cuantos(l)
      ? `<div class="fila-items" data-fila="l-${esc(l.id)}">${items(l).slice(0, 20).map(cfg.tarjeta).join('')}</div>`
      : '<div class="vacio">Vacía. Mantené OK sobre un título y elegí «☰ Listas…».</div>'}</section>`).join('');
  const botones = () => `<div class="botones mis-listas" data-fila="listas">${todas().map((l) =>
    `<button class="boton" data-f data-k="l:${esc(l.id)}" data-ir="${esc(dir(l))}">${esc(l.nombre)} · ${cuantos(l)}</button>`).join('')}
    <button class="boton" data-f data-k="l:nueva" data-accion="l-nueva">+ Nueva lista</button></div>`;
  // En la página de un título: en qué listas está
  const boton = (slug) => {
    const en = todas().filter((l) => slug in l.items).map((l) => l.nombre);
    return `<button class="boton ${en.length ? 'marcado' : ''}" data-f data-k="a:listas" data-accion="l-menu">${en.length ? '✓ ' + esc(en.join(', ')) : '☰ Listas'}</button>`;
  };
  async function pagina(pant, r) {
    const l = una(r.p[1]);
    if (!l) { pant.innerHTML = '<div class="estado">Esa lista ya no existe.</div>' + botones(); return; }
    const b = (acc, t) => `<button class="boton" data-f data-k="${acc}" data-accion="${acc}" data-lista="${esc(l.id)}">${t}</button>`;
    pant.innerHTML = `<h1 class="titulo-lista">${esc(l.nombre)}<small>${cuantos(l)} título${cuantos(l) === 1 ? '' : 's'}</small></h1>
      <div class="botones mis-listas" data-fila="acciones">${b('l-nombre', 'Cambiar nombre')}${todas()[0] !== l ? b('l-subir', '↑ Subir') : ''}${b('l-borrar', 'Borrar lista')}</div>
      ${cuantos(l) ? `<div class="grilla" data-fila="l-${esc(l.id)}" data-grilla>${items(l).map(cfg.tarjeta).join('')}</div>`
        : '<div class="vacio">Vacía. Mantené OK sobre un título y elegí «☰ Listas…».</div>'}`;
  }

  // ---------- Menú ----------
  function pintar(titulo, sub, html) {
    $('#m-titulo').textContent = titulo;
    $('#m-sub').textContent = sub;
    $('#m-opciones').innerHTML = html;
    clearTimeout(ocultarT);
    $('#menu').classList.add('abierto');
  }
  const opcion = (i, acc, texto, { clase = '', lista = '' } = {}) =>
    `<div data-fila="m${i}"><button class="boton ${clase}" data-f data-accion="${acc}" data-lista="${esc(lista)}">${esc(texto)}</button></div>`;

  // Las listas, con ✓ en las que tienen el título: OK lo pone o lo saca
  function elegir(conFoco = 0) {
    const ls = todas();
    pintar(menuDe.title || menuDe.slug, 'OK lo agrega o lo quita de la lista', ls.map((l, i) => {
      const en = menuDe.slug in l.items;
      return opcion(i, 'l-item', (en ? '✓ ' : '+ ') + l.nombre, { clase: en ? 'marcado' : '', lista: l.id });
    }).join('') + opcion(ls.length, 'l-nueva', '+ Nueva lista…') + opcion(ls.length + 1, 'm-cerrar', 'Listo'));
    const bs = document.querySelectorAll('#m-opciones [data-f]');
    enfocar(bs[Math.min(conFoco, bs.length - 1)]);
  }
  // El cuadro para escribir el nombre (abre el teclado del celular)
  function pedirNombre(que, titulo, valor) {
    escribiendo = que;
    pintar(titulo, 'Escribí el nombre con el teclado del celular y dale OK', `<div data-fila="m0"><input id="l-texto" data-f type="text" maxlength="40" autocomplete="off" placeholder="Nombre de la lista" value="${esc(valor)}"></div>`
      + opcion(1, 'l-guardar', 'Guardar', { clase: 'principal' }) + opcion(2, 'm-cerrar', 'Cancelar'));
    const inp = $('#l-texto');
    enfocar(inp); inp.focus(); inp.select();
    return { editable: true };
  }
  // Desde un botón de la página (no desde el menú): no hay ningún título elegido
  function desdePagina() {
    if (menuAbierto()) return false;
    menuDe = null; focoAntes = foco;
    return true;
  }

  function cerrar() {
    const d = menuDe || {}, habia = cambios;
    cambios = false; escribiendo = null;
    if (document.activeElement && document.activeElement.tagName === 'INPUT') document.activeElement.blur();
    cerrarMenu();
    if (!habia || viendo) return;
    const el = d.el || focoAntes, f = el && el.isConnected && filaDe(el);
    if (menuDe) menuDe.el = el; else menuDe = { el };
    // Si se sacó de la lista en la que estaba parado, el foco va a la tarjeta de al lado
    const l = f && f.dataset.fila.startsWith('l-') && una(f.dataset.fila.slice(2));
    refrescar(!!(l && d.slug && !(d.slug in l.items)));
  }

  function hacer(acc, el) {
    const id = el && el.dataset.lista;
    if (acc === 'l-menu') {
      if (!menuAbierto()) abrirMenu();
      if (menuDe && menuAbierto()) elegir();
      return {};
    }
    if (acc === 'l-item') {
      const l = una(id), d = menuDe;
      if (!l || !d) return {};
      const i = todas().indexOf(l), on = !(d.slug in l.items);
      guardar({ accion: 'l-item', lista: id, on: on ? 1 : 0, ...datos(d) }).then(() => {
        cambios = true;
        if (menuDe === d && menuAbierto() && !escribiendo) elegir(i);
      });
      return {};
    }
    if (acc === 'l-nueva') {
      const con = desdePagina() ? null : menuDe;
      return pedirNombre({ con }, 'Nueva lista', '');
    }
    if (acc === 'l-nombre') { desdePagina(); return pedirNombre({ id }, 'Cambiar nombre', una(id).nombre); }
    if (acc === 'l-guardar') {
      const nombre = $('#l-texto').value.trim(), q = escribiendo;
      if (!nombre) { toast('Escribí un nombre'); return {}; }
      if (!q) return {};
      escribiendo = null;
      guardar(q.id ? { accion: 'l-nombre', lista: q.id, nombre } : { accion: 'l-nueva', nombre, ...(q.con ? datos(q.con) : {}) }).then(() => {
        toast(q.id ? 'Nombre cambiado' : q.con ? `Agregado a «${nombre}»` : `Lista «${nombre}» creada`);
        cambios = true;
        cerrar();
      });
      return {};
    }
    if (acc === 'l-subir') {
      guardar({ accion: 'l-subir', lista: id }).then(() => { toast('Ahora está más arriba'); menuDe = { el }; refrescar(false); });
      return {};
    }
    if (acc === 'l-borrar') {
      desdePagina();
      const l = una(id), n = cuantos(l);
      pintar(`¿Borrar «${l.nombre}»?`, n ? `Tiene ${n} título${n === 1 ? '' : 's'}. No se borra lo visto ni el progreso.` : 'Está vacía.',
        opcion(0, 'm-cerrar', 'Cancelar', { clase: 'principal' }) + opcion(1, 'l-borrar-si', 'Borrar', { lista: id }));
      enfocar($('#m-opciones [data-f]'));
      return {};
    }
    if (acc === 'l-borrar-si') {
      cerrarMenu();
      guardar({ accion: 'l-borrar', lista: id }).then(() => {
        toast('Lista borrada');
        history.replaceState(history.state, '', cfg.base);
        render();
      });
      return {};
    }
    return {};
  }

  return { configurar: (c) => { cfg = c; }, filas, botones, boton, pagina, cerrar, hacer };
})();
