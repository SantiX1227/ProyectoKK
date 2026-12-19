/* static/js/main.js
   JS global: se carga en todas las páginas desde base.html */

/* Modal de aviso (mensajes de Django).
   La plantilla lo pinta con "open" (visible aunque no haya JS);
   aquí se reabre con showModal() para que sea un modal real:
   fondo oscuro, foco atrapado y cierre con Esc.
   Si en la página está la animación de la racha, el aviso espera
   a que termine (evento "racha:terminada" de racha.js). */
document.addEventListener('DOMContentLoaded', () => {

    const modal = document.getElementById('modal-aviso');

    if (!modal || typeof modal.showModal !== 'function') {
        return;
    }

    modal.close();

    if (document.getElementById('racha-celebracion')) {
        document.addEventListener(
            'racha:terminada',
            () => modal.showModal(),
            { once: true }
        );
    } else {
        modal.showModal();
    }

    // Tocar fuera del recuadro (en el fondo) también lo cierra
    modal.addEventListener('click', (evento) => {

        if (evento.target === modal) {
            modal.close();
        }

    });

});

/* Campos de contraseña: botón para mostrarla u ocultarla y aviso de
   Bloq Mayús. Se aplica a todos los input[type="password"] de la app
   (login, registro, cambiar, restablecer contraseña y eliminar cuenta).
   Sin JavaScript los campos funcionan igual, solo sin estas ayudas. */
const ICONO_OJO = `
    <svg class="icono-ojo" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/>
        <circle cx="12" cy="12" r="3"/>
    </svg>
    <svg class="icono-ojo-tachado" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M10.6 5.1A10.4 10.4 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-2.5 3.4"/>
        <path d="M6.6 6.6C3.7 8.4 2 12 2 12s3.6 7 10 7a9.7 9.7 0 0 0 5.4-1.6"/>
        <path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/>
        <path d="M2 2l20 20"/>
    </svg>
`;

function prepararCampoContrasena(campo) {

    // Envoltorio para colocar el botón dentro del campo
    const envoltorio = document.createElement('span');
    envoltorio.className = 'campo-contrasena';
    campo.parentNode.insertBefore(envoltorio, campo);
    envoltorio.appendChild(campo);

    // Botón del ojo (el SVG es fijo: no lleva datos del usuario)
    const boton = document.createElement('button');
    boton.type = 'button';
    boton.className = 'ver-contrasena';
    boton.setAttribute('aria-label', 'Mostrar contraseña');
    boton.setAttribute('aria-pressed', 'false');
    boton.innerHTML = ICONO_OJO;

    if (campo.id) {
        boton.setAttribute('aria-controls', campo.id);
    }

    envoltorio.appendChild(boton);

    boton.addEventListener('click', () => {

        const mostrar = campo.type === 'password';

        campo.type = mostrar ? 'text' : 'password';

        boton.setAttribute('aria-pressed', String(mostrar));
        boton.setAttribute(
            'aria-label',
            mostrar ? 'Ocultar contraseña' : 'Mostrar contraseña'
        );

        // Seguir escribiendo donde se estaba, con el cursor al final
        campo.focus({ preventScroll: true });

        const fin = campo.value.length;
        campo.setSelectionRange(fin, fin);

    });

    // Al enviar, vuelve a ocultarse (así el navegador la guarda como contraseña)
    if (campo.form) {
        campo.form.addEventListener('submit', () => {
            campo.type = 'password';
            boton.setAttribute('aria-pressed', 'false');
            boton.setAttribute('aria-label', 'Mostrar contraseña');
        });
    }

    // Aviso de Bloq Mayús, debajo del campo. En los teclados táctiles casi
    // nunca aparece: no informan de la tecla.
    const aviso = document.createElement('span');
    aviso.className = 'aviso-mayusculas';
    aviso.setAttribute('role', 'status');
    aviso.hidden = true;
    aviso.textContent = '⇪ Bloq Mayús activado';
    envoltorio.after(aviso);

    const revisarMayusculas = (evento) => {

        if (typeof evento.getModifierState === 'function') {
            aviso.hidden = !evento.getModifierState('CapsLock');
        }

    };

    campo.addEventListener('keydown', revisarMayusculas);
    campo.addEventListener('keyup', revisarMayusculas);
    campo.addEventListener('blur', () => {
        aviso.hidden = true;
    });

}

document.addEventListener('DOMContentLoaded', () => {

    document
        .querySelectorAll('input[type="password"]')
        .forEach(prepararCampoContrasena);

});


/* Selectores que cambian una sección sin recargar la página
   (Evolución de la analítica, periodo de la página Salud).
   Son enlaces normales con data-actualizar-seccion="<id de la sección>":
   sin JS recargan la página como siempre. Con JS se pide la misma URL,
   se cambia solo esa sección y se actualiza la dirección, así no se
   repite la animación de entrada de la página ni se mueve el scroll.
   Si algo falla, se navega a la URL normal. */
document.addEventListener('click', async (evento) => {

    const enlace = evento.target.closest('a[data-actualizar-seccion]');

    // Ctrl/Cmd + clic o clic central: abrir en otra pestaña como siempre
    if (
        !enlace ||
        evento.defaultPrevented ||
        evento.button !== 0 ||
        evento.metaKey ||
        evento.ctrlKey ||
        evento.shiftKey ||
        evento.altKey
    ) {
        return;
    }

    const id = enlace.dataset.actualizarSeccion;
    const seccion = document.getElementById(id);

    if (!seccion) {
        return;
    }

    evento.preventDefault();

    // Ya está elegido: no hay nada que cambiar
    if (enlace.getAttribute('aria-current') === 'true') {
        return;
    }

    seccion.setAttribute('aria-busy', 'true');

    try {

        const respuesta = await fetch(enlace.href, {
            credentials: 'same-origin',
        });

        if (!respuesta.ok || respuesta.redirected) {
            throw new Error(`Respuesta ${respuesta.status}`);
        }

        const pagina = new DOMParser().parseFromString(
            await respuesta.text(),
            'text/html'
        );

        const nueva = pagina.getElementById(id);

        if (!nueva) {
            throw new Error(`La respuesta no trae #${id}`);
        }

        seccion.replaceWith(nueva);

        // La dirección cambia sin saltar (así recargar o compartir da lo mismo)
        history.replaceState(history.state, '', enlace.href);

        // El foco sigue en el botón recién elegido (teclado y lectores de pantalla)
        const elegido = nueva.querySelector(
            'a[data-actualizar-seccion][aria-current="true"]'
        );

        if (elegido) {
            elegido.focus({ preventScroll: true });
        }

    } catch (error) {

        console.warn('No se pudo actualizar la sección:', error);
        window.location.href = enlace.href;

    }

});
