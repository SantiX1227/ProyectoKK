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
