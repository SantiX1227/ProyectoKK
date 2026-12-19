// static/js/usuario.js

document.addEventListener("DOMContentLoaded", () => {
  const fileInput = document.querySelector(".file-dropzone input[type='file']");
  const fileLabel = document.getElementById("file-name");

  if (fileInput && fileLabel) {
    fileInput.addEventListener("change", (event) => {
      const files = event.target.files;
      if (files && files.length > 0) {
        fileLabel.textContent = `Archivo: ${files[0].name}`;
        fileLabel.style.fontWeight = "600";
        fileLabel.style.color = "var(--text-main)";
      } else {
        fileLabel.textContent = "PNG, JPG hasta 5MB";
        fileLabel.style.fontWeight = "normal";
        fileLabel.style.color = "var(--text-muted)";
      }
    });
  }
});

/* Login sin recargar: se envía con fetch y, si el correo o la contraseña
   fallan, el error aparece en la misma página con el correo aún escrito.
   La vista responde JSON cuando la petición pide "application/json"
   (iniciar_sesion en usuarios/views.py). Sin JavaScript, o si fetch falla,
   el formulario se envía de la forma normal. */
document.addEventListener("DOMContentLoaded", () => {
  const formulario = document.getElementById("form-login");
  const cajaError = document.getElementById("error-login");

  if (!formulario || !cajaError || !window.fetch) {
    return;
  }

  const boton = formulario.querySelector("button[type='submit']");
  const campoClave = formulario.querySelector("input[name='password']");

  formulario.addEventListener("submit", async (evento) => {
    evento.preventDefault();

    boton.disabled = true;
    boton.setAttribute("aria-busy", "true");

    try {
      // formulario.action incluye el ?next= de la dirección actual
      const respuesta = await fetch(formulario.action, {
        method: "POST",
        body: new FormData(formulario),
        headers: { Accept: "application/json" },
        credentials: "same-origin",
      });

      const datos = await respuesta.json();

      if (datos.ok) {
        window.location.assign(datos.redirect);
        return;
      }

      // Error: se muestra (y se sacude) sin borrar el correo
      cajaError.textContent = datos.error;
      cajaError.hidden = false;
      cajaError.classList.remove("sacudir");
      void cajaError.offsetWidth;
      cajaError.classList.add("sacudir");

      campoClave.value = "";
      campoClave.focus();
    } catch (error) {
      // Sin respuesta JSON (red, CSRF caducado…): envío normal
      formulario.submit();
    } finally {
      boton.disabled = false;
      boton.removeAttribute("aria-busy");
    }
  });
});


/* Registro y perfil sin recargar (formularios con data-sin-recargar).
   Se envían con fetch; si hay errores, la vista responde
   {"errores": {campo: [mensajes]}} y se muestran debajo de cada campo
   sin recargar, así la foto elegida no se pierde. '__all__' son los
   errores generales, que van encima del formulario. Sin JavaScript, o si
   fetch falla, el formulario se envía de la forma normal. */
function mostrarErroresFormulario(formulario, errores) {

  // Quitar los errores anteriores (también los que pintó Django al recargar)
  formulario
    .querySelectorAll(".errorlist")
    .forEach((lista) => lista.remove());

  formulario
    .querySelectorAll("[aria-invalid='true']")
    .forEach((campo) => campo.removeAttribute("aria-invalid"));

  const anterior = formulario.previousElementSibling;

  if (anterior && anterior.classList.contains("alert-error")) {
    anterior.remove();
  }

  let primero = null;

  Object.entries(errores).forEach(([nombre, mensajes]) => {
    const lista = document.createElement("ul");
    lista.className = "errorlist";

    mensajes.forEach((mensaje) => {
      const elemento = document.createElement("li");
      elemento.textContent = mensaje;
      lista.appendChild(elemento);
    });

    const campo = formulario.elements[nombre];

    if (nombre === "__all__" || !campo || !campo.closest) {
      // Errores generales: una caja encima del formulario
      const caja = document.createElement("div");
      caja.className = "alert-error";
      caja.setAttribute("role", "alert");
      caja.appendChild(lista);
      lista.className = "";
      formulario.before(caja);
      primero = primero || caja;
      return;
    }

    campo.setAttribute("aria-invalid", "true");

    const grupo = campo.closest(".form-group, p") || campo.parentElement;
    grupo.appendChild(lista);

    primero = primero || campo;
  });

  if (primero) {
    primero.scrollIntoView({ behavior: "smooth", block: "center" });

    if (primero.focus) {
      primero.focus({ preventScroll: true });
    }
  }
}

document.addEventListener("DOMContentLoaded", () => {
  if (!window.fetch) {
    return;
  }

  document.querySelectorAll("form[data-sin-recargar]").forEach((formulario) => {
    const boton = formulario.querySelector("button[type='submit']");

    formulario.addEventListener("submit", async (evento) => {
      evento.preventDefault();

      boton.disabled = true;
      boton.setAttribute("aria-busy", "true");

      try {
        // FormData incluye la foto elegida
        const respuesta = await fetch(formulario.action, {
          method: "POST",
          body: new FormData(formulario),
          headers: { Accept: "application/json" },
          credentials: "same-origin",
        });

        const datos = await respuesta.json();

        if (datos.ok) {
          window.location.assign(datos.redirect);
          return;
        }

        mostrarErroresFormulario(formulario, datos.errores);
      } catch (error) {
        // Sin respuesta JSON (red, CSRF caducado…): envío normal
        formulario.submit();
      } finally {
        boton.disabled = false;
        boton.removeAttribute("aria-busy");
      }
    });
  });
});


/* Vista previa de la foto elegida: en el recuadro del registro y en el
   avatar del perfil, antes de guardar */
document.addEventListener("DOMContentLoaded", () => {
  const campoFoto = document.querySelector("form input[type='file'][name='foto']");

  if (!campoFoto) {
    return;
  }

  let urlAnterior = null;

  campoFoto.addEventListener("change", () => {
    const archivo = campoFoto.files && campoFoto.files[0];

    if (urlAnterior) {
      URL.revokeObjectURL(urlAnterior);
      urlAnterior = null;
    }

    if (!archivo || !archivo.type.startsWith("image/")) {
      return;
    }

    urlAnterior = URL.createObjectURL(archivo);

    // Registro: miniatura dentro del recuadro
    const recuadro = campoFoto.closest(".file-dropzone");

    if (recuadro) {
      let miniatura = recuadro.querySelector(".file-dropzone-preview");

      if (!miniatura) {
        miniatura = document.createElement("img");
        miniatura.className = "file-dropzone-preview";
        miniatura.alt = "Vista previa de tu foto";
        recuadro.prepend(miniatura);
      }

      miniatura.src = urlAnterior;
    }

    // Perfil: el avatar de arriba muestra la foto nueva
    const avatar = document.querySelector(".profile-avatar-wrapper");

    if (avatar) {
      let imagen = avatar.querySelector("img.profile-avatar");

      if (!imagen) {
        imagen = document.createElement("img");
        imagen.className = "profile-avatar";
        imagen.alt = "Foto de perfil";
        avatar.replaceChildren(imagen);
      }

      imagen.src = urlAnterior;
      avatar.classList.add("is-vista-previa");
    }
  });
});
