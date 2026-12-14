# Implementación · Facturación y cobros de TurbineH

Aplicación web en **Python + Django 6** que implementa el sistema descrito en la documentación del proyecto: requisitos (`Documentacion/requisitos`), casos de uso (`Documentacion/casosDeUso`), diagramas de clases, ER y componentes (`Diagramas`) y el diseño de Penpot (`Interfaz`, 68 pantallas).

## Puesta en marcha

Hace falta Python 3.12 o superior.

```bash
cd implementacion
pip install -r requirements.txt
python manage.py migrate
python manage.py cargar_demo        # datos ficticios de demostración (FR62)
python manage.py runserver
```

Abre <http://127.0.0.1:8000>. Usuarios de la demo (contraseña `TurbineH2026`):

| Usuario | Rol | Para probar |
|---|---|---|
| `esperanza.verjano@turbineh.com` | Superadministradora | Configuración global, auditoría, aprobaciones de importe alto, reabrir periodos |
| `francisco.delatorre@turbineh.com` | Administrador | Trabajo diario, aprobaciones, conciliación, informes, usuarios |
| `alvaro.nieto@turbineh.com` | Administrador | Segundo aprobador (separación de funciones) |
| `juancarlos.aguilera@turbineh.com` | Usuario | Solo ve sus clientes; solicita aprobaciones |

`python manage.py cargar_demo --reset` borra todo y vuelve a cargar la demo. La demo genera seis meses de facturación con los propios servicios de la aplicación (generación mensual, emisión, conciliación…), así que todo lo que se ve es coherente.

Para producción, copia `.env.example` como `.env` y define al menos `TURBINEH_SECRET_KEY`, `TURBINEH_CLAVE_CIFRADO` y `TURBINEH_DEBUG=0` (NFR17: ninguna clave va en el código).

## Estructura

Monolito modular (NFR5) con una app de Django por cada componente del diagrama de componentes:

| App | Componente | Tablas del ER |
|---|---|---|
| `usuarios` | Usuarios, accesos y trabajo diario | USUARIO, DELEGACION_TEMPORAL, NOTIFICACION, ALERTA_CORPORATIVA, COMENTARIO, DOCUMENTO_ADJUNTO |
| `configuracion` | Configuración, auditoría y datos | CONFIGURACION_SISTEMA, PLANTILLA_MENSAJE, FESTIVO, TARIFA_RANGO, PERIODO_CONTABLE, REGISTRO_AUDITORIA, CONEXION_PASARELA, EJECUCION_PROCESO, COPIA_SEGURIDAD |
| `clientes` | Clientes y suscripciones | CLIENTE, CONTACTO_CLIENTE, CLIENTE_ETIQUETA, FAVORITO, REVISION_RANGO, SUSCRIPCION, EXCEPCION_COMERCIAL |
| `facturacion` | Facturación, presupuestos y aprobaciones | PRODUCTO_CATALOGO, PRESUPUESTO, FACTURA, LINEA_FACTURA, ENVIO, SOLICITUD_APROBACION |
| `cobros` | Cobros, impagos e incidencias | COBRO, INCIDENCIA |
| `informes` | Informes, paquetes y operaciones masivas | INFORME |
| `nucleo` | Piezas comunes | Adaptadores de mensajería, PDF, cifrado, permisos, descargas firmadas, plantillas base |

En cada app, `models.py` tiene los datos, `servicios.py` las reglas de negocio y `views.py` las pantallas. Las plantillas HTML están en `templates/<app>/` y siguen la numeración de Penpot (1.1 Login, 2.1 Clientes…). El CSS (`static/css/app.css`) reproduce los tokens del diseño: tema oscuro, Geist y Geist Serif, tarjetas en columnas que ocupan toda la altura y listas con scroll. Es responsive (NFR4) y se maneja con teclado (NFR3).

Además de las 68 pantallas del diseño hay dos que la aplicación necesitaba: añadir y editar un contacto, y la pantalla de error genérica (403/404/500).

## Patrones de diseño

Son los seis del documento `Documentacion/Patrones/patrones_y_cambios_diagrama_clases.md`:

| Patrón | Dónde |
|---|---|
| Singleton | `configuracion/models.py` · `ConfiguracionSistema.obtener_instancia()` |
| Factory Method | `facturacion/fabricas.py` · interfaz `IFabricaFactura` con `crear_factura(cliente)`, que implementan `FabricaFacturaPuntual`, `FabricaFacturaRecurrente` y `FabricaFacturaRectificativa` |
| Adapter (mensajería) | `nucleo/mensajeria.py` · `IMensajeria`, `EmailAdapter`, `WhatsAppAdapter` |
| Adapter (cobros) | `cobros/pasarelas.py` · `IPasarela`, `StripeAdapter`, `RevolutAdapter`; traducen los pagos a `Cobro` y se obtienen con `ConexionPasarela.obtener_cliente_api()` |
| State | `facturacion/estados.py` · un estado por cada estado de la factura; cada uno decide qué operaciones admite y hace la transición con `Factura.cambiar_estado()` |
| Observer | `facturacion/observadores.py` (`IObservadorFactura`) y su observador `RegistroAuditoria.al_cambiar_estado(factura)`; se suscribe con `Factura.suscribir_observador()` en `facturacion/apps.py` |
| Command | `informes/comandos.py` · `ReasignarClientesCommand`, `EnvioMasivoFacturasCommand` y `ExportarSeleccionCommand`, y el invocador `AccionMasiva`, que no ejecuta nada sin confirmación |

## Procesos automáticos

La generación mensual (día 1), los recordatorios, la consulta de cobros, las tareas diarias (vencimientos, fin de pausas, bajas efectivas, alertas), la campaña de revisión anual y la copia de seguridad se registran en EJECUCION_PROCESO y se ven en *Configuración › Copias y procesos* (FR56, FR58).

- **En desarrollo** se lanzan solos con la primera visita del día (`TURBINEH_PLANIFICADOR=1`).
- **En producción** se programa un cron cada hora: `python manage.py ejecutar_procesos`.
- `python manage.py generar_mensual --mes 2026-11` genera un mes concreto.

Todos son idempotentes: si el servidor se cae, basta con volver a ejecutarlos y no se duplica ninguna factura (NFR10). La base de datos lo garantiza con restricciones únicas (serie + número, suscripción + mes).

## Copias de seguridad y restauración (FR60)

Cada día se crea un ZIP en `var/copias/` con la base de datos (copia en caliente de SQLite) y los documentos, y se comprueba que se puede leer. Se conservan 30 días (configurable). Para restaurar:

```bash
# 1. Para el servidor
python manage.py restaurar_copia --listar
python manage.py restaurar_copia copia_20261209_030000.zip
# 2. Arranca el servidor de nuevo
```

Antes de sobrescribir se guarda la base de datos actual junto a la original (`turbineh.antes_de_restaurar_*`).

## Integraciones simuladas (NFR6)

- **Email**: cada correo se guarda como fichero en `var/correos/`. Los dominios `rebote.test` e `invalido.test` simulan un rebote. En la demo, Forjas Arrieta tiene ese email para ver la incidencia de entrega.
- **WhatsApp**: los mensajes se guardan en `var/whatsapp/`.
- **Stripe**: en *Cobros e incidencias › Consultar Stripe* (o *Configuración › Cuenta de cobros › Simular 3 pagos*) llegan pagos de prueba: uno que se concilia solo, uno con importe distinto y otro sin referencia. También hay un webhook firmado con HMAC-SHA256:

```bash
BODY='{"data":{"object":{"id":"pi_prueba_1","amount":8900,"currency":"eur","created":1765270000,"description":"Pago F-2026-0001","payer":"Obrador Ugarte S.L."}}}'
FIRMA=$(printf '%s' "$BODY" | openssl dgst -sha256 -hmac whsec_desarrollo | cut -d' ' -f2)
curl -X POST http://127.0.0.1:8000/pasarela/stripe/webhook/ -H "Content-Type: application/json" -H "X-Firma: $FIRMA" -d "$BODY"
```

Si llega dos veces el mismo evento, el cobro solo cuenta una vez (FR42.1). Cambiar un proveedor simulado por uno real solo exige escribir otro adaptador.

## Seguridad y datos

- Sin autorregistro: solo se entra por invitación con el dominio corporativo. Bloqueo de 15 minutos tras 5 intentos fallidos; la sesión se cierra tras 30 minutos sin actividad (FR1).
- Los permisos se comprueban en el servidor en cada petición. Un usuario que abre por URL un cliente que no es suyo recibe un 404 (FR3.2).
- Los documentos no tienen URL pública: cada descarga es un enlace firmado, personal y que caduca a los 10 minutos (NFR16).
- Las claves de Stripe y Revolut se guardan cifradas; la clave maestra está en una variable de entorno (NFR17).
- La auditoría no se puede modificar ni borrar desde la aplicación (FR59).
- Importes con `Decimal` y redondeo al céntimo en cada línea (NFR8). Las fechas y horas se guardan en UTC (NFR9) y los CSV van en UTF-8 con BOM para que Excel muestre bien las tildes.

## Decisiones de implementación

- **Las cuotas de la tabla de rangos llevan el IVA incluido** (89,00 € = 73,55 € + 15,45 € de IVA), como en el diseño. La base se calcula para que la suma cuadre al céntimo.
- **Prorrateo** (FR14.2): cuota × días desde el alta (incluido) hasta fin de mes ÷ días naturales del mes. El alta el 15 de diciembre con 89 € sale a 48,81 €.
- **Recordatorios** (FR38): uno amistoso antes del vencimiento, otro el día del vencimiento y después cada N días. Los fines de semana y festivos pasan al siguiente día laborable.
- **El PDF se genera sin librerías externas** (`nucleo/pdf.py`). El de cada factura se guarda al emitirla y no se vuelve a generar (FR27.1, NFR7).
- **Base de datos SQLite**: para pasar a PostgreSQL solo hay que cambiar `DATABASES` en `turbineh/settings.py`. Las tareas largas (informes, paquete de la gestoría) se ejecutan en un hilo aparte y su estado se guarda en la base de datos, así que no dependen de la pestaña abierta.

## Tests

```bash
python manage.py test
```

Los 39 tests cubren las reglas críticas: prorrateo, IVA incluido sin perder céntimos, numeración correlativa, emisión doble sin duplicar número, idempotencia de la generación mensual, aislamiento de fallos, pausas, bajas y excepciones, aprobaciones con separación de funciones y umbral de superadministración, rectificativas, periodos cerrados, conciliación (referencia, importe distinto, eventos duplicados, facturas iguales), recordatorios en disputa y en festivos, permisos por URL, delegaciones, bloqueo por intentos fallidos, menciones y auditoría inmutable.
