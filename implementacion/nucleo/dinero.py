"""Cálculos monetarios con precisión decimal estricta (NFR8): nunca se usa float."""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENTIMO = Decimal('0.01')
CERO = Decimal('0.00')
SIMBOLOS = {'EUR': '€', 'USD': '$', 'GBP': '£'}


def a_decimal(valor, defecto=CERO):
    """Convierte texto ('1.234,56', '1234.56', '20 %', '89,00 €') o números a Decimal."""
    if valor is None or valor == '':
        return defecto
    if isinstance(valor, Decimal):
        return valor
    if isinstance(valor, int):
        return Decimal(valor)
    texto = str(valor).strip().replace('€', '').replace('%', '').replace('$', '').replace('£', '').replace(' ', '')
    texto = texto.replace('−', '-')
    if ',' in texto:
        texto = texto.replace('.', '').replace(',', '.')
    try:
        return Decimal(texto)
    except (InvalidOperation, ValueError):
        return defecto


def redondear(valor):
    return a_decimal(valor).quantize(CENTIMO, rounding=ROUND_HALF_UP)


def formato_numero(valor, decimales=2):
    """1234.5 -> '1.234,50' (formato español)."""
    v = a_decimal(valor)
    signo = '−' if v < 0 else ''
    v = abs(v).quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)
    entero, _, frac = f'{v:f}'.partition('.')
    grupos = []
    while len(entero) > 3:
        grupos.insert(0, entero[-3:])
        entero = entero[:-3]
    grupos.insert(0, entero)
    texto = '.'.join(grupos)
    if decimales:
        texto += ',' + (frac + '0' * decimales)[:decimales]
    return signo + texto


def porcentaje(valor):
    """Decimal('21.00') -> '21'; Decimal('2.50') -> '2,5'."""
    v = a_decimal(valor).normalize()
    return f'{v:f}'.replace('.', ',')


def formato_importe(valor, moneda='EUR', decimales=2):
    simbolo = SIMBOLOS.get(moneda or 'EUR', moneda or '')
    return f'{formato_numero(valor, decimales)} {simbolo}'


def calcular_linea(cantidad, precio, descuento, impuesto):
    """Devuelve (base, cuota_impuesto, total) de una línea, redondeando cada importe al céntimo."""
    cantidad = a_decimal(cantidad)
    bruto = cantidad * a_decimal(precio)
    base = redondear(bruto * (Decimal(100) - a_decimal(descuento)) / Decimal(100))
    cuota = redondear(base * a_decimal(impuesto) / Decimal(100))
    return base, cuota, base + cuota
