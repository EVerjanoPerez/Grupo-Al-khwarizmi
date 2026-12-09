"""
Generador mínimo de PDF sin dependencias externas.

Dibuja texto (Helvetica, codificación WinAnsi con tildes y €), rectángulos, líneas y trazados SVG
sencillos (para el símbolo de TurbineH). Las coordenadas son en puntos con el origen arriba a la
izquierda, como en el diseño, y se convierten al sistema del PDF al escribir.

El resultado es determinista: con los mismos datos se obtiene exactamente el mismo fichero, y
además el PDF de cada factura se guarda al emitirla y no se vuelve a generar (FR27.1, NFR7).
"""
import re
import zlib

A4 = (595.28, 841.89)

# Anchos de Helvetica (unidades de 1/1000 de em) para los caracteres ASCII imprimibles.
_ANCHOS = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
           556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
           1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
           667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
           333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
           556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584]
_BASE = str.maketrans('áéíóúÁÉÍÓÚñÑüÜçÇàèìòùº', 'aeiouAEIOUnNuUcCaeiouo')


def _hex(color):
    color = color.lstrip('#')
    return tuple(int(color[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _texto_pdf(s):
    s = str(s).replace('−', '-').replace('→', '->').replace('–', '-').replace('—', '-')
    crudo = s.encode('cp1252', errors='replace')
    return crudo.replace(b'\\', b'\\\\').replace(b'(', b'\\(').replace(b')', b'\\)')


def ancho_texto(s, tam, negrita=False):
    total = 0
    for ch in str(s).translate(_BASE):
        o = ord(ch)
        total += _ANCHOS[o - 32] if 32 <= o < 127 else 556
    return total * tam / 1000 * (1.06 if negrita else 1)


class DocumentoPDF:
    def __init__(self, tamano=A4, titulo=''):
        self.ancho, self.alto = tamano
        self.titulo = titulo
        self.paginas = []
        self.nueva_pagina()

    # ------------------------------------------------------------------ primitivas
    def nueva_pagina(self):
        self.ops = []
        self.paginas.append(self.ops)

    def _y(self, y):
        return self.alto - y

    def texto(self, x, y, s, tam=10, negrita=False, color='#171717', alinear='izq'):
        if s is None or s == '':
            return
        if alinear == 'der':
            x -= ancho_texto(s, tam, negrita)
        elif alinear == 'centro':
            x -= ancho_texto(s, tam, negrita) / 2
        r, g, b = _hex(color)
        fuente = 'F2' if negrita else 'F1'
        self.ops.append(b'BT %.3f %.3f %.3f rg /%s %.2f Tf %.2f %.2f Td (' % (r, g, b, fuente.encode(), tam, x, self._y(y))
                        + _texto_pdf(s) + b') Tj ET')

    def parrafo(self, x, y, s, ancho, tam=10, interlinea=None, **kw):
        """Escribe un texto ajustándolo al ancho. Devuelve la altura ocupada."""
        interlinea = interlinea or tam * 1.4
        lineas, actual = [], ''
        for palabra in str(s).split():
            prueba = (actual + ' ' + palabra).strip()
            if ancho_texto(prueba, tam) <= ancho or not actual:
                actual = prueba
            else:
                lineas.append(actual)
                actual = palabra
        if actual:
            lineas.append(actual)
        for i, linea in enumerate(lineas):
            self.texto(x, y + i * interlinea, linea, tam, **kw)
        return len(lineas) * interlinea

    def rect(self, x, y, w, h, relleno=None, borde=None, grosor=0.6):
        ops = []
        if relleno:
            ops.append(b'%.3f %.3f %.3f rg' % _hex(relleno))
        if borde:
            ops.append(b'%.3f %.3f %.3f RG %.2f w' % (*_hex(borde), grosor))
        ops.append(b'%.2f %.2f %.2f %.2f re' % (x, self._y(y + h), w, h))
        ops.append(b'B' if relleno and borde else (b'f' if relleno else b'S'))
        self.ops.append(b' '.join(ops))

    def linea(self, x1, y1, x2, y2, color='#e3e4e6', grosor=0.6):
        self.ops.append(b'%.3f %.3f %.3f RG %.2f w %.2f %.2f m %.2f %.2f l S'
                        % (*_hex(color), grosor, x1, self._y(y1), x2, self._y(y2)))

    def ruta_svg(self, d, x, y, escala, color):
        """Dibuja un trazado SVG con órdenes absolutas M, L, H, V, C y Z, relleno de un color."""
        tokens = re.findall(r'[MLHVCZ]|-?\d*\.?\d+(?:e-?\d+)?', d)
        ops, i, cx, cy, orden = [b'%.3f %.3f %.3f rg' % _hex(color)], 0, 0.0, 0.0, None

        def p(px, py):
            return b'%.2f %.2f' % (x + px * escala, self._y(y + py * escala))

        while i < len(tokens):
            t = tokens[i]
            if t in 'MLHVCZ':
                orden = t
                i += 1
                if t == 'Z':
                    ops.append(b'h')
                continue
            if orden == 'M':
                cx, cy = float(tokens[i]), float(tokens[i + 1])
                ops.append(p(cx, cy) + b' m')
                i += 2
                orden = 'L'
            elif orden == 'L':
                cx, cy = float(tokens[i]), float(tokens[i + 1])
                ops.append(p(cx, cy) + b' l')
                i += 2
            elif orden == 'H':
                cx = float(tokens[i])
                ops.append(p(cx, cy) + b' l')
                i += 1
            elif orden == 'V':
                cy = float(tokens[i])
                ops.append(p(cx, cy) + b' l')
                i += 1
            elif orden == 'C':
                v = [float(t) for t in tokens[i:i + 6]]
                ops.append(p(v[0], v[1]) + b' ' + p(v[2], v[3]) + b' ' + p(v[4], v[5]) + b' c')
                cx, cy = v[4], v[5]
                i += 6
            else:
                i += 1
        ops.append(b'f')
        self.ops.append(b' '.join(ops))

    # ------------------------------------------------------------------ salida
    def generar(self):
        objetos = []

        def nuevo(contenido):
            objetos.append(contenido)
            return len(objetos)

        catalogo = nuevo(None)
        paginas = nuevo(None)
        f1 = nuevo(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>')
        f2 = nuevo(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>')
        info = nuevo(b'<< /Title (' + _texto_pdf(self.titulo) + b') /Producer (TurbineH) >>')
        hijos = []
        for ops in self.paginas:
            datos = zlib.compress(b'\n'.join(ops), 9)
            contenido = nuevo(b'<< /Length %d /Filter /FlateDecode >>\nstream\n' % len(datos) + datos + b'\nendstream')
            hijos.append(nuevo(
                b'<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %.2f %.2f] /Contents %d 0 R '
                b'/Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >> >>'
                % (paginas, self.ancho, self.alto, contenido, f1, f2)))
        objetos[catalogo - 1] = b'<< /Type /Catalog /Pages %d 0 R >>' % paginas
        objetos[paginas - 1] = (b'<< /Type /Pages /Kids [' + b' '.join(b'%d 0 R' % h for h in hijos)
                                + b'] /Count %d >>' % len(hijos))
        salida = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
        offsets = []
        for n, obj in enumerate(objetos, start=1):
            offsets.append(len(salida))
            salida += b'%d 0 obj\n' % n + obj + b'\nendobj\n'
        xref = len(salida)
        salida += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objetos) + 1)
        for off in offsets:
            salida += b'%010d 00000 n \n' % off
        salida += b'trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (
            len(objetos) + 1, catalogo, info, xref)
        return bytes(salida)


SIMBOLO_TURBINEH = [
    'M26.5668 27.6328C29.8871 25.3864 34.2172 24.4368 37.9684 25.4419L44.5259 14.084C38.9288 12.5842 32.0427 15.4365 29.1454 20.4548L27.8339 22.7264L25.2109 27.2695L26.5668 27.6328Z',
    'M27.332 16.5685C23.7292 14.8162 20.7436 11.541 19.7384 7.78982H6.63507C8.13481 13.387 14.0439 17.9243 19.8333 17.9243H22.454H27.6953L27.332 16.5685Z',
    'M17.3864 21.4359C17.6702 25.4322 16.3267 29.6554 13.5806 32.4015L20.1323 43.7493C24.2297 39.6519 25.2046 32.2659 22.3099 27.2521L20.9996 24.9825L18.3789 20.4434L17.3864 21.4359Z',
]


def dibujar_simbolo(doc, x, y, tamano, color='#1976fe'):
    for d in SIMBOLO_TURBINEH:
        doc.ruta_svg(d, x, y, tamano / 48, color)
