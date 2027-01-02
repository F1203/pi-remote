# Pi Remote

Control remoto de la Raspberry Pi desde el celular: trackpad, teclado, atajos de Brave, volumen y modo reposo.

## Dos formas de conectarse

- **Bluetooth (recomendada):** abrir https://f1203.github.io/pi-remote/ en Chrome para Android y, desde el menú, elegir *Agregar a pantalla principal*. No depende de la IP ni de la red WiFi.
  La primera vez se elige «Pi Remote» en la lista y se escribe el código de 6 dígitos que aparece en la pantalla de la Raspberry. Después reconecta solo.
- **WiFi:** `http://<ip-de-la-pi>:8080` o `http://raspberry.local:8080`, igual que antes.

## Archivos

- `server.py`: servidor (WebSocket + HTTP en el puerto 8080). Inyecta mouse y teclado con `evdev`.
- `ble.py`: servicio Bluetooth LE (GATT) y agente de emparejamiento con código. Depende de `python3-dbus-fast`.
- `docs/`: la página. Es la misma que sirve la Pi y la que publica GitHub Pages.
- `extension/`: extensión de Brave que avisa cuando se enfoca un campo de texto, adelanta videos y
  hace la navegación del modo tele (`tv.js`).
- `anime.py` + `anime/`: modo anime (ver abajo). Lo guardado queda en `anime.json` (fuera del repo).
- `youtube.py` + `youtube/`: modo YouTube (ver abajo). Lo guardado queda en `youtube.json` (fuera del repo).

Corre como servicio de usuario: `systemctl --user restart pi-remote`.

## Gestos del trackpad

- 1 dedo: mover · toque: clic · dos toques seguidos: doble clic (tres: triple clic).
- Toque y volver a apoyar el dedo arrastrando: mantener apretado el clic (seleccionar, arrastrar).
- 2 dedos juntos: scroll (con inercia al soltar, se puede apagar en ⚙) · toque con 2: clic derecho.
- Pellizco con 2 dedos: zoom como en el celular (agranda la vista alrededor del cursor sin
  reacomodar la página). El servidor crea un trackpad virtual (`pi-remote-touchpad`) y repite ahí
  los dos dedos; libinput lo convierte en un gesto de pellizco que Brave (en Wayland) entiende.
- 3 dedos hacia la derecha / izquierda: atrás / adelante · toque con 3: clic medio.

## Claude Code

⚙ → **Abrir Claude Code** abre en la pantalla de la Pi el lanzador `~/Desktop/Claude-Code.desktop`
(mensaje `{t: "claude"}`; el servidor contesta `{t: "clauderes", ok}`).

## Al encender la Pi

`~/.config/autostart/brave.desktop` (fuera del repo) llama a `arranque.py`: espera al servidor, abre Brave
(que restaura la última pantalla usada) y, un segundo después de que aparece la ventana, la pone en pantalla
completa. Para salir: el botón de pantalla completa del control (F11).

Brave abre antes de que haya Wi-Fi: si una pantalla de anime, YouTube o pelis no pudo cargar, se reintenta
sola cada 2 s (después de 15 intentos, cada 15 s) hasta que carga (`anime/reintento.js`).

## Volumen

La ruedita de volumen (fila de abajo) es como la del ratón vista desde arriba: deslizar el dedo a la
derecha (o arriba) sube y a la izquierda (o abajo) baja; se puede seguir fuera de la ruedita sin soltar.
Cada estría es un 2 % y una vibración cortita; en 0 % y 100 % vibra más fuerte y se traba (en iPhone no
vibra: Safari no lo permite). Mensaje: `{t: "vol", v: 45}`; el servidor contesta `{t: "volst", v, muted}`.

Al encender la Pi, PipeWire puede informar el volumen guardado (por ejemplo 50 %) y aun así sonar al 100 %
hasta el primer cambio. Por eso el servidor lo reaplica al arrancar y cada vez que empieza a sonar algo
(`watch_sound`); queda en el log como «volumen reaplicado».

## Apagar y reiniciar

Botón rojo: dos toques seguidos apagan; mantenerlo apretado abre un menú con **Apagar** y **Reiniciar**.

## Ajustes

En ⚙ se ajusta **Doble toque**: el tiempo máximo entre dos toques para que cuenten como doble clic
(o para empezar a arrastrar). El servidor separa los clics sueltos al menos 550 ms para que Brave
no los junte por su cuenta, aunque el Bluetooth los entregue amontonados.

Al mantener Borrar en el teclado del celular, los borrados que todavía no salieron por Bluetooth
se juntan en un solo mensaje, así al soltar deja de borrar enseguida.

## Modo tele (cruceta)

La app tiene dos modos: **trackpad** y **tele**. El botón de abajo a la izquierda (donde antes
estaba «Clic»; tocar el trackpad ya hace clic) cambia entre uno y otro, y se recuerda el último.
En modo tele, la cruceta sirve para usar YouTube (y otros sitios) en Brave como en un Smart TV.
`tele.html` (y la app instalada «Pi Tele») abre la misma app directo en modo tele
(`index.html?modo=tv`).

- **Flechas:** mueven un recuadro azul por los videos, los chips, el menú lateral y el buscador
  (cada video es un solo lugar, no cada link como con Tab). Mantenidas, se repiten. Si el video
  elegido está fuera de la pantalla, la página se mueve sola.
- **OK:** abre lo elegido. Al abrir un video el foco queda en el reproductor: **← / →** atrasan o
  adelantan 10 s, **OK** pausa (o salta el anuncio si se puede) y **↓** baja a los botones y a los
  recomendados. En pantalla completa, ↑/↓ salen de ella.
- **Atrás:** sale de pantalla completa o del buscador, si no vuelve a la página anterior y el
  recuadro queda en el mismo video que se había elegido.
- **Inicio:** portada de YouTube. **Buscar:** va al buscador y abre el teclado del celular.
  Al salir sin buscar (Atrás o una flecha) se cierra también la lista de sugerencias.
- En Shorts, ↑/↓ pasan al anterior/siguiente y OK pausa.
- **Otros sitios** (probado con animeav1.com): cada tarjeta con imagen (serie, episodio) es un solo
  lugar; en una grilla ↑/↓ pasan a la fila siguiente aunque esté incompleta. El reproductor (un
  `<video>` o un iframe grande, aunque sea de otro dominio) funciona como en YouTube: ←/→ ±10 s,
  OK pausa, y los botones del panel de video (±5 s, subtítulos si el reproductor los tiene).
  **Completa** agranda el reproductor a toda la ventana y pone Brave en pantalla completa; ↓ o
  Atrás lo achican. Al abrir otra página el recuadro aparece solo y centrado (en una serie, en el
  primer episodio aunque haya relacionados más arriba), y al volver queda en la misma tarjeta. **Buscar** usa el buscador del sitio (si no tiene, YouTube); **Inicio** va al inicio del
  sitio y, si ya se está ahí, a YouTube.
- Si se usa el trackpad, el recuadro se esconde; la próxima flecha lo vuelve a mostrar.
- **Menús desplegables** (los filtros del catálogo de animeav1): OK abre el menú y el recuadro entra
  a la primera opción; mientras está abierto, la cruceta se mueve solo dentro del menú (cada
  opción es la etiqueta entera con su casilla), OK marca/desmarca, y Atrás (o ↑ desde la primera
  fila) lo cierra y vuelve al botón.
- **Accesos rápidos según el sitio abierto en Brave:** en YouTube, **Suscrip.** (a la derecha de
  Buscar); en animeav1, una fila con **Horario** y **Catálogo**. La extensión avisa el sitio
  (`tvstate` → `{t: "tv", watch, site}`).
- **Pantalla completa automática:** usando la cruceta, al poner un video entra solo en pantalla
  completa (YouTube: apenas aparece el reproductor, con la tecla f real; otros sitios: al entrar al
  episodio el reproductor ocupa toda la pantalla y a los 2 s se le da play, con clic real si hace
  falta y sin tocarlo si ya arrancó solo). Una vez por video: si se sale con Atrás o
  ↑/↓, no vuelve a entrar. Si se estaba usando el trackpad, no pasa.
- **Puntero escondido:** al usar la cruceta, el puntero se va a la esquina de abajo a la derecha
  (queda fuera de la pantalla). Lo mueve un mouse absoluto virtual del servidor (`pi-remote-abs`).
  Con el reproductor de otro sitio agrandado (animeav1) va al centro, porque en la esquina dejaría
  los controles del reproductor siempre a la vista.
- **Reproductores que piden un clic** (animeav1): si OK / play no logra arrancar el video por
  código, se hace un clic real en el centro del reproductor. Para acertar, la página mueve el
  puntero a uno o dos puntos fuera del video, mira dónde aparece y corrige la cuenta.
- **Rueda de la barra de reproducción:** con un video abierto, girar el dedo en círculos sobre la
  cruceta adelanta (sentido horario) o atrasa (antihorario): una vuelta = 60 s, y girando rápido hasta
  ×4. Vibra cortito por cada segundo, el OK muestra en qué minuto está el video
  («12:34») y la tele, además, cuánto dura («12:34 / 24:10»). Por eso, con un video abierto las flechas actúan al soltar (o al mantenerlas).
- **Con un video abierto** (un video o Short de YouTube, o una página con reproductor) los botones de
  abajo cambian por un panel grande: −5 s · reproducir/pausar · +5 s, pantalla completa,
  subtítulos, y volumen / +1:25 / teclado. La extensión avisa el cambio (`tvstate`) y el servidor
  se lo pasa al celular (`{t: "tv", watch}`).

El servidor reenvía `{t: "nav", a: ...}` a la extensión (`bg.js` → `tv.js` de la pestaña activa).
Si la extensión no responde, manda teclas parecidas (flechas, Enter, Alt+←, Ctrl+L).
Después de cambiar la extensión hay que recargarla en `brave://extensions`.

## Botones Anime, Pelis y YouTube

Funcionan desde cualquier programa: el servidor trae Brave al frente (`ventanas.py`, aunque esté minimizado
o tapado por algo en pantalla completa) y abre esa página en la pestaña activa. Si Brave está cerrado, lo arranca.

## Salir de pantalla completa (anime, YouTube y pelis)

El botón **Completa** del celular achica el video (sigue andando) y muestra al lado el título, los datos y la
sinopsis, y debajo qué más ver: en YouTube, los recomendados de ese video; en pelis, las que recomienda
Cinecalidad y más del mismo género; en anime, los episodios, los relacionados y otras series de los mismos géneros.
OK sobre el video (o **Completa** otra vez) vuelve a pantalla completa; **Atrás** sube al video y, si ya está
arriba, sale. Es común a los tres modos: `anime/ficha.js`.

**Sinopsis completa:** cuando el texto no entra (en la portada, en el detalle de una serie o película, en un canal
de YouTube o con el video achicado) se puede elegir con la cruceta: **OK** lo abre entero y **OK** o **Atrás** lo achica.

## Modo anime

Una pantalla propia, estilo Smart TV, con el contenido de animeav1.com: `http://<pi>:8080/anime/`.
Se abre con el botón **Anime** del modo tele del celular (en la pestaña activa de Brave). Ahí
los accesos rápidos cambian a **Mi lista**, **Horario** y **Catálogo**.

- **Inicio:** destacado, *Seguir viendo*, últimos episodios, mi lista, recién agregados, en emisión,
  populares y mejor puntuados. **Serie:** continuar / ver el episodio que toca, agregar a mi lista,
  episodios con captura (✓ = visto; en series largas, de a 50). **Catálogo:** filtros de orden, tipo,
  estado, calificación y género (trae más al bajar); se pueden elegir varios géneros (ver abajo). **Horario:** lo que salió hoy, ayer y los días anteriores.
  **Mi lista** (página y fila del inicio): las series en emisión agrupadas por el día de la semana
  en que salen, empezando por hoy, con una llave arriba de cada grupo que dice el día (sale del
  último episodio publicado según el horario); «Ep N · nuevo» si ese episodio no se vio. Aparte, al
  final: «Próximamente» y «Ya no se emiten».
  **Buscar:** escribe con el teclado del celular. **Audio:** SUB o DUB, se recuerda.
- **Varios géneros a la vez (Catálogo):** OK sobre cada género lo suma o lo saca (✓). Con dos o más aparece «Que tengan»:
  *Todos los elegidos (y)* o *Cualquiera de ellos (o)*. animeav1 solo sabe hacer «o»; para «y», `anime_generos.py` guarda qué
  series tiene cada género en `anime-generos.json` (si falta, la primera vez tarda hasta un minuto; después se le suma
  lo nuevo cada 12 horas) y las cruza.
- **Filtrar por calificación (Catálogo):** «★ 9 o más», 8.5, 8, 7.5, 7 o 6; se combina con los demás filtros y con
  cualquier orden. animeav1 no sabe filtrar por nota: `anime_notas.py` lee el catálogo ordenado por puntuación, busca dónde
  se corta cada mínimo y lo guarda en `anime-notas.json` (si falta, la primera vez tarda unos cuatro minutos; después se
  actualiza solo, en segundo plano, cada 3 días). Una serie nueva puede tardar esos días en aparecer con el filtro.
- **Mis listas** (en anime y en pelis, cada uno con las suyas): vienen «Viendo» y «Pendientes», y se
  crean otras. Mantener OK sobre un título → «☰ Listas…» lo pone o lo saca (también desde su página).
  En «Mis listas» de la barra están todas; al entrar a una se cambia el nombre, se sube o se borra. Las
  que tienen algo salen en el inicio. Al minuto de empezar a ver, el título pasa solo a «Viendo» (y sale
  de «Pendientes»); al terminar la película o la serie entera, sale de las dos. Código: `listas.py` y
  `anime/listas.js`.
- **Calificación:** cada tarjeta muestra su nota (★): abajo a la derecha en anime, arriba a la derecha en
  pelis (ahí es la de IMDb). Los listados no la traen: `notas.py` la busca en la página de cada título cuando la tarjeta
  aparece en pantalla y la guarda una semana en `notas.json`. Sin nota en el sitio, no se muestra nada.
- **Opciones («clic derecho»):** mantener apretado OK en el celular (o clic derecho del trackpad,
  o la tecla Menú / M) abre un menú sobre la tarjeta elegida: ir a la serie, agregar a / quitar de
  mi lista y quitar de «Seguir viendo». Viendo un episodio, el menú es de esa serie.
- **Reproductor:** a pantalla completa y con play solo. ←/→ ±10 s, OK pausa, ↓ (o ↑) abre el panel:
  **Episodios** (a la izquierda, elegido de entrada), episodio anterior/siguiente, subtitulado/doblado, **servidor** (HLS primero; el último elegido a
  mano se recuerda). Episodios siempre lleva a la página de la serie (Atrás, en cambio, vuelve a
  donde se estaba). Al terminar un episodio pasa solo al siguiente en 10 s.
  Al volver a un episodio sigue desde donde quedó.
- **Progreso:** se guarda el segundo exacto al salir, pausar, saltar o cerrar la página (y cada 5 s), y
  cada episodio recuerda el suyo. Al cambiar de servidor o de audio sigue en el mismo punto. El código
  es común con el modo pelis: `anime/progreso.js`; quien informa es la extensión (`content.js`).
- **Visto = solo falta el ending:** un episodio cuenta como terminado (✓) si le quedan 2½ minutos o
  menos (en los de menos de 15 minutos, el último 10 %; en las películas, 7 a 8 minutos). En «Seguir
  viendo» aparece entonces el siguiente sin ver; si todavía no salió, la serie no aparece. Si fue por
  adelantar de más y se vuelve atrás, se desmarca. **A mano** (mantener OK): un episodio, todos hasta
  ese, o la serie entera. Una serie finalizada con todo visto lleva ✓ en su tarjeta.
- **Cómo funciona:** `anime.py` lee los datos de animeav1 (`/<página>/__data.json` de SvelteKit) y
  los entrega simplificados en `/anime/api/...`; también guarda mi lista, seguir viendo, vistos y
  preferencias en `anime.json`. La página tiene `<html data-pitv-app>`: con eso `tv.js` no la
  navega, le pasa cada acción de la cruceta (`postMessage`) y hace lo que la página contesta
  (`{media}`, `{winFull}`, `{editable}`). El reproductor de otro dominio avisa cómo va el video
  desde `content.js` (`vprog`, vía `bg.js`). El servidor HLS solo se deja abrir desde animeav1:
  `extension/rules.json` le pone ese `Referer` cuando lo abre esta página.
- **Trabadas cortas en HLS (resuelto):** el reproductor (JW Player) arrancaba con `preload: metadata`
  y así hls.js guarda solo 1 s de margen: cada segmento se pedía al final y uno lento trababa el
  video. `extension/zilla.js` (en el iframe del reproductor, mundo MAIN) le pone `preload: auto`:
  margen de ~25 s. Para diagnosticar quedó un registro temporal en `anime-diag.log`
  (esperas, cuadros perdidos, tiempos de cada segmento, estado de la Pi cada 30 s).
- Sin extensión también se maneja con un teclado (flechas, Enter, Escape).

## Modo YouTube

Tu YouTube (con la sesión de Brave) como una app de tele: `http://<pi>:8080/youtube/`. Se abre con
el botón **YouTube** del modo tele del celular (o desde la barra del modo anime, y al revés). Ahí los
accesos rápidos del celular son **Suscrip.**, **Canales** e **Historial**. Se maneja igual que el
modo anime (misma cruceta, mantener OK = opciones, misma base de estilos `../anime/estilo.css`).

- **Inicio:** *Seguir viendo*, últimos videos de las suscripciones, una fila por cada **canal
  favorito** y los recomendados. También: **Suscripciones**, **Canales** (favoritos y todos los
  canales a los que estás suscrito), **Historial**, **Ver más tarde** y **Buscar** (canales y videos).
  Sin Shorts. En un **canal** y en **Buscar**, al acercarse al final de la grilla se traen 30 más (el
  servidor pide la continuación a `youtubei/v1`, sin sesión); las listas personales (suscripciones,
  historial, ver más tarde) muestran solo la primera tanda.
- **Opciones:** ir al canal, ★ canal favorito / quitarlo, quitar de «Seguir viendo», abrir en YouTube.
- **Reproductor propio** (`youtube.com/embed`, a pantalla completa, con play solo): ←/→ ±10 s, OK
  pausa, la ruedita del celular adelanta. ↓ abre el panel: **canal** (elegido de entrada),
  anterior/siguiente (de la fila desde la que se abrió el video; si no, el primer relacionado),
  subtítulos, ★ canal favorito, abrir en YouTube y una fila de **relacionados**. Al terminar de
  verdad (`ended`) pasa al siguiente en 10 s. Si el video no se deja ver fuera de YouTube (lo dice su
  página, `playableInEmbed`, o aparece la pantalla «no está disponible» del reproductor), se abre
  solo en youtube.com, en el mismo segundo.
- **Seguir viendo:** desde los 10 s de video (se guarda cada 5 s, al pausar, al saltar y al salir); sigue 3 s antes de donde quedó. Un video está visto
  si le falta el 5 % (entre 15 s y 1 min: la pantalla final) y sale de la lista.
- **Cómo funciona:** la página le pide a la extensión cada página de YouTube (`{ytFetch}` → `tv.js`
  → `bg.js`, que la baja con las cookies de Brave y devuelve su `ytInitialData`). La página
  recorre esos datos buscando `videoRenderer` / `lockupViewModel` / `channelRenderer`. Sin la
  extensión (otro navegador), el servidor baja las páginas sin sesión (`/youtube/api/pagina`):
  alcanza para buscar y ver canales. Si YouTube no ve la sesión, la página lo avisa y el servidor
  lo anota en su registro.
- **Puntero:** en las pantallas de anime, YouTube y pelis (y dentro de sus reproductores) se esconde solo a
  los 2,5 s sin moverse (`content.js`); vuelve al mover el trackpad.

En el celular, con un episodio abierto, **Siguiente** (al lado de Subtítulos y Completa) pasa al episodio que sigue.

## Modo pelis

Películas de Cinecalidad como una app de tele: `http://<pi>:8080/pelis/`. Se abre con el botón
**Pelis** del modo tele del celular (o desde la barra de anime/YouTube). Ahí los accesos rápidos del
celular son **Favoritos** y **Géneros**. Se maneja igual que los otros modos (misma cruceta,
mantener OK = opciones, misma base de estilos `../anime/estilo.css`).

- **Inicio:** una portada con una película *Destacada* (cambia cada vez que se abre), *Seguir viendo*
  (con lo que falta), *Recién agregadas*, *Destacadas*, *Mis favoritos* y una fila por género
  (acción, comedia, terror…). **Buscar:** por título, mientras se escribe. **Favoritos:** grilla.
  **Géneros:** mosaicos de colores; cada género es una grilla que trae más películas al llegar al final.
- **Detalle de película:** sinopsis, año, calidad, nota de IMDb, audio, dirección y elenco; botones
  para ver (o *Seguir viendo · mm:ss* y *Desde el principio*), favoritos, trailer y quitar de
  «Seguir viendo»; abajo, *Más de <género>*.
- **Reproductor:** un iframe con el servidor elegido (Filemoon, Voe, Doodstream, Mega).
  En Doodstream no se da play solo (pide un captcha): se resuelve y se le da play con el trackpad. ↓ abre el
  panel para cambiar de servidor; el último elegido se recuerda. ←/→ ±10 s, OK pausa. Atrás sale
  del video.
- **Varios géneros a la vez:** en Géneros, «Combinar varios…», o la fila «Géneros» dentro de cualquiera. Con dos o más
  aparece «Que tengan»: *Todos los elegidos (y)* o *Cualquiera de ellos (o)*. En la dirección, `#/genero/accion+fantasia`
  es «y» y `#/genero/accion,fantasia` es «o»; las dos las resuelve el sitio.
- **Filtros en Géneros** (en la pantalla de géneros y dentro de cada uno, también en «Todos los géneros»): solo
  destacadas, puntuación (★ 6, 7 u 8 o más) y 4K. Se combinan y se mantienen mientras la app esté abierta. La puntuación no está
  en los listados: se busca película por película (la primera vez tarda) y queda en `notas.json`.
- **Seguir viendo:** guarda el segundo exacto (como el modo anime, con la extensión) y al volver sigue
  desde ahí. Cuando faltan 7 a 8 minutos (los créditos) la película queda **vista** (✓) y sale de la
  fila; también se marca o desmarca a mano, en su página o manteniendo OK.
- **Opciones (mantener OK, o clic derecho del trackpad):** ver película, información, agregar/quitar
  de favoritos, quitar de «Seguir viendo». Un clic del trackpad hace lo mismo que OK.
- **Cómo funciona:** `pelis.py` scrapea el HTML de Cinecalidad (cartelera, búsqueda, página de cada
  película) y extrae los enlaces a los reproductores. El estado (favoritos, progreso) se guarda en
  `pelis.json`. La extensión quita `x-frame-options` de los embeds (`rules.json`) para que se puedan
  abrir en un iframe desde la Pi.
- Sin extensión también se maneja con un teclado (flechas, Enter, Escape).

## La tele se queda sin señal después del reposo

Si la tele se apaga durante el reposo, el escritorio no logra volver a prender la salida HDMI. Para
evitarlo, un servicio del sistema hace que la Pi trate al HDMI 0 como siempre conectado:

    sudo install -m 755 sistema/tele-siempre-conectada /usr/local/sbin/
    sudo install -m 644 sistema/tele-siempre-conectada.service /etc/systemd/system/
    sudo systemctl daemon-reload && sudo systemctl enable --now tele-siempre-conectada

Los datos de la tele se guardan en `/var/lib/tele-edid.bin` y se actualizan al arrancar con ella
prendida. El registro de la pantalla (sobrevive a los reinicios) está en
`~/.local/state/pi-remote/pantalla.log`.
