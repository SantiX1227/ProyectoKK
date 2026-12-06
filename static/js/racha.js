/* static/js/racha.js
   Coreografía de la animación «racha encendida» de la landing.
   El CSS (racha.css) hace casi todo con retrasos; este archivo:
     - muestra la capa (va con "hidden" para que sin JS no tape nada),
     - bloquea el scroll y centra la tarjeta de racha bajo la capa,
     - hace saltar el número de ayer a hoy (5 → 6),
     - hace volar la llama hasta la tarjeta y retira la capa,
     - permite saltarla (tocar, botón «Saltar» o Esc),
     - avisa con el evento "racha:terminada" (main.js espera a él
       para abrir el modal de avisos). */

document.addEventListener('DOMContentLoaded', () => {

    const capa = document.getElementById('racha-celebracion');

    if (!capa) {
        return;
    }

    const tarjeta = document.getElementById('racha-landing');
    const vuelo = capa.querySelector('.rc-llama-vuelo');
    const llama = capa.querySelector('.rc-llama-final');
    const numero = capa.querySelector('.rc-numero');
    const unidad = capa.querySelector('.rc-unidad');
    const saltar = capa.querySelector('.rc-saltar');

    const reducido = window.matchMedia(
        '(prefers-reduced-motion: reduce)'
    ).matches;

    // Momentos del guion (ms); deben cuadrar con los retrasos de racha.css
    const INICIO_SALTO = reducido ? 0 : 3400;
    const INICIO_SALIDA = reducido ? 2500 : 4000;
    const DURACION_VUELO = 800;
    const DURACION_FUNDIDO = 450;

    const temporizadores = [];
    const overflowAnterior = document.documentElement.style.overflow;
    let terminada = false;

    capa.hidden = false;

    // Sin scroll mientras dura; la tarjeta queda en el centro, bajo la capa
    document.documentElement.style.overflow = 'hidden';

    if (tarjeta) {
        tarjeta.classList.add('rc-esperando');
        tarjeta.scrollIntoView({
            block: 'center',
            behavior: 'instant'
        });
    }

    saltar.focus({
        preventScroll: true
    });

    // ---------------------------------------------------------
    // Número de días: aparece el de ayer y salta al de hoy
    // (el primer día sale directamente el 1)
    // ---------------------------------------------------------

    const total = Number(numero.dataset.dias) || 0;

    function mostrarDias(dias) {

        numero.textContent = dias;
        unidad.textContent = dias === 1
            ? 'día seguido'
            : 'días seguidos';

    }

    function saltarAHoy() {

        mostrarDias(total);

        if (!reducido) {
            numero.classList.add('rc-numero-sube');
        }

    }

    if (!reducido && total > 1) {
        mostrarDias(total - 1);
    }

    // ---------------------------------------------------------
    // Salida: la llama vuela a la tarjeta y la capa se desvanece
    // ---------------------------------------------------------

    function desvanecer(elemento, hasta) {

        elemento.animate(
            [
                { opacity: getComputedStyle(elemento).opacity },
                { opacity: hasta }
            ],
            {
                duration: DURACION_FUNDIDO,
                fill: 'forwards'
            }
        );

    }

    function volar() {

        const destino = tarjeta && tarjeta.querySelector('.racha-landing-svg');

        if (reducido || !destino) {
            desvanecer(llama, 0);
            return DURACION_FUNDIDO;
        }

        // Si se saltó antes de tiempo, la llama aún no se veía
        desvanecer(llama, 1);

        const origen = llama.getBoundingClientRect();
        const caja = vuelo.getBoundingClientRect();
        const fin = destino.getBoundingClientRect();

        const centroX = origen.left + origen.width / 2;
        const centroY = origen.top + origen.height / 2;

        vuelo.style.transformOrigin =
            `${centroX - caja.left}px ${centroY - caja.top}px`;

        const dx = fin.left + fin.width / 2 - centroX;
        const dy = fin.top + fin.height / 2 - centroY;
        const escala = fin.width / origen.width;

        vuelo.animate(
            [
                { transform: 'none' },
                { transform: `translate(${dx}px, ${dy}px) scale(${escala})` }
            ],
            {
                duration: DURACION_VUELO,
                easing: 'cubic-bezier(0.6, 0, 0.25, 1)',
                fill: 'forwards'
            }
        );

        return DURACION_VUELO;

    }

    function terminar() {

        if (terminada) {
            return;
        }

        terminada = true;
        temporizadores.forEach(clearTimeout);

        mostrarDias(total);
        capa.classList.add('rc-saliendo');

        capa.querySelectorAll(
            '.rc-fondo, .rc-resplandor, .rc-inodoro-mover, .rc-chispas, .rc-titulo, .rc-dias, .rc-saltar'
        ).forEach((elemento) => desvanecer(elemento, 0));

        const duracion = volar();

        setTimeout(() => {

            capa.remove();
            document.documentElement.style.overflow = overflowAnterior;

            if (tarjeta) {
                tarjeta.classList.remove('rc-esperando');
                tarjeta.classList.add('rc-recibida');
            }

            document.dispatchEvent(
                new CustomEvent('racha:terminada')
            );

        }, duracion);

    }

    temporizadores.push(
        setTimeout(saltarAHoy, INICIO_SALTO),
        setTimeout(terminar, INICIO_SALIDA)
    );

    // Tocar en cualquier parte (o el botón «Saltar») la adelanta
    capa.addEventListener('click', terminar);

    document.addEventListener('keydown', (evento) => {

        if (evento.key === 'Escape') {
            terminar();
        }

    });

});