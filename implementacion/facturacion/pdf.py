"""PDF de facturas y presupuestos con la identidad corporativa y en el idioma del cliente (FR27).

El PDF de una factura emitida se genera una sola vez y se guarda (FR27.1): las descargas y la vista
previa sirven siempre ese mismo fichero, así que un cambio de plantilla o de logo no altera las
facturas históricas (NFR7)."""
from nucleo.dinero import formato_importe, formato_numero
from nucleo.pdf import DocumentoPDF, dibujar_simbolo

TEXTOS = {
    'es': {'FACTURA': 'FACTURA', 'RECTIFICATIVA': 'FACTURA RECTIFICATIVA', 'PRESUPUESTO': 'PRESUPUESTO',
           'numero': 'Nº', 'al_emitir': 'Nº al emitir', 'fecha': 'Fecha', 'vence': 'Vencimiento', 'valido': 'Válido hasta',
           'facturar_a': 'Facturar a', 'emisor': 'Emisor', 'concepto': 'Concepto', 'cantidad': 'Cant.', 'precio': 'Precio',
           'dto': 'Dto.', 'iva': 'IVA', 'importe': 'Importe', 'base': 'Base imponible', 'total': 'Total',
           'condiciones': 'Condiciones de pago', 'pago': 'Pago por transferencia a {iban} antes del {vence}.',
           'rectifica': 'Rectifica la factura {num}. Motivo: {motivo}', 'soporte': '¿Dudas? Escríbenos a {email} o llama al {tel} ({horario}).',
           'borrador': 'BORRADOR · SIN VALIDEZ FISCAL', 'pagina': 'Página'},
    'en': {'FACTURA': 'INVOICE', 'RECTIFICATIVA': 'CORRECTIVE INVOICE', 'PRESUPUESTO': 'QUOTE',
           'numero': 'No.', 'al_emitir': 'No. on issue', 'fecha': 'Date', 'vence': 'Due date', 'valido': 'Valid until',
           'facturar_a': 'Bill to', 'emisor': 'Issuer', 'concepto': 'Description', 'cantidad': 'Qty', 'precio': 'Price',
           'dto': 'Disc.', 'iva': 'VAT', 'importe': 'Amount', 'base': 'Taxable base', 'total': 'Total',
           'condiciones': 'Payment terms', 'pago': 'Bank transfer to {iban} before {vence}.',
           'rectifica': 'Corrects invoice {num}. Reason: {motivo}', 'soporte': 'Questions? Write to {email} or call {tel} ({horario}).',
           'borrador': 'DRAFT · NOT A VALID INVOICE', 'pagina': 'Page'},
}
AZUL, NEGRO, GRIS, CLARO, FONDO = '#1976fe', '#171717', '#5a5f66', '#e3e4e6', '#f3f7fe'


def _f(d):
    return d.strftime('%d/%m/%Y') if d else '—'


def generar_pdf(documento, es_presupuesto=False):
    from configuracion.servicios import config
    cfg = config()
    idioma = 'en' if getattr(documento, 'idioma', 'es') == 'en' else 'es'
    if es_presupuesto:
        contacto = documento.cliente.contacto_principal
        idioma = 'en' if contacto and contacto.idioma == 'en' else 'es'
    t = TEXTOS[idioma]
    moneda = documento.moneda
    cliente = documento.cliente
    if es_presupuesto:
        titulo, numero = t['PRESUPUESTO'], documento.numero_completo
    else:
        titulo = t['RECTIFICATIVA'] if documento.tipo == 'RECTIFICATIVA' else t['FACTURA']
        numero = documento.numero_completo if documento.numero else t['al_emitir']

    pdf = DocumentoPDF(titulo=f'{titulo} {numero}')
    W = pdf.ancho
    m = 48
    # Cabecera con la identidad corporativa
    dibujar_simbolo(pdf, m, 40, 30, AZUL)
    pdf.texto(m + 38, 62, 'TurbineH', 17, True, NEGRO)
    pdf.texto(W - m, 56, titulo, 15, True, NEGRO, 'der')
    pdf.texto(W - m, 72, f'{t["numero"]} {numero}', 10, False, GRIS, 'der')
    # Emisor y cliente
    y = 116
    pdf.texto(m, y, t['emisor'].upper(), 7.5, True, GRIS)
    pdf.texto(m, y + 15, cfg.emisor_razon_social, 10, True, NEGRO)
    for i, linea in enumerate([f'NIF {cfg.emisor_nif}', cfg.emisor_direccion, f'{cfg.emisor_codigo_postal} {cfg.emisor_ciudad} · {cfg.emisor_pais}',
                               cfg.emisor_email]):
        pdf.texto(m, y + 29 + i * 12, linea, 8.5, False, GRIS)
    x2 = W / 2 + 10
    pdf.texto(x2, y, t['facturar_a'].upper(), 7.5, True, GRIS)
    pdf.texto(x2, y + 15, cliente.razon_social, 10, True, NEGRO)
    for i, linea in enumerate([f'NIF {cliente.nif}', cliente.direccion_fiscal,
                               f'{cliente.codigo_postal} {cliente.ciudad} · {cliente.get_pais_display()}']):
        pdf.texto(x2, y + 29 + i * 12, linea, 8.5, False, GRIS)
    # Fechas
    y = 200
    pdf.rect(m, y, W - 2 * m, 34, FONDO)
    fechas = [(t['fecha'], _f(documento.fecha_creacion if es_presupuesto else (documento.fecha_emision or documento.fecha)))]
    if es_presupuesto:
        fechas.append((t['valido'], _f(documento.valido_hasta)))
    else:
        fechas.append((t['vence'], _f(documento.fecha_vencimiento)))
        if documento.mes_facturado:
            fechas.append(('Periodo' if idioma == 'es' else 'Period', documento.mes_facturado))
    for i, (k, v) in enumerate(fechas):
        pdf.texto(m + 14 + i * 150, y + 14, k, 7.5, True, GRIS)
        pdf.texto(m + 14 + i * 150, y + 27, v, 9.5, False, NEGRO)
    # Líneas
    y = 256
    cols = [(t['concepto'], m + 8, 'izq'), (t['cantidad'], 330, 'der'), (t['precio'], 392, 'der'), (t['dto'], 430, 'der'),
            (t['iva'], 468, 'der'), (t['importe'], W - m - 8, 'der')]
    pdf.rect(m, y, W - 2 * m, 20, NEGRO)
    for texto, x, al in cols:
        pdf.texto(x, y + 13.5, texto, 8, True, '#ffffff', al)
    y += 20
    totales = documento.totales()
    for linea in documento.lineas_ordenadas():
        base, _, _ = linea.importes
        alto = pdf.parrafo(m + 8, y + 15, linea.concepto, 250, 9, color=NEGRO)
        pdf.texto(330, y + 15, formato_numero(linea.cantidad, 2 if linea.cantidad % 1 else 0), 9, False, NEGRO, 'der')
        pdf.texto(392, y + 15, formato_numero(linea.precio_unitario), 9, False, NEGRO, 'der')
        pdf.texto(430, y + 15, f'{formato_numero(linea.porcentaje_descuento, 0)} %' if linea.porcentaje_descuento else '—', 9, False, NEGRO, 'der')
        pdf.texto(468, y + 15, f'{formato_numero(linea.porcentaje_impuesto, 0)} %', 9, False, NEGRO, 'der')
        pdf.texto(W - m - 8, y + 15, formato_importe(base, moneda), 9, False, NEGRO, 'der')
        y += max(24, alto + 10)
        pdf.linea(m, y, W - m, y, CLARO)
        if y > 640:
            pdf.nueva_pagina()
            y = 60
    # Totales
    y += 18
    xk, xv = W - m - 130, W - m - 8
    pdf.texto(xk, y, t['base'], 9, False, GRIS, 'der')
    pdf.texto(xv, y, formato_importe(totales['base'], moneda), 9, False, NEGRO, 'der')
    for tasa, base, cuota in totales['desglose']:
        y += 16
        pdf.texto(xk, y, f'{t["iva"]} {formato_numero(tasa, 0)} %', 9, False, GRIS, 'der')
        pdf.texto(xv, y, formato_importe(cuota, moneda), 9, False, NEGRO, 'der')
    y += 12
    pdf.linea(xk - 80, y, W - m, y, NEGRO, 0.8)
    y += 20
    pdf.texto(xk, y, t['total'], 12, True, NEGRO, 'der')
    pdf.texto(xv, y, formato_importe(totales['total'], moneda), 13, True, NEGRO, 'der')
    # Condiciones y notas
    y += 40
    if not es_presupuesto and documento.factura_original_id:
        y += pdf.parrafo(m, y, t['rectifica'].format(num=documento.factura_original.numero_completo, motivo=documento.motivo),
                         W - 2 * m, 9, color=NEGRO) + 8
    pdf.texto(m, y, t['condiciones'].upper(), 7.5, True, GRIS)
    y += 14
    if es_presupuesto:
        y += pdf.parrafo(m, y, documento.notas or '—', W - 2 * m, 9, color=NEGRO)
    else:
        y += pdf.parrafo(m, y, t['pago'].format(iban=cfg.emisor_iban, vence=_f(documento.fecha_vencimiento)), W - 2 * m, 9, color=NEGRO)
    if not es_presupuesto and not documento.numero:
        pdf.texto(W / 2, 780, t['borrador'], 10, True, '#dc2626', 'centro')
    # Pie con los datos de soporte (FR37)
    pdf.linea(m, 800, W - m, 800, CLARO)
    pdf.texto(m, 815, t['soporte'].format(email=cfg.soporte_email, tel=cfg.soporte_telefono, horario=cfg.soporte_horario), 7.5, False, GRIS)
    pdf.texto(W - m, 815, f'{cfg.emisor_razon_social} · {cfg.emisor_nif}', 7.5, False, GRIS, 'der')
    return pdf.generar()
