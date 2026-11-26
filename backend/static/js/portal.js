// Comportamientos mínimos del sitio: sin dependencias.
(function () {
  // Mostrar / ocultar contraseña.
  document.querySelectorAll('[data-ver-clave]').forEach(function (boton) {
    boton.addEventListener('click', function () {
      var campo = boton.parentElement.querySelector('input');
      var visible = campo.type === 'text';
      campo.type = visible ? 'password' : 'text';
      boton.setAttribute('aria-pressed', String(!visible));
      boton.setAttribute('aria-label', visible ? 'Mostrar contraseña' : 'Ocultar contraseña');
      campo.focus();
    });
  });

  // Evita el doble envío y muestra el estado de carga (Enter y clic envían igual).
  document.querySelectorAll('form[data-enviar-una-vez]').forEach(function (form) {
    form.addEventListener('submit', function (evento) {
      if (form.dataset.enviado) {
        evento.preventDefault();
        return;
      }
      form.dataset.enviado = '1';
      var boton = form.querySelector('[type="submit"]');
      if (boton) boton.classList.add('cargando');
    });
  });

  // Los filtros se aplican al cambiar un selector.
  document.querySelectorAll('form[data-autoenvio] select').forEach(function (selector) {
    selector.addEventListener('change', function () {
      selector.form.submit();
    });
  });

  // Diálogos (foto ampliada, QR): abrir con [data-abrir="#id"], cerrar con la X o fuera.
  document.querySelectorAll('[data-abrir]').forEach(function (disparador) {
    disparador.addEventListener('click', function () {
      var dialogo = document.querySelector(disparador.dataset.abrir);
      if (!dialogo) return;
      var destino = disparador.dataset.imagen;
      if (destino) dialogo.querySelector('img').src = destino;
      dialogo.showModal();
    });
  });
  document.querySelectorAll('dialog').forEach(function (dialogo) {
    dialogo.addEventListener('click', function (evento) {
      if (evento.target === dialogo || evento.target.hasAttribute('data-cerrar')) dialogo.close();
    });
  });


  // Avisos (mensajes de guardado): se pueden cerrar y se ocultan solos a los pocos segundos.
  document.querySelectorAll('.mensaje').forEach(function (aviso) {
    var cerrar = aviso.querySelector('[data-descartar]');
    if (cerrar) cerrar.addEventListener('click', function () { aviso.remove(); });
    if (!aviso.classList.contains('error')) setTimeout(function () { aviso.remove(); }, 7000);
  });

  // Capa dependiente del yacimiento (formulario de pieza): solo se ofrecen las capas del elegido.
  var yacimiento = document.getElementById('id_yacimiento');
  var capa = document.getElementById('id_capa');
  if (yacimiento && capa) {
    var filtrarCapas = function () {
      var elegido = yacimiento.value;
      Array.prototype.forEach.call(capa.options, function (opcion) {
        if (!opcion.value) return;
        var coincide = Boolean(elegido) && opcion.dataset.yacimiento === elegido;
        opcion.hidden = !coincide;
        opcion.disabled = !coincide;
      });
      var actual = capa.options[capa.selectedIndex];
      if (actual && actual.value && actual.disabled) capa.value = '';
    };
    yacimiento.addEventListener('change', function () {
      capa.value = '';
      filtrarCapas();
    });
    filtrarCapas();
  }

  // Foto de una pieza: se reduce en el navegador (máx. 1600 px, JPEG) antes de subirla,
  // igual que la app móvil, y se envía sola al elegirla.
  var LADO_MAXIMO = 1600;
  function reducirImagen(archivo) {
    if (!window.createImageBitmap || !/^image\/(jpeg|png|webp)$/.test(archivo.type)) {
      return Promise.resolve(archivo);
    }
    return createImageBitmap(archivo, { imageOrientation: 'from-image' }).then(function (bmp) {
      var mayor = Math.max(bmp.width, bmp.height);
      var k = mayor > LADO_MAXIMO ? LADO_MAXIMO / mayor : 1;
      var lienzo = document.createElement('canvas');
      lienzo.width = Math.round(bmp.width * k);
      lienzo.height = Math.round(bmp.height * k);
      var ctx = lienzo.getContext('2d');
      ctx.fillStyle = '#fff'; // los PNG con transparencia se aplanan sobre blanco
      ctx.fillRect(0, 0, lienzo.width, lienzo.height);
      ctx.drawImage(bmp, 0, 0, lienzo.width, lienzo.height);
      return new Promise(function (resolver) {
        lienzo.toBlob(function (blob) {
          resolver(blob ? new File([blob], 'foto.jpg', { type: 'image/jpeg' }) : archivo);
        }, 'image/jpeg', 0.8);
      });
    }).catch(function () { return archivo; });
  }
  document.querySelectorAll('form[data-subir-foto]').forEach(function (form) {
    var estado = form.querySelector('[data-estado-subida]');
    form.querySelectorAll('[data-elegir]').forEach(function (boton) {
      boton.addEventListener('click', function () {
        form.querySelectorAll('input[type="file"]').forEach(function (i) { i.disabled = true; });
        var entrada = form.querySelector(boton.dataset.elegir);
        entrada.disabled = false;
        entrada.click();
      });
    });
    form.querySelectorAll('input[type="file"]').forEach(function (entrada) {
      entrada.addEventListener('change', function () {
        if (!entrada.files.length) return;
        form.querySelectorAll('button').forEach(function (b) { b.disabled = true; });
        if (estado) estado.hidden = false;
        reducirImagen(entrada.files[0]).then(function (listo) {
          var lote = new DataTransfer();
          lote.items.add(listo);
          entrada.files = lote.files;
          form.submit();
        });
      });
    });
  });

  // Si el usuario vuelve con «atrás» tras enviar, el formulario debe poder reenviarse.
  window.addEventListener('pageshow', function (evento) {
    if (!evento.persisted) return;
    document.querySelectorAll('form[data-enviar-una-vez]').forEach(function (form) {
      delete form.dataset.enviado;
      var boton = form.querySelector('[type="submit"]');
      if (boton) boton.classList.remove('cargando');
    });
  });
})();
