"""Informes, cuadro de mando, exportaciones y paquete para la gestoría (FR52, FR53, FR54)."""
import csv
import io
import zipfile
from datetime import timedelta
from decimal import Decimal

from django.core.files.base import ContentFile
from django.db.models import Count, Max, Q, Sum

from clientes.models import Cliente, Suscripcion, clientes_visibles
from cobros.models import Cobro
from configuracion.models import Moneda, PeriodoContable
from configuracion.servicios import auditar, config
from facturacion.models import Factura
from nucleo.dinero import CERO, formato_importe, formato_numero
from nucleo.fechas import MESES_CORTOS, hoy, nombre_mes, primer_dia, rango_periodo, sumar_meses, ultimo_dia
from nucleo.pdf import DocumentoPDF, dibujar_simbolo
from nucleo.tareas import en_segundo_plano

from .models import Informe

PERIODOS = [('semana', 'Semana'), ('mes', 'Mes'), ('trimestre', 'Trimestre'), ('anio', 'Año')]


def facturas_visibles(usuario):
    return Factura.objects.filter(cliente__in=clientes_visibles(usuario)).select_related('cliente', 'cliente__responsable')


def filtrar_facturas(qs, p):
    """Filtros de FR32: fecha, estado, tipo, cliente, responsable, país, moneda y texto."""
    texto = (p.get('q') or '').strip()
    if texto:
        filtro = Q(cliente__razon_social__icontains=texto) | Q(cliente__nombre_comercial__icontains=texto)
        if '-' in texto and texto.rsplit('-', 1)[-1].isdigit():
            serie, num = texto.upper().rsplit('-', 1)
            filtro |= Q(serie=serie, numero=int(num))
        elif texto.isdigit():
            filtro |= Q(numero=int(texto))
        qs = qs.filter(filtro)
    if p.get('desde'):
        qs = qs.filter(fecha__gte=p['desde'])
    if p.get('hasta'):
        qs = qs.filter(fecha__lte=p['hasta'])
    estados = p.getlist('estado') if hasattr(p, 'getlist') else p.get('estado', [])
    if estados:
        filtro = Q(estado__in=[e for e in estados if e != 'DISPUTA'])
        if 'PENDIENTE' in estados:
            filtro |= Q(estado='EMITIDA')
        if 'DISPUTA' in estados:
            filtro |= Q(incidencias__es_disputa=True, incidencias__fecha_cierre__isnull=True)
        qs = qs.filter(filtro).distinct()
    tipos = p.getlist('tipo') if hasattr(p, 'getlist') else p.get('tipo', [])
    if tipos:
        qs = qs.filter(tipo__in=tipos)
    for campo, clave in (('cliente_id', 'cliente'), ('cliente__responsable_id', 'responsable'), ('cliente__pais', 'pais'), ('moneda', 'moneda')):
        if p.get(clave):
            qs = qs.filter(**{campo: p[clave]})
    return qs


def a_base(importe, moneda, cambios):
    """Conversión a la moneda base solo para los informes (FR52.1)."""
    return (importe * cambios.get(moneda, Decimal(1))).quantize(Decimal('0.01'))


def kpis(usuario, periodo='mes'):
    inicio, fin = rango_periodo(periodo)
    dur = (fin - inicio).days + 1
    ant_inicio, ant_fin = inicio - timedelta(days=dur), inicio - timedelta(days=1)
    if periodo == 'mes':
        ant_inicio, ant_fin = primer_dia(sumar_meses(inicio, -1)), ultimo_dia(sumar_meses(inicio, -1))
    cambios = {m.codigo: m.tipo_cambio for m in Moneda.objects.all()}
    visibles = facturas_visibles(usuario)
    emitidas = visibles.filter(estado__in=Factura.ESTADOS_EMITIDOS)

    def facturado(a, b, qs=emitidas):
        return sum((a_base(f.importe_total, f.moneda, cambios) for f in qs.filter(fecha_emision__range=(a, b))), CERO)

    fact = facturado(inicio, fin)
    fact_ant = facturado(ant_inicio, ant_fin)
    cobros = Cobro.objects.filter(factura__in=visibles, fecha_cobro__range=(inicio, fin))
    cobrado = sum((a_base(c.importe, c.moneda, cambios) for c in cobros), CERO)
    abiertas = visibles.filter(estado__in=Factura.ESTADOS_PENDIENTES, importe_total__gt=0)
    pendiente = sum((a_base(f.pendiente, f.moneda, cambios) for f in abiertas), CERO)
    vencidas = [f for f in abiertas if f.estado == 'VENCIDA']
    vencido = sum((a_base(f.pendiente, f.moneda, cambios) for f in vencidas), CERO)
    pagadas = list(Cobro.objects.filter(factura__in=visibles, factura__estado='PAGADA', fecha_cobro__range=(inicio - timedelta(days=90), fin))
                   .select_related('factura'))
    dias = [(c.fecha_cobro - c.factura.fecha_emision).days for c in pagadas if c.factura.fecha_emision]
    variacion = ((fact - fact_ant) / fact_ant * 100) if fact_ant else None
    return {
        'inicio': inicio, 'fin': fin, 'facturado': fact, 'facturado_anterior': fact_ant, 'variacion': variacion,
        'cobrado': cobrado, 'pct_cobrado': (cobrado / fact * 100) if fact else Decimal(0),
        'pendiente': pendiente, 'n_pendientes': len(abiertas), 'vencido': vencido, 'n_vencidas': len(vencidas),
        'tiempo_medio_cobro': round(sum(dias) / len(dias)) if dias else None,
        'puntuales': facturado(inicio, fin, emitidas.filter(tipo='PUNTUAL')),
        'n_emitidas': emitidas.filter(fecha_emision__range=(inicio, fin)).count(),
    }


def serie_mensual(usuario, meses=6):
    cambios = {m.codigo: m.tipo_cambio for m in Moneda.objects.all()}
    emitidas = facturas_visibles(usuario).filter(estado__in=Factura.ESTADOS_EMITIDOS)
    base = primer_dia(hoy())
    datos = []
    for i in range(meses - 1, -1, -1):
        m = sumar_meses(base, -i)
        total = sum((a_base(f.importe_total, f.moneda, cambios)
                     for f in emitidas.filter(fecha_emision__range=(m, ultimo_dia(m)))), CERO)
        datos.append({'mes': MESES_CORTOS[m.month - 1].capitalize(), 'valor': total, 'actual': i == 0, 'inicio': m})
    maximo = max([d['valor'] for d in datos] + [Decimal(1)])
    for d in datos:
        d['pct'] = float(d['valor'] / maximo * 82)
    return datos


def prevision(usuario):
    """Previsión sencilla basada en las suscripciones activas (FR52)."""
    siguiente = sumar_meses(primer_dia(hoy()), 1)
    subs = Suscripcion.objects.filter(cliente__in=clientes_visibles(usuario)).select_related('cliente')
    activas = [s for s in subs if s.estado in ('ACTIVA', 'PROGRAMADA') and not (s.fecha_fin and s.fecha_fin < siguiente)]
    total = CERO
    for s in activas:
        cuota = s.cuota_para(siguiente)
        for e in s.excepciones_vigentes(siguiente):
            cuota = e.aplicar(cuota)
        total += cuota
    actual = primer_dia(hoy())
    recurrente_mes = sum((s.cuota_para(actual) for s in subs if s.estado == 'ACTIVA'), CERO)
    return {'mes': nombre_mes(siguiente, anio=False), 'total': total, 'activas': len(activas),
            'pausadas': sum(1 for s in subs if s.estado == 'PAUSADA'), 'recurrente_mes': recurrente_mes}


def mayores_deudores(usuario, n=5):
    clientes = clientes_visibles(usuario).filter(facturas__estado__in=Factura.ESTADOS_PENDIENTES).distinct()
    lista = sorted(((c, c.deuda) for c in clientes), key=lambda x: -x[1])
    return [x for x in lista if x[1] > 0][:n]


# ------------------------------------------------------------------ exportaciones (FR53)

INFORMES = {
    'facturas': 'Listado de facturas', 'cobros_cliente': 'Cobros por cliente', 'vencidas': 'Facturas vencidas por antigüedad',
    'clientes': 'Clientes y saldo',
}


def _csv(cabeceras, filas):
    """CSV compatible con Excel en español y con tildes (NFR9): UTF-8 con BOM y punto y coma."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=';')
    w.writerow(cabeceras)
    w.writerows(filas)
    return buf.getvalue().encode('utf-8-sig')


def _f(d):
    return d.strftime('%d/%m/%Y') if d else ''


def datos_informe(tipo, usuario, filtros):
    if tipo == 'cobros_cliente':
        inicio, fin = filtros.get('desde'), filtros.get('hasta')
        qs = Cobro.objects.filter(factura__in=facturas_visibles(usuario)).select_related('factura__cliente')
        if inicio:
            qs = qs.filter(fecha_cobro__gte=inicio)
        if fin:
            qs = qs.filter(fecha_cobro__lte=fin)
        agrupado = {}
        for c in qs:
            k = c.factura.cliente
            agrupado.setdefault(k, [0, CERO])
            agrupado[k][0] += 1
            agrupado[k][1] += c.importe
        filas = [[k.razon_social, k.nif, v[0], formato_numero(v[1]), k.moneda] for k, v in sorted(agrupado.items(), key=lambda x: -x[1][1])]
        return ['Cliente', 'NIF', 'Cobros', 'Importe cobrado', 'Moneda'], filas
    if tipo == 'vencidas':
        qs = facturas_visibles(usuario).filter(estado='VENCIDA').order_by('fecha_vencimiento')
        filas = [[f.numero_completo, f.cliente.razon_social, _f(f.fecha_vencimiento), f.dias_vencida, formato_numero(f.pendiente), f.moneda,
                  f.cliente.responsable.nombre if f.cliente.responsable else ''] for f in qs]
        return ['Factura', 'Cliente', 'Vencimiento', 'Días vencida', 'Pendiente', 'Moneda', 'Responsable'], filas
    if tipo == 'clientes':
        qs = clientes_visibles(usuario).select_related('responsable', 'tarifa_rango')
        if filtros.get('ids'):
            qs = qs.filter(pk__in=filtros['ids'])
        filas = []
        for c in qs:
            s = c.saldo()
            filas.append([c.razon_social, c.nombre_comercial, c.nif, c.ciudad, c.get_pais_display(), c.sector, str(c.tarifa_rango),
                          c.estado_facturacion, c.responsable.nombre if c.responsable else '', formato_numero(s['facturado']),
                          formato_numero(s['cobrado']), formato_numero(s['pendiente'])])
        return ['Razón social', 'Nombre comercial', 'NIF', 'Ciudad', 'País', 'Sector', 'Rango', 'Estado', 'Responsable',
                'Facturado', 'Cobrado', 'Pendiente'], filas
    qs = filtrar_facturas(facturas_visibles(usuario), filtros).order_by('fecha', 'numero')
    filas = [[f.numero_completo, _f(f.fecha_emision or f.fecha), _f(f.fecha_vencimiento), f.cliente.razon_social, f.cliente.nif,
              f.get_tipo_display(), f.estado_visible, formato_numero(f.base_imponible), formato_numero(f.total_impuestos),
              formato_numero(f.importe_total), f.moneda, f.centro_coste] for f in qs]
    return ['Factura', 'Emisión', 'Vencimiento', 'Cliente', 'NIF', 'Tipo', 'Estado', 'Base', 'Impuestos', 'Total', 'Moneda',
            'Centro de coste'], filas


def _pdf_tabla(titulo, subtitulo, cabeceras, filas):
    pdf = DocumentoPDF(tamano=(841.89, 595.28), titulo=titulo)
    W = pdf.ancho
    anchos = [max(len(str(c)) for c in [cab] + [f[i] for f in filas[:200]] or ['']) for i, cab in enumerate(cabeceras)]
    total = sum(min(a, 32) for a in anchos) or 1
    xs, x = [], 40
    for a in anchos:
        xs.append(x)
        x += (W - 80) * min(a, 32) / total

    def cabecera():
        dibujar_simbolo(pdf, 40, 26, 22)
        pdf.texto(68, 44, titulo, 14, True)
        pdf.texto(W - 40, 44, subtitulo, 9, False, '#5a5f66', 'der')
        pdf.rect(40, 62, W - 80, 18, '#171717')
        for cab, xx in zip(cabeceras, xs):
            pdf.texto(xx + 4, 74, str(cab)[:22], 7.5, True, '#ffffff')
        return 92

    y = cabecera()
    for fila in filas:
        for valor, xx, a in zip(fila, xs, anchos):
            pdf.texto(xx + 4, y, str(valor)[:min(a, 32) + 2], 7.5)
        pdf.linea(40, y + 5, W - 40, y + 5)
        y += 15
        if y > 560:
            pdf.nueva_pagina()
            y = cabecera()
    return pdf.generar()


def crear_exportacion(usuario, tipo, formato, filtros):
    """Registra fecha, filtros y autor; las exportaciones quedan auditadas (FR53). Se generan en
    segundo plano y se avisa cuando están listas (FR53.1)."""
    nombre = INFORMES.get(tipo, 'Informe')
    inf = Informe.objects.create(usuario=usuario, tipo=Informe.Tipo.LISTADO, nombre=nombre, formato=formato,
                                 filtros={'informe': tipo, **filtros})
    auditar(usuario, 'Exportar', nombre, '', f'{formato} · filtros: {filtros or "ninguno"}')
    en_segundo_plano(generar_exportacion, inf.pk)
    return inf


def generar_exportacion(informe_id):
    from usuarios.servicios import notificar
    inf = Informe.objects.get(pk=informe_id)
    try:
        filtros = dict(inf.filtros)
        tipo = filtros.pop('informe', 'facturas')
        cab, filas = datos_informe(tipo, inf.usuario, filtros)
        if inf.formato == 'PDF':
            contenido = _pdf_tabla(inf.nombre, f'{len(filas)} filas · {hoy():%d/%m/%Y} · {inf.usuario}', cab, filas)
        else:
            contenido = _csv(cab, filas)
        nombre = f'{tipo}_{hoy():%Y%m%d}_{inf.pk}.{inf.formato.lower()}'
        inf.archivo.save(nombre, ContentFile(contenido), save=False)
        inf.tamano_bytes = len(contenido)
        inf.estado = Informe.Estado.LISTO
        inf.save()
        notificar(inf.usuario, f'Ya está listo tu informe «{inf.nombre}»', categoria='SISTEMA', detalle=f'{inf.formato} · {len(filas)} filas',
                  elemento=('INFORME', inf.pk))
    except Exception as e:  # noqa: BLE001
        inf.estado = Informe.Estado.ERROR
        inf.detalle_error = str(e)[:255]
        inf.save()
        notificar(inf.usuario, f'No se pudo generar «{inf.nombre}»', categoria='SISTEMA', prioridad='ALTA', detalle=str(e)[:200])


# ------------------------------------------------------------------ paquete para la gestoría (FR54)

def crear_paquete(usuario, periodo, contenido):
    version = (Informe.objects.filter(tipo='PAQUETE_GESTORIA', periodo=periodo).aggregate(m=Max('version'))['m'] or 0) + 1
    inf = Informe.objects.create(usuario=usuario, periodo=periodo, tipo=Informe.Tipo.PAQUETE_GESTORIA, formato='ZIP',
                                 nombre=f'Paquete gestoría {periodo.nombre}' + (f' (v{version})' if version > 1 else ''),
                                 version=version, filtros={'contenido': contenido})
    auditar(usuario, 'Exportar', inf.nombre, '', f'Paquete para la gestoría · versión {version}')
    en_segundo_plano(generar_paquete, inf.pk)
    return inf


def resumen_paquete(periodo):
    emitidas = Factura.objects.filter(fecha_emision__range=(periodo.fecha_inicio, periodo.fecha_fin), estado__in=Factura.ESTADOS_EMITIDOS + ['ANULADA'])
    cobros = Cobro.objects.filter(fecha_cobro__range=(periodo.fecha_inicio, periodo.fecha_fin), factura__isnull=False)
    return {'facturas': emitidas.exclude(tipo='RECTIFICATIVA').count(), 'rectificativas': emitidas.filter(tipo='RECTIFICATIVA').count(),
            'cobros': cobros.count(), 'pdfs': emitidas.exclude(pdf='').count(),
            'facturado': emitidas.exclude(tipo='RECTIFICATIVA').aggregate(t=Sum('importe_total'))['t'] or CERO,
            'rectificado': emitidas.filter(tipo='RECTIFICATIVA').aggregate(t=Sum('importe_total'))['t'] or CERO,
            'cobrado': cobros.aggregate(t=Sum('importe'))['t'] or CERO}


def generar_paquete(informe_id):
    from usuarios.servicios import notificar
    inf = Informe.objects.select_related('periodo').get(pk=informe_id)
    p = inf.periodo
    contenido = inf.filtros.get('contenido', ['facturas', 'rectificativas', 'cobros', 'pdf'])
    try:
        emitidas = (Factura.objects.filter(fecha_emision__range=(p.fecha_inicio, p.fecha_fin), estado__in=Factura.ESTADOS_EMITIDOS + ['ANULADA'])
                    .select_related('cliente').order_by('serie', 'numero'))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            cab = ['Factura', 'Emisión', 'Vencimiento', 'Cliente', 'NIF', 'Tipo', 'Estado', 'Base', 'Impuestos', 'Total', 'Moneda', 'Rectifica a']

            def filas(qs):
                return [[f.numero_completo, _f(f.fecha_emision), _f(f.fecha_vencimiento), f.cliente.razon_social, f.cliente.nif,
                         f.get_tipo_display(), f.get_estado_display(), formato_numero(f.base_imponible), formato_numero(f.total_impuestos),
                         formato_numero(f.importe_total), f.moneda, f.factura_original.numero_completo if f.factura_original_id else '']
                        for f in qs]
            if 'facturas' in contenido:
                z.writestr('facturas_emitidas.csv', _csv(cab, filas(emitidas.exclude(tipo='RECTIFICATIVA'))))
            if 'rectificativas' in contenido:
                z.writestr('rectificativas.csv', _csv(cab, filas(emitidas.filter(tipo='RECTIFICATIVA'))))
            if 'cobros' in contenido:
                cobros = Cobro.objects.filter(fecha_cobro__range=(p.fecha_inicio, p.fecha_fin), factura__isnull=False).select_related('factura__cliente')
                z.writestr('cobros.csv', _csv(['Fecha', 'Factura', 'Cliente', 'Importe', 'Moneda', 'Origen', 'Referencia'],
                                              [[_f(c.fecha_cobro), c.factura.numero_completo, c.factura.cliente.razon_social,
                                                formato_numero(c.importe), c.moneda, c.get_origen_display(), c.referencia_externa or ''] for c in cobros]))
            if 'pdf' in contenido:
                for f in emitidas.exclude(pdf=''):
                    with f.pdf.open('rb') as fh:
                        z.writestr(f'pdf/{f.numero_completo}.pdf', fh.read())
            z.writestr('LEEME.txt', f'Paquete para la gestoría · {p.nombre}\nGenerado el {hoy():%d/%m/%Y} por {inf.usuario}\n'
                                    f'Versión {inf.version}\nEmisor: {config().emisor_razon_social} ({config().emisor_nif})\n')
        datos = buf.getvalue()
        inf.archivo.save(f'gestoria_{p.id_periodo}_v{inf.version}.zip', ContentFile(datos), save=False)
        inf.tamano_bytes = len(datos)
        inf.estado = Informe.Estado.LISTO
        inf.save()
        notificar(inf.usuario, f'Ya está listo el paquete de {p.nombre}', categoria='SISTEMA', elemento=('INFORME', inf.pk))
    except Exception as e:  # noqa: BLE001
        inf.estado = Informe.Estado.ERROR
        inf.detalle_error = str(e)[:255]
        inf.save()
        notificar(inf.usuario, f'No se pudo generar el paquete de {p.nombre}', categoria='SISTEMA', prioridad='ALTA', detalle=str(e)[:200])


__all__ = ['PERIODOS', 'INFORMES', 'Cliente', 'Count', 'PeriodoContable', 'formato_importe']
