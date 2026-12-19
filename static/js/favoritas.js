// static/js/favoritas.js
// Estrella de favoritas (historial y detalle): envía el formulario con fetch
// y cambia la estrella sin recargar. Sin JS, el formulario funciona igual.

document.addEventListener('DOMContentLoaded', () => {

    document.querySelectorAll('.form-favorita').forEach((formulario) => {

        formulario.addEventListener('submit', async (evento) => {

            evento.preventDefault();

            const boton = formulario.querySelector('.boton-favorita');

            boton.disabled = true;

            try {

                const respuesta = await fetch(formulario.action, {
                    method: 'POST',
                    body: new FormData(formulario),
                    headers: {
                        'Accept': 'application/json'
                    }
                });

                if (!respuesta.ok) {
                    throw new Error('No se pudo cambiar la favorita.');
                }

                const datos = await respuesta.json();

                pintarFavorita(boton, datos.favorita);

            } catch (error) {

                // Si fetch falla, se envía como un formulario normal
                formulario.submit();

            } finally {

                boton.disabled = false;

            }

        });

    });

});


function pintarFavorita(boton, favorita) {

    boton.classList.toggle('is-favorita', favorita);
    boton.setAttribute('aria-pressed', favorita ? 'true' : 'false');

    boton.querySelector('.favorita-icono').textContent = favorita ? '★' : '☆';

}
