import re

from django.core.exceptions import ValidationError


class MayusculaYNumeroValidator:
    """La contraseña debe tener al menos una mayúscula y un número (pantalla 1.5)."""

    def validate(self, password, user=None):
        if not re.search(r'[A-ZÁÉÍÓÚÑ]', password) or not re.search(r'\d', password):
            raise ValidationError('La contraseña debe tener al menos una mayúscula y un número.',
                                  code='sin_mayuscula_numero')

    def get_help_text(self):
        return 'Al menos una mayúscula y un número.'


LETRAS_NIF = 'TRWAGMYFPDXBNJZSQVHLCKE'


def nif_valido(nif, pais='ES'):
    """Valida identificadores fiscales españoles (NIF, NIE, CIF). En otros países solo se
    comprueba que no esté vacío ni tenga caracteres raros: no se asume el formato español (FR5.2)."""
    nif = (nif or '').upper().replace('-', '').replace(' ', '')
    if not nif:
        return False
    if (pais or 'ES').upper() not in ('ES', 'ESPAÑA', 'ESPANA'):
        return bool(re.fullmatch(r'[A-Z0-9]{4,20}', nif))
    if re.fullmatch(r'\d{8}[A-Z]', nif):
        return LETRAS_NIF[int(nif[:8]) % 23] == nif[8]
    if re.fullmatch(r'[XYZ]\d{7}[A-Z]', nif):
        num = str('XYZ'.index(nif[0])) + nif[1:8]
        return LETRAS_NIF[int(num) % 23] == nif[8]
    if re.fullmatch(r'[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]', nif):
        digitos = nif[1:8]
        pares = sum(int(d) for d in digitos[1::2])
        impares = sum(sum(divmod(int(d) * 2, 10)) for d in digitos[0::2])
        control = (10 - (pares + impares) % 10) % 10
        return nif[8] in (str(control), 'JABCDEFGHI'[control])
    return False


def email_valido(email):
    return bool(re.fullmatch(r'[^@\s]+@[^@\s]+\.[A-Za-z]{2,}', email or ''))


def telefono_valido(telefono):
    """Número apto para WhatsApp: prefijo internacional y entre 8 y 15 dígitos."""
    t = (telefono or '').replace(' ', '').replace('-', '')
    return bool(re.fullmatch(r'\+\d{8,15}', t))
