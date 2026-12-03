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

  // Sin configurar: desde el servidor se va directo a Parámetros; desde otra PC, se avisa.
  // Ya configurada y con sesión: directo al visor.
  fetch('api/estado', { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (e) {
    if (!e.configurado) {
      if (e.local) { location.replace('./#/parametros'); return; }
      var aviso = document.getElementById('aviso');
      aviso.className = 'th-alert th-alert--aviso';
      aviso.textContent = 'La app todavía no está configurada. Un administrador tiene que abrirla desde el ' +
        'mismo servidor (http://localhost) y cargar los parámetros.';
      boton.disabled = true;
      return;
    }
    return fetch('api/sesion', { credentials: 'same-origin' }).then(function (r) {
      if (r.ok) location.replace('./' + (location.hash || ''));
    });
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
