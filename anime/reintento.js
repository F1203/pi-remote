// Común a anime, YouTube y pelis: la pantalla de error («No se pudo conectar…») se reintenta sola.
// Al encender la Pi, Brave abre antes de que haya Wi-Fi. Los primeros intentos son seguidos; si no
// era eso, se espacian para no insistirle al sitio.
const Reintento = (() => {
  let t = 0, n = 0;
  return {
    // libre(): si se puede rehacer la pantalla sin molestar; si no, se espera a la próxima
    programar(reintentar, libre) {
      clearTimeout(t);
      const ms = n < 15 ? 2000 : 15000;
      const probar = () => {
        if (!libre()) { t = setTimeout(probar, ms); return; }
        n++; reintentar();
      };
      t = setTimeout(probar, ms);
    },
    cancelar() { clearTimeout(t); },     // se va a mostrar otra pantalla
    listo() { clearTimeout(t); n = 0; }, // cargó bien
  };
})();
