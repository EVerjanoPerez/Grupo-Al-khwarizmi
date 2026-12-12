# Diagramas

Código [PlantUML](https://plantuml.com/es/) de los diagramas UML del proyecto, junto con sus imágenes. Cualquier información adicional debe quedar reflejada en este readme.

---

## Contenido

| Carpeta | Diagrama | Ficheros principales |
|---|---|---|
| `diagrama_CU` | Casos de uso: el diagrama completo y 5 subdiagramas por bloques | `Diagrama_completo_sistema.puml`, `imagenes/` |
| `diagramas_clases` | Clases, organizado en 6 bloques | **Versión vigente:** `diagramas_clases_patrones/diagrama_clases_patrones.puml` (completo) y `diagramas_clases_patrones/por_bloques/` (8 diagramas pequeños por bloques), cada uno con su `.svg`. Versiones anteriores (sin patrones, desactualizadas): `diagrama_clases`, `DiagramaCompleto.png`, `bloques/`, `borrador_clases.md` |
| `diagrama_entidad_relacion` | Entidad-relación físico de la base de datos | `diagrama_ER_turbine.puml`, `documentacion_er.md` (notación y decisiones de diseño) |
| `diagramas_secuencia` | Secuencia: un diagrama maestro y 6 bloques | `DiagramaCompletoBorrador`, `DiagrmasPorBloques/` |
| `diagrama_de_componentes` | Componentes del sistema (versión simplificada) | `diagrama_componentes.puml`, `diagrama_de_componentes.svg` |
| `diagramas_de_ejemplo` | Ejemplos hechos en clase durante las prácticas | — |

## Diagrama de clases: completo y por bloques

Todo está en `diagramas_clases/diagramas_clases_patrones/`:

| Fichero | Contenido |
|---|---|
| `diagrama_clases_patrones.puml` | Diagrama completo |
| `por_bloques/00_vista_general` | Mapa con las clases de cada bloque, sin atributos ni relaciones |
| `por_bloques/01_usuarios` … `06_informes` | Cada bloque completo, con las clases de otros bloques con las que se relaciona (solo el nombre) y las enumeraciones que usa |
| `por_bloques/07_enumeraciones` | Todas las enumeraciones con sus valores |

Si cambias una clase, una relación o una enumeración, cámbiala en el diagrama completo y en los diagramas de `por_bloques/` donde aparezca, y vuelve a exportar sus `.svg` desde PlantUML.

### Tamaño: se genera en cualquier herramienta

PlantUML, y muchos otros motores, cortan por defecto las imágenes de más de 4096 px. Todos los diagramas de clases caben en ese límite: el completo mide unos 3 500 × 3 900 px y los de `por_bloques/`, como mucho 3 400 px. Para conseguirlo, el completo incluye:

- `left to right direction` y poco espacio entre clases (`nodesep 3`, `ranksep 25`, letra de 10). Los diagramas por bloque usan más espacio y letra de 12, y el bloque 4 se dibuja también de izquierda a derecha.
- Las restricciones `{xor}`, dentro de su clase (compartimento `-- {xor} --`) en vez de en notas sueltas.
- Unos enlaces invisibles (`-[hidden]->`, al final del fichero) que colocan las enumeraciones en una rejilla al lado del bloque 3. No son relaciones del modelo.
- `scale max 4000*4000`: si el diagrama crece, se reduce un poco en vez de cortarse.

Si añades clases, comprueba que los diagramas siguen cabiendo sin que haya que reducirlos mucho.

## Relación entre los diagramas

- **Clases → ER:** el diagrama ER sale del de clases. Lo que no se guarda en la base de datos y las tablas que se fusionan están explicados en `documentacion_er.md`.
- **Clases → secuencia:** los diagramas de secuencia solo usan clases y métodos del diagrama de clases. Los atributos privados se leen con su getter (por ejemplo, `getMonedaBase()`).
- **Clases → componentes:** cada bloque del diagrama de clases es un componente del backend.
- **Secuencia → componentes:** el participante `:Controlador / Interfaz` de los diagramas de secuencia equivale a la Interfaz web más la API REST.
- **Maestro de secuencia:** es la unión de los 6 bloques. Si se cambia un bloque, hay que cambiar también el maestro y volver a generar la imagen del bloque.

---

## Reparto del trabajo del diagrama de casos de uso

La numeración de los casos es la del primer borrador. La actual está en [Casos de Uso.md](../Documentacion/casosDeUso/Casos%20de%20Uso.md).

| Persona | Área | Casos de uso |
|---|---|---|
| Francis | Usuarios y acceso | Login, registro de usuarios internos, asignación de usuarios a administradores, asignación de clientes y borrado de cuentas |
| Marcondes | Administración y configuración | Configuración global, cuenta de recepción de pagos (Stripe/Revolut), revisión anual del rango, facturación recurrente y métricas globales |
| Esperanza | Pagos e impagos | Consulta de pagos e impagos, control de pagos por notificación, registro manual de pagos, facturas pendientes y flujo de impagos |
| Juan | Clientes y facturas | Modificación de facturas, alta, baja y edición de clientes, importación masiva, anulación de facturas y búsqueda de clientes |
| Álvaro | Documentos, métricas y sistema | Métricas por equipos, envío de facturas, borrado lógico, auditoría y copias de seguridad, y descarga del PDF |
