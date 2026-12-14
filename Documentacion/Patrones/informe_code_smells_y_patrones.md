# Informe de Prevención de Code Smells mediante Patrones de Diseño (Sistema de facturación para Turbine)

## 1. Marco Teórico: Deuda Técnica y Síntomas de Degradación del Diseño

En el desarrollo de sistemas de información orientados a objetos, la acumulación de **deuda técnica** representa el coste derivado de optar por soluciones poco modulares, generando un mantenimiento progresivamente más frágil y costoso  . Un **code smell** no es un error de sintaxis ni una falla de ejecución inmediata, sino un síntoma en la estructura interna del diseño que advierte sobre rigidez ante el cambio, alto acoplamiento o dificultad de lectura  :

* **Bloaters (Estructuras Sobredimensionadas):** Clases o métodos que crecen de forma desmedida (*Large Class*, *Long Method*, *Data Clumps*), asumiendo responsabilidades heterogéneas  .
* **Object-Orientation Abusers (Mal Uso de la Orientación a Objetos):** Soluciones que ignoran el polimorfismo y abusan de estructuras condicionales repetitivas sobre estados o tipos (*Switch Statements*)  .
* **Change Preventers (Impedidores del Cambio):** Defectos donde una modificación puntual obliga a alterar múltiples clases dispersas (*Shotgun Surgery*) o donde una clase cambia por motivos inconexos (*Divergent Change*)  .
* **Couplers (Acoplamiento Excesivo):** Dependencias rígidas entre el núcleo de negocio y servicios o proveedores externos  .
* **Dispensables (Elementos Prescindibles):** Código duplicado o lógica muerta que añade ruido innecesario  .

En el sistema de facturación y cobros **Turbine**, la aplicación deliberada de **6 patrones de diseño del catálogo Gang of Four (GoF)** —sin introducir sobreingeniería innecesaria— previene estos síntomas manteniendo la trazabilidad directa con los 36 casos de uso, el modelo relacional y el diagrama de componentes  .

---

## 2. Matriz de Mapeo: Code Smells Potenciales y Soluciones mediante Patrones

| Categoría de Smell | Code Smell Identificado | Clase / Componente Afectado | Patrón GoF Aplicado | Solución y Beneficio de Diseño |
| :--- | :--- | :--- | :--- | :--- |
| **OO Abuser / Bloater** | *Switch Statements* / *Large Class* | `Factura` (Bloque 4) | **State** (`IEstadoFactura`) | Sustituye condicionales `if/switch` sobre el estado de la factura por polimorfismo (`EstadoBorrador`, `EstadoEmitida`, `EstadoPagada`), delegando las reglas de edición, emisión y anulación. |
| **Change Preventer / Coupler** | *Shotgun Surgery* / Acoplamiento externo | `EnvioFactura`, `RecordatorioImpago`, `Notificacion` (Bloques 1, 4 y 5) | **Adapter** (`IMensajeria`) | Aísla los proveedores de envío externo (`EmailAdapter`, `WhatsAppAdapter`) tras una interfaz única (cumpliendo NFR6 y el Diagrama de Componentes)  . |
| **Change Preventer / Coupler** | *Shotgun Surgery* / Acoplamiento externo | `Cobro` y pasarelas (Bloque 5) | **Adapter** (`IPasarela`) | Desacopla el núcleo de cobros de `StripeAdapter` y `RevolutAdapter` (NFR6). Al ser opcional (`0..1`), permite registrar cobros manuales (CU-12) sin pasarela asociada  . |
| **Change Preventer** | *Shotgun Surgery* / *Divergent Change* | `Factura` y `RegistroAuditoria` (Bloques 2 y 4) | **Observer** (`IObservadorFactura`) | Desacopla los cambios de estado de la factura de la generación de trazas inmutables de auditoría mediante `alCambiarEstado(Factura f)`  . |
| **Bloater / Change Preventer** | *Data Clumps* / *Shotgun Surgery* | `ConfiguracionSistema` (Bloque 2) | **Singleton** (`ConfiguracionSistema`) | Centraliza los parámetros globales (impuestos, umbrales de aprobación, plazos) en una única instancia accesible sin pasar listas de parámetros entre clases. |
| **Change Preventer / Dispensable** | *Switch Statements* / *Duplicated Code* | `Suscripcion` y creación de facturas (Bloques 3 y 4) | **Factory Method** (`IFabricaFactura`) | Encapsula la instanciación y reglas iniciales según el tipo de factura (`FabricaFacturaPuntual`, `FabricaFacturaRecurrente`, `FabricaFacturaRectificativa`)  . |
| **Bloater / OO Abuser** | *Long Method* / *Switch Statements* | `AccionMasiva` (Bloque 6) | **Command** (`IComandoMasivo`) | Encapsula cada operación en bloque (`ReasignarClientesCommand`, `EnvioMasivoFacturasCommand`, `ExportarSeleccionCommand`) en un objeto ejecutable homogéneo  . |

---

## 3. Análisis Detallado de Prevención de Smells en Turbine

### A. Eliminación de Object-Orientation Abusers (`State` y `Factory Method`)
* **Sustitución de *Switch Statements* en `Factura` mediante `State` (`IEstadoFactura`):** Una factura en borrador se puede editar y eliminar libremente (CU-14, CU-16), mientras que una factura emitida queda bloqueada fiscalmente y solo admite rectificación o anulación (CU-21). Sin el patrón State, cada método de `Factura` (`modificarBorrador()`, `emitir()`, `anular()`) contendría bloques condicionales repetidos comprobando el estado. Delegando estas operaciones a `EstadoBorrador`, `EstadoEmitida` y `EstadoPagada`, cada estado encapsula sus propias restricciones  .
* **Encapsulación de la instanciación mediante `Factory Method` (`IFabricaFactura`):** Generar una factura puntual (CU-28), una recurrente mensual (CU-29) o una rectificativa vinculada a una original (CU-21) implica inicializar series, fechas y reglas distintas. `IFabricaFactura` y sus tres fábricas concretas evitan acoplar `Suscripcion` o los controladores a constructores complejos con lógica condicional  .

### B. Prevención de Change Preventers y Couplers (`Adapter`, `Observer` y `Singleton`)
* **Aislamiento de servicios externos mediante `Adapter` (`IMensajeria` e `IPasarela`):** Para satisfacer el requisito no funcional NFR6 y mantener la coherencia con el Diagrama de Componentes  , el núcleo de negocio no conoce las APIs de Stripe, Revolut, SMTP ni WhatsApp. Si cambia un proveedor o se añade uno nuevo, basta con implementar un nuevo adaptador sin tocar `Cobro`, `EnvioFactura` ni `RecordatorioImpago`  . Además, la asociación `Cobro "0..*" --> "0..1" IPasarela` permite que los cobros manuales con justificante (CU-12) coexistan de forma natural sin forzar una pasarela ficticia  .
* **Desacoplamiento de eventos mediante `Observer` (`IObservadorFactura`):** Cuando una factura cambia de estado (por ejemplo, al emitirse, pagarse o declararse incobrable), debe quedar constancia inmutable en `RegistroAuditoria` (CU-20). Al hacer que `RegistroAuditoria` implemente `IObservadorFactura` (`alCambiarEstado(Factura f)`), `Factura` notifica el cambio sin acoplarse directamente a la infraestructura de auditoría  .
* **Punto único de configuración mediante `Singleton` (`ConfiguracionSistema`):** Los umbrales de aprobación (`umbralAprobacionInferior`, `umbralAprobacionSuperior` en CU-27), el impuesto por defecto (CU-28) y la tabla de tarifas por tramos (CU-05) residen en `ConfiguracionSistema`, evitando duplicidad de datos (*Data Clumps*) e inconsistencias entre módulos.

### C. Prevención de Bloaters en Operaciones en Lote (`Command`)
* **Desacoplamiento de tareas masivas mediante `Command` (`IComandoMasivo`):** En CU-33, un usuario puede lanzar operaciones en lote heterogéneas como reasignar clientes, exportar selecciones o enviar facturas masivamente  . Encapsular cada operación en `ReasignarClientesCommand`, `EnvioMasivoFacturasCommand` y `ExportarSeleccionCommand` evita que `AccionMasiva` se convierta en una *Large Class* llena de condicionales. De forma coherente con el dominio, la interfaz `IComandoMasivo` define `ejecutar()` y `obtenerResultado()` sin incluir `undo()`, ya que acciones como el envío masivo de facturas por correo o WhatsApp al cliente son irreversibles una vez emitidas  .

---

## 4. Cumplimiento de Principios SOLID

1. **Principio de Responsabilidad Única (SRP):** Cada clase mantiene un único eje de cambio: `Factura` gestiona sus datos contables y totales, `IEstadoFactura` controla las transiciones de ciclo de vida, `IFabricaFactura` la creación y `RegistroAuditoria` la trazabilidad  .
2. **Principio Abierto/Cerrado (OCP):** Incorporar una nueva pasarela de cobro, un nuevo canal de mensajería o una nueva acción masiva requiere únicamente crear una clase que implemente `IPasarela`, `IMensajeria` o `IComandoMasivo`, sin modificar el código existente  .
3. **Principio de Inversión de Dependencias (DIP):** Las clases de dominio (`Suscripcion`, `Cobro`, `EnvioFactura`, `AccionMasiva`) dependen de abstracciones (`IFabricaFactura`, `IPasarela`, `IMensajeria`, `IComandoMasivo`) y no de implementaciones concretas  .
