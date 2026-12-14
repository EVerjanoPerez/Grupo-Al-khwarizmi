# Esquema de Clases (Sistema de facturación para Turbine) — Versión Aplicando los Patrones

* **Orientado a Objetos (no Modelo ER):** Cada clase incluye estado (atributos privados `-`), comportamiento (métodos públicos `+` extraídos de los Casos de Uso) y patrones de diseño aplicados.
* **Sin claves foráneas (FK):** Las relaciones entre clases se modelan mediante referencias de objetos, interfaces, listas y multiplicidades UML  .
* **Alineación total:** Sincronizado al 100 % con el diagrama PlantUML (`diagrama_clases_patrones.puml`), el Diagrama de Componentes (`IMensajeria`, `IPasarela`), el Modelo Físico (ER) y los requisitos no funcionales (NFR6) .

---

## 1. Bloque de Usuarios, Accesos y Trabajo Diario
*(Extraído de CU-01, CU-02, CU-07, CU-13, CU-31, CU-32)*  

### Interfaz `IMensajeria` y Adaptadores *(Patrón Adapter — NFR6)*
Aísla el núcleo de negocio respecto a los proveedores externos de correo electrónico y mensajería instantánea (`EmailAdapter`, `WhatsAppAdapter`).
* **Métodos de `IMensajeria`:**
  * `+ enviar(destinatario : String, asunto : String, cuerpo : String, adjunto : File) : bool`  

### Clase `Usuario`
Representa a los empleados internos de Turbine (Lector/Usuario operativo, Administrador, Superadministrador)  .
* **Atributos:**
  * `- idUsuario : int`
  * `- nombre : String`
  * `- correoCorporativo : String`
  * `- passwordHash : String`
  * `- rol : RolUsuario` *(Enum: LECTOR, ADMINISTRADOR, SUPERADMINISTRADOR)*
  * `- puedeGestionarUsuarios : bool` *(Permiso delegable a Administrador, CU-02/CU-13)*
  * `- activo : bool`
  * `- intentosFallidos : int`
  * `- bloqueadoHasta : DateTime` *(Bloqueo temporal tras intentos fallidos, CU-01)*
  * `- canalesPreferidos : List<CanalNotificacion>`  
* **Métodos:**
  * `+ iniciarSesion(correo : String, pass : String) : Sesion` *(CU-01)*
  * `+ cerrarSesion() : void` *(CU-01)*
  * `+ recuperarPassword() : void` *(CU-01)*
  * `+ enviarInvitacion() : bool` *(CU-02)*
  * `+ reactivarCuenta() : void` *(CU-02)*
  * `+ desactivarCuenta(motivo : String) : void` *(CU-13)*
  * `+ invalidarSesionesActivas() : void` *(CU-13)*
  * `+ configurarCanales(canales : List<CanalNotificacion>) : void` *(CU-32)*  

### Clase `Sesion`
Representa cada inicio de sesión activo de un usuario para permitir su expiración e invalidación centralizada  .
* **Atributos:**
  * `- idSesion : String`
  * `- token : String`
  * `- fechaInicio : DateTime`
  * `- ultimaActividad : DateTime`
  * `- direccionIP : String`
  * `- dispositivo : String`
  * `- activa : bool`  
* **Métodos:**
  * `+ esValida() : bool` *(CU-01)*
  * `+ invalidar() : void` *(CU-01, CU-13)*  

### Clase `DelegacionTemporal`
Permite delegar los clientes de un usuario a un sustituto durante una ausencia temporal  .
* **Atributos:**
  * `- idDelegacion : int`
  * `- fechaInicio : Date`
  * `- fechaFin : Date`
  * `- activa : bool`  
* **Métodos:**
  * `+ activarDelegacion() : void` *(CU-07)*
  * `+ cancelarDelegacion() : void` *(CU-07)*
  * `+ estaVigente(fecha : Date) : bool` *(CU-07, la delegación caduca sola)*  

### Clase `Notificacion`
Avisos internos en la pantalla de trabajo diario  .
* **Atributos:**
  * `- idNotificacion : int`
  * `- mensaje : String`
  * `- fechaCreacion : DateTime`
  * `- estado : EstadoNotificacion` *(Enum: NO_LEIDA, LEIDA, ATENDIDA)*
  * `- canal : CanalNotificacion` *(Enum: INTERNO, EMAIL, WHATSAPP)*  
* **Métodos:**
  * `+ marcarComoLeida() : void` *(CU-32)*
  * `+ marcarComoAtendida() : void` *(CU-32)*
  * `+ enviar(servicio : IMensajeria) : bool` *(CU-32)*  

### Clase `AlertaCorporativa`
Reglas y condiciones del sistema para disparar alertas automáticas a grupos o roles de usuarios  .
* **Atributos:**
  * `- idAlerta : int`
  * `- nombre : String`
  * `- condicionEvaluacion : String` *(ej. "Factura > 5000€" o "Impago > 15 días")*
  * `- canal : CanalNotificacion`
  * `- activa : bool`  
* **Métodos:**
  * `+ evaluarCondicion(contexto : Object) : bool` *(CU-32 2b)*
  * `+ dispararAlerta() : void` *(CU-32 2b, notifica a sus destinatarios)*  

### Clase `Comentario`
Notas internas con soporte de menciones y visibilidad restringida en clientes, facturas o incidencias  .
* **Atributos:**
  * `- idComentario : int`
  * `- texto : String`
  * `- fechaCreacion : DateTime`
  * `- restringidoSoloAdmin : bool`  
* **Métodos:**
  * `+ publicar() : void` *(CU-31, CU-32)*
  * `+ notificarMencionados() : void` *(CU-32)*  

### Clase `DocumentoAdjunto`
Archivo adjunto (justificantes de cobro, evidencias de presupuesto, PDFs emitidos o adjuntos generales)  .
* **Atributos:**
  * `- idDocumento : int`
  * `- nombreArchivo : String`
  * `- formato : FormatoArchivo` *(Enum: PDF, CSV, PNG, JPG, ZIP)*
  * `- tamanoBytes : long`
  * `- rutaAlmacenamiento : String`
  * `- fechaSubida : DateTime`  
* **Métodos:**
  * `+ validarFormatoYTamano() : bool` *(CU-32)*
  * `+ descargar() : File` *(CU-12, CU-23, CU-30, CU-32)*  

---

## 2. Bloque de Configuración, Auditoría y Datos
*(Extraído de CU-03, CU-04, CU-19, CU-20, CU-24, CU-34)*  

### Clase `ConfiguracionSistema` *(Patrón Singleton)*
Parámetros globales modificables exclusivamente por el Superadministrador.
* **Atributos:**
  * `{static} - instancia : ConfiguracionSistema`
  * `- plazoPagoDefecto : int`
  * `- diasRecordatorio : List<int>` *(ej. días 3 y 5, CU-19)*
  * `- impuestoDefecto : double`
  * `- monedaBase : String`
  * `- umbralAprobacionInferior : double`
  * `- umbralAprobacionSuperior : double`
  * `- periodicidadCopias : int`
  * `- datosEmisor : String`
  * `- datosSoporte : String`
* **Métodos:**
  * `- ConfiguracionSistema()` *(Constructor privado del Singleton)*
  * `{static} + obtenerInstancia() : ConfiguracionSistema`
  * `+ actualizarParametros() : bool` *(CU-03)*
  * `+ validarUmbrales() : bool` *(CU-03)*
  * `+ obtenerRangoPara(facturacionAnual : double) : TarifaRango` *(CU-05)*

### Clase `ConexionPasarelaCobro`
Gestión de credenciales cifradas para proveedores externos (Stripe, Revolut)  .
* **Atributos:**
  * `- idConexion : int`
  * `- proveedor : ProveedorPasarela` *(Enum: STRIPE, REVOLUT)*
  * `- apiKeyCifrada : String`
  * `- webhookSecretCifrado : String`
  * `- activa : bool`
  * `- entorno : EntornoPasarela` *(Enum: SANDBOX, PRODUCCION)*  
* **Métodos:**
  * `+ guardarCredencialesCifradas(apiKey : String, secret : String) : bool` *(CU-04)*
  * `+ probarConexion() : bool` *(CU-04)*
  * `+ obtenerClienteAPI() : Object` *(CU-04, CU-11)*  

### Clase `PlantillaMensaje`
Plantillas dinámicas por idioma y canal para comunicaciones con clientes y usuarios internos  .
* **Atributos:**
  * `- idPlantilla : int`
  * `- nombre : String`
  * `- tipoEvento : TipoEvento` *(Enum: EMISION_FACTURA, RECORDATORIO_IMPAGO, ENVIO_PRESUPUESTO, INVITACION_USUARIO, RECUPERACION_PASSWORD, NOTIFICACION_GENERAL)*
  * `- idioma : String`
  * `- canal : CanalNotificacion`
  * `- asunto : String`
  * `- cuerpo : String`
  * `- variablesDisponibles : List<String>`  
* **Métodos:**
  * `+ previsualizar(datosPrueba : Map<String, String>) : String` *(CU-03, CU-10)*
  * `+ enviarPrueba(destinatarioTest : String) : bool` *(CU-03)*
  * `+ renderizar(datos : Map<String, String>) : String` *(CU-10, CU-19)*  

### Clase `CalendarioLaboral`
Definición del calendario anual para el ajuste automático de fechas límite y recordatorios  .
* **Atributos:**
  * `- anio : int`
  * `- region : String`  
* **Métodos:**
  * `+ esLaborable(fecha : Date) : bool` *(CU-19 2b)*
  * `+ obtenerSiguienteDiaLaborable(fecha : Date) : Date` *(CU-03, CU-19 2b)*
  * `+ agregarFestivo(festivo : DiaFestivo) : void` *(CU-03)*  

### Clase `DiaFestivo`
Fecha concreta marcada como no laborable dentro del calendario  .
* **Atributos:**
  * `- fecha : Date`
  * `- descripcion : String`
  * `- esNacional : bool`  

### Clase `TarifaRango`
Tabla versionada de tramos de facturación anual para calcular el rango y cuota de cada cliente  .
* **Atributos:**
  * `- idTarifaRango : int`
  * `- nombreRango : String`
  * `- facturacionMinima : double`
  * `- facturacionMaxima : double`
  * `- cuotaBaseAsociada : double`  
* **Métodos:**
  * `+ contiene(facturacionAnual : double) : bool` *(CU-05)*  

### Clase `SerieFacturacion`
Controla la numeración correlativa obligatoria para facturas ordinarias y rectificativas  .
* **Atributos:**
  * `- codigoSerie : String`
  * `- tipoSerie : TipoSerie` *(Enum: ORDINARIA, RECTIFICATIVA)*
  * `- anio : int`
  * `- ultimoNumeroAsignado : int`  
* **Métodos:**
  * `+ siguienteNumeroCorrelativo() : String` *(CU-03, CU-21, CU-28)*  

### Clase `RegistroAuditoria` *(Implementa `IObservadorFactura` — Patrón Observer)*
Trazabilidad inmutable de todas las operaciones críticas del sistema (sin métodos de modificación ni borrado)  .
* **Atributos:**
  * `- idRegistro : int`
  * `- fechaHora : DateTime`
  * `- tipoOperacion : String`
  * `- entidadAfectada : String`
  * `- valorAnterior : String`
  * `- valorNuevo : String`  
* **Métodos:**
  * `+ alCambiarEstado(f : Factura) : void` *(Firma exacta de `IObservadorFactura`, registra transiciones de estado)*
  * `{static} + registrarEvento(u : Usuario, tipoOperacion : String, entidad : String, valorAnterior : String, valorNuevo : String) : RegistroAuditoria` *(CU-03, CU-20)*
  * `{static} + consultar(usuario : Usuario, tipoOperacion : String, entidad : String, desde : Date, hasta : Date) : List<RegistroAuditoria>` *(CU-20)*  

### Clase `PeriodoContable`
Control de cierre mensual o trimestral para evitar modificaciones ordinarias en facturas declaradas  .
* **Atributos:**
  * `- idPeriodo : String` *(ej. "2026-03" o "2026-Q3")*
  * `- tipo : TipoPeriodo` *(Enum: MENSUAL, TRIMESTRAL)*
  * `- fechaInicio : Date`
  * `- fechaFin : Date`
  * `- cerrado : bool`
  * `- fechaCierre : DateTime`
  * `- motivoReapertura : String`  
* **Métodos:**
  * `+ obtenerAvisosPendientes() : List<String>` *(CU-34, borradores o cobros sin conciliar)*
  * `+ cerrarPeriodo(admin : Usuario) : bool` *(CU-34)*
  * `+ reabrirPeriodo(superadmin : Usuario, motivo : String) : bool` *(CU-34)*
  * `+ contieneFecha(fecha : Date) : bool` *(CU-16)*  

### Clase `EjecucionProceso`
Registro de cada tarea automática lanzada por el Planificador (generación mensual, recordatorios, copias)  .
* **Atributos:**
  * `- idEjecucion : int`
  * `- tipoProceso : TipoProceso` *(Enum: GENERACION_MENSUAL, RECORDATORIOS_IMPAGO, CONSULTA_COBROS, REVISION_ANUAL, COPIA_SEGURIDAD, ACCIONES_PROGRAMADAS)*
  * `- fechaHoraInicio : DateTime`
  * `- fechaHoraFin : DateTime`
  * `- estadoSalud : String`
  * `- totalGeneradas : int`
  * `- totalOmitidas : int`
  * `- totalErrores : int`
  * `- detalleErrores : List<String>`  
* **Métodos:**
  * `+ registrarResultado() : void` *(CU-19, CU-20 1a, CU-24, CU-29)*  

### Clase `CopiaSeguridad`
Representa los backups periódicos de datos y documentos del sistema  .
* **Atributos:**
  * `- idCopia : int`
  * `- fechaCreacion : DateTime`
  * `- rutaArchivo : String`
  * `- tamanoBytes : long`
  * `- verificadaCompleta : bool`  
* **Métodos:**
  * `+ generarCopia() : bool` *(CU-24)*
  * `+ verificarIntegridad() : bool` *(CU-24)*
  * `+ descargar() : File` *(CU-20 1b)*
  * `+ restaurar(superadmin : Usuario) : bool` *(CU-20 1b)*  

---

## 3. Bloque de Clientes y Suscripciones
*(Extraído de CU-05, CU-06, CU-08, CU-10, CU-14, CU-15, CU-17, CU-18, CU-25, CU-26, CU-29, CU-35, CU-36)*  

### Clase `Cliente`
Entidad principal sobre la que gira la facturación  .
* **Atributos:**
  * `- idCliente : int`
  * `- nombreComercial : String`
  * `- razonSocial : String`
  * `- nif : String`
  * `- direccionFiscal : String`
  * `- pais : String`
  * `- moneda : String`
  * `- sector : String`
  * `- etiquetas : List<String>`
  * `- estado : EstadoCliente` *(Enum: PENDIENTE_ACTIVACION, ACTIVO, PAUSADO, BAJA_SOLICITADA, INACTIVO, BLOQUEADO)*
  * `- fechaBaja : Date`
  * `- eliminadoLogico : bool`  
* **Métodos:**
  * `+ darDeAlta() : bool` *(CU-36)*
  * `+ reactivar() : void` *(CU-36, cliente que vuelve)*
  * `+ modificarDatosFiscales() : void` *(CU-17)*
  * `+ asignarResponsable(u : Usuario) : void` *(CU-08)*
  * `+ desasignarResponsable() : void` *(CU-08)*
  * `+ iniciarRevisionRango(importe : double, fuente : String, fecha : Date) : RevisionRango` *(CU-05)*
  * `+ obtenerFacturasPendientes() : List<Factura>` *(CU-15)*
  * `+ calcularDeudaTotal() : double` *(CU-15)*
  * `+ darDeBaja(fechaEfectiva : Date) : void` *(CU-17)*
  * `+ borradoLogico(motivo : String) : void` *(CU-14)*  

### Clase `RevisionRango`
Historial de la revisión de facturación anual del cliente con su fuente, rango anterior y rango nuevo propuesto  .
* **Atributos:**
  * `- idRevision : int`
  * `- fechaRevision : Date`
  * `- facturacionAnualRegistrada : double`
  * `- fuenteDato : String`
  * `- fechaEfecto : Date`
  * `- motivoCorreccion : String`  
* **Métodos:**
  * `+ solicitarAprobacionCambio() : SolicitudAprobacion` *(CU-05, CU-27)*
  * `+ aplicarCambioRango() : void` *(CU-05)*  

### Clase `ContactoCliente`
Persona de contacto dentro de la empresa cliente (separado para cumplir protección de datos CU-35)  .
* **Atributos:**
  * `- idContacto : int`
  * `- nombre : String`
  * `- email : String`
  * `- telefono : String`
  * `- funcion : String` *(ej. contacto de facturación, contratación o cobros, CU-10)*
  * `- idioma : String`
  * `- consienteWhatsApp : bool`
  * `- activo : bool`  
* **Métodos:**
  * `+ obtenerCanalEnvio() : CanalNotificacion` *(CU-10)*
  * `+ anonimizarDatos() : void` *(CU-35)*
  * `+ eliminarDatos() : void` *(CU-35)*  

### Clase `ImportacionClientes`
Gestión de cargas masivas de clientes desde archivos CSV, con mapeo e inspección de errores por fila  .
* **Atributos:**
  * `- idImportacion : int`
  * `- nombreArchivo : String`
  * `- fechaEjecucion : DateTime`
  * `- mapeoColumnas : Map<String, String>`
  * `- totalFilas : int`
  * `- filasExitosas : int`
  * `- filasConError : int`
  * `- filasDuplicadas : int` *(NIF ya registrado, CU-18)*
  * `- erroresDetalle : List<String>`  
* **Métodos:**
  * `+ cargarArchivo(archivo : File) : bool` *(CU-18)*
  * `+ definirMapeo(mapeo : Map<String, String>) : void` *(CU-18)*
  * `+ validarFilas() : bool` *(CU-18)*
  * `+ procesarImportacion() : List<Cliente>` *(CU-18)*
  * `+ obtenerResumen() : String` *(CU-18)*  

### Clase `Suscripcion`
Acuerdo de facturación recurrente mes a mes asociado a un cliente  .
* **Atributos:**
  * `- idSuscripcion : int`
  * `- plan : String`
  * `- cuotaMensual : double`
  * `- diaVencimientoPactado : int`
  * `- fechaInicio : Date`
  * `- fechaFin : Date`
  * `- estado : EstadoSuscripcion` *(Enum: PROGRAMADA, ACTIVA, PAUSADA, CANCELADA)*
  * `- motivoPausa : String`
  * `- fechaInicioPausa : Date`
  * `- fechaReactivacionPrevista : Date`  
* **Métodos:**
  * `+ activar() : void` *(CU-06)*
  * `+ calcularProrrateo(fechaAlta : Date) : double` *(CU-06)*
  * `+ pausar(fechaInicio : Date, fechaReactivacion : Date, motivo : String) : void` *(CU-25)*
  * `+ reactivar() : void` *(CU-25)*
  * `+ cancelar(fechaEfectiva : Date) : void` *(CU-17)*
  * `+ actualizarTarifa(nuevoRango : TarifaRango, fechaEfecto : Date) : void` *(CU-05)*
  * `+ agregarExcepcion(e : ExcepcionComercial) : void` *(CU-26)*
  * `+ obtenerExcepcionesVigentes(mes : Date) : List<ExcepcionComercial>` *(CU-29)*
  * `+ calcularImporteMensual(mes : Date) : double` *(CU-29)*
  * `+ generarFacturaMensual(mes : Date, fabrica : IFabricaFactura) : Factura` *(CU-29)*  

### Clase `ExcepcionComercial`
Condición especial sujeta a aprobación (descuento temporal, mes gratis, precio pactado o exención de prorrateo)  .
* **Atributos:**
  * `- idExcepcion : int`
  * `- tipo : TipoExcepcion` *(Enum: DESCUENTO, MES_GRATIS, PRECIO_PACTADO, NO_PRORRATEAR)*
  * `- valor : double`
  * `- motivo : String`
  * `- fechaInicio : Date`
  * `- fechaFin : Date`
  * `- vigente : bool`  
* **Métodos:**
  * `+ solicitarAprobacion() : SolicitudAprobacion` *(CU-06 4a, CU-26)*
  * `+ aplicarEnCuota(importeBase : double) : double` *(CU-26, CU-29)*  

---

## 4. Bloque de Facturación, Presupuestos y Aprobaciones
*(Extraído de CU-10, CU-11, CU-12, CU-14, CU-15, CU-16, CU-19, CU-21, CU-23, CU-27, CU-28, CU-29, CU-30)*  

### Interfaz `IFabricaFactura` y Clases Concretas *(Patrón Factory Method)*
Encapsula la instanciación y reglas iniciales según el tipo de documento contable (`FabricaFacturaPuntual`, `FabricaFacturaRecurrente`, `FabricaFacturaRectificativa`)  .
* **Métodos de `IFabricaFactura`:**
  * `+ crearFactura(c : Cliente) : Factura` *(CU-06, CU-21, CU-28, CU-29)*  

### Interfaz `IObservadorFactura` y `IEstadoFactura` *(Patrones Observer y State)*
* **`IObservadorFactura`:**
  * `+ alCambiarEstado(f : Factura) : void` *(Implementado por `RegistroAuditoria`)*
* **`IEstadoFactura`** *(Encapsula transiciones válidas: `EstadoBorrador`, `EstadoEmitida`, `EstadoPagada`, etc.)*:
  * `+ obtenerEstado() : EstadoFactura`
  * `+ editar(f : Factura) : bool`
  * `+ emitir(f : Factura) : bool`
  * `+ anular(f : Factura, motivo : String) : bool`  

### Clase `ProductoCatalogo`
Catálogo maestro ligero de conceptos frecuentes reutilizables para confeccionar presupuestos y facturas  .
* **Atributos:**
  * `- idProducto : int`
  * `- codigoSKU : String`
  * `- nombre : String`
  * `- descripcion : String`
  * `- precioUnitarioBase : double`
  * `- porcentajeImpuestoDefecto : double`
  * `- activo : bool`  
* **Métodos:**
  * `+ actualizarPrecio(nuevoPrecio : double) : void`  

### Clase `Presupuesto`
Propuesta comercial previa que puede convertirse en borrador de factura  .
* **Atributos:**
  * `- idPresupuesto : String`
  * `- fechaCreacion : Date`
  * `- estado : EstadoPresupuesto` *(Enum: PENDIENTE, ENVIADO, ACEPTADO, RECHAZADO)*  
* **Métodos:**
  * `+ calcularTotal() : double` *(CU-30)*
  * `+ enviar(servicio : IMensajeria) : bool` *(CU-30)*
  * `+ aceptar(evidencia : DocumentoAdjunto) : void` *(CU-30)*
  * `+ rechazar(evidencia : DocumentoAdjunto) : void` *(CU-30)*
  * `+ convertirEnFactura() : Factura` *(CU-30)*  

### Clase `Factura` *(Sujeto Observable y Contexto de Estado)*
Documento contable (puntual, recurrente o rectificativa)  .
* **Atributos:**
  * `- idFactura : int` *(un borrador aún no tiene número)*
  * `- numeroFactura : String` *(se asigna al emitir, CU-28)*
  * `- tipo : TipoFactura` *(Enum: PUNTUAL, RECURRENTE, RECTIFICATIVA)*
  * `- fechaEmision : Date`
  * `- fechaVencimiento : Date`
  * `- mesFacturado : String` *(solo recurrentes, evita duplicados en CU-29)*
  * `- moneda : String`
  * `- centroCoste : String`
  * `- baseImponible : double`
  * `- totalImpuestos : double`
  * `- importeTotal : double`
  * `- saldoPendiente : double`
  * `- estadoActual : IEstadoFactura`
  * `- enDisputa : bool`  
* **Métodos:**
  * `+ obtenerEstado() : EstadoFactura`
  * `+ suscribirObservador(obs : IObservadorFactura) : void`
  * `+ notificarObservadores() : void`
  * `+ calcularTotales() : void` *(CU-28)*
  * `+ agregarLineaDesdeCatalogo(p : ProductoCatalogo, cantidad : int, dto : double) : void` *(CU-28)*
  * `+ modificarBorrador() : bool` *(CU-16)*
  * `+ eliminarBorrador() : bool` *(CU-14, solo si nunca se emitió)*
  * `+ emitir() : bool` *(CU-06, CU-28, CU-29)*
  * `+ generarPdf() : DocumentoAdjunto` *(CU-16, CU-28)*
  * `+ obtenerPdf() : DocumentoAdjunto` *(CU-23, devuelve el PDF guardado, no lo regenera)*
  * `+ enviarAlCliente() : bool` *(CU-10)*
  * `+ marcarComoPagada(c : Cobro) : void` *(CU-11, CU-12)*
  * `+ calcularDiasRetraso() : int` *(CU-15)*
  * `+ requiereRecordatorio(fecha : Date) : bool` *(CU-19)*
  * `+ crearRectificativa(motivo : String) : Factura` *(CU-21)*
  * `+ anular(motivo : String) : bool` *(CU-21)*
  * `+ declararIncobrable(motivo : String) : void` *(CU-21)*  

### Clase `LineaFactura`
Detalle de cada concepto facturado. Pertenece **o** a una `Factura` **o** a un `Presupuesto` (composición con restricción `{xor}`)  .
* **Atributos:**
  * `- numeroLinea : int`
  * `- concepto : String`
  * `- cantidad : int`
  * `- precioUnitario : double`
  * `- porcentajeDescuento : double`
  * `- porcentajeImpuesto : double`  
* **Métodos:**
  * `+ calcularSubtotal() : double` *(CU-28)*  

### Clase `EnvioFactura`
Historial de cada intento de entrega de una factura al cliente por email o WhatsApp  .
* **Atributos:**
  * `- idEnvio : int`
  * `- fechaHoraEnvio : DateTime`
  * `- canalUtilizado : CanalNotificacion`
  * `- destinatario : String`
  * `- exitoso : bool`
  * `- detalleErrorRebote : String`  
* **Métodos:**
  * `+ enviar(servicio : IMensajeria) : bool` *(CU-10)*
  * `+ reintentarEnvio(servicio : IMensajeria) : bool` *(CU-10 4a)*  

### Clase `SolicitudAprobacion`
Bandeja de control para operaciones que superan umbrales o requieren validación de un Administrador  .
* **Atributos:**
  * `- idSolicitud : int`
  * `- tipoOperacion : TipoAprobacion` *(Enum: IMPORTE_MANUAL, DESCUENTO_FACTURA, EXCEPCION_COMERCIAL, VENCIMIENTO_ESPECIAL, FACTURA_IMPORTE_ALTO, CAMBIO_RANGO, RECTIFICATIVA, INCOBRABLE)*
  * `- importeAfectado : double`
  * `- motivoSolicitud : String`
  * `- comentarioResolucion : String`
  * `- fechaSolicitud : DateTime`
  * `- fechaResolucion : DateTime`
  * `- estado : EstadoAprobacion` *(Enum: PENDIENTE, APROBADA, RECHAZADA)*  
* **Métodos:**
  * `+ requiereSuperadmin() : bool` *(CU-27, supera el umbral superior)*
  * `+ aprobar(aprobador : Usuario, comentario : String) : bool` *(CU-27, separación de funciones)*
  * `+ rechazar(aprobador : Usuario, comentario : String) : void` *(CU-27)*
  * `+ reasignar(suplente : Usuario) : void` *(CU-27)*  

---

## 5. Bloque de Cobros, Impagos e Incidencias
*(Extraído de CU-11, CU-12, CU-19, CU-31)*  

### Interfaz `IPasarela` y Adaptadores *(Patrón Adapter — NFR6)*
Desacopla el núcleo de cobros respecto a los proveedores externos (`StripeAdapter`, `RevolutAdapter`), alineado con el Diagrama de Componentes.
* **Métodos de `IPasarela`:**
  * `+ consultarMovimientos(desde : Date) : List<Cobro>` *(CU-11)*
  * `+ verificarFirmaWebhook(payload : String, firma : String) : bool` *(CU-11)*  

### Clase `Cobro`
Registro de un pago recibido (automático por pasarela o registrado manualmente con justificante)  .
* **Atributos:**
  * `- idCobro : int`
  * `- referenciaExterna : String` *(evita aplicar dos veces el mismo evento, CU-11)*
  * `- fechaCobro : Date`
  * `- importe : double`
  * `- origen : OrigenCobro` *(Enum: STRIPE, REVOLUT, MANUAL)*
  * `- conciliado : bool`  
* **Métodos:**
  * `+ procesarCobroAutomatico() : bool` *(CU-11)*
  * `+ conciliarManualmente(f : Factura, justificante : DocumentoAdjunto) : bool` *(CU-12)*
  * `+ deshacerConciliacion(motivo : String) : void` *(CU-12)*  

### Clase `RecordatorioImpago`
Avisos amistosos enviados automáticamente cuando una factura está próxima a vencer o vencida  .
* **Atributos:**
  * `- idRecordatorio : int`
  * `- fechaEnvio : DateTime`
  * `- numeroIntento : int`
  * `- canal : CanalNotificacion`
  * `- enviadoConExito : bool`  
* **Métodos:**
  * `+ enviarRecordatorio(servicio : IMensajeria) : bool` *(CU-19)*  

### Clase `Incidencia`
Ticket interno o disputa abierta sobre un cliente o una factura (detiene los recordatorios)  .
* **Atributos:**
  * `- idIncidencia : int`
  * `- descripcion : String`
  * `- prioridad : Prioridad` *(Enum: BAJA, MEDIA, ALTA)*
  * `- fechaApertura : DateTime`
  * `- esDisputaFactura : bool`
  * `- fechaRevision : Date`
  * `- resolucion : String`
  * `- resuelta : bool`  
* **Métodos:**
  * `+ abrirIncidencia() : void` *(CU-31)*
  * `+ pausarSeguimientoImpago(motivo : String, fechaRevision : Date) : void` *(CU-19, CU-31)*
  * `+ reanudarSeguimientoImpago() : void` *(CU-31, si la factura sigue pendiente al cerrar)*
  * `+ resolverYCerrar(resolucion : String) : void` *(CU-31)*  

---

## 6. Bloque de Informes, Paquetes y Operaciones Masivas
*(Extraído de CU-09, CU-33)*  

### Interfaz `IComandoMasivo` y Comandos Concretos *(Patrón Command)*
Encapsula cada acción masiva ejecutada en bloque (`ReasignarClientesCommand`, `EnvioMasivoFacturasCommand`, `ExportarSeleccionCommand`)  .
* **Nota de diseño:** `IComandoMasivo` define únicamente `+ ejecutar() : void` y `+ obtenerResultado() : String`  . Las operaciones irreversibles (como el envío de facturas por correo/WhatsApp) no implementan deshacer (`undo`), evitando operaciones ficticias sobre comunicaciones externas ya emitidas  .

### Clase `Informe`
Exportación del listado de facturas y cobros con los filtros aplicados, respetando los permisos del usuario  .
* **Atributos:**
  * `- idInforme : int`
  * `- fechaDesde : Date`
  * `- fechaHasta : Date`
  * `- filtroEstado : EstadoFactura`
  * `- filtroTipo : TipoFactura`
  * `- filtroPais : String`
  * `- filtroMoneda : String`
  * `- formatoExportacion : FormatoArchivo` *(solo CSV o PDF)*
  * `- estado : EstadoInforme` *(Enum: EN_PROCESO, LISTO, ERROR)*
  * `- fechaGeneracion : DateTime`  
* **Métodos:**
  * `+ generar() : DocumentoAdjunto` *(CU-09 4b, CU-33)*
  * `+ notificarListo() : void` *(CU-09 4b, CU-32)*  

### Clase `PaqueteGestoria`
Empaquetado periódico (mensual o trimestral) de facturas y documentos contables en un archivo comprimido ZIP para gestoría  .
* **Atributos:**
  * `- idPaquete : int`
  * `- fechaGeneracion : DateTime`
  * `- totalFacturasIncluidas : int`  
* **Métodos:**
  * `+ compilarPaquete() : DocumentoAdjunto` *(CU-09 1b)*
  * `+ descargarZip() : File` *(CU-09 1b)*  

### Clase `AccionMasiva` *(Invocador del Patrón Command)*
Orquestador y registro de ejecución para tareas ejecutadas en bloque sobre múltiples elementos  .
* **Atributos:**
  * `- idAccionMasiva : int`
  * `- tipoAccion : TipoAccionMasiva` *(Enum: REASIGNAR_CLIENTES, EXPORTAR_SELECCION, CAMBIAR_SECTOR, GENERAR_INFORMES, ENVIO_MASIVO_FACTURAS)*
  * `- confirmada : bool`
  * `- fechaEjecucion : DateTime`
  * `- totalProcesados : int`
  * `- totalExitosos : int`
  * `- totalFallidos : int`
  * `- resultadosPorElemento : Map<String, bool>`
  * `- erroresDetalle : Map<String, String>`  
* **Métodos:**
  * `+ previsualizarAfectados(elementos : List<Object>) : int` *(CU-33, paso 3)*
  * `+ esSensible() : bool` *(CU-33 4a, pide confirmación explícita adicional)*
  * `+ confirmar() : void` *(CU-33, nada se ejecuta sin confirmación)*
  * `+ ejecutarComando(comando : IComandoMasivo) : void` *(CU-33)*
  * `+ obtenerInformeResultados() : String` *(CU-33)*  

---

## 7. Resumen de Relaciones Principales (UML)

1. **Realización de Interfaces (`..|>` — Patrones de Diseño):**
   * `EmailAdapter ..|> IMensajeria` y `WhatsAppAdapter ..|> IMensajeria` *(Patrón Adapter)*
   * `FabricaFacturaPuntual ..|> IFabricaFactura`, `FabricaFacturaRecurrente ..|> IFabricaFactura` y `FabricaFacturaRectificativa ..|> IFabricaFactura` *(Patrón Factory Method)*
   * `RegistroAuditoria ..|> IObservadorFactura` *(Patrón Observer)*
   * `EstadoBorrador ..|> IEstadoFactura`, `EstadoEmitida ..|> IEstadoFactura` y `EstadoPagada ..|> IEstadoFactura` *(Patrón State)*
   * `StripeAdapter ..|> IPasarela` y `RevolutAdapter ..|> IPasarela` *(Patrón Adapter)*
   * `ReasignarClientesCommand ..|> IComandoMasivo`, `EnvioMasivoFacturasCommand ..|> IComandoMasivo` y `ExportarSeleccionCommand ..|> IComandoMasivo` *(Patrón Command)*  

2. **Composición (`*--`, rombo negro - ciclo de vida dependiente):**
   * `Usuario "1" *-- "0..*" Sesion : -sesionesActivas` *(Al desactivar o invalidar las sesiones del usuario, CU-13).*
   * `CalendarioLaboral "1" *-- "0..*" DiaFestivo : -festivos` *(El calendario contiene los días festivos).*
   * `Factura "0..1" *-- "1..*" LineaFactura` *(Si se borra un borrador de factura, desaparecen sus líneas).*
   * `Presupuesto "0..1" *-- "1..*" LineaFactura` *(`{xor}` con la anterior: cada línea pertenece a uno solo de los dos).*
   * `Cliente "1" *-- "1..*" ContactoCliente`
   * `Factura "1" *-- "1" IEstadoFactura : -estadoActual` *(Patrón State).*  

3. **Agregación / Asociación (`o--` / `-->` - ciclo de vida independiente):**
   * `ConfiguracionSistema "1" --> "0..*" ConexionPasarelaCobro : -pasarelasConfiguradas` *(CU-04).*
   * `ConfiguracionSistema "1" --> "0..*" PlantillaMensaje : -plantillasNotificacion` *(CU-03).*
   * `ConfiguracionSistema "1" --> "1..*" CalendarioLaboral : -calendarios` *(Uno por año, CU-03).*
   * `ConfiguracionSistema "1" --> "1..*" TarifaRango : -tablaTarifas` *(CU-03, CU-05).*
   * `ConfiguracionSistema "1" --> "1..*" SerieFacturacion : -seriesConfiguradas` *(CU-03).*
   * `AlertaCorporativa "0..*" --> "0..*" Usuario : -destinatarios` *(CU-32 2b).*
   * `Usuario "0..1" --> "0..*" Cliente : -clientesAsignados` *(Un empleado gestiona varios clientes; un cliente puede quedar sin responsable, CU-08/CU-13).*
   * `Usuario "0..*" --> "0..*" Cliente : -favoritos` *(CU-22).*
   * `Usuario "1" --> "0..*" Notificacion : -notificaciones` *(CU-32).*
   * `DelegacionTemporal "0..*" --> "1" Usuario : -titular` *(CU-07).*
   * `DelegacionTemporal "0..*" --> "1" Usuario : -sustituto` *(CU-07).*
   * `DelegacionTemporal "0..*" --> "0..*" Cliente : -clientesDelegados` *(Si está vacía, se delegan todos, CU-07).*
   * `Comentario "0..*" --> "1" Usuario : -autor` y `Comentario "0..*" --> "0..*" Usuario : -mencionados` *(CU-32).*
   * `Comentario "0..*" --> "0..1" Cliente`, `--> "0..1" Factura` y `--> "0..1" Incidencia` *(`{xor}`: sobre un cliente, una factura o una incidencia, CU-31/CU-32).*
   * `DocumentoAdjunto "0..*" --> "1" Usuario : -subidoPor` *(CU-32).*
   * `DocumentoAdjunto "0..*" <-- "0..1" Cliente`, `<-- "0..1" Factura` y `<-- "0..1" Incidencia` *(`{xor}`: cada documento pertenece a un único elemento, CU-31/CU-32).*
   * `RegistroAuditoria "0..*" --> "0..1" Usuario : -autor` *(0..1 porque los procesos del Planificador no tienen usuario, CU-20).*
   * `CopiaSeguridad "0..*" --> "0..1" EjecucionProceso : -ejecucionOrigen` *(CU-20 1a, CU-24).*
   * `CopiaSeguridad "0..*" --> "0..1" Usuario : -restauradaPor` *(CU-20 1b).*
   * `Cliente "0..*" --> "1" TarifaRango : -rangoActual` *(CU-05, CU-36).*
   * `Cliente "1" --> "0..*" RevisionRango : -historialRevisiones` *(CU-05).*
   * `RevisionRango "0..*" --> "1" TarifaRango : -rangoAnterior` y `RevisionRango "0..*" --> "1" TarifaRango : -rangoNuevo` *(Trazabilidad histórica, CU-05).*
   * `ImportacionClientes "0..*" --> "1" Usuario : -ejecutadoPor` *(CU-18).*
   * `Cliente "1" --> "0..*" Suscripcion : -suscripciones` *(CU-06).*
   * `Suscripcion "1" --> "0..*" ExcepcionComercial : -excepciones` *(CU-06 4a, CU-26, CU-29).*
   * `Suscripcion "0..1" --> "0..*" Factura : -facturasGeneradas` *(Vincula la suscripción con las mensualidades emitidas, CU-06, CU-29).*
   * `Cliente "1" --> "0..*" Presupuesto : -presupuestos` *(CU-30).*
   * `Cliente "1" --> "0..*" Factura : -facturas` *(CU-28, CU-29).*
   * `Presupuesto "0..1" --> "0..1" DocumentoAdjunto : -evidencia` *(CU-30).*
   * `Presupuesto "0..1" --> "0..1" Factura : -facturaGenerada` *(CU-30).*
   * `LineaFactura "0..*" --> "0..1" ProductoCatalogo : -productoOrigen` *(CU-28).*
   * `Factura "0..*" --> "0..1" SerieFacturacion : -serie` *(0..1 porque en borrador aún no tiene serie asignada, CU-21/CU-28).*
   * `Factura "0..1" --> "0..1" DocumentoAdjunto : -pdfEmitido` *(CU-23/CU-28).*
   * `Factura "0..1" <-- "0..*" Factura : -facturaOriginal` *(Asociación reflexiva para rectificativas, CU-21).*
   * `Factura "1" --> "0..*" EnvioFactura : -historialEnvios` *(CU-09, CU-10).*
   * `Factura "0..*" --> "0..*" IObservadorFactura : -observadores` *(Patrón Observer, implementado por `RegistroAuditoria`).*
   * `EnvioFactura "0..*" --> "1" PlantillaMensaje : -plantillaUsada` *(CU-10).*
   * `SolicitudAprobacion "0..*" --> "1" Usuario : -solicitante` *(CU-27).*
   * `SolicitudAprobacion "0..*" --> "0..1" Usuario : -aprobador` *(CU-27).*
   * `SolicitudAprobacion "0..*" --> "0..1" Usuario : -asignadoA` *(CU-27 4a).*
   * `SolicitudAprobacion "0..1" <-- "0..1" RevisionRango`, `<-- "0..1" ExcepcionComercial`, `SolicitudAprobacion "0..*" <-- "0..1" Factura` y `SolicitudAprobacion "0..*" <-- "0..1" Suscripcion` *(`{xor}` entre las cuatro: mantiene la referencia exacta al objeto pendiente de aprobación, CU-27).*
   * `Factura "0..1" --> "0..*" Cobro : -cobros` *(Un cobro sin coincidencia clara queda sin factura hasta conciliarse, CU-11/CU-12).*
   * `Cobro "0..*" --> "0..1" IPasarela : -pasarelaOrigen` *(Multiplicidad `0..1`: obligatoria para Stripe/Revolut y nula cuando `origen == MANUAL`, CU-11/CU-12).*
   * `Cobro "0..1" --> "0..1" DocumentoAdjunto : -justificante` *(CU-12).*
   * `Factura "1" --> "0..*" RecordatorioImpago : -recordatorios` *(CU-19).*
   * `RecordatorioImpago "0..*" --> "1" PlantillaMensaje : -plantillaUsada` *(CU-19).*
   * `Incidencia "0..*" --> "0..1" Cliente` y `Incidencia "0..*" --> "0..1" Factura` *(`{xor}`: sobre un cliente o sobre una factura, CU-31).*
   * `Incidencia "0..*" --> "1" Usuario : -responsable` *(CU-31).*
   * `Informe "0..*" --> "1" Usuario : -generadoPor` *(CU-09).*
   * `Informe "0..*" --> "0..1" Cliente : -filtroCliente` y `Informe "0..*" --> "0..1" Usuario : -filtroResponsable` *(Filtros de CU-09).*
   * `Informe "0..1" --> "0..1" DocumentoAdjunto : -archivoGenerado` *(CU-09 4b).*
   * `PaqueteGestoria "0..*" --> "1" PeriodoContable : -periodoAsociado` *(CU-09 1b).*
   * `PaqueteGestoria "0..1" --> "0..1" DocumentoAdjunto : -archivoZip` *(CU-09 1b).*
   * `PaqueteGestoria "0..*" --> "1" Usuario : -generadoPor` *(CU-09 1b).*
   * `AccionMasiva "0..*" --> "1" Usuario : -ejecutadoPor` *(CU-33).*
   * `AccionMasiva "0..1" --> "0..*" Informe : -informesGenerados` *(CU-33).*
   * `AccionMasiva "1" o-- "1..*" IComandoMasivo : -comandos` *(Patrón Command, CU-33).*  

4. **Dependencia (`..>`, línea discontinua - relación de uso):**
   * `Suscripcion ..> IFabricaFactura : <<uses>>` *(Patrón Factory Method para instanciar facturas recurrentes).*
   * `Factura ..> PeriodoContable : <<uses>>` *(Comprueba si el periodo está abierto antes de editar, CU-16/CU-34).*
   * `Factura ..> ConfiguracionSistema : <<uses>>` *(Lee los impuestos y la moneda vigentes al emitirse, CU-03/CU-28).*
   * `EnvioFactura ..> IMensajeria : <<uses>>` *(Delega el envío externo por Email o WhatsApp, NFR6).*
   * `RecordatorioImpago ..> IMensajeria : <<uses>>` *(Delega el aviso de impago por Email o WhatsApp, NFR6).*
   * `RecordatorioImpago ..> CalendarioLaboral : <<uses>>` *(Salta festivos para posponer al siguiente día hábil, CU-19 2b).*
   * `Notificacion ..> IMensajeria : <<uses>>` *(Delega las notificaciones externas multicanal, CU-32/NFR6).*
   * `SolicitudAprobacion ..> ConfiguracionSistema : <<uses>>` *(Lee los umbrales de aprobación, CU-27).*
   * `RevisionRango ..> ConfiguracionSistema : <<uses>>` *(Calcula el rango nuevo con la tabla de tarifas, CU-05).*  
