# Justificación de Patrones de Diseño y Evolución del Diagrama de Clases (Proyecto Turbine)

En este documento se detalla la selección definitiva de patrones de diseño aplicados al sistema de facturación y cobros **Turbine**, justificando cada decisión en función de los 36 casos de uso, los requisitos no funcionales (NFR6) y la coherencia con los diagramas de componentes, secuencia y entidad-relación.

---

## 1. Patrones de diseño seleccionados y justificación

Se han aplicado **6 patrones del catálogo GoF** (2 creacionales, 1 estructural aplicado en dos fronteras externas y 3 de comportamiento). Siguiendo un criterio pragmático alineado con los casos de uso reales del sistema, se han descartado patrones innecesarios que añadirían complejidad artificial sin respaldo funcional.

| Categoría | Patrón | Interfaz / Clase base | Implementaciones concretas | Justificación en el dominio de Turbine |
| :--- | :--- | :--- | :--- | :--- |
| **Creacional** | **Singleton** | `ConfiguracionSistema` (Bloque 2) | `ConfiguracionSistema` | Garantiza una única instancia global con los datos fiscales del emisor, impuesto por defecto, días de recordatorio y umbrales de aprobación (CU-03, CU-05, CU-19, CU-27, CU-28). |
| **Creacional** | **Factory Method** | `IFabricaFactura` (Bloque 4) | `FabricaFacturaPuntual`, `FabricaFacturaRecurrente`, `FabricaFacturaRectificativa` | Encapsula la creación e inicialización de reglas específicas según el tipo de factura (puntual en CU-28, recurrente mensual en CU-06/CU-29 o rectificativa vinculada en CU-21). |
| **Estructural** | **Adapter** *(Mensajería)* | `IMensajeria` (Bloque 1) | `EmailAdapter`, `WhatsAppAdapter` | Aísla el núcleo de negocio respecto a los proveedores externos de correo y WhatsApp, cumpliendo NFR6 y conectando con el interfaz `IMensajeria` del Diagrama de Componentes (CU-10, CU-19, CU-30, CU-32). |
| **Estructural** | **Adapter** *(Cobros)* | `IPasarela` (Bloque 5) | `StripeAdapter`, `RevolutAdapter` | Desacopla la conciliación automática y verificación de webhooks de Stripe y Revolut (CU-11, NFR6), coincidiendo con `IPasarela` en el Diagrama de Componentes. La relación `0..1` desde `Cobro` permite cobros manuales (CU-12) sin pasarela. |
| **Comportamiento** | **State** | `IEstadoFactura` (Bloque 4) | `EstadoBorrador`, `EstadoEmitida`, `EstadoPagada` | Modela el comportamiento dependiente del ciclo de vida de `Factura`: editable y borrable en `Borrador` (CU-14, CU-16), bloqueada fiscalmente en `Emitida` y sujeta a rectificación o anulación (CU-21). |
| **Comportamiento** | **Observer** | `IObservadorFactura` (Bloque 4) | `RegistroAuditoria` (Bloque 2) | Permite que `Factura` notifique sus transiciones de estado (`alCambiarEstado(Factura f)`) para registrar trazabilidad inmutable (CU-20) sin acoplar la factura con la auditoría. |
| **Comportamiento** | **Command** | `IComandoMasivo` (Bloque 6) | `ReasignarClientesCommand`, `EnvioMasivoFacturasCommand`, `ExportarSeleccionCommand` | Encapsula las acciones en bloque de CU-33 ejecutadas por `AccionMasiva`. Omite deliberadamente `undo()` porque las comunicaciones externas enviadas al cliente son irreversibles. |

---

## 2. Explicación detallada por categoría

### A. Patrones Creacionales
* **Singleton (`ConfiguracionSistema`, Bloque 2):** Define el atributo estático privado `- instancia : ConfiguracionSistema`, el constructor privado `- ConfiguracionSistema()` y el método estático `+ obtenerInstancia() : ConfiguracionSistema`. De este modo, cualquier módulo (facturación, aprobaciones, revisión de rangos) consulta los mismos parámetros vigentes configurados por el Superadministrador en CU-03.
* **Factory Method (`IFabricaFactura`, Bloque 4):** La interfaz declara `+ crearFactura(c : Cliente) : Factura`. `Suscripcion` recibe `IFabricaFactura` por parámetro en `generarFacturaMensual(mes, fabrica)` (CU-29), delegando la construcción de facturas recurrentes sin acoplarse a la clase concreta.

### B. Patrones Estructurales
* **Adapter (`IMensajeria` en Bloque 1 e `IPasarela` en Bloque 5):** En el Diagrama de Componentes del sistema, los sistemas externos se aíslan tras los contratos `IMensajeria` e `IPasarela`. En el Diagrama de Clases se materializan mediante el patrón Adapter:
  * `EmailAdapter` y `WhatsAppAdapter` implementan `IMensajeria`, utilizada por `EnvioFactura` (CU-10), `RecordatorioImpago` (CU-19), `Notificacion` (CU-32) y `Presupuesto` (CU-30).
  * `StripeAdapter` y `RevolutAdapter` implementan `IPasarela` para consultar movimientos y verificar firmas de webhooks (CU-11). En `Cobro`, la asociación `-pasarelaOrigen` tiene multiplicidad `0..1` para soportar tanto los cobros automáticos como los registrados manualmente con justificante (`origen == MANUAL`, CU-12).

### C. Patrones de Comportamiento
* **State (`IEstadoFactura`, Bloque 4):** `Factura` mantiene una composición `1 -> 1` con `-estadoActual : IEstadoFactura` y expone `obtenerEstado() : EstadoFactura`. Las operaciones sensibles al estado (`editar`, `emitir`, `anular`) delegan su validez en el objeto estado activo (`EstadoBorrador`, `EstadoEmitida`, `EstadoPagada`, etc.), eliminando condicionales complejos.
* **Observer (`IObservadorFactura`, Bloque 4):** `Factura` actúa como sujeto observable (`suscribirObservador`, `notificarObservadores`) y `RegistroAuditoria` actúa como observador concreto implementando `+ alCambiarEstado(f : Factura) : void`. Así, cada cambio de estado queda auditado automáticamente cumpliendo CU-20.
* **Command (`IComandoMasivo`, Bloque 6):** `AccionMasiva` actúa como invocador (`ejecutarComando(comando : IComandoMasivo)`), ejecutando comandos concretos tras validar la previsualización y confirmación explícita exigidas en CU-33. La interfaz solo define `ejecutar()` y `obtenerResultado()`, evitando un método `undo()` artificial en operaciones irreversibles como `EnvioMasivoFacturasCommand`.

---

## 3. Cambios introducidos respecto al diagrama de clases inicial

1. **Bloque 1 (`IMensajeria`):** Se incorpora la interfaz `IMensajeria` junto con `EmailAdapter` y `WhatsAppAdapter`, añadiendo dependencias `<<uses>>` desde `Notificacion`, `EnvioFactura` y `RecordatorioImpago`.
2. **Bloque 2 (`ConfiguracionSistema` y `RegistroAuditoria`):** Se transforma `ConfiguracionSistema` en Singleton (`- instancia`, `- ConfiguracionSistema()`, `+ obtenerInstancia()`) y se hace que `RegistroAuditoria` implemente `IObservadorFactura` con el método `alCambiarEstado(Factura f)`.
3. **Bloque 3 (`Suscripcion` y `RevisionRango`):** Se actualiza la firma de `Suscripcion.generarFacturaMensual(Date mes, IFabricaFactura fabrica)` para recibir la fábrica por inyección, conservando intactas sus asociaciones con `Factura` (`-facturasGeneradas`), el historial de `RevisionRango` (`-rangoAnterior` y `-rangoNuevo`) y las solicitudes de aprobación (`SolicitudAprobacion`).
4. **Bloque 4 (`IFabricaFactura`, `IEstadoFactura` e `IObservadorFactura`):** Se añaden las tres jerarquías de patrones para la creación, gestión de estados y observación de `Factura`, sustituyendo la gestión manual del estado por `-estadoActual : IEstadoFactura`.
5. **Bloque 5 (`IPasarela`):** Se añade `IPasarela` con `StripeAdapter` y `RevolutAdapter`, conectándola con `Cobro` mediante multiplicidad `0..1` (`-pasarelaOrigen`) para respetar los cobros manuales de CU-12.
6. **Bloque 6 (`IComandoMasivo`):** Se incorpora `IComandoMasivo` (sin `undo()`) junto con sus tres comandos concretos asociados por agregación (`1 o-- 1..*`) a `AccionMasiva`.