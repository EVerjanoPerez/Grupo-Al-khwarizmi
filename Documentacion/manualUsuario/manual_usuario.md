# Manual de usuario · Aplicación de facturación y cobros de TurbineH

---

Este manual explica cómo usar la aplicación de facturación y cobros de TurbineH en el día a día: entrar, gestionar clientes, emitir facturas y presupuestos, aprobar operaciones, controlar los cobros, consultar informes y configurar el sistema.

Las capturas corresponden al diseño de la interfaz. Los clientes y los importes que aparecen en ellas son datos de ejemplo, y las cuentas de usuario llevan los nombres de los miembros del equipo.

En cada apartado encontrarás, además de los pasos, dos tipos de notas:

- **A tener en cuenta:** reglas del sistema que conviene conocer antes de hacer la operación.
- **Posibles mensajes:** los avisos y errores que puede mostrar la aplicación en ese punto y qué hacer en cada caso. En el apartado [10](#10-mensajes-de-error) tienes todos reunidos.

---

## Índice

1. [Antes de empezar](#1-antes-de-empezar)
2. [Acceso a la aplicación](#2-acceso-a-la-aplicación)
3. [Inicio: el trabajo del día](#3-inicio-el-trabajo-del-día)
4. [Clientes](#4-clientes)
5. [Facturas y presupuestos](#5-facturas-y-presupuestos)
6. [Aprobaciones](#6-aprobaciones)
7. [Cobros e incidencias](#7-cobros-e-incidencias)
8. [Informes](#8-informes)
9. [Configuración](#9-configuración)
10. [Mensajes de error](#10-mensajes-de-error)
11. [Preguntas frecuentes](#11-preguntas-frecuentes)

---

## 1. Antes de empezar

### 1.1 Perfiles

Lo que puedes ver y hacer depende de tu rol:

| Rol | Qué puede hacer |
|---|---|
| **Usuario** | Consulta y gestiona solo los clientes que tiene asignados (o que le han delegado) y sus facturas, presupuestos, cobros e incidencias. Puede activar, pausar y dar de baja suscripciones, crear facturas y presupuestos, solicitar descuentos y registrar pagos con justificante. |
| **Administrador** | Todo lo del usuario sobre **todos** los clientes. Además da de alta, importa y elimina clientes, asigna responsables, hace la revisión anual de rango, rectifica y anula facturas, aprueba solicitudes, consulta el cuadro de mando, prepara el paquete para la gestoría, configura alertas corporativas, gestiona los datos personales y cierra periodos. Si tiene el permiso de gestión de usuarios, también invita, desactiva usuarios y delega clientes. |
| **Superadministrador** | Todo lo del administrador. Además configura el sistema y la cuenta de cobros, crea otros superadministradores, aprueba por encima del umbral superior, reabre periodos y consulta la auditoría, los procesos automáticos y las copias de seguridad. |

Si una opción de este manual no aparece en tu pantalla, es porque tu rol no tiene permiso para usarla.

> **A tener en cuenta**
> - Los permisos se comprueban siempre en el servidor. Si abres un enlace directo (por ejemplo, uno que te ha pasado un compañero) a un cliente o una factura que no tienes asignados, la aplicación lo rechazará aunque tengas el enlace.
> - Tener un cliente en *Favoritos* o *Recientes* no da permiso para verlo: si te lo reasignan a otra persona, dejarás de verlo.
> - Si un compañero se ausenta y te delegan sus clientes, los verás y gestionarás como tuyos solo durante las fechas de la delegación.

### 1.2 Partes de la pantalla

Todas las pantallas comparten la misma estructura:

- **Barra superior:** a la izquierda, las siete secciones de la aplicación (Inicio, Clientes, Facturas y presupuestos, Aprobaciones, Cobros e incidencias, Informes y Configuración); la sección en la que estás aparece subrayada en azul y el número azul junto a *Aprobaciones* indica cuántas solicitudes esperan tu decisión. A la derecha, el **buscador** (clientes, NIF o número de factura), la **campana** de notificaciones (el número rojo indica las que no has leído), tu **avatar** con tus iniciales (lleva a *Mi cuenta*) y el botón para **cerrar sesión**.
- **Cabecera de la página:** el título, una línea de contexto y, a la derecha, los botones de las acciones principales. El botón azul es siempre la acción principal; el botón rojo indica una acción que no se puede deshacer fácilmente (por ejemplo, *Confirmar baja*).
- **Contenido:** ocupa todo el ancho de la pantalla y se organiza en columnas. Cada bloque empieza con su título sobre una línea fina, como en un libro de registro.

> **A tener en cuenta**
> - La aplicación funciona en el navegador de un ordenador, una tablet o un móvil, y se puede usar con teclado, ratón o pantalla táctil.
> - Los paneles de **Comprobaciones** que aparecen en muchos formularios te avisan antes de guardar: una marca verde indica que todo está bien, un triángulo amarillo es un **aviso** (puedes seguir, pero revísalo) y una cruz roja es un **dato que falta o es incorrecto** (no podrás continuar hasta corregirlo).

### 1.3 Estados que verás

Cada estado aparece como un texto con una barra de color a su izquierda: **verde** cuando todo está en orden (pagada, activa, aprobada…), **ámbar** cuando falta algo por hacer (pendiente, pausada…), **rojo** cuando hay un problema (vencida, rechazada…), **azul** cuando está en curso (emitida, en disputa…) y **gris** cuando no requiere atención (borrador, anulada…).

**Facturas**

| Etiqueta | Significado |
|---|---|
| Borrador | Factura todavía no emitida. Se puede editar o eliminar y aún no tiene número. |
| Pendiente de aprobación | La factura necesita la aprobación de un administrador antes de poder emitirse. |
| Pendiente | La factura está emitida y enviada, y aún no ha vencido. |
| Vencida | Ha pasado la fecha de vencimiento sin pago. Sigue recibiendo recordatorios. |
| Pagada | El cobro está registrado (detectado automáticamente o validado con justificante). |
| En disputa | El cliente discute la factura; no se le envían recordatorios, pero sigue contando como no cobrada. |
| Rectificada | Se ha emitido una factura rectificativa que la corrige. La original conserva su número. |
| Anulada | Se ha anulado porque legalmente procedía. Conserva su número y no recibe recordatorios. |
| Incobrable | Se ha declarado como deuda que no se cobrará (con aprobación). Es distinto de *Pagada*. |

**Suscripciones**

| Etiqueta | Significado |
|---|---|
| Programada | Tiene una fecha de inicio futura. Hasta entonces no se emiten facturas ni recordatorios. |
| Activa | Se factura cada mes el día 1. |
| Pausada | No se emiten mensualidades hasta que se reactive. Las facturas anteriores siguen su curso. |
| Cancelada | El cliente se ha dado de baja. No se emiten más mensualidades, pero la deuda anterior se sigue cobrando. |

**Otros elementos**

| Elemento | Estados |
|---|---|
| Presupuestos | *Pendiente* (creado, sin enviar), *Enviado*, *Aceptado* y *Rechazado*. |
| Solicitudes de aprobación | *Pendiente*, *Aprobada* y *Rechazada*. |
| Incidencias | *Abierta* (o *En disputa*, si ha pausado los recordatorios de una factura) y *Cerrada*. |
| Periodos | *Abierto* y *Cerrado*. |
| Usuarios | *Activo*, *Invitado* (aún no ha creado su contraseña) y *Desactivado*. |

---

## 2. Acceso a la aplicación

### 2.1 Iniciar sesión

1. Escribe tu **correo corporativo** y tu **contraseña**.
2. Pulsa **Entrar**.
3. Mientras se prepara tu trabajo verás una pantalla de carga. En unos segundos llegarás al **Inicio**.

![Inicio de sesión](capturas/1-1_login.png)

![Pantalla de carga](capturas/1-2_cargando.png)

> **A tener en cuenta**
> - Solo pueden entrar empleados con un correo del dominio de la empresa y una cuenta activa. No existe el autorregistro: las cuentas las crea un administrador mediante una invitación (ver [2.4](#24-primer-acceso-aceptar-la-invitación)).
> - Tras **5 intentos fallidos** la cuenta se bloquea temporalmente. Espera unos minutos o usa *¿Has olvidado tu contraseña?*.
> - Si dejas la aplicación sin usar durante un tiempo, la sesión se cierra sola y tendrás que volver a entrar. Las facturas y presupuestos en los que trabajas se van guardando como borrador.

**Posibles mensajes**

| Mensaje | Por qué aparece | Qué hacer |
|---|---|---|
| El correo no pertenece al dominio de la empresa | Has usado un correo personal o de otro dominio. | Entra con tu correo corporativo. |
| Correo o contraseña incorrectos | Las credenciales no coinciden. | Revisa mayúsculas y el teclado; si no la recuerdas, recupérala. |
| Cuenta bloqueada temporalmente | Has fallado 5 veces seguidas. | Espera y vuelve a intentarlo, o recupera la contraseña. |
| Cuenta desactivada | Un administrador ha desactivado tu cuenta. | Habla con un administrador. |
| Tu sesión ha caducado | Ha pasado tiempo sin actividad. | Vuelve a iniciar sesión. |

### 2.2 Recuperar la contraseña

1. En la pantalla de acceso pulsa **¿Has olvidado tu contraseña?**
2. Escribe tu correo corporativo y pulsa **Enviar enlace**.
3. Abre el email que recibirás, elige una contraseña nueva (mínimo 12 caracteres, con una mayúscula y un número) y pulsa **Guardar y entrar**.

![Recuperar contraseña](capturas/1-4_recuperar_contrasena.png)

> **A tener en cuenta**
> - Si el correo no pertenece a una cuenta activa, **no se enviará nada**, pero la pantalla no te lo dirá (así nadie puede averiguar qué correos tienen cuenta). Si no recibes el email, revisa la carpeta de correo no deseado y comprueba que has escrito bien tu correo.
> - El enlace **caduca** pasado un tiempo y solo sirve una vez. Si ha caducado, vuelve a pedir otro.

**Posibles mensajes**

| Mensaje | Por qué aparece | Qué hacer |
|---|---|---|
| El enlace ha caducado o ya se ha usado | Ha pasado demasiado tiempo o ya cambiaste la contraseña con él. | Pide un enlace nuevo desde *¿Has olvidado tu contraseña?*. |
| La contraseña no cumple los requisitos | Tiene menos de 12 caracteres o le falta una mayúscula o un número. | Elige otra que cumpla los requisitos. |

### 2.3 Cerrar sesión

Pulsa el icono de salida en la esquina superior derecha. También puedes hacerlo desde *Mi cuenta*.

> **A tener en cuenta:** cierra siempre la sesión si usas un ordenador compartido. Si un administrador desactiva tu cuenta, todas tus sesiones abiertas se cierran al momento.

### 2.4 Primer acceso: aceptar la invitación

1. Cuando un administrador te da de alta recibirás un **email de invitación**.
2. Abre el enlace, elige tu contraseña (mismos requisitos que en [2.2](#22-recuperar-la-contraseña)) y entra.

> **A tener en cuenta:** hasta que aceptes la invitación tu cuenta aparece como *Invitado*. Si no te llega el email, pide al administrador que te reenvíe la invitación.

---

## 3. Inicio: el trabajo del día

Es la primera pantalla tras entrar. Arriba tienes la fecha de hoy, un resumen tuyo (rol, clientes asignados y delegaciones) y tres cifras del mes. Debajo:

- **Trabajo del día:** lo que requiere tu atención (facturas que vencen, cobros por conciliar, envíos fallidos, aprobaciones, disputas que toca revisar, revisiones de rango, pausas que terminan y, si eres administrador, clientes sin responsable). Cada tarea tiene un botón que te lleva directamente a resolverla.
- **Notificaciones:** los últimos avisos. Pulsa uno para ir al elemento al que se refiere.

![Inicio](capturas/1-3_inicio.png)

> **A tener en cuenta**
> - Como usuario solo ves las tareas y avisos de tus clientes asignados o delegados. El administrador ve además la **bandeja global**, con lo que no tiene responsable (por ejemplo, clientes sin asignar).
> - Una tarea desaparece de *Trabajo del día* cuando se resuelve (por ejemplo, cuando concilias el cobro o corriges el contacto y reenvías la factura), no por abrirla.

### 3.1 Notificaciones

Pulsa la **campana** o **Ver todas** para abrir la lista completa. Puedes filtrar por *Todas*, *Sin leer* o *Menciones*, elegir qué tipos se muestran y marcarlas todas como leídas.

![Notificaciones](capturas/1-6_notificaciones.png)

> **A tener en cuenta**
> - Cada notificación tiene una **prioridad** (baja, media o alta).
> - **Leída** y **atendida** son cosas distintas: *leída* solo indica que la has visto; márcala como *atendida* cuando hayas resuelto lo que pedía.
> - Recibirás aviso, entre otros, de: pagos confirmados, facturas vencidas, envíos rebotados, disputas, revisiones anuales, aprobaciones resueltas, menciones y clientes nuevos asignados.

### 3.2 Mi cuenta y canales de aviso

Pulsa tu avatar (tus iniciales) en la barra superior. Aquí puedes cambiar tu nombre, idioma y contraseña, y en **Canales de aviso** elegir cómo recibes cada tipo de aviso (en la aplicación, por email o por WhatsApp). Pulsa **Guardar** para aplicar los cambios.

![Mi cuenta y avisos](capturas/1-7_mi_cuenta_y_avisos.png)

> **A tener en cuenta**
> - Algunos avisos son obligatorios por configuración de la empresa y no se pueden desactivar; aparecerán bloqueados.
> - Estos ajustes solo afectan a los avisos que **tú** recibes. No sirven para dejar de enviar recordatorios a tus clientes: para eso hay que poner la factura en disputa (ver [7.4](#74-abrir-una-incidencia-o-poner-una-factura-en-disputa)).

### 3.3 Buscar

Escribe en el buscador de la barra superior un nombre, una razón social, un NIF, una persona de contacto, un email o un número de factura. Los resultados aparecen separados en clientes y en facturas y presupuestos; pulsa cualquiera para abrirlo.

![Resultados de búsqueda](capturas/1-8_resultados_de_busqueda.png)

> **A tener en cuenta:** los resultados solo incluyen lo que tienes permiso para ver. Si buscas un cliente que existe pero no aparece, probablemente no lo tienes asignado (ver [Preguntas frecuentes](#11-preguntas-frecuentes)).

**Posibles mensajes:** *No hay resultados*: revisa la ortografía o busca por otro dato (el NIF o el número de factura son los más precisos).

---

## 4. Clientes

### 4.1 Consultar la lista de clientes

En la barra superior pulsa **Clientes**. Verás cada cliente con su NIF, su responsable, el estado de su suscripción y lo que tiene pendiente de pago.

- Usa el **buscador** para encontrar un cliente por nombre, NIF o email.
- Pulsa **Filtros** para filtrar por ubicación, responsable, sector, estado o etiquetas.
- Usa **Todos / Favoritos / Recientes** para acceder rápido a los clientes que más usas.
- Pulsa una fila para abrir la **ficha** del cliente.

![Lista de clientes](capturas/2-1_clientes.png)

> **A tener en cuenta**
> - Los clientes eliminados no aparecen en la lista ordinaria, aunque su histórico se conserva.
> - Las etiquetas son manuales y las define la empresa (por ejemplo, *multisede*, *estacional* o *piloto Brain OS*). Situaciones como "impagado" no son etiquetas: salen del estado de sus facturas.

### 4.2 La ficha del cliente

La ficha reúne todo lo del cliente en cuatro pestañas:

- **Resumen:** suscripción, lo pendiente de pago, últimas facturas, contacto de facturación y notas internas.
- **Facturas:** todas sus facturas y presupuestos.
- **Contactos:** las personas de contacto, su función (contratación, facturación, cobros), su idioma y los canales que han aceptado.
- **Actividad:** la línea temporal de todo lo ocurrido (alta, cambios de responsable y tarifa, facturas, pagos, incidencias, pausas, baja…), los comentarios internos y los documentos adjuntos.

Pulsa la **estrella** junto al nombre para marcarlo como favorito.

![Ficha del cliente](capturas/2-2_ficha_resumen.png)

En la pestaña **Actividad** puedes dejar comentarios internos (el cliente nunca los ve). Escribe **@** seguido de un nombre para avisar a un compañero y marca **Restringido** si solo deben verlo los administradores. Con **Adjuntar documento** añades contratos, justificantes, etc.

![Actividad del cliente](capturas/2-9_ficha_actividad.png)

> **A tener en cuenta**
> - Los comentarios y adjuntos **nunca se envían al cliente** y quedan guardados con su autor y su fecha.
> - Al adjuntar, indica el **tipo** de documento (pedido, presupuesto aceptado, justificante, documento firmado, documento de gestoría) y una descripción.
> - Solo se admiten **PDF, CSV, PNG, JPG y ZIP**, con un tamaño máximo. Quien no pueda ver el cliente tampoco podrá abrir sus adjuntos.
> - El saldo pendiente que muestra la ficha ya tiene en cuenta las rectificativas.

**Posibles mensajes**

| Mensaje | Por qué aparece | Qué hacer |
|---|---|---|
| Formato de archivo no permitido | El archivo no es PDF, CSV, PNG, JPG ni ZIP. | Conviértelo (por ejemplo, a PDF) o comprímelo en ZIP. |
| El archivo supera el tamaño máximo | El archivo es demasiado grande. | Redúcelo o divídelo en varios. |

### 4.3 Dar de alta un cliente *(administrador)*

1. En *Clientes* pulsa **Alta de cliente**.
2. Rellena los **datos fiscales** (razón social, NIF, dirección, ciudad, país, sector y rango de facturación).
3. Rellena el **contacto de facturación** (nombre, email, teléfono, idioma y si acepta recibir facturas por email o WhatsApp).
4. Elige el **responsable** y, si quieres, añade etiquetas.
5. Revisa el panel **Comprobaciones**: te avisa si el NIF no es válido, si ya existe otro cliente con ese NIF o si falta algún dato.
6. Pulsa **Guardar cliente**. El responsable recibirá un aviso. El siguiente paso es activar su facturación recurrente ([4.4](#44-activar-la-facturación-recurrente)).

![Alta de cliente](capturas/2-3_alta_de_cliente.png)

> **A tener en cuenta**
> - Los **datos fiscales son obligatorios para poder facturar**. Puedes guardar un cliente con datos incompletos, pero no podrás activar su suscripción ni emitirle facturas hasta completarlos.
> - El formato del NIF se valida según el país elegido; no todos los países usan el formato español ni tienen provincia.
> - Para recibir facturas por **WhatsApp**, el contacto debe haberlo aceptado y tener un teléfono válido. El email es siempre el canal principal.
> - **Cliente que vuelve:** si el NIF corresponde a un cliente que se dio de baja, la aplicación te ofrecerá **reactivar su ficha** en lugar de crear otra. Hazlo así para conservar su histórico.

**Posibles mensajes**

| Mensaje | Por qué aparece | Qué hacer |
|---|---|---|
| El NIF no tiene un formato válido | El NIF no cumple el formato del país. | Revisa el NIF y el país seleccionado. |
| Ya existe un cliente con este NIF | Hay otro cliente con el mismo NIF. | Abre el existente para comprobar si es el mismo. Si de verdad es otro cliente (por ejemplo, otra sede), puedes continuar indicando el motivo. |
| Este cliente estaba dado de baja | El NIF pertenece a un cliente antiguo. | Pulsa **Reactivar** para recuperar su ficha. |
| Falta el email de facturación | El contacto no tiene email. | Añádelo: sin él no se le podrán enviar las facturas. |
| El email no es válido | El email está mal escrito. | Corrígelo. |

### 4.4 Activar la facturación recurrente

Tras el alta (o desde la ficha de un cliente sin suscripción):

1. Indica la **fecha de inicio**, el **plan** y el **vencimiento pactado**. La cuota se calcula sola según el rango del cliente.
2. Revisa el **Resumen** y el **Calendario de facturas**. Si el alta es a mitad de mes, la primera factura se prorratea por los días que quedan.
3. Pulsa **Activar**. La primera factura se emite y se envía al cliente; desde el día 1 siguiente se aplica la cuota normal.

> Marcar *No prorratear el primer mes* o pactar un vencimiento poco habitual necesita aprobación.

![Activar facturación recurrente](capturas/2-14_activar_facturacion_recurrente.png)

> **A tener en cuenta**
> - **Cálculo del prorrateo:** se cobra la parte proporcional de la cuota según los días naturales reales que quedan del mes, contando el día del alta (por ejemplo, del 15 al 31 de diciembre son 17 días). Si el alta es el día 1, no hay prorrateo: se emite la mensualidad completa.
> - **Fecha de inicio futura:** la suscripción queda *Programada* y no se emite nada hasta esa fecha; ese día se activa sola.
> - Si pides *No prorratear* o un vencimiento especial, la suscripción no se activa con esas condiciones hasta que se aprueben. Tendrás que indicar el motivo.
> - No existe permanencia: el servicio es mes a mes.
> - Si cambias de idea antes de pulsar **Activar**, pulsa **Cancelar**: no se guarda nada.

**Posibles mensajes**

| Mensaje | Por qué aparece | Qué hacer |
|---|---|---|
| Faltan datos fiscales (se indica cuáles) | El cliente no tiene completos los datos para facturar. | Pulsa el botón para completar los datos del cliente y vuelve a activar. |
| El cliente no tiene un contacto de facturación válido | Falta el email del contacto o es incorrecto. | Corrige el contacto en la pestaña *Contactos*. |
| Pendiente de aprobación | Has marcado *No prorratear* o un vencimiento especial. | Espera a la decisión; recibirás un aviso. |

### 4.5 Importar clientes desde un CSV *(administrador)*

1. En *Clientes* pulsa **Importar CSV** y elige el fichero.
2. La aplicación propone un **campo para cada columna**: revísalo y corrígelo si hace falta.
3. Comprueba la **Revisión**: cuántas filas se importarán y cuáles no (con el motivo: falta el NIF, email no válido, NIF duplicado…).
4. Pulsa **Importar**. Las filas con errores no se importan.

![Importar clientes](capturas/2-4_importar_clientes.png)

> **A tener en cuenta**
> - **No se importa nada hasta que pulsas *Importar*.** Si cancelas antes, no cambia nada.
> - Guarda el fichero en **UTF-8** para que las tildes y la ñ se lean bien.
> - Las filas con errores no bloquean al resto: se importan las válidas y al final ves un **resumen** con las importadas, las erróneas y las duplicadas, con el motivo de cada una. Corrige las erróneas en el fichero y vuelve a importarlas.
> - Cada importación queda registrada.

**Posibles mensajes**

| Mensaje | Por qué aparece | Qué hacer |
|---|---|---|
| El fichero no tiene un formato válido | No es un CSV o está dañado. | Exporta de nuevo el fichero como CSV. |
| Ninguna fila se puede importar | Todas las filas tienen errores. | El botón *Importar* queda desactivado: revisa el mapeo de columnas y los datos. |
| NIF duplicado | El NIF ya existe en la aplicación o se repite en el fichero. | Revisa si es el mismo cliente; esa fila no se importará. |

### 4.6 Editar los datos de un cliente

En la ficha pulsa **Editar**, cambia los datos y pulsa **Guardar cambios**. Todos los cambios quedan registrados. El rango de facturación no se cambia aquí, sino con la *revisión anual de rango* ([4.11](#411-revisión-anual-del-rango-administrador)).

Desde la pestaña **Contactos** puedes añadir personas de contacto, cambiar sus datos, su idioma y sus canales, o marcarlas como **inactivas** (se conserva el histórico de lo que se les envió).

> **A tener en cuenta**
> - Los cambios en los datos fiscales quedan en la auditoría con el valor anterior y el nuevo.
> - Los cambios no modifican las facturas ya emitidas: solo se aplican a las siguientes.
> - Si cambias el idioma del contacto de facturación, las próximas facturas y recordatorios se enviarán en ese idioma.

**Posibles mensajes**

| Mensaje | Por qué aparece | Qué hacer |
|---|---|---|
| Hay datos no válidos (se indican cuáles) | Algún campo es incorrecto. | Corrige los campos marcados. |
| Es el único contacto de facturación del cliente | Intentas eliminar o desactivar el único contacto que recibe las facturas. | Añade antes otro contacto de facturación. |

### 4.7 Pausar una suscripción

1. En la ficha, dentro de *Suscripción*, pulsa **Pausar**.
2. Indica desde cuándo, cuándo se reactivará (si se sabe) y el motivo.
3. Pulsa **Pausar suscripción**.

Durante la pausa no se emiten mensualidades, pero las facturas anteriores siguen su curso. El día previsto recibirás un aviso para reactivarla.

![Pausar suscripción](capturas/2-11_pausar_suscripcion.png)

> **A tener en cuenta**
> - La reactivación **no es automática**: cuando recibas el aviso, entra en la ficha y pulsa **Reactivar**. También puedes reactivarla antes de tiempo.
> - Si al terminar la pausa el cliente no quiere volver, tramita su baja ([4.9](#49-dar-de-baja-a-un-cliente)).
> - Si se reactiva a mitad de mes, la factura de ese mes se prorratea.

**Posibles mensajes:** *Las fechas no son válidas*: la fecha de reactivación debe ser posterior a la de inicio de la pausa.

### 4.8 Solicitar un descuento o una condición especial

1. En la ficha pulsa **Solicitar descuento**.
2. Elige el tipo (*descuento temporal*, *mes gratis* o *precio pactado*), el valor, la fecha de fin y el motivo.
3. Comprueba el **Resultado** y pulsa **Enviar a aprobación**.

Cuando se apruebe, se aplicará en la facturación mensual hasta la fecha de fin y luego dejará de aplicarse solo.

![Solicitar descuento](capturas/2-12_solicitar_descuento.png)

> **A tener en cuenta**
> - Solo se puede pedir para clientes con suscripción.
> - **Ningún descuento se aplica sin aprobación.** Mientras esté pendiente, las facturas se emiten con la cuota normal.
> - La **fecha de fin es obligatoria**: no existen descuentos indefinidos.
> - Si la rechazan, recibirás un aviso con el comentario del aprobador.

**Posibles mensajes:** *Falta la fecha de fin* o *El valor no es válido* (por ejemplo, un descuento mayor del 100 %): corrige el dato y vuelve a enviar.

### 4.9 Dar de baja a un cliente

1. En la ficha pulsa **Dar de baja**.
2. Indica la fecha efectiva, el motivo y un comentario.
3. Revisa la **deuda pendiente** y pulsa **Confirmar baja**.

> La baja **no anula la deuda**: las facturas pendientes seguirán su flujo de cobro.

![Dar de baja](capturas/2-13_dar_de_baja.png)

> **A tener en cuenta**
> - Hasta la fecha efectiva el cliente sigue activo y figura como *baja solicitada*. Desde esa fecha la suscripción queda *Cancelada* y no se emiten más mensualidades.
> - La deuda no impide la baja, y la baja no borra la deuda: las facturas pendientes siguen recibiendo recordatorios hasta que se paguen.
> - El cliente sigue en el histórico. Si vuelve, se reactiva su ficha (ver [4.3](#43-dar-de-alta-un-cliente-administrador)).
> - Dar de baja no es lo mismo que **eliminar** el cliente ([4.12](#412-eliminar-un-cliente-administrador)).

### 4.10 Acciones sobre varios clientes y cambio de responsable *(administrador)*

1. En *Clientes* pulsa **Seleccionar** y marca los clientes.
2. En la barra inferior elige la acción: **Reasignar**, **Exportar** o **Informes**.
3. Para reasignar, elige el nuevo responsable y revisa las tareas que se le traspasarán. Pulsa **Asignar**.

![Acciones masivas](capturas/2-6_clientes_acciones_masivas.png)

![Asignar responsable](capturas/2-15_asignar_responsable.png)

> **A tener en cuenta**
> - Antes de ejecutar, la aplicación te dice **cuántos clientes se verán afectados**. Las acciones sensibles piden una confirmación adicional.
> - Si la acción falla en algún cliente, sigue con el resto y al final te muestra un **resultado** con los éxitos y los errores.
> - El nuevo responsable **hereda las tareas pendientes** y recibe un aviso. El histórico sigue mostrando quién hizo cada acción antes del cambio.
> - Si dejas un cliente **sin responsable**, aparecerá en la bandeja global de los administradores hasta que se le asigne uno.
> - No existe una acción masiva para marcar facturas como pagadas: cada pago se registra con su justificante.
> - El sector no se cambia en bloque: se cambia en cada cliente, editando sus datos (ver [4.6](#46-editar-los-datos-de-un-cliente)).

### 4.11 Revisión anual del rango *(administrador)*

Cada año (o en la fecha configurada) la aplicación propone los clientes cuya facturación anual hay que revisar. Aparecen en *Trabajo del día* como **Revisión anual de rango**.

1. Pulsa **Revisar** en la tarea (o abre la lista de clientes pendientes de revisión).
2. Elige el cliente: verás su rango actual y su facturación anual registrada.
3. Introduce la **facturación anual nueva**, su **fuente** y su **fecha**. La aplicación calcula el rango que le corresponde.
4. Indica la **fecha de efecto** y confirma. El cambio queda **pendiente de aprobación**.

> **A tener en cuenta**
> - El nuevo rango se aplica desde la fecha de efecto. **Las facturas anteriores no se modifican** ni se generan facturas retroactivas.
> - Si el rango no cambia, la revisión queda registrada como hecha.
> - Si no tienes todavía el dato de facturación, la revisión queda pendiente.
> - Si después descubres que el dato era incorrecto, puedes corregirlo indicando el motivo; el valor anterior se conserva en el historial y cualquier regularización necesita aprobación.

### 4.12 Eliminar un cliente *(administrador)*

En la ficha, abre el menú de acciones y elige **Eliminar cliente**. Indica el motivo y confirma.

> **A tener en cuenta**
> - La eliminación es **lógica**: el cliente deja de aparecer en los listados, pero se conservan sus datos y sus facturas durante el tiempo que exige la ley.
> - **No se puede eliminar un cliente con suscripción activa.** Tramita antes su baja.
> - Si lo que pide un contacto es que se borren sus datos personales, usa *Datos personales* ([9.4](#94-otros-ajustes-del-sistema)).

---

## 5. Facturas y presupuestos

### 5.1 Consultar facturas

En la barra superior pulsa **Facturas y presupuestos**. Verás las facturas con su cliente, vencimiento, tipo, importe y estado.

- Usa el **buscador** y **Filtros** (fechas, estado, tipo, responsable, país, moneda).
- Pulsa **Exportar** para descargar el listado filtrado en CSV o PDF.
- Pulsa una fila para ver el **detalle** de la factura.

![Lista de facturas](capturas/3-1_facturas.png)

> **A tener en cuenta**
> - Como usuario solo ves las facturas de tus clientes. La exportación incluye solo lo que puedes ver y queda registrada.
> - Cada factura se emite y se conserva en su **moneda**. Los totales en moneda base solo aparecen en los informes.

### 5.2 Crear una factura

1. Pulsa **Nueva factura** (aquí o desde la ficha del cliente).
2. Elige el **cliente**, la fecha y el vencimiento. Si lo necesitas, cambia la serie o el centro de coste.
3. Añade las **líneas**: concepto, cantidad, precio e IVA. Puedes usar **Añadir desde el catálogo**. Los totales se calculan solos.
4. Pulsa **Vista previa** para ver el PDF tal y como lo recibirá el cliente.
5. Pulsa **Emitir**, o **Solicitar aprobación** si la aplicación te avisa de que la factura la necesita (importe alto, importe manual o descuento por encima del umbral).

La factura se guarda como **borrador** mientras trabajas. Al emitirla recibe su número de serie, se genera el PDF y se envía al cliente por email (o por WhatsApp si lo ha aceptado).

![Nueva factura](capturas/3-2_nueva_factura.png)

![Vista previa del PDF](capturas/3-4_vista_previa_del_pdf.png)

> **A tener en cuenta**
> - Los **borradores no tienen número**: el número se asigna al emitir y es correlativo dentro de su serie.
> - El panel **Envío** te dice a qué email (o WhatsApp) y en qué idioma se enviará. Compruébalo antes de emitir.
> - Los precios del catálogo son orientativos: puedes cambiarlos en la factura sin que cambie el catálogo.
> - Los tipos de IVA son los dados de alta en la configuración. Si necesitas otro, pídeselo a un superadministrador.
> - Pulsa **Emitir** una sola vez: aunque hagas doble clic no se creará una factura duplicada.
> - Una vez emitida, la factura **no se puede modificar**; solo se corrige con una rectificativa ([5.5](#55-rectificar-una-factura-emitida-administrador)). Revisa bien la vista previa.

**Posibles mensajes**

| Mensaje | Por qué aparece | Qué hacer |
|---|---|---|
| No se puede emitir la factura: faltan datos fiscales | Al cliente le falta un dato imprescindible (por ejemplo, dirección fiscal o código postal). | Pulsa **Completar datos del cliente** (ver el ejemplo de [10](#10-mensajes-de-error)). |
| Las facturas de más de X € necesitan aprobación | El total supera el umbral configurado. | Pulsa **Solicitar aprobación**. Cuando se apruebe, podrás emitirla. |
| El importe es muy distinto del habitual de este cliente | El total se sale mucho de lo que suele facturar el cliente. | Revisa las líneas; si es correcto, confirma. |
| No se ha podido enviar la factura | El email rebotó o el contacto no es válido. | La factura **sí está emitida**, pero no consta como notificada y se abre una incidencia de entrega. Corrige el contacto (o usa otro contacto de facturación) y pulsa **Reenviar al cliente**: se envía la misma factura, sin crear otra ni consumir otro número. |
| El periodo está cerrado | La fecha de la factura cae en un mes o trimestre cerrado. | Usa una fecha del periodo abierto o pide a un superadministrador que lo reabra. |

### 5.3 Editar o eliminar un borrador

Abre la factura en estado **Borrador**, cambia lo que necesites y vuelve a pulsar **Vista previa**. Para descartarla, pulsa **Cancelar** y confirma que quieres **eliminar el borrador**.

> **A tener en cuenta**
> - Solo se pueden eliminar facturas que **nunca se han emitido**. El borrado queda registrado.
> - Si al editar introduces un importe manual por encima del umbral, la factura pasará a necesitar aprobación.
> - Una factura **emitida nunca se borra**: se rectifica o se anula ([5.5](#55-rectificar-una-factura-emitida-administrador)).

### 5.4 Ver el detalle de una factura

En el detalle tienes las líneas y los totales, el **historial de envíos y pagos**, los datos del cliente con su deuda total, los **comentarios** internos y las acciones disponibles:

- **Descargar PDF:** descarga el mismo documento que recibió el cliente.
- **Registrar pago:** ver [7.3](#73-registrar-un-pago-a-mano).
- **Reenviar al cliente**, **Poner en disputa**, **Rectificar** y **Anular o declarar incobrable**.

![Detalle de factura](capturas/3-3_detalle_de_factura.png)

> **A tener en cuenta**
> - El PDF descargado es **siempre el original emitido**: aunque luego cambie el logo o la plantilla, la factura histórica no cambia.
> - El historial muestra cada envío y recordatorio con su canal y su estado (*en cola*, *enviado*, *entregado*, *fallido* o *reintentado*). *Entregado* solo aparece si el proveedor lo confirma; la aplicación no sabe si el cliente lo ha leído.
> - **Reenviar al cliente** envía la misma factura: no crea otra ni otro número.

**Posibles mensajes:** *El PDF no está disponible*: el error queda registrado automáticamente. Inténtalo más tarde y, si sigue, comunícalo a soporte con el código de error.

### 5.5 Rectificar una factura emitida *(administrador)*

Una factura emitida no se modifica: se corrige con una **rectificativa**.

1. En el detalle de la factura pulsa **Rectificar**. Se crea un borrador vinculado a la original con sus mismas líneas.
2. Indica los cambios y el motivo. La aplicación calcula la diferencia y muestra la vista previa.
3. Pulsa **Enviar a aprobación**. Cuando se apruebe se emitirá la rectificativa con su propia serie y la original conservará su número.

![Rectificar factura](capturas/3-7_rectificar_factura.png)

Con **Anular o declarar incobrable** puedes anular una factura cuando legalmente procede o declarar una deuda incobrable (esto último necesita aprobación). En ambos casos se detienen sus recordatorios.

> **A tener en cuenta**
> - Si el importe de la rectificativa no supera el umbral de aprobación, se emite directamente al confirmar, sin pasar por *Aprobaciones*.
> - Si la aprobación se rechaza, la rectificativa no se emite y recibes un aviso con el comentario.
> - El saldo del cliente tiene en cuenta la original y la rectificativa.
> - Si eres **usuario** y detectas un error en una factura emitida, no puedes rectificarla: avisa a un administrador (por ejemplo, con un comentario mencionándolo en la factura).
> - *Incobrable* no es *Pagada*: la factura sigue constando como no cobrada en los informes.

**Posibles mensajes:** *No procede anular esta factura*: la anulación no es legalmente posible en este caso; haz una rectificativa.

### 5.6 Presupuestos

1. En *Facturas y presupuestos* cambia a la pestaña **Presupuestos** para ver los que has enviado y su estado.
2. Pulsa **Nuevo presupuesto**, elige el cliente y la validez, añade las líneas y pulsa **Enviar al cliente**.
3. Cuando el cliente responda, abre el presupuesto, **sube la evidencia** (email, documento firmado) y márcalo como **aceptado** o **rechazado**.
4. Si lo acepta, pulsa **Convertir en factura**: se crea un borrador con las mismas líneas.

![Presupuestos](capturas/3-5_presupuestos.png)

![Nuevo presupuesto](capturas/3-6_nuevo_presupuesto.png)

![Detalle de presupuesto](capturas/3-11_detalle_de_presupuesto.png)

> **A tener en cuenta**
> - Sin evidencia adjunta **no se puede** marcar un presupuesto como aceptado ni como rechazado.
> - La factura que se crea es un **borrador**: revisa la vista previa y emítela como cualquier otra ([5.2](#52-crear-una-factura)). Si supera el umbral, necesitará aprobación.
> - Presupuesto y factura son documentos distintos y cada uno conserva su identidad; el presupuesto no consume número de factura.

**Posibles mensajes:** *Adjunta la evidencia para cambiar el estado*: sube el email o el documento del cliente antes de marcarlo.

---

## 6. Aprobaciones

*(Resolver solicitudes: administrador y superadministrador. Los usuarios solo consultan las suyas.)*

Las operaciones sensibles no se aplican hasta que alguien las aprueba: descuentos y condiciones especiales (incluido no prorratear el primer mes), cambios de rango, facturas de importe alto, importes manuales, vencimientos especiales, rectificativas y deudas incobrables.

1. En la barra superior pulsa **Aprobaciones**. A la izquierda tienes la **lista de solicitudes** pendientes (desplázate para ver todas).
2. Pulsa una solicitud para ver su detalle: quién la pide, el valor, el motivo y el impacto.
3. Escribe un **comentario** (obligatorio si la rechazas) y pulsa **Aprobar** o **Rechazar**. El solicitante recibirá un aviso.
4. Si no puedes resolverla, pulsa **Pasar a un suplente**.

![Aprobaciones](capturas/4-1_aprobaciones_pendientes.png)

> No puedes aprobar tus propias solicitudes. Las que superan el umbral superior (marcadas con un candado) solo las puede aprobar un superadministrador.

En la pestaña **Resueltas** consultas las decisiones de los últimos 30 días.

> **A tener en cuenta**
> - Revisa el **Impacto estimado** antes de decidir: indica cuánto cambia la facturación y en cuántas facturas.
> - Las facturas mensuales que salen de una suscripción ya aprobada **no necesitan aprobación**.
> - Al aprobar, la operación se aplica en ese momento. Al rechazar, no se aplica nada.
> - Al pasar una solicitud a un suplente, se mueve a su bandeja, se le avisa y queda registrado.
> - Si eres **usuario**, no resuelves solicitudes, pero en **Aprobaciones** puedes consultar el estado de las que has pedido (pendiente, aprobada o rechazada) y el comentario del aprobador. Además, recibes un aviso cuando se resuelven.

**Posibles mensajes**

| Mensaje | Por qué aparece | Qué hacer |
|---|---|---|
| No puedes resolver tu propia solicitud | La pediste tú. | Otra persona debe aprobarla. Puedes pasarla a un suplente. |
| Solo superadministración | El importe supera el umbral superior. | Solo puede resolverla un superadministrador. |
| El comentario es obligatorio para rechazar | Has pulsado *Rechazar* sin comentario. | Explica al solicitante por qué la rechazas. |

---

## 7. Cobros e incidencias

Los cobros de Stripe (y de Revolut, si está conectado) se detectan solos: cuando coinciden por referencia, cliente e importe, la factura se marca como pagada, se detienen sus recordatorios y se avisa al responsable. Esta sección recoge los cobros que **no** se han podido asignar automáticamente y las incidencias abiertas.

![Cobros e incidencias](capturas/5-1_cobros_e_incidencias.png)

> **A tener en cuenta**
> - Si el mismo pago llega dos veces desde Stripe, solo se contabiliza una vez.
> - Un cobro pasa a *Cobros por conciliar* cuando: no tiene una referencia clara, **el importe no cuadra** con ninguna factura o **hay varias facturas con el mismo importe**. La aplicación nunca elige al azar: te deja la decisión a ti.
> - No existe el pago fraccionado: si el cliente paga de menos o de más, la factura no se marca como pagada hasta que se revisa la diferencia.

### 7.1 Conciliar un cobro

1. En **Cobros por conciliar** pulsa **Conciliar** en el cobro.
2. Marca la factura o facturas a las que corresponde. Si no aparece, búscala por número o cliente.
3. Comprueba que la **diferencia** es cero y pulsa **Confirmar conciliación**.

![Conciliar cobro](capturas/5-2_conciliar_cobro.png)

> **A tener en cuenta**
> - Un mismo cobro puede pagar **varias facturas** (por ejemplo, un cliente que paga dos meses juntos).
> - Si la diferencia **no es cero**, el cobro queda asociado pero la factura no se marca como pagada: la diferencia queda pendiente de revisión. Habla con el cliente o abre una incidencia.
> - **Si te equivocas**, abre la factura y deshaz la conciliación indicando el motivo. La factura vuelve a quedar pendiente y queda constancia de quién la concilió, quién la deshizo y por qué.

### 7.2 Recordatorios automáticos

Las facturas pendientes reciben recordatorios amistosos (por defecto los días 3 y 5 y, después del vencimiento, cada 3 días) hasta que se pagan. Pulsa **Recordatorios** para ver los próximos envíos. Las facturas en disputa no reciben recordatorios.

> **A tener en cuenta**
> - Los días y la hora de envío los configura un superadministrador ([9.2](#92-parámetros-de-facturación-superadministrador)). Si el cliente tiene un **vencimiento pactado**, se usa el suyo.
> - Si un envío cae en **fin de semana o festivo**, pasa al siguiente día laborable.
> - Los recordatorios son siempre amistosos: nunca cancelan el servicio ni aplican recargos.
> - No reciben recordatorios las facturas pagadas, en disputa, con el seguimiento pausado, anuladas o incobrables.
> - No puedes desactivar los recordatorios de un cliente entero; solo pausar una factura concreta poniéndola en disputa ([7.4](#74-abrir-una-incidencia-o-poner-una-factura-en-disputa)).
> - Si un recordatorio no se puede enviar, recibirás un aviso para corregir el contacto.

### 7.3 Registrar un pago a mano

Para pagos que no llegan por la pasarela y que, por tanto, no se detectan automáticamente (por ejemplo, una transferencia a otra cuenta o un pago en efectivo):

1. Pulsa **Registrar pago**.
2. Elige la factura e indica la fecha, el importe y el medio de pago.
3. **Adjunta el justificante** (obligatorio).
4. Pulsa **Marcar como pagada**.

![Registrar pago](capturas/5-3_registrar_pago.png)

> **A tener en cuenta**
> - Solo se pueden registrar pagos de facturas **pendientes o vencidas**.
> - El justificante queda guardado con el pago y se incluye en el paquete para la gestoría.
> - Al marcarla como pagada se detienen sus recordatorios y se avisa al responsable.
> - El registro queda en la auditoría y se puede deshacer con un motivo, igual que una conciliación.

**Posibles mensajes**

| Mensaje | Por qué aparece | Qué hacer |
|---|---|---|
| Adjunta el justificante | No has subido el justificante. | Sin justificante no se puede continuar. |
| El importe no coincide con el de la factura | El pago es mayor o menor que la factura. | Revisa el importe. Si es correcto, la aplicación te pedirá confirmación y la diferencia quedará pendiente de revisión. |
| Esta factura no está pendiente | La factura ya está pagada, anulada o es un borrador. | Comprueba que has elegido la factura correcta. |

### 7.4 Abrir una incidencia o poner una factura en disputa

1. Pulsa **Abrir incidencia**.
2. Indica si es sobre una factura o un cliente, describe el problema y elige responsable y prioridad.
3. Si el cliente discute la factura, marca **Poner la factura en disputa** e indica el motivo y la fecha de revisión: sus recordatorios se detienen mientras dure la disputa.
4. Pulsa **Abrir incidencia**.

![Abrir incidencia](capturas/5-4_abrir_incidencia.png)

En el detalle de la incidencia los implicados pueden comentar (con @menciones) y adjuntar documentos. Cuando esté solucionada, escribe la resolución y pulsa **Cerrar incidencia**. Si la factura sigue pendiente, sus recordatorios se reanudan.

![Detalle de incidencia](capturas/5-5_detalle_de_incidencia.png)

> **A tener en cuenta**
> - Una factura en disputa **sigue contando como no cobrada**.
> - El día de la fecha de revisión te aparecerá la tarea *Disputa con revisión hoy* en el Inicio. Los recordatorios no se reanudan solos ese día: se reanudan cuando **cierras la incidencia**.
> - El responsable que elijas recibe un aviso al abrirse la incidencia.
> - Para cerrar una incidencia es obligatorio escribir la resolución.

---

## 8. Informes

### 8.1 Cuadro de mando *(administrador)*

En **Informes** elige el periodo (*semana*, *mes*, *trimestre* o *año*) y consulta lo facturado, cobrado, pendiente y vencido, la evolución mensual y la previsión de la próxima facturación recurrente. Pulsa **Ver** en cualquier cifra para abrir las facturas que la componen.

![Informes](capturas/6-1_informes.png)

> **A tener en cuenta**
> - Las cifras se muestran en la **moneda base**. Las facturas en otras monedas se convierten con el tipo de cambio registrado solo para el informe; el importe legal de cada factura no cambia.
> - Si no hay datos en el periodo, las cifras aparecen a cero y se indica.
> - La previsión es orientativa: se calcula con las suscripciones activas a día de hoy.

### 8.2 Exportar un informe

Pulsa **Exportar** (o uno de los *Informes rápidos*), elige el informe, el periodo y el formato (CSV o PDF) y pulsa **Exportar**. Solo se incluyen los datos que tienes permiso para ver.

> **A tener en cuenta**
> - Los informes grandes se generan **en segundo plano**: puedes seguir trabajando (o cerrar la pestaña) y recibirás una notificación cuando estén listos para descargar.
> - Cada exportación queda registrada con la fecha, los filtros y su autor.
> - Los informes generados se guardan solo durante un tiempo; si lo necesitas más adelante, descárgalo o vuelve a generarlo.
> - Los CSV se generan en UTF-8. Si las tildes se ven mal al abrirlo en una hoja de cálculo, impórtalo indicando esa codificación.

### 8.3 Paquete para la gestoría *(administrador)*

1. Pulsa **Preparar paquete**.
2. Elige si es mensual o trimestral y el periodo.
3. Marca qué incluir (facturas emitidas, rectificativas, cobros, PDF).
4. Pulsa **Generar paquete** para descargar un único archivo con toda la documentación.

![Paquete para la gestoría](capturas/6-3_paquete_para_la_gestoria.png)

> **A tener en cuenta**
> - El paquete se descarga como un archivo **ZIP**.
> - Si regeneras el paquete de un periodo, se crea una **nueva versión** y queda registrado cuándo se generó cada una.
> - Conviene **cerrar el periodo** ([9.3](#93-cierre-de-periodos)) antes de generar el paquete definitivo, para que lo enviado a la gestoría no cambie después.
> - La gestoría no tiene acceso a la aplicación: el paquete se le envía por fuera.

---

## 9. Configuración

*(Administrador y superadministrador. Las opciones con candado solo las cambia un superadministrador.)*

La pantalla principal de **Configuración** muestra en tres columnas el **equipo**, los **parámetros** (los valores actuales de cada ajuste) y el **estado del sistema** (copias, procesos automáticos, periodos…). Pulsa cualquier fila para ir a su ajuste. Dentro de cada ajuste, el menú de la izquierda te permite saltar entre ellos.

![Configuración](capturas/7-1_configuracion.png)

> **A tener en cuenta:** el punto de color de cada fila del estado del sistema indica si todo va bien (verde), si hay algo pendiente de revisar (amarillo) o si hay un error.

### 9.1 Usuarios

- **Invitar a alguien:** pulsa **Invitar usuario**, escribe su nombre y su correo corporativo, elige el rol y pulsa **Enviar invitación**. Recibirá un email para crear su contraseña.
- **Desactivar una cuenta:** pulsa la persona y luego **Desactivar**. Perderá el acceso al momento, pero su historial se conserva. Antes conviene reasignar sus clientes.
- **Delegar clientes durante una ausencia:** pulsa **Delegar clientes**, elige quién se ausenta, quién le sustituye y las fechas. Al terminar, la delegación caduca sola.

![Usuarios](capturas/7-2_usuarios.png)

![Invitar usuario](capturas/7-3_invitar_usuario.png)

> **A tener en cuenta**
> - Para gestionar usuarios, un administrador necesita el **permiso de gestión de usuarios**.
> - Solo un superadministrador puede dar el rol de **superadministrador**.
> - Al desactivar a alguien se te piden el motivo y se muestran sus clientes y tareas pendientes. Sus clientes quedan **pendientes de reasignar** y aparecerán como *clientes sin responsable*.
> - En una delegación puedes elegir **todos** los clientes o solo algunos. El sustituto los verá y recibirá sus avisos durante esas fechas, pero el responsable principal no cambia. Puedes cancelar la delegación antes de tiempo desde *Delegaciones*.

**Posibles mensajes**

| Mensaje | Por qué aparece | Qué hacer |
|---|---|---|
| El correo no es corporativo | El correo no es del dominio de la empresa. | Usa su correo corporativo. |
| Este correo ya está registrado | Ya existe una cuenta con ese correo. | Si está desactivada, la aplicación te ofrecerá **reactivarla**. |
| No puedes asignar el rol de superadministrador | Eres administrador. | Pídeselo a un superadministrador. |
| No se ha podido enviar la invitación | Ha fallado el envío del email. | La cuenta se crea igualmente; pulsa **Reenviar invitación**. |
| No puedes desactivar tu propia cuenta / al último superadministrador | Dejaría la aplicación sin acceso. | Pide a otro administrador que lo haga, o crea antes otro superadministrador. |
| El sustituto no está activo / las fechas no son válidas | En una delegación, el sustituto está desactivado o la fecha de fin es anterior a la de inicio. | Elige otro sustituto o corrige las fechas. |

### 9.2 Parámetros de facturación *(superadministrador)*

| Ajuste | Qué se configura |
|---|---|
| Series, impuestos y monedas | Series de numeración, tipos de IVA y monedas. |
| Tarifas y umbrales | Cuota de cada rango de facturación y a partir de qué importe se necesita aprobación (umbral normal y umbral superior, que solo aprueba un superadministrador). |
| Plazos y recordatorios | Plazo de pago, días de los recordatorios, hora de envío y calendario laboral. |
| Plantillas | Textos de los emails y WhatsApp, con vista previa y envío de prueba. |
| Datos del emisor | Datos de la empresa que aparecen en las facturas y en los mensajes, incluido el contacto de soporte. |
| Cuenta de cobros | Conexión con Stripe y Revolut. Las claves nunca se muestran completas. |

Los cambios se aplican desde ese momento y nunca modifican facturas ya emitidas.

![Plazos y recordatorios](capturas/7-8_plazos_y_recordatorios.png)

> **A tener en cuenta**
> - Pulsa **Guardar cambios** para aplicarlos. Si sales sin guardar, sigue vigente la configuración anterior.
> - Cada cambio queda en la **auditoría** con quién lo hizo, cuándo y los valores anterior y nuevo.
> - En *Plazos y recordatorios*, el bloque *Ejemplo: factura que vence el día 5* te muestra el calendario resultante antes de guardar.
> - Al añadir un **festivo**, los envíos de ese día pasan al siguiente día laborable.
> - Las plantillas existen al menos en **español e inglés**; cada cliente recibe la de su idioma. La vista previa te avisa si falta alguna variable (por ejemplo, el importe o el número de factura). Usa el **envío de prueba** antes de activarla: se envía a un correo interno, nunca a clientes.
> - Al cambiar la tarifa de un rango, indica su **fecha de efecto**: las facturas anteriores mantienen el precio antiguo.
> - Los **datos de demostración** solo se pueden cargar en el entorno de pruebas, nunca en el real.

**Posibles mensajes**

| Mensaje | Por qué aparece | Qué hacer |
|---|---|---|
| Valor no válido (se indica cuál) | Por ejemplo, el umbral superior es menor que el normal o un plazo es negativo. | Corrige el valor indicado. |
| Falta una variable en la plantilla | La plantilla no incluye un dato obligatorio. | Añade la variable que se indica. |
| No se ha podido conectar con la cuenta de cobros | Las claves son incorrectas o el servicio no responde. | Revisa las claves. Mientras tanto **se mantiene la conexión anterior**. |

### 9.3 Cierre de periodos

1. En **Cierre de periodos** elige el mes o trimestre.
2. Revisa el resumen y los avisos (borradores, cobros sin conciliar). Puedes resolverlos antes o cerrar igualmente.
3. Pulsa **Cerrar el periodo**. A partir de entonces no se permiten cambios ordinarios en sus facturas.

Solo un superadministrador puede reabrir un periodo cerrado, indicando el motivo.

![Cierre de periodos](capturas/7-13_cierre_de_periodos.png)

> **A tener en cuenta**
> - Solo se pueden cerrar periodos que **ya han terminado**; el mes en curso no se puede cerrar.
> - Lo recomendable es pulsar **Resolver antes** y dejar sin borradores ni cobros pendientes el periodo antes de cerrarlo.
> - El cierre y cada reapertura quedan registrados con su autor y, en la reapertura, con su motivo.

**Posibles mensajes:** *Solo un superadministrador puede reabrir el periodo*: si eres administrador, pídeselo a un superadministrador indicando el motivo.

### 9.4 Otros ajustes del sistema

- **Alertas corporativas:** avisos que llegan a varias personas cuando se cumple una condición (por ejemplo, una factura vencida más de 30 días).
- **Datos personales:** busca un contacto y anonimiza o elimina sus datos cuando lo pida. Las facturas emitidas se conservan por obligación contable.
- **Auditoría** *(superadministrador)*: quién hizo cada operación, cuándo y qué cambió. El registro no se puede modificar.
- **Copias y procesos** *(superadministrador)*: estado de los procesos automáticos y lista de copias de seguridad, que se pueden descargar o restaurar.

![Auditoría](capturas/7-15_auditoria.png)

> **A tener en cuenta**
> - **Alertas corporativas:** las condiciones son fijas y se ajustan con un valor: factura vencida más de X días, cliente con más de X € pendientes, varios fallos de envío o revisión anual sin resolver durante X días. Para cada alerta eliges los destinatarios y el canal.
> - **Datos personales:** antes de confirmar, la aplicación te indica qué datos **deben conservarse** por obligación legal o contable (por ejemplo, los que aparecen en facturas emitidas). Si todo debe conservarse, no se cambia nada. La operación queda registrada.
> - **Auditoría:** puedes filtrar por usuario, tipo de operación, elemento o fechas. Nadie puede editar ni borrar el registro, ni siquiera un superadministrador.
> - **Copias y procesos:** cada proceso automático (generación mensual del día 1, recordatorios, consulta de cobros, revisión anual y copias) muestra su última ejecución con los elementos procesados y los fallidos. Si un cliente falla en la generación mensual, el resto se factura igualmente y se avisa a quien pueda resolverlo.
> - **Restaurar una copia** sustituye los datos actuales por los de la copia: la aplicación pide confirmación y la restauración queda registrada. Si una copia falla, se avisa al superadministrador y se conservan las anteriores.

---

## 10. Mensajes de error

Cuando algo impide completar una operación, la aplicación muestra un **error guiado**:

- **Qué ha pasado**, en lenguaje claro.
- **Cómo solucionarlo**, paso a paso.
- **Qué falta exactamente** (por ejemplo, los datos fiscales que no están completos).
- Un **botón que te lleva a resolverlo** y otro para volver sin perder lo que estabas haciendo.
- Un **código de error** (por ejemplo, *FAC-07*) para comunicarlo a soporte si el problema continúa.

Por ejemplo, si intentas emitir una factura para un cliente al que le faltan datos fiscales:

![Error al emitir factura](capturas/3-12_error_al_emitir_factura.png)

1. Pulsa **Completar datos del cliente**.
2. Rellena los datos que faltan y guarda.
3. Vuelve a la factura (se guardó como borrador) y emítela o solicita su aprobación de nuevo.

### 10.1 Avisos y errores

La aplicación distingue dos tipos de mensaje:

- **Aviso (amarillo):** algo que conviene revisar, pero que no te impide seguir. Por ejemplo, *Las facturas de más de 1.000 € necesitan aprobación* o *Falta el email de facturación*.
- **Error (rojo):** la operación no se puede completar hasta corregir lo que se indica. Por ejemplo, *No se puede emitir la factura*.

En ningún caso pierdes el trabajo: las facturas y presupuestos quedan guardados como borrador.

### 10.2 Mensajes más habituales

| Área | Mensaje | Qué hacer | Ver |
|---|---|---|---|
| Acceso | El correo no pertenece al dominio de la empresa | Entra con tu correo corporativo. | [2.1](#21-iniciar-sesión) |
| Acceso | Cuenta bloqueada temporalmente | Espera o recupera la contraseña. | [2.1](#21-iniciar-sesión) |
| Acceso | El enlace ha caducado | Pide otro enlace de recuperación. | [2.2](#22-recuperar-la-contraseña) |
| Permisos | No tienes permiso para ver este elemento | Pide a un administrador que te asigne el cliente. | [1.1](#11-perfiles) |
| Clientes | Ya existe un cliente con este NIF | Abre el existente o continúa indicando el motivo. | [4.3](#43-dar-de-alta-un-cliente-administrador) |
| Clientes | Faltan datos fiscales | Completa los datos del cliente. | [4.4](#44-activar-la-facturación-recurrente) |
| Clientes | Es el único contacto de facturación | Añade otro contacto antes de quitar este. | [4.6](#46-editar-los-datos-de-un-cliente) |
| Clientes | No se puede eliminar un cliente con suscripción activa | Tramita antes la baja. | [4.12](#412-eliminar-un-cliente-administrador) |
| Importación | El fichero no tiene un formato válido | Exporta de nuevo el CSV en UTF-8. | [4.5](#45-importar-clientes-desde-un-csv-administrador) |
| Adjuntos | Formato no permitido / archivo demasiado grande | Usa PDF, CSV, PNG, JPG o ZIP y reduce el tamaño. | [4.2](#42-la-ficha-del-cliente) |
| Facturas | No se puede emitir la factura (*FAC-07*) | Completa los datos fiscales del cliente. | [10](#10-mensajes-de-error) |
| Facturas | Necesita aprobación antes de emitirse | Pulsa **Solicitar aprobación**. | [5.2](#52-crear-una-factura) |
| Facturas | No se ha podido enviar la factura | Corrige el contacto y pulsa **Reenviar al cliente**. | [5.2](#52-crear-una-factura) |
| Facturas | El periodo está cerrado | Pide a un superadministrador que lo reabra. | [9.3](#93-cierre-de-periodos) |
| Facturas | Una factura emitida no se puede borrar | Rectifícala o anúlala. | [5.5](#55-rectificar-una-factura-emitida-administrador) |
| Presupuestos | Adjunta la evidencia para cambiar el estado | Sube el email o documento del cliente. | [5.6](#56-presupuestos) |
| Aprobaciones | No puedes resolver tu propia solicitud | Pásala a un suplente. | [6](#6-aprobaciones) |
| Cobros | Adjunta el justificante | Sin justificante no se puede registrar el pago. | [7.3](#73-registrar-un-pago-a-mano) |
| Cobros | El importe no coincide con el de la factura | Revisa el importe; la diferencia queda pendiente de revisión. | [7.1](#71-conciliar-un-cobro) |
| Configuración | Valor no válido | Corrige el valor indicado; no se guarda nada hasta entonces. | [9.2](#92-parámetros-de-facturación-superadministrador) |
| Configuración | No se ha podido conectar con la cuenta de cobros | Revisa las claves; se mantiene la conexión anterior. | [9.2](#92-parámetros-de-facturación-superadministrador) |
| Usuarios | Este correo ya está registrado | Reactiva la cuenta si estaba desactivada. | [9.1](#91-usuarios) |

Si un error no aparece aquí o persiste tras seguir los pasos, escribe a soporte indicando el **código de error**, la pantalla en la que estabas y lo que intentabas hacer.

---

## 11. Preguntas frecuentes

**No veo un cliente que sé que existe.**
Como usuario solo ves los clientes que tienes asignados o delegados. Pide a un administrador que te lo asigne.

**Quiero cambiar una factura que ya he emitido.**
No se puede modificar sin dejar rastro: pide a un administrador que haga una rectificativa (ver [5.5](#55-rectificar-una-factura-emitida-administrador)). Si la factura aún es un borrador, edítala sin más.

**El cliente ha pagado pero la factura sigue pendiente.**
Mira en *Cobros e incidencias* si el cobro está por conciliar. Si pagó por un medio que el sistema no detecta, registra el pago a mano con su justificante.

**El cliente ha pagado de menos (o de más).**
La factura no se marca como pagada: el cobro queda asociado y la diferencia pendiente de revisión. Contacta con el cliente y, si hace falta, abre una incidencia. No existe el pago fraccionado.

**El cliente dice que no debe una factura.**
Ponla en disputa: dejará de recibir recordatorios mientras se resuelve.

**No puedo modificar una factura de un mes anterior.**
El periodo está cerrado. Solo un superadministrador puede reabrirlo.

**No me llegan los avisos por email.**
Revisa tus canales en *Mi cuenta y avisos* y la carpeta de correo no deseado.

**He emitido una factura y el email ha rebotado. ¿Tengo que crear otra?**
No. La factura ya está emitida y numerada. Corrige el email del contacto y pulsa **Reenviar al cliente**: se envía la misma factura.

**¿Por qué mi factura necesita aprobación?**
Porque supera el umbral configurado, lleva un importe manual o un descuento por encima del umbral. El aviso amarillo de la factura te indica el motivo.

**Un cliente que se dio de baja vuelve a contratar.**
Al darlo de alta con su NIF, la aplicación te ofrecerá reactivar su ficha. Hazlo así para conservar su histórico y luego activa de nuevo su facturación recurrente.

**Un compañero se va de vacaciones. ¿Quién atiende sus clientes?**
Un administrador puede delegar sus clientes en otra persona durante esas fechas (ver [9.1](#91-usuarios)). Al terminar, la delegación caduca sola.

**¿Qué pasa si el día 1 falla la generación de alguna factura?**
El resto de clientes se factura con normalidad. El que ha fallado aparece en *Copias y procesos* con el motivo y se avisa a quien pueda resolverlo. Al volver a lanzarse, el proceso no duplica las facturas ya emitidas.

**He descubierto que el rango de un cliente estaba mal calculado.**
Un administrador puede corregir el dato de la revisión indicando el motivo. Las facturas pasadas no se cambian solas: cualquier regularización se hace de forma explícita y con aprobación.

**No puedo cerrar el mes actual.**
Solo se pueden cerrar periodos que ya han terminado.
