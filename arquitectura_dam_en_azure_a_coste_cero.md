# Arquitectura de Repositorio Inteligente (DAM) en Azure a Coste Cero

## 1. Contexto y Objetivo del Proyecto
Una agencia de publicidad del sector del automóvil acumula sesiones fotográficas de vehículos en un repositorio. El objetivo es transformar un almacenamiento pasivo en un **sistema de búsqueda inteligente por contenido** que permita resolver consultas complejas de negocio como:

> *«Un coche rojo, al aire libre, con animales y sin personas»*

### Reto técnico: Negaciones en búsquedas semánticas
Las búsquedas vectoriales puras fallan ante negaciones como *«sin personas»*, ya que el modelo matemático asocia el término *«personas»* con imágenes donde aparecen sujetos humanos. 

**Solución:** Combinar **filtrado estructurado estricto (OData)** para descartar personas (`num_personas == 0`) junto con **búsqueda híbrida (Vectorial + Léxica)** para localizar los atributos positivos (*coche rojo*, *exterior*, *animales*).

---

## 2. Arquitectura Orientada a Eventos

```text
[Subida de Fotos] ──► Azure Blob Storage (Contenedor privado)
                             │
                (Script Local o Azure Function)
                             │
                             ▼
                    Azure AI Vision 4.0 (F0)
              (Objetos, Personas, Captions, Vectores)
                             │
                             ▼
[App / Buscador] ◄── (Consulta Híbrida + SAS) ── Azure AI Search (Free)
```

### Flujo de trabajo:
1. **Almacenamiento:** Las fotografías originales se guardan en un contenedor privado de **Azure Blob Storage**.
2. **Análisis con IA:** Se procesa cada imagen mediante **Azure AI Vision 4.0** extrayendo etiquetas, descripción automática (*caption*), conteo de personas y su representación vectorial multimodal (1024 dimensiones).
3. **Indexación:** Se almacena un documento JSON por fotografía en **Azure AI Search**.
4. **Explotación y entrega segura:** Se ejecuta una consulta híbrida con filtro negativo (`num_personas eq 0`) y se genera un **SAS Token** temporal de solo lectura (15 min) para visualizar o descargar la foto ganadora sin hacer público el repositorio.

---

## 3. Stack Tecnológico Optimizado (0,00 € / mes)

Configuración diseñada para operar íntegramente dentro de los niveles **Free (`F0`)** y cuotas permanentes (*Always Free*) de una cuenta gratuita de Azure:

| Función en la práctica | Servicio en Azure | Plan / SKU exacto | Cuota gratuita incluida | Coste estimado |
| :--- | :--- | :--- | :--- | :--- |
| **Almacenar fotos** | **Azure Blob Storage** | **StandardV2 — LRS** (Nivel *Hot*) | **5 GB** gratis durante 12 meses (20.000 lecturas y 10.000 escrituras/mes) | **0,00 €** |
| **Analizar contenido** | **Azure AI Vision** | **Free (`F0`)** | **5.000 transacciones/mes** gratis (hasta 20/min) para etiquetas, personas, *captions* y vectores | **0,00 €** |
| **Explotar / Buscar** | **Azure AI Search** | **Free (`F0`)** | **50 MB** de índice, hasta **3 índices** y **10.000 documentos** (*Always Free*) | **0,00 €** |
| **Procesar e ingestar** | **Script Python local** *(o Azure Functions)* | Ejecución local *(o Plan de Consumo)* | **1.000.000 ejecuciones/mes** y 400.000 GB-s gratis (*Always Free*) | **0,00 €** |

---

## 4. Guía de Configuración por Servicio

### A. Azure Blob Storage
* **Rendimiento y redundancia:** Seleccionar **Standard** y **LRS** (*Locally Redundant Storage*), única redundancia incluida en los 5 GB gratuitos.
* **Seguridad:** Nivel de acceso **Privado** (sin acceso anónimo).
* **Región:** Desplegar todos los recursos en la misma región (ej. `West Europe` o `France Central`) para evitar latencia y costes de transferencia entre regiones.

### B. Azure AI Vision (`F0`)
* **Capacidades incluidas en `F0`:**
  * *Image Analysis 4.0:* Detección de personas (`People`), etiquetas (`Tags`), objetos (`Objects`) y descripciones (`Caption`).
  * *Multimodal Embeddings:* Vectorización de imágenes y texto en un espacio común de 1024 dimensiones.
* **Límite de tasa:** Máximo 20 llamadas por minuto en el nivel gratuito (tenerlo en cuenta añadiendo un pequeño `time.sleep(3)` en scripts de carga masiva).

### C. Azure AI Search (`Free`)
* **Capacidad:** En 50 MB caben aproximadamente **5.000 – 6.000 documentos** con sus vectores de 1024 dimensiones.
* **Esquema del índice recomendado:**

| Campo del índice | Tipo de dato | Propiedades | Función en la consulta |
| :--- | :--- | :--- | :--- |
| `id` | `Edm.String` | `Key`, `Retrievable` | Identificador único de la fotografía |
| `blob_path` | `Edm.String` | `Retrievable` | Ruta interna del archivo en Blob Storage |
| `descripcion` | `Edm.String` | `Searchable`, `Retrievable` | Búsqueda léxica sobre el *caption* generado |
| `etiquetas` | `Collection(Edm.String)` | `Searchable`, `Filterable` | Filtrado exacto por categorías (`outdoor`, `animal`, `car`) |
| `num_personas` | `Edm.Int32` | `Filterable` | Garantiza el requisito **«sin personas»** (`num_personas eq 0`) |
| `vector_imagen` | `Collection(Edm.Single)` | `Vector (1024 dim)` | Búsqueda semántica por similitud visual |

* **Alternativa si ya existe un `AI Search Free`:** Azure permite solo un servicio `Free` por suscripción. Como alternativa gratuita permanente, se puede usar **Azure Cosmos DB** (`1.000 RU/s` y `25 GB` gratis *Always Free*).

---

## 5. Checklist Anti-Sobrecostes

- [ ] **Mantener Azure AI Search en `Free`:** El salto al nivel `Basic` cuesta ~73 $/mes por hora activa aunque no haya consultas.
- [ ] **No activar *Semantic Ranker*:** Mantenerlo desactivado; la búsqueda híbrida (vector + texto) ya está incluida sin coste en el tier `Free`.
- [ ] **Evitar instancias *Always Ready* en Functions:** Si se usa Azure Functions en lugar de ejecución local, emplear estrictamente el **Plan de Consumo** (*Consumption*).
- [ ] **Configurar alerta de presupuesto:** Crear una alerta en *Cost Management + Billing* con umbral en **1,00 €**.