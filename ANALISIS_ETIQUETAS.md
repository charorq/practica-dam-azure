# Análisis del índice de etiquetas

## Conclusión

Ampliar el vocabulario de etiquetas es relativamente sencillo; rehacer desde cero el índice de Azure AI Search no suele ser necesario. El campo `etiquetas` ya es una colección de cadenas con búsqueda, filtros y facetas habilitados. Se pueden guardar etiquetas nuevas en ese mismo campo.

Lo que sí hay que actualizar es la lógica que detecta y normaliza los conceptos. Después hay que volver a procesar las imágenes para que sus documentos reciban las nuevas etiquetas. Añadir una palabra a la búsqueda sin reindexar no hará que aparezca en documentos antiguos.

## Cómo se generan y usan hoy las etiquetas

En `dam_azure.py`:

- `analizar_imagen()` combina etiquetas detectadas por Azure Vision, etiquetas de objetos y algunas palabras extraídas de las descripciones.
- Los conceptos rescatados de la descripción están escritos a mano en `conceptos_desc`; los umbrales de confianza también están fijados en esa función.
- `ATRIBUTOS_OBLIGATORIOS_ES_EN` mantiene otra lista manual para reconocer atributos en consultas en español. Las dos listas pueden quedar desincronizadas.
- `crear_indice()` define `etiquetas` como una colección de cadenas buscable, filtrable y facetada.
- La búsqueda aplica filtros OData de igualdad sobre las etiquetas. Por eso la normalización y el vocabulario deben ser consistentes entre la ingesta y la consulta.
- `merge_or_upload_documents()` vuelve a cargar los documentos procesados con las etiquetas calculadas en ese momento.

## Qué implican los conceptos propuestos

| Concepto | Estado actual | Consideración |
|---|---|---|
| De noche | Ya aparece como `night` en la lista de conceptos de descripción y como atributo de consulta en español. | Está parcialmente cubierto; conviene probar imágenes reales y comprobar que Vision o la descripción lo detecten de forma consistente. |
| Lloviendo | No figura en las listas manuales. | Puede aparecer en las etiquetas de Vision, pero no hay una regla propia que garantice `rain` o `raining`. |
| Foto en blanco y negro | No existe como atributo de estilo. | No conviene representarlo como la presencia conjunta de `black` y `white`: esos colores pueden describir objetos distintos y no significan que la imagen sea monocroma. |

Vision puede proponer etiquetas, pero añadir un concepto al vocabulario no garantiza que el servicio lo detecte en todas las imágenes. Para atributos visuales sutiles —por ejemplo, lluvia tenue o monocromía— hará falta validar la calidad con una muestra representativa y, si no basta, incorporar un detector o una clasificación adicional.

## Cambios mínimos para ampliar etiquetas

1. Definir una forma canónica por concepto, por ejemplo `weather:rain`, `lighting:night` y `style:monochrome`, y asociarle alias en español e inglés.
2. Usar ese vocabulario común tanto al generar etiquetas como al interpretar consultas; no mantener listas equivalentes independientes.
3. Normalizar mayúsculas, plurales y sinónimos antes de guardar o filtrar. Mantener separados los atributos de estilo, clima, iluminación, color y objetos.
4. Añadir pruebas con ejemplos positivos y negativos: una foto nocturna, una diurna, una en blanco y negro y una foto en color con objetos negros y blancos.
5. Reprocesar las imágenes existentes y revisar los resultados en el índice antes de dar por buena la ampliación.

La estructura de `etiquetas` puede mantenerse mientras los nuevos conceptos se representen como cadenas. Si se decide introducir campos separados o cambiar las propiedades de campos existentes, sí habrá que revisar el esquema del índice y el proceso de migración.

## Reprocesamiento con el flujo actual

La opción 2 del menú llama a `ingestar_carpeta()`. Para reprocesar lo que ya está en Blob Storage, se puede activar **“Incluir también imágenes ya subidas en Blob Storage”**; el parámetro correspondiente es `incluir_blobs_existentes=True`. Cada imagen se descarga, se vuelve a analizar y se carga en el índice con el mismo identificador.

El reprocesamiento ejecuta llamadas a Vision y a la generación del vector, y espera 6,5 segundos por imagen. Por tanto, para un catálogo grande será lento y tendrá coste de servicio. Conviene hacerlo de forma controlada y comprobar primero unas pocas imágenes.

## Mejoras recomendadas al diseño actual

- **Centralizar el vocabulario:** reunir etiquetas canónicas, alias y traducciones en una sola definición reutilizada por ingesta y búsqueda.
- **Separar dimensiones semánticas:** distinguir objeto (`car`), color (`red`), clima (`weather:rain`), iluminación (`lighting:night`) y estilo (`style:monochrome`). Esto evita inferencias ambiguas como deducir una foto monocroma de `black` y `white`.
- **Guardar solo etiquetas normalizadas:** reducir diferencias como singular/plural y variantes del mismo concepto para que los filtros exactos no pierdan coincidencias.
- **Validar detecciones antes del refresco completo:** inspeccionar una muestra etiquetada manualmente y medir falsos positivos y omisiones, especialmente para lluvia y blanco y negro.
- **Hacer explícita la versión de reglas:** registrar una versión de la taxonomía o del proceso de análisis facilita saber qué documentos están pendientes de reprocesar.

## Esfuerzo estimado

- **Añadir un alias o término que Vision ya detecta:** bajo; ajustar la normalización y los alias de consulta, y reindexar.
- **Añadir una categoría que Vision describe de manera irregular:** medio; además de la taxonomía, hace falta validar detecciones y decidir qué hacer cuando no aparezca en las etiquetas o descripción.
- **Cambiar la estructura del índice o garantizar conceptos que el modelo no detecta:** medio o alto; puede requerir campos nuevos, otro clasificador y una migración planificada.

En resumen: el índice actual ya permite ampliar el conjunto de etiquetas sin reconstruir el esquema. La parte más importante es mejorar y unificar la extracción/normalización, y después reprocesar los documentos para que la nueva taxonomía tenga efecto.
