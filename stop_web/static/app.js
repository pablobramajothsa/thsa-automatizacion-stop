/* Cupos STOP: visor de cupos (reemplazo de CyTT) y turnos sin CTG (reemplazo de StopClient). */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const REFRESCO_MS = 60 * 1000; // CyTT refrescaba cada 60 segundos
  const PREFS = 'stop.cupos';

  // ---------------------------------------------------------------- utilidades

  const esc = (v) => String(v == null ? '' : v)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');

  const normalizar = (v) => String(v == null ? '' : v).normalize('NFD')
    .replace(/[̀-ͯ]/g, '').toLowerCase();

  const dos = (n) => String(n).padStart(2, '0');

  // Las fechas llegan como "2026-12-03" o "2026-12-03T10:15:00" (hora argentina, sin zona).
  function partes(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/.exec(iso || '');
    return m ? { a: m[1], m: m[2], d: m[3], hh: m[4], mm: m[5] } : null;
  }
  function fecha(iso) { const p = partes(iso); return p ? `${p.d}/${p.m}/${p.a}` : ''; }
  function fechaHora(iso) {
    const p = partes(iso);
    return p ? `${p.d}/${p.m}/${p.a.slice(2)} ${p.hh || '00'}:${p.mm || '00'}` : '';
  }
  function fechaLarga(iso) {
    const p = partes(iso);
    if (!p) return '';
    const f = new Date(Number(p.a), Number(p.m) - 1, Number(p.d));
    return f.toLocaleDateString('es-AR', { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric' });
  }
  function hoyISO() { const h = new Date(); return `${h.getFullYear()}-${dos(h.getMonth() + 1)}-${dos(h.getDate())}`; }
  const numero = (n) => new Intl.NumberFormat('es-AR').format(n);
  const codigo = (n) => (n && Number(n) !== 0 ? String(n) : '');

  function debounce(fn, ms) {
    let t;
    return function (...args) { clearTimeout(t); t = setTimeout(() => fn.apply(this, args), ms); };
  }

  function leerPrefs() { try { return JSON.parse(localStorage.getItem(PREFS)) || {}; } catch (e) { return {}; } }
  function guardarPrefs(p) { try { localStorage.setItem(PREFS, JSON.stringify(p)); } catch (e) { /* sin storage */ } }

  async function api(ruta, opciones = {}) {
    const init = { credentials: 'same-origin', method: opciones.method || 'GET', headers: {} };
    if (opciones.archivo !== undefined) {
      init.headers['Content-Type'] = 'application/octet-stream';
      init.body = opciones.archivo;
    } else if (opciones.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opciones.body);
    }
    let r;
    try { r = await fetch('api/' + ruta, init); } catch (e) { throw new Error('No hay conexión con el servidor.'); }
    if (r.status === 401) { location.replace('login.html' + location.hash); throw new Error('Sesión vencida.'); }
    const datos = await r.json().catch(() => ({}));
    if (!r.ok) {
      const error = new Error(typeof datos.detail === 'string' ? datos.detail : 'Revisá los datos ingresados.');
      error.datos = datos;
      throw error;
    }
    return datos;
  }

  function aviso(texto, tipo = 'ok') {
    const div = document.createElement('div');
    div.className = `th-alert th-alert--${tipo}`;
    div.setAttribute('role', tipo === 'error' ? 'alert' : 'status');
    div.innerHTML = '<svg class="th-icon"><use href="#i-info"/></svg>';
    div.appendChild(document.createTextNode(texto));
    $('avisos').appendChild(div);
    setTimeout(() => div.remove(), tipo === 'error' ? 8000 : 4500);
  }

  function confirmar(titulo, texto, boton, peligro) {
    const dlg = $('dlg-confirmar');
    $('dlg-confirmar-titulo').textContent = titulo;
    $('dlg-confirmar-texto').textContent = texto;
    const si = $('dlg-confirmar-si');
    si.textContent = boton;
    si.className = 'th-btn ' + (peligro ? 'th-btn--peligro' : 'th-btn--primario');
    dlg.showModal();
    si.focus();
    // Se resuelve con el clic en el botón (o Esc), sin depender del evento "close".
    return new Promise((ok) => {
      const fin = (valor) => {
        dlg.removeEventListener('click', alClic);
        dlg.removeEventListener('cancel', alCancelar);
        if (dlg.open) dlg.close();
        ok(valor);
      };
      const alClic = (e) => {
        const b = e.target.closest('button[data-respuesta]');
        if (b) fin(b.dataset.respuesta === 'si');
      };
      const alCancelar = (e) => { e.preventDefault(); fin(false); };
      dlg.addEventListener('click', alClic);
      dlg.addEventListener('cancel', alCancelar);
    });
  }

  // ---------------------------------------------------------------- sesión

  // inicial: la app todavía no está configurada y se abrió desde el mismo servidor (sin login).
  let sesion = { admin: false, inicial: false };

  async function iniciarSesion() {
    const estado = await api('estado');
    $('version').textContent = 'v' + estado.version;
    if (!estado.configurado) {
      if (!estado.local) { location.replace('login.html'); throw new Error('Sesión vencida.'); }
      sesion = { admin: true, inicial: true };
      document.querySelector('.th-app').classList.add('app-inicial');
      $('usuario-nombre').textContent = 'Configuración inicial';
      $('usuario-login').textContent = 'desde el servidor';
      document.querySelectorAll('.th-nav [data-ruta="cupos"], .th-nav [data-ruta="pendientes"]')
        .forEach((a) => { a.closest('li').hidden = true; });
      $('nav-sistema').hidden = false;
      return;
    }
    const s = await api('sesion');
    sesion = { admin: !!s.admin, inicial: false };
    $('usuario-nombre').textContent = s.nombre;
    $('usuario-login').textContent = s.usuario;
    $('usuario-inicial').textContent = (s.nombre || s.usuario || '?').trim().charAt(0).toUpperCase();
    $('nav-sistema').hidden = !sesion.admin;
  }

  $('btn-salir').addEventListener('click', async () => {
    try { await api('logout', { method: 'POST' }); } finally { location.replace('login.html'); }
  });

  const dlgClave = $('dlg-contrasena');
  $('btn-contrasena').addEventListener('click', (e) => {
    e.preventDefault();
    $('form-contrasena').reset();
    $('c-error').innerHTML = '';
    dlgClave.showModal();
    $('c-actual').focus();
  });
  dlgClave.querySelectorAll('[data-cerrar]').forEach((b) => b.addEventListener('click', () => dlgClave.close()));
  $('form-contrasena').addEventListener('submit', async (e) => {
    e.preventDefault();
    const actual = $('c-actual').value, nueva = $('c-nueva').value, repetida = $('c-repetida').value;
    const error = (t) => { $('c-error').innerHTML = `<div class="th-alert th-alert--error" role="alert">${esc(t)}</div>`; };
    if (!actual || !nueva) return error('Completá la contraseña actual y la nueva.');
    if (nueva.length < 4) return error('La contraseña nueva tiene que tener al menos 4 caracteres.');
    if (nueva !== repetida) return error('Las contraseñas nuevas no coinciden.');
    try {
      await api('contrasena', { method: 'POST', body: { actual, nueva } });
      dlgClave.close();
      aviso('Contraseña actualizada.');
    } catch (err) { error(err.message); }
  });

  // ---------------------------------------------------------------- navegación

  const VISTAS = {
    cupos: { titulo: 'Cupos y pedidos', cargar: () => cargarCupos() },
    pendientes: { titulo: 'Turnos sin CTG', cargar: () => cargarPendientes() },
    parametros: { titulo: 'Parámetros', cargar: () => cargarParametros(false) },
  };

  function permitida(vista) {
    if (sesion.inicial) return vista === 'parametros';
    return vista !== 'parametros' || sesion.admin;
  }
  let vistaActual = null;

  function navegar() {
    const nombre = (location.hash.replace(/^#\/?/, '') || 'cupos');
    const vista = VISTAS[nombre] && permitida(nombre) ? nombre : (sesion.inicial ? 'parametros' : 'cupos');
    vistaActual = vista;
    document.querySelectorAll('[data-vista]').forEach((s) => { s.hidden = s.dataset.vista !== vista; });
    document.querySelectorAll('.th-nav [data-ruta]').forEach((a) => {
      if (a.dataset.ruta === vista) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
    $('titulo').textContent = VISTAS[vista].titulo;
    $('miga').textContent = VISTAS[vista].titulo;
    document.title = `${VISTAS[vista].titulo} · Cupos STOP · Tomás Hnos.`;
    $('chip-actualizado').hidden = vista !== 'cupos' || !ultimaCarga;
    VISTAS[vista].cargar();
  }
  window.addEventListener('hashchange', navegar);
  $('btn-refrescar').addEventListener('click', () => {
    if (vistaActual === 'parametros') recargarParametros(); else VISTAS[vistaActual].cargar();
  });

  // ================================================================ CUPOS Y PEDIDOS

  const COLUMNAS = [
    { k: 'id', t: 'Turno', clase: 'nowrap' },
    { k: 'fechaTurno', t: 'Fecha turno', tipo: 'fecha' },
    { k: 'contrato', t: 'Contrato', tipo: 'num' },
    { k: 'grano', t: 'Grano', clase: 'nowrap' },
    { k: 'compradorNombre', t: 'Comprador', clase: 'recorte' },
    { k: 'corredorNombre', t: 'Corredor', clase: 'recorte' },
    { k: 'procedenciaNombre', t: 'Origen', clase: 'recorte' },
    { k: 'destinoNombre', t: 'Destino', clase: 'recorte' },
    { k: 'productorNombre', t: 'Productor', clase: 'recorte' },
    { k: 'ctg', t: 'CTG', tipo: 'num' },
    { k: 'cp', t: 'CP', tipo: 'num' },
    { k: 'estadoNombre', t: 'Estado', clase: 'nowrap' },
    { k: 'fecha', t: 'Alta', tipo: 'fechahora' },
    { k: 'actualizado', t: 'Últ. actualiz.', tipo: 'fechahora' },
    { k: 'usuarioNombre', t: 'Usuario', clase: 'nowrap' },
  ];
  const BUSCABLES = ['id', 'ctg', 'cp', 'contrato', 'grano', 'compradorNombre', 'corredorNombre',
    'procedenciaNombre', 'destinoNombre', 'productorNombre', 'usuarioNombre', 'estadoNombre'];

  const prefs = Object.assign({ orden: { k: 'fechaTurno', asc: true }, agrupar: '', estados: [], grano: '', fecha: '', sinContrato: false }, leerPrefs());
  let cupos = [];
  let estados = [];
  let ultimaCarga = null;
  let cargandoCupos = false;
  const gruposCerrados = new Set();

  function productor(c) {
    if (c.productorNombre) return c.productorNombre;
    if (!c.esProductor && c.planta) return `Tomás Hnos. · planta ${c.planta}`;
    return '';
  }

  async function cargarCupos() {
    if (cargandoCupos) return;
    cargandoCupos = true;
    try {
      const datos = await api('cupos');
      cupos = datos.cupos.map((c) => Object.assign(c, { productorNombre: productor(c) }));
      estados = datos.estados;
      ultimaCarga = datos.generado;
      $('cupos-aviso').innerHTML = '';
      const chip = $('chip-actualizado');
      chip.textContent = 'Actualizado ' + (fechaHora(ultimaCarga).split(' ')[1] || '');
      chip.hidden = vistaActual !== 'cupos';
      armarFiltros();
      dibujarCupos();
    } catch (err) {
      $('cupos-aviso').innerHTML = `<div class="th-alert th-alert--error" role="alert"><svg class="th-icon"><use href="#i-info"/></svg>${esc(err.message)}</div>`;
      if (!cupos.length) $('cupos-cuerpo').innerHTML = `<tr><td class="celda-vacia" colspan="${COLUMNAS.length}">No se pudieron cargar los cupos.</td></tr>`;
    } finally {
      cargandoCupos = false;
    }
  }

  function armarFiltros() {
    // Estados con su cantidad
    const cuenta = {};
    cupos.forEach((c) => { cuenta[c.estado] = (cuenta[c.estado] || 0) + 1; });
    const activos = new Set(prefs.estados);
    let html = `<button type="button" class="todos" data-estado="" aria-pressed="${activos.size === 0}">Todos <strong>${numero(cupos.length)}</strong></button>`;
    estados.forEach((e) => {
      html += `<button type="button" class="estado-${esc(e.id)}" data-estado="${esc(e.id)}" aria-pressed="${activos.has(e.id)}">${esc(e.nombre)} <strong>${numero(cuenta[e.id] || 0)}</strong></button>`;
    });
    $('filtro-estados').innerHTML = html;

    llenarSelect($('f-grano'), 'Todos', [...new Set(cupos.map((c) => c.grano).filter(Boolean))].sort()
      .map((g) => [g, g]), prefs.grano);
    llenarSelect($('f-fecha'), 'Todas', [...new Set(cupos.map((c) => (c.fechaTurno || '').slice(0, 10)).filter(Boolean))].sort()
      .map((f) => [f, fechaLarga(f)]), prefs.fecha);
    $('f-agrupar').value = prefs.agrupar;
    $('f-sin-contrato').checked = !!prefs.sinContrato;
  }

  function llenarSelect(sel, todos, opciones, valor) {
    sel.innerHTML = `<option value="">${esc(todos)}</option>` +
      opciones.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join('');
    sel.value = opciones.some(([v]) => v === valor) ? valor : '';
  }

  $('filtro-estados').addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    const id = b.dataset.estado === '' ? null : Number(b.dataset.estado);
    if (id === null) prefs.estados = [];
    else if (prefs.estados.includes(id)) prefs.estados = prefs.estados.filter((x) => x !== id);
    else prefs.estados = [...prefs.estados, id];
    guardarPrefs(prefs);
    armarFiltros();
    dibujarCupos();
  });
  $('f-buscar').addEventListener('input', debounce(dibujarCupos, 150));
  $('f-grano').addEventListener('change', (e) => { prefs.grano = e.target.value; guardarPrefs(prefs); dibujarCupos(); });
  $('f-fecha').addEventListener('change', (e) => { prefs.fecha = e.target.value; guardarPrefs(prefs); dibujarCupos(); });
  $('f-agrupar').addEventListener('change', (e) => { prefs.agrupar = e.target.value; gruposCerrados.clear(); guardarPrefs(prefs); dibujarCupos(); });
  $('f-sin-contrato').addEventListener('change', (e) => { prefs.sinContrato = e.target.checked; guardarPrefs(prefs); dibujarCupos(); });
  $('f-limpiar').addEventListener('click', () => {
    Object.assign(prefs, { estados: [], grano: '', fecha: '', sinContrato: false, agrupar: '' });
    $('f-buscar').value = '';
    guardarPrefs(prefs);
    armarFiltros();
    dibujarCupos();
  });

  function filtrar() {
    const texto = normalizar($('f-buscar').value.trim());
    const activos = new Set(prefs.estados);
    return cupos.filter((c) => {
      if (activos.size && !activos.has(c.estado)) return false;
      if (prefs.grano && c.grano !== prefs.grano) return false;
      if (prefs.fecha && (c.fechaTurno || '').slice(0, 10) !== prefs.fecha) return false;
      if (prefs.sinContrato && c.contrato) return false;
      if (texto && !BUSCABLES.some((k) => normalizar(c[k]).includes(texto))) return false;
      return true;
    });
  }

  function comparar(k, asc) {
    const col = COLUMNAS.find((x) => x.k === k) || COLUMNAS[0];
    const valor = (c) => (col.tipo === 'num' ? Number(c[k] || 0) : normalizar(c[k]));
    return (a, b) => {
      const va = valor(a), vb = valor(b);
      const r = va < vb ? -1 : va > vb ? 1 : String(a.id).localeCompare(String(b.id));
      return asc ? r : -r;
    };
  }

  function celda(c, col) {
    const v = c[col.k];
    switch (col.tipo) {
      case 'fecha': return `<td class="mono">${esc(fecha(v))}</td>`;
      case 'fechahora': return `<td class="mono">${esc(fechaHora(v))}</td>`;
      case 'num':
        if (col.k === 'contrato' && !v) return '<td class="num"><span class="sin-contrato">Sin contrato</span></td>';
        return `<td class="num">${esc(codigo(v))}</td>`;
      default: {
        const t = v == null || v === 'N/A' ? '' : v;
        return `<td class="${col.clase || ''}" title="${esc(t)}">${esc(t)}</td>`;
      }
    }
  }

  function filaCupo(c) {
    return `<tr class="fila-cupo estado-${esc(c.estado)}">${COLUMNAS.map((col) => celda(c, col)).join('')}</tr>`;
  }

  function dibujarCabecera() {
    $('cupos-cabecera').innerHTML = COLUMNAS.map((col) => {
      const activa = prefs.orden.k === col.k;
      const flecha = activa ? (prefs.orden.asc ? '▲' : '▼') : '';
      const aria = activa ? (prefs.orden.asc ? 'ascending' : 'descending') : 'none';
      return `<th class="ordenable${col.tipo === 'num' ? ' num' : ''}" data-k="${col.k}" aria-sort="${aria}" tabindex="0">${esc(col.t)}<span class="orden">${flecha}</span></th>`;
    }).join('');
  }

  function ordenarPor(k) {
    prefs.orden = prefs.orden.k === k ? { k, asc: !prefs.orden.asc } : { k, asc: true };
    guardarPrefs(prefs);
    dibujarCupos();
  }
  $('cupos-cabecera').addEventListener('click', (e) => { const th = e.target.closest('th'); if (th) ordenarPor(th.dataset.k); });
  $('cupos-cabecera').addEventListener('keydown', (e) => {
    const th = e.target.closest('th');
    if (th && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); ordenarPor(th.dataset.k); }
  });

  function dibujarCupos() {
    dibujarCabecera();
    const visibles = filtrar().sort(comparar(prefs.orden.k, prefs.orden.asc));
    const cuerpo = $('cupos-cuerpo');
    if (!visibles.length) {
      cuerpo.innerHTML = `<tr><td class="celda-vacia" colspan="${COLUMNAS.length}">${cupos.length ? 'Ningún cupo coincide con los filtros. Probá con "Limpiar filtros".' : 'No hay cupos en la base.'}</td></tr>`;
    } else if (!prefs.agrupar) {
      cuerpo.innerHTML = visibles.map(filaCupo).join('');
    } else {
      const grupos = new Map();
      visibles.forEach((c) => {
        let clave = prefs.agrupar === 'contrato' ? (c.contrato ? String(c.contrato) : 'Sin contrato') : (c[prefs.agrupar] || '');
        if (!clave || clave === 'N/A') clave = '(sin dato)';
        if (!grupos.has(clave)) grupos.set(clave, []);
        grupos.get(clave).push(c);
      });
      const etiqueta = $('f-agrupar').selectedOptions[0].textContent;
      const claves = [...grupos.keys()].sort((a, b) => a.localeCompare(b, 'es', { numeric: true }));
      cuerpo.innerHTML = claves.map((clave) => {
        const cerrado = gruposCerrados.has(clave);
        const filas = grupos.get(clave);
        return `<tr class="fila-grupo"${cerrado ? ' data-cerrado' : ''}><td colspan="${COLUMNAS.length}">` +
          `<button type="button" data-grupo="${esc(clave)}" aria-expanded="${!cerrado}"><svg class="th-icon"><use href="#i-chevron"/></svg>` +
          `${esc(clave)} <small>${esc(etiqueta)} · ${numero(filas.length)} ${filas.length === 1 ? 'cupo' : 'cupos'}</small></button></td></tr>` +
          (cerrado ? '' : filas.map(filaCupo).join(''));
      }).join('');
    }
    const sinContrato = visibles.filter((c) => !c.contrato).length;
    $('cupos-pie').textContent = `Mostrando ${numero(visibles.length)} de ${numero(cupos.length)} cupos` +
      (sinContrato ? ` · ${numero(sinContrato)} sin contrato` : '');
  }

  $('cupos-cuerpo').addEventListener('click', (e) => {
    const b = e.target.closest('[data-grupo]');
    if (!b) return;
    const clave = b.dataset.grupo;
    if (gruposCerrados.has(clave)) gruposCerrados.delete(clave); else gruposCerrados.add(clave);
    dibujarCupos();
  });

  setInterval(() => {
    if (vistaActual === 'cupos' && document.visibilityState === 'visible') cargarCupos();
  }, REFRESCO_MS);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible' && vistaActual === 'cupos' && ultimaCarga) cargarCupos();
  });

  // ================================================================ TURNOS SIN CTG

  const CAMPOS = ['comprador', 'corredor', 'entregador', 'vendedor'];
  const entidadesOk = {}; // campo -> true si el código es válido (o vacío)
  let pendientes = [];
  let especiesCargadas = false;
  const seleccionados = new Set();

  // Misma regla que el servidor (stop_web/turnos.py)
  function detectarTurnos(texto) {
    const vistos = new Set();
    (texto || '').split(/[\s.,;]+/).forEach((p) => {
      if (p.length >= 5 && p.length <= 50 && /^[A-Za-z0-9_\-/]+$/.test(p)) vistos.add(p);
    });
    return [...vistos];
  }

  // Campos de entidad: código + botón de búsqueda + nombre debajo (F3 abre la búsqueda, como antes)
  document.querySelectorAll('.entidad').forEach((div) => {
    const campo = div.dataset.campo;
    div.insertAdjacentHTML('beforeend',
      `<div class="entidad__fila"><input class="th-input" id="p-${campo}" inputmode="numeric" autocomplete="off" placeholder="Código (0 = sin asignar)">` +
      `<button class="th-iconbtn" type="button" data-buscar="${campo}" aria-label="Buscar ${campo}" title="Buscar (F3)"><svg class="th-icon"><use href="#i-buscar"/></svg></button></div>` +
      `<span class="th-help" id="p-${campo}-nombre">Sin asignar</span>`);
    entidadesOk[campo] = true;
    const input = $(`p-${campo}`);
    input.addEventListener('input', debounce(() => validarEntidad(campo), 300));
    input.addEventListener('keydown', (e) => { if (e.key === 'F3') { e.preventDefault(); abrirBusqueda(campo); } });
    div.querySelector('[data-buscar]').addEventListener('click', () => abrirBusqueda(campo));
  });

  async function validarEntidad(campo) {
    const input = $(`p-${campo}`), ayuda = $(`p-${campo}-nombre`), div = input.closest('.entidad');
    const valor = input.value.trim();
    const marcar = (ok, texto) => {
      entidadesOk[campo] = ok;
      div.classList.toggle('is-error', !ok);
      ayuda.classList.toggle('ok', ok && texto !== 'Sin asignar');
      ayuda.textContent = texto;
      ayuda.title = texto;
      actualizarCarga();
    };
    if (!valor || valor === '0') return marcar(true, 'Sin asignar');
    if (!/^\d{1,9}$/.test(valor)) return marcar(false, 'El código tiene que ser un número.');
    entidadesOk[campo] = false;
    actualizarCarga();
    try {
      const lista = await api('entidades?codigo=' + encodeURIComponent(valor));
      if (input.value.trim() !== valor) return; // cambió mientras consultaba
      const e = lista[0];
      if (!e) return marcar(false, `No existe la entidad ${valor}.`);
      marcar(true, `${e.nombre} (${e.cuit || 's/CUIT'})${e.inactiva ? ' · inactiva' : ''}`);
    } catch (err) { marcar(false, err.message); }
  }

  // Diálogo de búsqueda de entidades
  const dlgEntidad = $('dlg-entidad');
  let campoBuscado = null;
  let resultados = [];
  let elegido = -1;

  function abrirBusqueda(campo) {
    campoBuscado = campo;
    $('dlg-entidad-titulo').textContent = 'Buscar ' + campo;
    $('dlg-entidad-q').value = '';
    resultados = [];
    elegido = -1;
    dibujarResultados('Escribí al menos 2 letras del nombre, el CUIT o el código.');
    dlgEntidad.showModal();
    $('dlg-entidad-q').focus();
  }

  function dibujarResultados(vacio) {
    const cuerpo = $('dlg-entidad-cuerpo');
    if (!resultados.length) { cuerpo.innerHTML = `<tr><td class="celda-vacia" colspan="3">${esc(vacio)}</td></tr>`; return; }
    cuerpo.innerHTML = resultados.map((e, i) =>
      `<tr data-i="${i}" aria-selected="${i === elegido}"><td class="num">${esc(e.codigo)}</td>` +
      `<td>${esc(e.nombre)}${e.inactiva ? ' <span class="th-status th-status--neutro">Inactiva</span>' : ''}</td><td class="mono">${esc(e.cuit)}</td></tr>`).join('');
  }

  const buscarEntidades = debounce(async () => {
    const q = $('dlg-entidad-q').value.trim();
    if (q.length < 2) { resultados = []; dibujarResultados('Escribí al menos 2 letras del nombre, el CUIT o el código.'); return; }
    try {
      const lista = await api('entidades?q=' + encodeURIComponent(q));
      if ($('dlg-entidad-q').value.trim() !== q) return;
      resultados = lista;
      elegido = lista.length ? 0 : -1;
      dibujarResultados('No se encontraron entidades. Probá con otra parte del nombre o el CUIT.');
    } catch (err) { resultados = []; dibujarResultados(err.message); }
  }, 250);

  function elegir(i) {
    const e = resultados[i];
    if (!e || !campoBuscado) return;
    $(`p-${campoBuscado}`).value = e.codigo;
    dlgEntidad.close();
    validarEntidad(campoBuscado);
    $(`p-${campoBuscado}`).focus();
  }

  $('dlg-entidad-q').addEventListener('input', buscarEntidades);
  $('dlg-entidad-q').addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!resultados.length) return;
      elegido = (elegido + (e.key === 'ArrowDown' ? 1 : -1) + resultados.length) % resultados.length;
      dibujarResultados('');
      const fila = $('dlg-entidad-cuerpo').querySelector('[aria-selected="true"]');
      if (fila) fila.scrollIntoView({ block: 'nearest' });
    } else if (e.key === 'Enter') {
      e.preventDefault();
      elegir(elegido);
    }
  });
  $('dlg-entidad-cuerpo').addEventListener('click', (e) => {
    const fila = e.target.closest('tr[data-i]');
    if (fila) elegir(Number(fila.dataset.i));
  });

  // Formulario de carga
  const texto = $('p-texto');
  function actualizarCarga() {
    const turnos = detectarTurnos(texto.value);
    $('p-detectados').textContent = turnos.length
      ? `Se detectaron ${numero(turnos.length)} ${turnos.length === 1 ? 'turno' : 'turnos'}.`
      : 'No se detectaron turnos (cada código tiene que tener al menos 5 caracteres).';
    $('p-vista-previa').innerHTML = turnos.length
      ? turnos.map((t) => `<span class="th-badge">${esc(t)}</span>`).join('')
      : '<div class="th-empty"><strong>Todavía no hay turnos</strong>Pegá los códigos en el campo "Turnos".</div>';
    const boton = $('p-agregar');
    boton.querySelector('span').textContent = turnos.length > 1 ? `Agregar ${numero(turnos.length)} turnos` : 'Agregar turno';
    boton.disabled = !turnos.length || !$('p-especie').value || !$('p-fecha').value ||
      CAMPOS.some((c) => !entidadesOk[c]);
    return turnos;
  }
  texto.addEventListener('input', debounce(actualizarCarga, 120));
  $('p-especie').addEventListener('change', actualizarCarga);
  $('p-fecha').addEventListener('change', actualizarCarga);

  function limpiarCarga() {
    texto.value = '';
    actualizarCarga();
    texto.focus();
  }
  $('p-limpiar').addEventListener('click', limpiarCarga);

  $('form-pendientes').addEventListener('submit', async (e) => {
    e.preventDefault();
    const turnos = actualizarCarga();
    if ($('p-agregar').disabled) return;
    const especie = $('p-especie').selectedOptions[0].textContent;
    const ok = await confirmar('Agregar turnos sin CTG',
      `Se van a agregar ${numero(turnos.length)} ${turnos.length === 1 ? 'turno' : 'turnos'} de ${especie} para el ${fecha($('p-fecha').value)}.`,
      'Agregar turnos');
    if (!ok) return;
    const boton = $('p-agregar');
    boton.disabled = true;
    try {
      const cuerpo = { texto: texto.value, especie: Number($('p-especie').value), fecha: $('p-fecha').value };
      CAMPOS.forEach((c) => { cuerpo[c] = Number($(`p-${c}`).value.trim() || 0); });
      const r = await api('pendientes', { method: 'POST', body: cuerpo });
      const repetidos = r.detectados - r.agregados;
      aviso((r.agregados === 1 ? 'Se agregó 1 turno' : `Se agregaron ${numero(r.agregados)} turnos`) +
        (repetidos ? ` (${numero(repetidos)} ya ${repetidos === 1 ? 'estaba pendiente' : 'estaban pendientes'}).` : '.'));
      limpiarCarga();
      await cargarListaPendientes();
    } catch (err) {
      aviso(err.message, 'error');
    } finally {
      actualizarCarga();
    }
  });

  // Lista de pendientes
  async function cargarPendientes() {
    const fechaInput = $('p-fecha');
    fechaInput.min = hoyISO();
    if (!fechaInput.value || fechaInput.value < fechaInput.min) fechaInput.value = fechaInput.min;
    if (!especiesCargadas) {
      try {
        const especies = await api('especies');
        $('p-especie').innerHTML = '<option value="">Seleccioná una especie…</option>' +
          especies.map((x) => `<option value="${esc(x.id)}">${esc(x.nombre)}</option>`).join('');
        especiesCargadas = true;
      } catch (err) { aviso(err.message, 'error'); }
    }
    actualizarCarga();
    await cargarListaPendientes();
  }

  async function cargarListaPendientes() {
    try {
      pendientes = await api('pendientes');
    } catch (err) {
      $('pend-cuerpo').innerHTML = `<tr><td class="celda-vacia" colspan="10">${esc(err.message)}</td></tr>`;
      return;
    }
    const existentes = new Set(pendientes.map((p) => p.turno));
    [...seleccionados].forEach((t) => { if (!existentes.has(t)) seleccionados.delete(t); });
    dibujarPendientes();
  }

  function entidad(nombre, cod) {
    if (!cod || Number(cod) === 0) return '';
    return nombre ? nombre : `Código ${cod}`;
  }

  function filtrarPendientes() {
    const q = normalizar($('pend-buscar').value.trim());
    if (!q) return pendientes;
    return pendientes.filter((p) => ['turno', 'usuario', 'especie', 'destinatarioNombre', 'corredorNombre',
      'entregadorNombre', 'vendedorNombre', 'contrato'].some((k) => normalizar(p[k]).includes(q)));
  }

  function dibujarPendientes() {
    const nav = $('nav-pendientes');
    nav.textContent = pendientes.length;
    nav.hidden = !pendientes.length;
    $('pend-cantidad').textContent = `${numero(pendientes.length)} ${pendientes.length === 1 ? 'turno' : 'turnos'}`;
    const visibles = filtrarPendientes();
    $('pend-cuerpo').innerHTML = visibles.length ? visibles.map((p) => {
      const sel = seleccionados.has(p.turno);
      return `<tr><td class="col-check"><input type="checkbox" data-turno="${esc(p.turno)}" ${sel ? 'checked' : ''} aria-label="Seleccionar ${esc(p.turno)}"></td>` +
        `<td class="nowrap">${esc(p.turno)}</td><td class="mono">${esc(fecha(p.fecha))}</td><td>${esc(p.especie)}</td>` +
        `<td class="recorte">${esc(entidad(p.destinatarioNombre, p.destinatario))}</td>` +
        `<td class="recorte">${esc(entidad(p.corredorNombre, p.corredor))}</td>` +
        `<td class="recorte">${esc(entidad(p.entregadorNombre, p.entregador))}</td>` +
        `<td class="recorte">${esc(entidad(p.vendedorNombre, p.vendedor))}</td>` +
        `<td class="num">${p.contrato ? esc(p.contrato) : '<span class="sin-contrato">Sin contrato</span>'}</td>` +
        `<td class="nowrap">${esc(p.usuario)}</td></tr>`;
    }).join('') : `<tr><td class="celda-vacia" colspan="10">${pendientes.length ? 'Ningún turno coincide con la búsqueda.' : 'No hay turnos sin CTG pendientes.'}</td></tr>`;
    const todosVisiblesSel = visibles.length && visibles.every((p) => seleccionados.has(p.turno));
    $('pend-todos').checked = !!todosVisiblesSel;
    $('pend-todos').indeterminate = !todosVisiblesSel && visibles.some((p) => seleccionados.has(p.turno));
    const boton = $('pend-eliminar');
    boton.disabled = !seleccionados.size;
    boton.querySelector('span').textContent = seleccionados.size ? `Eliminar ${numero(seleccionados.size)} ${seleccionados.size === 1 ? 'seleccionado' : 'seleccionados'}` : 'Eliminar seleccionados';
  }

  $('pend-buscar').addEventListener('input', debounce(dibujarPendientes, 150));
  $('pend-cuerpo').addEventListener('change', (e) => {
    const t = e.target.dataset.turno;
    if (t === undefined) return;
    if (e.target.checked) seleccionados.add(t); else seleccionados.delete(t);
    dibujarPendientes();
  });
  $('pend-todos').addEventListener('change', (e) => {
    filtrarPendientes().forEach((p) => { if (e.target.checked) seleccionados.add(p.turno); else seleccionados.delete(p.turno); });
    dibujarPendientes();
  });
  $('pend-eliminar').addEventListener('click', async () => {
    const turnos = [...seleccionados];
    if (!turnos.length) return;
    const ok = await confirmar('Eliminar turnos sin CTG',
      `Se van a eliminar ${numero(turnos.length)} ${turnos.length === 1 ? 'turno' : 'turnos'} de la lista de pendientes. Esta acción no se puede deshacer.`,
      'Eliminar', true);
    if (!ok) return;
    try {
      const r = await api('pendientes/eliminar', { method: 'POST', body: { turnos } });
      seleccionados.clear();
      aviso(r.eliminados === 1 ? 'Se eliminó 1 turno sin CTG.' : `Se eliminaron ${numero(r.eliminados)} turnos sin CTG.`);
      await cargarListaPendientes();
    } catch (err) { aviso(err.message, 'error'); }
  });

  // ================================================================ PARÁMETROS

  const par = { datos: null, sucio: false };
  const BOTON_PRUEBA = {
    mysql: 'Probar conexión', oracle: 'Probar conexión', stop: 'Probar token', afip: 'Probar certificado y AFIP',
  };
  const MAX_CERTIFICADO = 1024 * 1024;

  async function cargarParametros(forzar) {
    if (par.datos && par.sucio && !forzar) { marcarCambios(); return; } // vuelve sin perder lo editado
    try {
      pintarParametros(await api('parametros'));
    } catch (err) {
      $('par-grupos').innerHTML = `<div class="th-alert th-alert--error" role="alert">${esc(err.message)}</div>`;
    }
  }

  async function recargarParametros() {
    if (par.sucio && !(await confirmar('Descartar cambios',
      'Hay parámetros modificados sin guardar. ¿Los descartás y volvés a leer los guardados?', 'Descartar', true))) return;
    cargarParametros(true);
  }

  function marcas(p) {
    let html = '';
    if (p.tipo === 'secreto') {
      html += p.configurada ? '<span class="th-status th-status--ok">Configurada</span>'
        : '<span class="th-status th-status--neutro">Sin configurar</span>';
    }
    if (p.reinicio) html += '<span class="th-status th-status--aviso">Requiere reiniciar</span>';
    return html;
  }

  function control(p, id) {
    const comun = `id="${id}" data-clave="${esc(p.clave)}"`;
    const valor = esc(p.valor);
    switch (p.tipo) {
      case 'bool':
        return `<label class="th-check"><input type="checkbox" ${comun}${p.valor === 'true' ? ' checked' : ''}> Activado</label>`;
      case 'opcion': {
        const opciones = p.opciones.includes(p.valor) || !p.valor ? p.opciones : [p.valor].concat(p.opciones);
        return `<select class="th-select" ${comun}>${opciones.map((o) =>
          `<option value="${esc(o)}"${o === p.valor ? ' selected' : ''}>${esc(o)}</option>`).join('')}</select>`;
      }
      case 'secreto':
        return `<input class="th-input" type="password" autocomplete="new-password" ${comun} placeholder="${
          p.configurada ? 'Dejá vacío para no cambiarla' : 'Sin configurar'}">`;
      case 'hora':
        return `<input class="th-input" type="time" ${comun} value="${valor}">`;
      case 'entero':
        return `<input class="th-input" type="text" inputmode="numeric" autocomplete="off" ${comun} value="${valor}">`;
      default:
        return `<input class="th-input" type="text" autocomplete="off" spellcheck="false" ${comun} value="${valor}">`;
    }
  }

  function campoParametro(p) {
    const id = 'par-' + p.clave;
    const entorno = p.en_entorno
      ? '<span class="th-help entorno">También está definido como variable de entorno del servidor: ese valor manda sobre el que se guarde acá.</span>'
      : '';
    return `<div class="th-field par-campo" data-campo="${esc(p.clave)}">
      <label class="th-label" for="${id}">${esc(p.etiqueta)} ${marcas(p)}</label>
      ${control(p, id)}
      <span class="th-help" data-ayuda="${esc(p.ayuda)}">${esc(p.ayuda)}</span>${entorno}
    </div>`;
  }

  function pintarParametros(datos) {
    par.datos = datos;
    $('par-inicial').hidden = !sesion.inicial || datos.configurado;
    $('par-listo').hidden = !(sesion.inicial && datos.configurado);
    const porGrupo = {};
    datos.parametros.forEach((p) => { (porGrupo[p.grupo] = porGrupo[p.grupo] || []).push(p); });
    $('par-grupos').innerHTML = Object.keys(datos.grupos).map((g) => {
      const lista = porGrupo[g] || [];
      const acciones = (g === 'afip'
        ? '<button class="th-btn th-btn--secundario th-btn--sm" type="button" data-subir><svg class="th-icon"><use href="#i-subir"/></svg><span>Subir certificado</span></button>'
        : '') + (BOTON_PRUEBA[g] && lista.some((p) => p.prueba === g)
        ? `<button class="th-btn th-btn--secundario th-btn--sm" type="button" data-probar="${esc(g)}"><svg class="th-icon"><use href="#i-enchufe"/></svg><span>${esc(BOTON_PRUEBA[g])}</span></button>`
        : '');
      return `<section class="th-card" data-grupo="${esc(g)}">
        <div class="th-card__header"><div><h2 class="th-card__title">${esc(datos.grupos[g])}</h2></div>
          <div class="par-acciones">${acciones}</div></div>
        <div class="th-grid">${lista.map(campoParametro).join('')}</div>
        <div class="par-prueba" data-resultado hidden></div>
      </section>`;
    }).join('');
    marcarCambios();
  }

  function valorDe(el) { return el.type === 'checkbox' ? (el.checked ? 'true' : 'false') : el.value; }

  // Solo lo que cambió. Claves: vacío = no se toca. Resto: vacío = vuelve al valor por defecto.
  function cambios() {
    const salida = {};
    if (!par.datos) return salida;
    par.datos.parametros.forEach((p) => {
      const el = $('par-' + p.clave);
      if (!el) return;
      const v = valorDe(el);
      if (p.tipo === 'secreto') { if (v !== '') salida[p.clave] = v; } else if (v.trim() !== (p.valor || '')) salida[p.clave] = v.trim();
    });
    return salida;
  }

  function marcarCambios() {
    const c = cambios();
    const n = Object.keys(c).length;
    par.sucio = n > 0;
    document.querySelectorAll('.par-campo').forEach((f) => f.classList.toggle('is-cambiado', f.dataset.campo in c));
    $('par-cambios').textContent = n === 0 ? 'Sin cambios.'
      : (n === 1 ? '1 parámetro modificado sin guardar.' : `${n} parámetros modificados sin guardar.`);
    $('par-barra').classList.toggle('is-sucio', par.sucio);
    $('par-guardar').disabled = !par.sucio;
    $('par-descartar').disabled = !par.sucio;
  }

  function limpiarErrores() {
    document.querySelectorAll('.par-campo.is-error').forEach((f) => {
      f.classList.remove('is-error');
      const ayuda = f.querySelector('[data-ayuda]');
      ayuda.textContent = ayuda.dataset.ayuda;
    });
  }

  function mostrarErrores(errores) {
    let primero = null;
    const otros = [];
    Object.entries(errores).forEach(([clave, texto]) => {
      const f = document.querySelector(`.par-campo[data-campo="${CSS.escape(clave)}"]`);
      if (!f) { otros.push(`${clave}: ${texto}`); return; }
      f.classList.add('is-error');
      f.querySelector('[data-ayuda]').textContent = texto;
      primero = primero || f;
    });
    if (primero) { primero.scrollIntoView({ block: 'center' }); primero.querySelector('[data-clave]').focus(); }
    if (otros.length) aviso(otros.join(' · '), 'error');
  }

  const etiqueta = (clave) => {
    const p = par.datos && par.datos.parametros.find((x) => x.clave === clave);
    return p ? p.etiqueta : clave;
  };

  async function guardarParametros() {
    const valores = cambios();
    if (!Object.keys(valores).length) return true;
    limpiarErrores();
    $('par-guardar').disabled = true;
    try {
      const r = await api('parametros', { method: 'PUT', body: { valores } });
      pintarParametros(r);
      const n = r.cambiados.length;
      aviso(n === 0 ? 'No había nada distinto para guardar.' : (n === 1 ? 'Se guardó 1 parámetro.' : `Se guardaron ${n} parámetros.`));
      if (r.reinicio.length) {
        aviso(`Reiniciá el servicio y la app web para que tome${r.reinicio.length === 1 ? '' : 'n'} efecto: ${
          r.reinicio.map(etiqueta).join(', ')}.`, 'aviso');
      }
      return true;
    } catch (err) {
      if (err.datos && err.datos.errores) mostrarErrores(err.datos.errores);
      aviso(err.message, 'error');
      marcarCambios();
      return false;
    }
  }

  // Probar y subir el certificado trabajan con lo guardado: si hay cambios, primero se guardan.
  async function guardarAntesDe(accion) {
    if (!par.sucio) return true;
    if (!(await confirmar('Guardar los cambios', `${accion} usa los parámetros guardados. ¿Guardás los cambios primero?`,
      'Guardar y seguir'))) return false;
    return guardarParametros();
  }

  async function probarGrupo(grupo) {
    if (!(await guardarAntesDe('La prueba'))) return;
    const tarjeta = document.querySelector(`[data-grupo="${CSS.escape(grupo)}"]`);
    const boton = tarjeta.querySelector('[data-probar]');
    const texto = boton.querySelector('span');
    const original = texto.textContent;
    const resultado = tarjeta.querySelector('[data-resultado]');
    boton.disabled = true;
    texto.textContent = 'Probando…';
    resultado.hidden = true;
    try {
      const r = await api('parametros/probar', { method: 'POST', body: { grupo } });
      resultado.innerHTML = `<div class="th-alert th-alert--${r.ok ? 'ok' : 'error'}" role="status">
        <svg class="th-icon"><use href="#i-info"/></svg>
        <div><strong>${esc(r.detalle)}</strong><ul>${r.pasos.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div></div>`;
      resultado.hidden = false;
    } catch (err) {
      aviso(err.message, 'error');
    } finally {
      boton.disabled = false;
      texto.textContent = original;
    }
  }

  async function subirCertificado(archivo) {
    if (archivo.size === 0 || archivo.size > MAX_CERTIFICADO) {
      aviso('El certificado tiene que ser un .pfx de menos de 1 MB.', 'error');
      return;
    }
    if (!(await guardarAntesDe('La subida del certificado'))) return;
    try {
      pintarParametros(await api('parametros/certificado', { method: 'POST', archivo }));
      aviso('Certificado subido. Cargá su contraseña si hace falta y probá la conexión con AFIP.');
    } catch (err) { aviso(err.message, 'error'); }
  }

  $('par-grupos').addEventListener('input', marcarCambios);
  $('par-grupos').addEventListener('change', marcarCambios);
  $('par-grupos').addEventListener('click', (e) => {
    const probar = e.target.closest('[data-probar]');
    if (probar) probarGrupo(probar.dataset.probar);
    if (e.target.closest('[data-subir]')) $('par-archivo').click();
  });
  $('par-archivo').addEventListener('change', () => {
    const archivo = $('par-archivo').files[0];
    $('par-archivo').value = '';
    if (archivo) subirCertificado(archivo);
  });
  $('par-guardar').addEventListener('click', guardarParametros);
  $('par-descartar').addEventListener('click', () => { limpiarErrores(); pintarParametros(par.datos); });
  window.addEventListener('beforeunload', (e) => {
    if (par.sucio) { e.preventDefault(); e.returnValue = ''; }
  });

  // ---------------------------------------------------------------- arranque

  iniciarSesion().then(navegar).catch((err) => {
    if (err.message !== 'Sesión vencida.') aviso(err.message, 'error');
  });
})();
