// =========================================================
// CRONÓMETRO DE LA CAGADA (registrar)
// Las horas las apunta el servidor (cagadas/cronometro.py): al pulsar
// Iniciar, Terminar o Reiniciar se le avisa con fetch y se pinta lo
// que responde. La página trae el estado guardado (#estado-cronometro),
// así no se pierde al recargar, si el formulario vuelve con un error
// o al volver de "Añadir nueva ubicación".
// Sin JS, o si fetch falla, cada botón envía el formulario a su vista.
// =========================================================

document.addEventListener('DOMContentLoaded', function () {
    const formulario = document.getElementById('form-registrar-cagada');

    const btnIniciar = document.getElementById('btn-iniciar');
    const btnTerminar = document.getElementById('btn-terminar');
    const btnReiniciar = document.getElementById('btn-reiniciar');
    const btnRegistrar = document.getElementById('btn-registrar');

    const estado = document.getElementById('estado');
    const horaInicio = document.getElementById('hora-inicio');
    const horaFinal = document.getElementById('hora-final');
    const temporizador = document.getElementById('temporizador');
    const aviso = document.getElementById('aviso-cronometro');
    const datosIniciales = document.getElementById('estado-cronometro');

    if (
        !formulario ||
        !btnIniciar ||
        !btnTerminar ||
        !btnReiniciar ||
        !btnRegistrar ||
        !estado ||
        !horaInicio ||
        !horaFinal ||
        !temporizador ||
        !aviso ||
        !datosIniciales
    ) {
        return;
    }

    // La versión anterior guardaba las horas en el navegador: se limpian
    try {
        localStorage.removeItem(
            `proyectokk_cronometro_${formulario.dataset.usuario || 'anonimo'}`
        );
    } catch (error) {
        // Almacenamiento bloqueado: no había nada que limpiar
    }

    let inicioMs = null;
    let intervalo = null;
    let ocupado = false;

    // Hora del servidor menos la del celular: el temporizador de la
    // pantalla cuenta con la del servidor aunque el celular vaya mal
    let desfaseMs = 0;

    // ---------------------------------------------------------
    // Pintar
    // ---------------------------------------------------------

    function formatearHora(ms) {
        return new Date(ms).toLocaleTimeString('es-CO', {
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit',
        });
    }

    function pintarTiempo(hastaMs) {
        if (inicioMs === null) return;

        const diferencia = Math.max(
            0,
            Math.floor((hastaMs - inicioMs) / 1000)
        );
        const horas = Math.floor(diferencia / 3600);
        const minutos = Math.floor((diferencia % 3600) / 60);
        const segundos = diferencia % 60;

        const pad = (n) => String(n).padStart(2, '0');
        temporizador.textContent = `${pad(horas)}:${pad(minutos)}:${pad(segundos)}`;
    }

    function detenerTemporizador() {
        if (intervalo !== null) {
            clearInterval(intervalo);
            intervalo = null;
        }
    }

    function mostrarAviso(texto) {
        aviso.textContent = texto;
        aviso.hidden = !texto;
    }

    // datos: {inicio, final, ahora} en ISO (o null), como los da el servidor
    function aplicarEstado(datos) {
        detenerTemporizador();

        if (datos.ahora) {
            desfaseMs = Date.parse(datos.ahora) - Date.now();
        }

        const inicio = datos.inicio ? Date.parse(datos.inicio) : null;
        const final = datos.final ? Date.parse(datos.final) : null;

        inicioMs = inicio;

        btnIniciar.disabled = inicio !== null;
        btnTerminar.disabled = inicio === null || final !== null;
        btnReiniciar.disabled = inicio === null;
        btnRegistrar.disabled = final === null;

        if (inicio === null) {
            horaInicio.textContent = '—';
            horaFinal.textContent = '—';
            temporizador.textContent = '00:00:00';
            estado.textContent = 'Sin iniciar';
            return;
        }

        horaInicio.textContent = formatearHora(inicio);

        if (final === null) {
            horaFinal.textContent = '—';
            estado.textContent = 'En progreso';

            const pintarAhora = () => pintarTiempo(Date.now() + desfaseMs);

            intervalo = setInterval(pintarAhora, 250);
            pintarAhora();
            return;
        }

        horaFinal.textContent = formatearHora(final);
        estado.textContent = 'Finalizada';
        pintarTiempo(final);
    }

    // ---------------------------------------------------------
    // Avisar al servidor
    // ---------------------------------------------------------

    async function avisarServidor(boton) {
        if (ocupado) return;

        ocupado = true;
        mostrarAviso('');

        try {
            const token = formulario.querySelector(
                'input[name="csrfmiddlewaretoken"]'
            );

            const respuesta = await fetch(boton.formAction, {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'Accept': 'application/json',
                    'X-CSRFToken': token ? token.value : '',
                },
            });

            let datos = null;

            try {
                datos = await respuesta.json();
            } catch (error) {
                datos = null;
            }

            // Sin JSON (sesión caducada, error del servidor…): se envía el
            // formulario de la forma normal y el servidor decide
            if (!datos) {
                throw new Error(`Respuesta ${respuesta.status}`);
            }

            if (!datos.ok) {
                mostrarAviso(datos.error || 'No se pudo actualizar el cronómetro.');
                return;
            }

            aplicarEstado(datos);

        } catch (error) {
            console.warn('No se pudo avisar al servidor:', error);
            ocupado = false;

            if (typeof formulario.requestSubmit === 'function') {
                formulario.requestSubmit(boton);
            } else {
                mostrarAviso('No se pudo conectar. Revisa tu conexión e inténtalo de nuevo.');
            }

            return;

        } finally {
            ocupado = false;
        }
    }

    // ---------------------------------------------------------
    // Botones
    // ---------------------------------------------------------

    btnIniciar.addEventListener('click', function (evento) {
        evento.preventDefault();
        avisarServidor(btnIniciar);
    });

    btnTerminar.addEventListener('click', function (evento) {
        evento.preventDefault();
        avisarServidor(btnTerminar);
    });

    // Reiniciar pide confirmación con un modal propio (#modal-reiniciar).
    // Si el navegador no soporta <dialog>, se usa el confirm() de siempre.
    const modalReiniciar = document.getElementById('modal-reiniciar');

    btnReiniciar.addEventListener('click', function (evento) {
        evento.preventDefault();

        if (!modalReiniciar || typeof modalReiniciar.showModal !== 'function') {
            const confirmar = confirm(
                '¿Seguro que quieres reiniciar la cagada? Se perderá el tiempo registrado actualmente.'
            );

            if (confirmar) {
                avisarServidor(btnReiniciar);
            }

            return;
        }

        modalReiniciar.returnValue = '';
        modalReiniciar.showModal();
    });

    if (modalReiniciar) {
        // Al cerrarse: solo reinicia si se pulsó "Sí, reiniciar"
        // (Esc, "Cancelar" o tocar fuera no hacen nada)
        modalReiniciar.addEventListener('close', function () {
            if (modalReiniciar.returnValue === 'reiniciar') {
                avisarServidor(btnReiniciar);
            }
        });

        // Tocar el fondo, fuera del recuadro, cierra sin reiniciar
        modalReiniciar.addEventListener('click', function (evento) {
            if (evento.target === modalReiniciar) {
                modalReiniciar.close('cancelar');
            }
        });
    }

    // Al volver con el botón "Atrás" el navegador puede mostrar la página
    // guardada en memoria: se recarga para pintar el estado del servidor
    // (evita registrar dos veces la misma cagada)
    window.addEventListener('pageshow', function (evento) {
        if (evento.persisted) {
            window.location.reload();
        }
    });

    // ---------------------------------------------------------
    // Al cargar la página: el estado que trae el servidor
    // ---------------------------------------------------------

    try {
        aplicarEstado(JSON.parse(datosIniciales.textContent));
    } catch (error) {
        aplicarEstado({ inicio: null, final: null, ahora: null });
    }
});

document.addEventListener('DOMContentLoaded', () => {

    const botonesReaccion = document.querySelectorAll(
        '.boton-reaccion'
    );

    botonesReaccion.forEach((boton) => {

        boton.addEventListener('click', async () => {

            const url = boton.dataset.url;
            const contenedor = boton.closest('.reacciones');

            try {

                const respuesta = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'X-Requested-With': 'XMLHttpRequest',
                        'X-CSRFToken': obtenerCSRFToken()
                    }
                });

                if (!respuesta.ok) {
                    throw new Error(
                        'No se pudo registrar la reacción.'
                    );
                }

                const datos = await respuesta.json();

                actualizarReacciones(
                    contenedor,
                    datos.reacciones,
                    datos.reaccion_usuario
                );

            } catch (error) {

                console.error(
                    'Error al reaccionar:',
                    error
                );

            }

        });

    });

});


function obtenerCSRFToken() {

    const cookies = document.cookie.split(';');

    for (const cookie of cookies) {

        const [nombre, valor] = cookie.trim().split('=');

        if (nombre === 'csrftoken') {
            return decodeURIComponent(valor);
        }

    }

    return '';
}


function actualizarReacciones(
    contenedor,
    reacciones,
    reaccionUsuario
) {

    const botones = contenedor.querySelectorAll(
        '.boton-reaccion'
    );

    botones.forEach((boton) => {

        const tipo = boton.dataset.tipo;

        const contador = boton.querySelector(
            '.contador-reaccion'
        );

        contador.textContent = reacciones[tipo] ?? 0;

        // Marca la reacción elegida (ninguna si el usuario la quitó)
        const seleccionada = tipo === reaccionUsuario;

        boton.classList.toggle('is-selected', seleccionada);
        boton.setAttribute('aria-pressed', seleccionada ? 'true' : 'false');

    });

}



// =========================================================
// VALIDACIÓN EN TIEMPO REAL DE LA CALIFICACIÓN (registrar)
// =========================================================

document.addEventListener('DOMContentLoaded', () => {

    // Solo el input numérico del registro: el feed también carga este
    // archivo y tiene un <select> con el mismo id en sus filtros
    const campoCalificacion = document.querySelector(
        'input[type="number"]#id_calificacion'
    );

    if (!campoCalificacion) {
        return;
    }

    const avisoCalificacion = document.createElement('span');

    avisoCalificacion.id = 'aviso-calificacion';
    avisoCalificacion.setAttribute('aria-live', 'polite');

    campoCalificacion.insertAdjacentElement(
        'afterend',
        avisoCalificacion
    );

    function obtenerMensajeCalificacion() {

        // El navegador marca badInput si lo escrito no es un número
        if (campoCalificacion.validity.badInput) {
            return 'Solo se admiten números, por ejemplo 4.5.';
        }

        const valor = campoCalificacion.value.trim();

        if (valor === '') {
            return 'La calificación es obligatoria.';
        }

        if (!/^\d+(\.\d+)?$/.test(valor)) {
            return 'Solo se admiten números positivos, por ejemplo 4.5.';
        }

        const numero = Number(valor);

        if (numero < 0 || numero > 5) {
            return 'La calificación debe estar entre 0 y 5.';
        }

        if (!/^\d+(\.\d)?$/.test(valor)) {
            return 'Usa como máximo un decimal, por ejemplo 4.5.';
        }

        return '';
    }

    function validarCalificacion() {

        const mensaje = obtenerMensajeCalificacion();

        // Con un mensaje no vacío, el navegador bloquea el envío del formulario
        campoCalificacion.setCustomValidity(mensaje);

        campoCalificacion.setAttribute(
            'aria-invalid',
            mensaje ? 'true' : 'false'
        );

        avisoCalificacion.textContent = mensaje;
    }

    campoCalificacion.addEventListener('input', validarCalificacion);
    campoCalificacion.addEventListener('blur', validarCalificacion);

    // Si la página volvió del servidor con un valor, validarlo de una vez
    if (campoCalificacion.value !== '') {
        validarCalificacion();
    }

});