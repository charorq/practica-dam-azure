# Arquitectura y Estructura del Proyecto DAM Azure (Digital Asset Management)

Este documento detalla la estructura de archivos, componentes y arquitectura cloud implementada para el proyecto **DAM-Azure**, un sistema de repositorio inteligente de recursos digitales enfocado en el sector del automóvil que permite búsquedas híbridas (vectoriales + léxicas), traducción automática multilingüe y filtrado estricto (OData) a **coste cero (€0.00)**.

---

## 1. Estructura del Repositorio y Directorios

El proyecto se encuentra organizado bajo la siguiente estructura de directorios y archivos:

```text
practica-dam-azure/
├── .env                              # Variables de entorno generadas automáticamente por Terraform
├── requirements.txt                  # Dependencias de Python (Azure SDKs, requests, dotenv)
├── dam_azure.py                      # Script principal de orquestación, traducción, análisis de IA y consultas híbridas
├── arquitectura_dam_en_azure_a_coste_cero.md # Documentación conceptual y guía de despliegue
├── Definición del problema.docx      # Documento de especificación del caso de uso publicitario
├── detalles de arquitectura y uso.docx # Documentación detallada de arquitectura y manual de usuario
├── imagenes/                         # Conjunto de imágenes de prueba (vehículos, entornos, animales)
│   ├── CREDITOS.txt                  # Atribuciones y créditos de las imágenes de muestra
│   ├── LEEME.txt                     # Instrucciones del set de imágenes
│   └── [*.jpg]                       # Fotografías de vehículos (coche rojo, todoterreno, SUV, etc.)
└── terraform/                        # Infraestructura como Código (IaC)
    ├── main.tf                       # Definición de recursos de Azure (RG, Storage, AI Vision, AI Search)
    ├── variables.tf                  # Variables parametrizadas (región, nombres de recursos, índices)
    ├── outputs.tf                    # Salidas expuestas por Terraform (endpoints y claves)
    └── variables.tf                  # Parámetros de configuración de infraestructura
```

---

## 2. Arquitectura del Sistema (Orientada a Eventos / Ingesta)

```text
[Subida de Fotos] ──► Azure Blob Storage (Contenedor Privado)
                             │
                      (Script Python / Ingesta)
                             │
                             ▼
                    Azure AI Vision 4.0 (F0)
              (Extracción: Tags, Objetos, Captions, Vectores 1024-dim)
                             │
                             ▼
[App / Buscador] ◄── (Traducción + Consulta Híbrida + SAS Token) ◄── Azure AI Search (Free)
                             ▲
                    Azure AI Translator
```

### Componentes de la Arquitectura Cloud:
1. **Azure Blob Storage (`Standard LRS`):** Almacenamiento seguro en contenedor privado (`catalogo-vehiculos`) de las imágenes originales.
2. **Azure AI Vision 4.0 (`SKU F0`):** Servicio cognitivo gratuito encargado de:
   - Análisis de imagen (`ImageAnalysis`) para detectar objetos, etiquetas (`tags`) y descripción automática (*caption*).
   - Conteo estricto de personas (`num_personas`).
   - Generación de **Embeddings Multimodales** (vectores de 1024 dimensiones) para la búsqueda semántica.
3. **Azure AI Translator:** Servicio integrado para traducir consultas de usuario en lenguaje natural (ej. español) al inglés, optimizando la coincidencia con el índice lematizado.
4. **Azure AI Search (`SKU Free`):** Motor de búsqueda indexado que almacena los metadatos y vectores para realizar búsquedas híbridas combinando texto y similitud vectorial con analizador en inglés (`en.microsoft`).
5. **Terraform (`IaC`):** Automatiza el despliegue completo de los recursos y autogenera el archivo `.env`.

---

## 3. Esquema del Índice en Azure AI Search

| Campo del Índice | Tipo de Dato | Propiedades | Propósito en el Negocio |
| :--- | :--- | :--- | :--- |
| `id` | `Edm.String` | `Key`, `Retrievable` | Identificador único de la imagen en el índice. |
| `nombre_archivo` | `Edm.String` | `Filterable`, `Retrievable` | Nombre original del archivo de imagen. |
| `blob_name` | `Edm.String` | `Retrievable` | Nombre interno o ruta del archivo en Blob Storage. |
| `descripcion` | `Edm.String` | `Searchable`, `Retrievable` | Texto descriptivo (*caption*) generado por IA con analizador lematizador en inglés (`en.microsoft`). |
| `etiquetas` | `Collection(Edm.String)`| `Searchable`, `Filterable`, `Facetable` | Categorías y atributos detectados (`car`, `outdoor`, `animal`, etc.). |
| `num_personas` | `Edm.Int32` | `Filterable`, `Sortable` | Conteo exacto de personas para aplicar filtros negativos estrictos (`num_personas eq 0`). |
| `vector_imagen` | `Collection(Edm.Single)`| `Vector (1024 dim)` | Representación vectorial multimodal para búsquedas semánticas y de similitud visual. |

---

## 4. Estrategia de Búsqueda Avanzada (Resolución de Negaciones)

Para satisfacer consultas complejas como:
> *«Un coche rojo, al aire libre, con animales y sin personas»*

El script `dam_azure.py` integra el flujo completo:
1. **Traducción Automática:** Traduce la consulta del usuario a inglés.
2. **Vectorización:** Genera el vector de texto de 1024 dimensiones mediante Azure AI Vision (`vectorizeText`).
3. **Filtro OData Estricto:** Aplica `num_personas eq 0` a nivel de motor de búsqueda para eliminar de forma determinista cualquier imagen con humanos.
4. **Búsqueda Híbrida (Vectorial + Léxica):** Cruza la similitud vectorial con el motor de texto lematizado (`en.microsoft`).
5. **Seguridad de Acceso (SAS Tokens):** Genera un **SAS Token temporal** (válido por 15 minutos) para visualizar o descargar la imagen de forma segura sin exponer el bucket privado.
