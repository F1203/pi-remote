// Calificación (★) en las tarjetas; lo usan los modos anime y pelis. Los listados no traen la nota:
// cuando una tarjeta está por verse se pide al servidor (notas.py, que las recuerda) y se agrega.
'use strict';
(() => {
  const POR_PEDIDO = 6;
  const A_LA_VEZ = 2; // pedidos juntos: que no demoren a los de la página
  const notas = new Map(); // slug -> nota (null = no tiene)
  const cola = new Map(); // slug -> una tarjeta que la espera
  const pidiendo = new Set();
  let enCurso = 0, reloj = 0;

  const slugDe = (t) => t.dataset.serie || t.dataset.slug;
  // En la página de una serie, sus episodios no repiten la nota (ya está arriba)
  const SEL = ':is(#pantalla, #f-filas) .tarjeta:is([data-serie], [data-slug])';
  const lleva = (t) => !t.closest('[data-fila="eps"], [data-fila="f-eps"]');

  function poner(t, nota) {
    const img = t.querySelector('.img');
    if (!nota || !img || img.querySelector('.nota')) return;
    img.insertAdjacentHTML('beforeend', `<span class="insignia nota">★ ${Number(nota).toFixed(1)}</span>`);
  }

  async function pedir() {
    if (enCurso >= A_LA_VEZ) return;
    const slugs = [];
    for (const [slug, t] of cola) {
      if (slugs.length >= POR_PEDIDO) break;
      cola.delete(slug);
      if (t.isConnected) slugs.push(slug); // si ya se fue a otra página, no hace falta
    }
    if (!slugs.length) return;
    enCurso++;
    slugs.forEach((s) => pidiendo.add(s));
    pedir();
    try {
      const r = await fetch('api/notas?' + new URLSearchParams({ slugs: slugs.join(',') }));
      if (r.ok) {
        for (const [slug, nota] of Object.entries(await r.json())) notas.set(slug, nota);
        document.querySelectorAll(SEL).forEach((t) => { if (lleva(t)) poner(t, notas.get(slugDe(t))); });
      }
    } catch (e) { console.warn('notas', e); }
    slugs.forEach((s) => pidiendo.delete(s));
    enCurso--;
    pedir();
  }

  const aLaVista = new IntersectionObserver((entradas) => {
    for (const { isIntersecting, target } of entradas) {
      if (!isIntersecting) continue;
      aLaVista.unobserve(target);
      const slug = slugDe(target);
      if (!notas.has(slug) && !pidiendo.has(slug)) cola.set(slug, target);
    }
    clearTimeout(reloj); reloj = setTimeout(pedir, 100);
  }, { rootMargin: '300px' });

  const vistas = new WeakSet();
  const obs = new MutationObserver(() => {
    document.querySelectorAll(SEL).forEach((t) => {
      if (vistas.has(t) || !lleva(t)) return;
      vistas.add(t);
      if (notas.has(slugDe(t))) poner(t, notas.get(slugDe(t))); else aLaVista.observe(t);
    });
  });
  for (const id of ['pantalla', 'f-filas']) obs.observe(document.getElementById(id), { childList: true, subtree: true });
})();
