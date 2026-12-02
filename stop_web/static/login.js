(function () {
  'use strict';
  var form = document.getElementById('form-login');
  var error = document.getElementById('error');
  var boton = document.getElementById('ingresar');

  function mostrarError(texto) {
    error.innerHTML = '';
    if (!texto) return;
    var div = document.createElement('div');
    div.className = 'th-alert th-alert--error';
    div.setAttribute('role', 'alert');
    div.textContent = texto;
    error.appendChild(div);
  }

  // Si ya hay sesión, ir directo al visor.
  fetch('api/sesion', { credentials: 'same-origin' }).then(function (r) {
    if (r.ok) location.replace('./');
  }).catch(function () { /* sin conexión: queda el formulario */ });

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var usuario = form.usuario.value.trim();
    var contrasena = form.contrasena.value;
    if (!usuario || !contrasena) { mostrarError('Completá usuario y contraseña.'); return; }
    boton.disabled = true;
    mostrarError('');
    fetch('api/login', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ usuario: usuario, contrasena: contrasena })
    }).then(function (r) {
      if (r.ok) { location.replace('./' + (location.hash || '')); return; }
      return r.json().catch(function () { return {}; }).then(function (d) {
        mostrarError(typeof d.detail === 'string' ? d.detail : 'No se pudo iniciar sesión.');
        form.contrasena.value = '';
        form.contrasena.focus();
      });
    }).catch(function () {
      mostrarError('No hay conexión con el servidor.');
    }).finally(function () { boton.disabled = false; });
  });
})();
