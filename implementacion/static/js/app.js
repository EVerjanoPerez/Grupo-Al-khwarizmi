/* TurbineH · comportamiento de la interfaz (sin dependencias). */
(function () {
  'use strict';

  const $ = (sel, raiz) => (raiz || document).querySelector(sel);
  const $$ = (sel, raiz) => Array.from((raiz || document).querySelectorAll(sel));

  // ------------------------------------------------------------ importes en formato español
  function redondear(x) { return Math.round((x + Number.EPSILON) * 100) / 100; }
  function numero(texto) {
    if (typeof texto === 'number') return texto;
    let t = String(texto || '').replace(/[€%\s]/g, '').replace('−', '-');
    if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.');
    const n = parseFloat(t);
    return isNaN(n) ? 0 : n;
  }
  function euros(x, moneda) {
    const simbolo = { EUR: '€', USD: '$', GBP: '£' }[moneda || 'EUR'] || moneda;
    const neg = x < 0;
    const [ent, dec] = Math.abs(x).toFixed(2).split('.');
    return (neg ? '−' : '') + ent.replace(/\B(?=(\d{3})+(?!\d))/g, '.') + ',' + dec + ' ' + simbolo;
  }
  window.TurbineH = { euros, numero };

  // ------------------------------------------------------------ ventanas (modales y paneles)
  document.addEventListener('click', (e) => {
    const abrir = e.target.closest('[data-abrir]');
    if (abrir) {
      e.preventDefault();
      const d = document.getElementById(abrir.dataset.abrir);
      if (d) {
        if (abrir.dataset.valor !== undefined) {
          const campo = d.querySelector('[data-recibe]');
          if (campo) campo.value = abrir.dataset.valor;
        }
        d.showModal();
        const primero = d.querySelector('input:not([type=hidden]), select, textarea');
        if (primero) primero.focus();
      }
      return;
    }
    const cerrar = e.target.closest('[data-cerrar]');
    if (cerrar) {
      e.preventDefault();
      cerrar.closest('dialog').close();
      return;
    }
    if (e.target.tagName === 'DIALOG') {
      const r = e.target.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) e.target.close();
    }
  });
  $$('dialog[data-abierto]').forEach((d) => d.showModal());

  // ------------------------------------------------------------ filas que enlazan
  document.addEventListener('click', (e) => {
    const fila = e.target.closest('tr[data-href]');
    if (!fila || e.target.closest('a, button, input, label, select')) return;
    if (document.body.classList.contains('seleccionando') && fila.querySelector('input[type=checkbox]')) {
      const c = fila.querySelector('input[type=checkbox]');
      c.checked = !c.checked;
      c.dispatchEvent(new Event('change', { bubbles: true }));
      return;
    }
    if (e.ctrlKey || e.metaKey) window.open(fila.dataset.href, '_blank');
    else window.location = fila.dataset.href;
  });
  document.addEventListener('keydown', (e) => {
    const fila = e.target.closest && e.target.closest('tr[data-href]');
    if (fila && e.key === 'Enter') window.location = fila.dataset.href;
  });

  // ------------------------------------------------------------ menú desplegable (pantallas estrechas)
  const botonMenu = $('.menu-movil');
  if (botonMenu) {
    const abrir = (si) => { $('.app').classList.toggle('menu-abierto', si); botonMenu.setAttribute('aria-expanded', si ? 'true' : 'false'); };
    botonMenu.addEventListener('click', () => abrir(!$('.app').classList.contains('menu-abierto')));
    document.addEventListener('click', (e) => {
      if ($('.app').classList.contains('menu-abierto') && !e.target.closest('.nav, .menu-movil')) abrir(false);
    });
  }

  // ------------------------------------------------------------ mensajes
  $$('.mensajes .aviso').forEach((m, i) => setTimeout(() => m.remove(), 7000 + i * 800));

  // ------------------------------------------------------------ protección frente al doble clic (FR57)
  document.addEventListener('submit', (e) => {
    const form = e.target;
    if (form.dataset.confirmar && !window.confirm(form.dataset.confirmar)) { e.preventDefault(); return; }
    if (form.method.toLowerCase() !== 'post' || form.dataset.repetible !== undefined) return;
    if (form.dataset.enviado) { e.preventDefault(); return; }
    form.dataset.enviado = '1';
    setTimeout(() => {
      $$('button[type=submit], button:not([type])', form).forEach((b) => { b.disabled = true; });
      const boton = e.submitter;
      if (boton && boton.name) {
        const oculto = document.createElement('input');
        oculto.type = 'hidden'; oculto.name = boton.name; oculto.value = boton.value;
        form.appendChild(oculto);
      }
    }, 0);
  });
  // Botones que envían un formulario con otro valor de "accion"
  $$('select[data-autoenviar]').forEach((s) => s.addEventListener('change', () => s.form.submit()));

  // ------------------------------------------------------------ redirección de la pantalla de carga
  const redirigir = $('[data-redirigir]');
  if (redirigir) setTimeout(() => { window.location = redirigir.dataset.redirigir; }, parseInt(redirigir.dataset.espera || '1600', 10));

  // ------------------------------------------------------------ editor de líneas de factura y presupuesto
  const editor = $('[data-lineas]');
  if (editor) {
    const cuerpo = $('tbody', editor);
    const plantilla = $('#plantilla-linea');
    const moneda = editor.dataset.moneda || 'EUR';
    const catalogo = JSON.parse(($('#catalogo-json') || { textContent: '[]' }).textContent);

    function recalcular() {
      let base = 0;
      const porTipo = {};
      $$('tr.linea', cuerpo).forEach((tr) => {
        const cant = numero($('[name=cantidad]', tr).value);
        const precio = numero($('[name=precio]', tr).value);
        const dto = numero($('[name=descuento]', tr).value);
        const iva = numero($('[name=impuesto]', tr).value);
        const b = redondear(cant * precio * (100 - dto) / 100);
        const c = redondear(b * iva / 100);
        base += b;
        porTipo[iva] = (porTipo[iva] || 0) + c;
        $('.total-linea', tr).textContent = euros(b, moneda);
      });
      const impuestos = Object.values(porTipo).reduce((a, b) => a + b, 0);
      $('#total-base').textContent = euros(base, moneda);
      $('#total-impuestos').textContent = euros(impuestos, moneda);
      $('#total-total').textContent = euros(base + impuestos, moneda);
      const umbral = numero(editor.dataset.umbral || '0');
      const aviso = $('#aviso-umbral');
      if (aviso) aviso.classList.toggle('oculto', !(umbral && base + impuestos >= umbral));
      const boton = $('#boton-emitir');
      if (boton && umbral) boton.textContent = base + impuestos >= umbral ? 'Solicitar aprobación' : 'Emitir factura';
    }
    function nuevaLinea(datos) {
      const tr = plantilla.content.firstElementChild.cloneNode(true);
      if (datos) {
        $('[name=concepto]', tr).value = datos.nombre;
        $('[name=precio]', tr).value = String(datos.precio).replace('.', ',');
        $('[name=impuesto]', tr).value = datos.impuesto;
        $('[name=producto]', tr).value = datos.id;
      }
      cuerpo.appendChild(tr);
      recalcular();
      $('[name=concepto]', tr).focus();
    }
    editor.addEventListener('input', recalcular);
    editor.addEventListener('change', recalcular);
    editor.addEventListener('click', (e) => {
      if (e.target.closest('.quitar')) {
        e.preventDefault();
        const filas = $$('tr.linea', cuerpo);
        if (filas.length > 1) e.target.closest('tr').remove(); else $$('input', filas[0]).forEach((i) => { if (i.name !== 'cantidad') i.value = ''; });
        recalcular();
      }
    });
    const anadir = $('#anadir-linea');
    if (anadir) anadir.addEventListener('click', (e) => { e.preventDefault(); nuevaLinea(); });
    const selCatalogo = $('#anadir-catalogo');
    if (selCatalogo) selCatalogo.addEventListener('change', () => {
      const p = catalogo.find((x) => String(x.id) === selCatalogo.value);
      if (p) {
        const vacia = $$('tr.linea', cuerpo).find((tr) => !$('[name=concepto]', tr).value && !$('[name=precio]', tr).value);
        if (vacia) {
          $('[name=concepto]', vacia).value = p.nombre;
          $('[name=precio]', vacia).value = String(p.precio).replace('.', ',');
          $('[name=impuesto]', vacia).value = p.impuesto;
          $('[name=producto]', vacia).value = p.id;
          recalcular();
        } else nuevaLinea(p);
      }
      selCatalogo.value = '';
    });
    if (!$$('tr.linea', cuerpo).length) nuevaLinea();
    recalcular();
  }

  // ------------------------------------------------------------ selección masiva de clientes (CU-33)
  const tablaSel = $('[data-seleccion]');
  if (tablaSel) {
    const barra = $('#barra-masiva');
    const contador = $('#contador-seleccion');
    const todos = $('#seleccionar-todos');
    function actualizar() {
      const marcados = $$('input[name=ids]:checked', tablaSel);
      contador.textContent = marcados.length + (marcados.length === 1 ? ' seleccionado' : ' seleccionados');
      barra.classList.toggle('oculto', marcados.length === 0);
      $$('[data-ids]').forEach((campo) => { campo.value = marcados.map((m) => m.value).join(','); });
    }
    tablaSel.addEventListener('change', actualizar);
    if (todos) todos.addEventListener('change', () => { $$('input[name=ids]', tablaSel).forEach((c) => { c.checked = todos.checked; }); actualizar(); });
    const botonSel = $('#modo-seleccion');
    if (botonSel) botonSel.addEventListener('click', (e) => {
      e.preventDefault();
      document.body.classList.toggle('seleccionando');
      $$('.col-sel').forEach((c) => c.classList.toggle('oculto'));
      if (!document.body.classList.contains('seleccionando')) { $$('input[name=ids]', tablaSel).forEach((c) => { c.checked = false; }); actualizar(); }
    });
    $$('[data-cancelar-seleccion]').forEach((b) => b.addEventListener('click', (e) => { e.preventDefault(); botonSel.click(); }));
    if (document.body.classList.contains('seleccionando')) actualizar();
  }

  // ------------------------------------------------------------ plantillas: variables y vista previa
  const editorPlantilla = $('[data-plantilla]');
  if (editorPlantilla) {
    const cuerpo = $('textarea[name=cuerpo]', editorPlantilla);
    const asunto = $('input[name=asunto]', editorPlantilla);
    const ejemplo = JSON.parse($('#ejemplo-json').textContent);
    let ultimo = cuerpo;
    [cuerpo, asunto].forEach((c) => c && c.addEventListener('focus', () => { ultimo = c; }));
    function previsualizar() {
      const conocidas = Object.keys(ejemplo);
      const texto = cuerpo.value.replace(/\{(\w+)\}/g, (m, v) => (v in ejemplo ? ejemplo[v] : m));
      $('#vista-previa').textContent = texto;
      const desconocidas = (cuerpo.value + ' ' + (asunto ? asunto.value : '')).match(/\{(\w+)\}/g) || [];
      const malas = desconocidas.map((v) => v.slice(1, -1)).filter((v) => !conocidas.includes(v));
      const aviso = $('#aviso-variables');
      aviso.classList.toggle('oculto', malas.length === 0);
      aviso.querySelector('span').textContent = 'Variable desconocida: ' + malas.map((v) => '{' + v + '}').join(', ');
    }
    $$('[data-variable]', editorPlantilla).forEach((b) => b.addEventListener('click', (e) => {
      e.preventDefault();
      const v = '{' + b.dataset.variable + '}';
      const ini = ultimo.selectionStart, fin = ultimo.selectionEnd;
      ultimo.value = ultimo.value.slice(0, ini) + v + ultimo.value.slice(fin);
      ultimo.focus();
      ultimo.selectionStart = ultimo.selectionEnd = ini + v.length;
      previsualizar();
    }));
    editorPlantilla.addEventListener('input', previsualizar);
    previsualizar();
  }

  // ------------------------------------------------------------ conciliación: suma de lo seleccionado
  const conciliar = $('[data-conciliar]');
  if (conciliar) {
    const importe = numero(conciliar.dataset.importe);
    const moneda = conciliar.dataset.moneda;
    function suma() {
      let total = 0;
      $$('input[name=facturas]:checked', conciliar).forEach((c) => { total += numero(c.dataset.pendiente); });
      $('#sel-total').textContent = euros(total, moneda);
      const dif = redondear(importe - total);
      $('#sel-diferencia').textContent = euros(dif, moneda);
      $('#aviso-cuadra').classList.toggle('oculto', !(total > 0 && dif === 0));
      $('#aviso-no-cuadra').classList.toggle('oculto', !(total > 0 && dif !== 0));
    }
    conciliar.addEventListener('change', suma);
    $$('.tarjeta-mini input[type=checkbox]', conciliar).forEach((c) => c.addEventListener('change', () => c.closest('.tarjeta-mini').classList.toggle('sel', c.checked)));
    suma();
  }

  // ------------------------------------------------------------ vista previa del descuento
  const desc = $('[data-descuento]');
  if (desc) {
    const cuota = numero(desc.dataset.cuota);
    function calcular() {
      const tipo = ($('input[name=tipo]:checked', desc) || {}).value;
      const valor = numero(($('input[name=valor]', desc) || {}).value);
      let nueva = cuota;
      if (tipo === 'DESCUENTO') nueva = redondear(cuota * (100 - valor) / 100);
      if (tipo === 'MES_GRATIS') nueva = 0;
      if (tipo === 'PRECIO_PACTADO') nueva = valor || cuota;
      $('#cuota-nueva').textContent = euros(nueva);
      $('#campo-valor').classList.toggle('oculto', tipo === 'MES_GRATIS');
      $('#etiqueta-valor').textContent = tipo === 'PRECIO_PACTADO' ? 'Precio pactado (€ al mes, IVA incl.)' : 'Descuento (%)';
    }
    desc.addEventListener('input', calcular);
    desc.addEventListener('change', calcular);
    calcular();
  }
})();
