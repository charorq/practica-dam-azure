import base64
import os
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from azure.ai.vision.imageanalysis import ImageAnalysisClient
from azure.ai.vision.imageanalysis.models import VisualFeatures
from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import ResourceNotFoundError
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SearchableField,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)
from azure.search.documents.models import VectorizedQuery
from azure.storage.blob import (
    BlobSasPermissions,
    BlobServiceClient,
    ContentSettings,
    generate_blob_sas,
)
from dotenv import load_dotenv

load_dotenv()

STORAGE_ACCOUNT = os.getenv("AZURE_STORAGE_ACCOUNT_NAME")
STORAGE_KEY = os.getenv("AZURE_STORAGE_ACCOUNT_KEY")
CONTAINER_NAME = os.getenv("AZURE_STORAGE_CONTAINER", "catalogo-vehiculos")

VISION_ENDPOINT = os.getenv("AZURE_VISION_ENDPOINT").rstrip("/")
VISION_KEY = os.getenv("AZURE_VISION_KEY")

TRANSLATOR_ENDPOINT = os.getenv(
    "AZURE_TRANSLATOR_ENDPOINT", "https://api.cognitive.microsofttranslator.com"
).rstrip("/")
TRANSLATOR_KEY = os.getenv("AZURE_TRANSLATOR_KEY")
TRANSLATOR_REGION = os.getenv("AZURE_TRANSLATOR_REGION", "francecentral")

SEARCH_ENDPOINT = os.getenv("AZURE_SEARCH_ENDPOINT").rstrip("/")
SEARCH_KEY = os.getenv("AZURE_SEARCH_KEY")
INDEX_NAME = os.getenv("AZURE_SEARCH_INDEX", "indice-vehiculos")

blob_service = BlobServiceClient(
    account_url=f"https://{STORAGE_ACCOUNT}.blob.core.windows.net",
    credential=STORAGE_KEY,
)
vision_client = ImageAnalysisClient(
    endpoint=VISION_ENDPOINT,
    credential=AzureKeyCredential(VISION_KEY),
)
index_client = SearchIndexClient(
    endpoint=SEARCH_ENDPOINT,
    credential=AzureKeyCredential(SEARCH_KEY),
)
search_client = SearchClient(
    endpoint=SEARCH_ENDPOINT,
    index_name=INDEX_NAME,
    credential=AzureKeyCredential(SEARCH_KEY),
)


# ---------------------------------------------------------------------------
# 1. ÍNDICE E INGESTA
# ---------------------------------------------------------------------------
def crear_indice():
    campos = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True),
        SimpleField(name="nombre_archivo", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="blob_name", type=SearchFieldDataType.String),
        SearchableField(
            name="descripcion",
            type=SearchFieldDataType.String,
            analyzer_name="en.microsoft",
        ),
        SearchField(
            name="etiquetas",
            type=SearchFieldDataType.Collection(SearchFieldDataType.String),
            searchable=True,
            filterable=True,
            facetable=True,
            analyzer_name="en.microsoft",
        ),
        SimpleField(
            name="num_personas",
            type=SearchFieldDataType.Int32,
            filterable=True,
            sortable=True,
        ),
        SearchField(
            name="vector_imagen",
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            vector_search_dimensions=1024,
            vector_search_profile_name="perfil-vectorial",
        ),
    ]

    vector_search = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="algoritmo-hnsw")],
        profiles=[
            VectorSearchProfile(
                name="perfil-vectorial",
                algorithm_configuration_name="algoritmo-hnsw",
            )
        ],
    )

    try:
        index_client.delete_index(INDEX_NAME)
        print(f"[INFO] Índice anterior '{INDEX_NAME}' eliminado.")
    except ResourceNotFoundError:
        pass

    indice = SearchIndex(name=INDEX_NAME, fields=campos, vector_search=vector_search)
    index_client.create_or_update_index(indice)
    print(f"[OK] Índice '{INDEX_NAME}' creado con lematización en inglés.")


def obtener_vector_imagen(image_bytes: bytes) -> list[float]:
    url = (
        f"{VISION_ENDPOINT}/computervision/retrieval:vectorizeImage"
        "?api-version=2024-02-01&model-version=2023-04-15"
    )
    headers = {
        "Ocp-Apim-Subscription-Key": VISION_KEY,
        "Content-Type": "application/octet-stream",
    }
    resp = requests.post(url, headers=headers, data=image_bytes, timeout=30)
    resp.raise_for_status()
    return resp.json()["vector"]


def obtener_vector_texto(texto_busqueda: str) -> list[float]:
    url = (
        f"{VISION_ENDPOINT}/computervision/retrieval:vectorizeText"
        "?api-version=2024-02-01&model-version=2023-04-15"
    )
    headers = {
        "Ocp-Apim-Subscription-Key": VISION_KEY,
        "Content-Type": "application/json",
    }
    resp = requests.post(url, headers=headers, json={"text": texto_busqueda}, timeout=30)
    resp.raise_for_status()
    return resp.json()["vector"]


def analizar_imagen(image_bytes: bytes) -> dict:
    resultado = vision_client.analyze(
        image_data=image_bytes,
        visual_features=[
            VisualFeatures.CAPTION,
            VisualFeatures.DENSE_CAPTIONS,
            VisualFeatures.TAGS,
            VisualFeatures.OBJECTS,
            VisualFeatures.PEOPLE,
        ],
    )

    frases_desc = []
    if resultado.caption and resultado.caption.text:
        frases_desc.append(resultado.caption.text.strip())

    if getattr(resultado, "dense_captions", None):
        for dc in resultado.dense_captions.list:
            texto_dc = dc.text.strip()
            if dc.confidence >= 0.55 and texto_dc not in frases_desc:
                frases_desc.append(texto_dc)

    descripcion_completa = ". ".join(frases_desc)

    etiquetas = set()
    if resultado.tags:
        for tag in resultado.tags.list:
            if tag.confidence >= 0.45:
                etiquetas.add(tag.name.lower())
    if resultado.objects:
        for obj in resultado.objects.list:
            for tag in obj.tags:
                if tag.confidence >= 0.45:
                    etiquetas.add(tag.name.lower())

    num_personas = 0
    if resultado.people:
        num_personas = sum(1 for p in resultado.people.list if p.confidence >= 0.75)

    vector = obtener_vector_imagen(image_bytes)

    return {
        "descripcion": descripcion_completa,
        "etiquetas": sorted(etiquetas),
        "num_personas": num_personas,
        "vector_imagen": vector,
    }


def ingestar_carpeta(ruta_carpeta: str):
    ruta_limpia = ruta_carpeta.strip().strip('"').strip("'")
    path_carpeta = Path(ruta_limpia)

    if not path_carpeta.is_absolute() and not path_carpeta.exists():
        path_carpeta = Path(__file__).resolve().parent / path_carpeta

    if not path_carpeta.exists() or not path_carpeta.is_dir():
        print(f"[ERROR] No existe la carpeta: '{path_carpeta.resolve()}'")
        return

    container_client = blob_service.get_container_client(CONTAINER_NAME)
    if not container_client.exists():
        container_client.create_container()

    # Consultar qué archivos ya existen en Blob Storage para no repetirlos
    ya_subidas = set(container_client.list_blob_names())

    extensiones = {".jpg", ".jpeg", ".png", ".webp"}
    archivos = [
        f for f in path_carpeta.iterdir()
        if f.is_file() and f.suffix.lower() in extensiones and f.name not in ya_subidas
    ]

    if not archivos:
        print("[INFO] No hay imágenes nuevas en la carpeta; todas están ya indexadas en Azure.")
        return
    
    documentos = []
    for ruta in archivos:
        print(f"Procesando: {ruta.name} ...")
        image_bytes = ruta.read_bytes()

        content_type = "image/png" if ruta.suffix.lower() == ".png" else "image/jpeg"
        blob_client = container_client.get_blob_client(ruta.name)
        blob_client.upload_blob(
            image_bytes,
            overwrite=True,
            content_settings=ContentSettings(content_type=content_type),
        )

        metadatos = analizar_imagen(image_bytes)
        doc_id = base64.urlsafe_b64encode(ruta.name.encode("utf-8")).decode("ascii")

        documentos.append(
            {
                "id": doc_id,
                "nombre_archivo": ruta.name,
                "blob_name": ruta.name,
                "descripcion": metadatos["descripcion"],
                "etiquetas": metadatos["etiquetas"],
                "num_personas": metadatos["num_personas"],
                "vector_imagen": metadatos["vector_imagen"],
            }
        )
        print(f"   -> Personas (>=75%): {metadatos['num_personas']} | {metadatos['descripcion']}")
        time.sleep(6.5)

    search_client.upload_documents(documents=documentos)
    print(f"[OK] {len(documentos)} imágenes indexadas.")


# ---------------------------------------------------------------------------
# 2. LENGUAJE NATURAL: EXTRACCIÓN DE COLORES, ATRIBUTOS OBLIGATORIOS Y NEGACIONES
# ---------------------------------------------------------------------------
ALIAS_PERSONAS = {
    "person", "people", "persona", "personas", "gente", "nadie",
    "humano", "humanos", "conductor", "conductores", "peaton", "peatones",
}

COLORES_ES_EN = {
    "rojo": "red", "roja": "red", "rojos": "red", "rojas": "red",
    "azul": "blue", "azules": "blue",
    "negro": "black", "negra": "black", "negros": "black", "negras": "black",
    "blanco": "white", "blanca": "white", "blancos": "white", "blancas": "white",
    "gris": "gray", "grises": "gray",
    "verde": "green", "verdes": "green",
    "amarillo": "yellow", "amarilla": "yellow", "amarillos": "yellow", "amarillas": "yellow",
    "marron": "brown", "marrón": "brown", "marrones": "brown",
    "naranja": "orange", "naranjas": "orange",
    "rosa": "pink", "rosas": "pink",
    "morado": "purple", "morada": "purple", "violeta": "purple",
    "plateado": "silver", "plateada": "silver", "plata": "silver",
}

ATRIBUTOS_OBLIGATORIOS_ES_EN = {
    "aire libre": "outdoor",
    "exterior": "outdoor",
    "exteriores": "outdoor",
    "interior": "indoor",
    "interiores": "indoor",
    "animal": "animal",
    "animales": "animal",
    "perro": "dog",
    "perros": "dog",
    "gato": "cat",
    "gatos": "cat",
    "caballo": "horse",
    "caballos": "horse",
    "nieve": "snow",
    "playa": "beach",
    "montaña": "mountain",
    "montañas": "mountain",
    "noche": "night",
    "ciudad": "city",
}


def traducir_lote_azure(textos: list[str]) -> list[str]:
    if not textos:
        return []
    if not TRANSLATOR_KEY:
        return textos

    url = f"{TRANSLATOR_ENDPOINT}/translate"
    params = {"api-version": "3.0", "from": "es", "to": "en"}
    headers = {
        "Ocp-Apim-Subscription-Key": TRANSLATOR_KEY,
        "Ocp-Apim-Subscription-Region": TRANSLATOR_REGION,
        "Content-Type": "application/json",
        "X-ClientTraceId": str(uuid.uuid4()),
    }
    cuerpo = [{"text": t} for t in textos]

    resp = requests.post(url, params=params, headers=headers, json=cuerpo, timeout=15)
    resp.raise_for_status()
    return [item["translations"][0]["text"] for item in resp.json()]


def normalizar_etiqueta_en(texto_en: str) -> str:
    t = texto_en.strip().lower()
    t = re.sub(r"^(?:a|an|the)\s+", "", t)
    excepciones_s = {"grass", "glass", "bus", "asphalt", "outdoors", "indoors"}
    if t not in excepciones_s and len(t) > 3:
        if t.endswith("ies"):
            t = t[:-3] + "y"
        elif t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
    return t


def limpiar_muletillas_consulta(frase: str) -> str:
    patron_inicio = re.compile(
        r"^(?:quiero|busco|búscame|necesito|muéstrame|dame|encuentra)\s+"
        r"(?:una\s+foto\s+de|una\s+imagen\s+de|fotos\s+de|imágenes\s+de|un|una|el|la)?\s*",
        flags=re.IGNORECASE,
    )
    return patron_inicio.sub("", frase).strip()


def extraer_obligatorios_positivos(frase_es: str) -> tuple[list[str], list[str]]:
    """
    Detecta colores y atributos clave en la parte positiva de la frase
    para forzarlos mediante filtros OData exactos.
    Devuelve (colores_en, otros_obligatorios_en).
    """
    texto_min = frase_es.lower()
    colores_en = []
    otros_en = []

    for palabra_es, tag_en in COLORES_ES_EN.items():
        if re.search(rf"\b{re.escape(palabra_es)}\b", texto_min):
            colores_en.append(tag_en)

    for expr_es, tag_en in ATRIBUTOS_OBLIGATORIOS_ES_EN.items():
        if re.search(rf"\b{re.escape(expr_es)}\b", texto_min):
            otros_en.append(tag_en)

    return list(dict.fromkeys(colores_en)), list(dict.fromkeys(otros_en))


def interpretar_lenguaje_natural(frase_libre: str) -> tuple[str, list[str], list[str], list[str]]:
    """
    Devuelve:
      - consulta_positiva_en: frase en inglés para búsqueda híbrida
      - colores_en: filtros de color estrictos
      - otros_obligatorios_en: filtros positivos adicionales (outdoor, animal, etc.)
      - exclusiones_en: filtros negativos ('sin personas', etc.)
    """
    exclusiones_es = []
    hay_exclusion_personas = False

    patron_negacion = re.compile(
        r"(?:,|\s+y\s+|\s+pero\s+)?\b(?:sin|libre\s+de|libres\s+de|excepto|menos|que\s+no\s+tenga|que\s+no\s+haya|donde\s+no\s+haya|no)\s+([^,.;]+)",
        flags=re.IGNORECASE,
    )

    def extraer_negacion(match: re.Match) -> str:
        nonlocal hay_exclusion_personas
        bloque_negativo = match.group(1)
        partes = re.split(r"\s*(?:,|\bni\b|\by\b|\bo\b)\s*", bloque_negativo)
        for item in partes:
            limpio = item.strip().lower()
            if not limpio:
                continue
            if limpio in ALIAS_PERSONAS:
                hay_exclusion_personas = True
            else:
                exclusiones_es.append(limpio)
        return ""

    frase_positiva_es = patron_negacion.sub(extraer_negacion, frase_libre).strip(" ,.;")
    frase_positiva_es = limpiar_muletillas_consulta(frase_positiva_es)

    colores_en, otros_obligatorios_en = extraer_obligatorios_positivos(frase_positiva_es)

    indices_a_traducir = []
    textos_a_traducir = []

    if frase_positiva_es:
        indices_a_traducir.append("positiva")
        textos_a_traducir.append(frase_positiva_es)

    for excl in exclusiones_es:
        indices_a_traducir.append("exclusion")
        textos_a_traducir.append(excl)

    traducidos = traducir_lote_azure(textos_a_traducir)

    consulta_positiva_en = ""
    exclusiones_en = ["person"] if hay_exclusion_personas else []

    for tipo, texto_en in zip(indices_a_traducir, traducidos):
        if tipo == "positiva":
            consulta_positiva_en = texto_en
        else:
            exclusiones_en.append(normalizar_etiqueta_en(texto_en))

    return (
        consulta_positiva_en,
        colores_en,
        otros_obligatorios_en,
        list(dict.fromkeys(exclusiones_en)),
    )


# ---------------------------------------------------------------------------
# 3. FILTROS ODATA, BÚSQUEDA EN DOS NIVELES Y DIAGNÓSTICO
# ---------------------------------------------------------------------------
def construir_filtro_odata(
    incluir: list[str] | None = None,
    excluir: list[str] | None = None,
) -> str | None:
    condiciones = []

    for tag in incluir or []:
        t = tag.strip().lower().replace("'", "''")
        if not t:
            continue
        if t in ALIAS_PERSONAS:
            condiciones.append("num_personas gt 0")
        elif t in {"gray", "grey"}:
            condiciones.append("(etiquetas/any(t: t eq 'gray') or etiquetas/any(t: t eq 'grey'))")
        else:
            condiciones.append(f"etiquetas/any(t: t eq '{t}')")

    for tag in excluir or []:
        t = tag.strip().lower().replace("'", "''")
        if not t:
            continue
        if t in ALIAS_PERSONAS:
            condiciones.append("num_personas eq 0")
        elif t in {"gray", "grey"}:
            condiciones.append(
                "(not etiquetas/any(t: t eq 'gray') and not etiquetas/any(t: t eq 'grey'))"
            )
        else:
            condiciones.append(f"not etiquetas/any(t: t eq '{t}')")

    return " and ".join(condiciones) if condiciones else None


def generar_url_sas(blob_name: str, minutos: int = 15) -> str:
    sas = generate_blob_sas(
        account_name=STORAGE_ACCOUNT,
        container_name=CONTAINER_NAME,
        blob_name=blob_name,
        account_key=STORAGE_KEY,
        permission=BlobSasPermissions(read=True),
        expiry=datetime.now(timezone.utc) + timedelta(minutes=minutos),
    )
    return f"https://{STORAGE_ACCOUNT}.blob.core.windows.net/{CONTAINER_NAME}/{blob_name}?{sas}"


def mostrar_resultados(lista_resultados: list[dict], total_coincidencias: int | None = None):
    for idx, res in enumerate(lista_resultados, start=1):
        url_sas = generar_url_sas(res["blob_name"], minutos=15)
        print(f"\n#{idx} Archivo: {res['nombre_archivo']} (Score RRF: {res['@search.score']:.4f})")
        print(f"   Descripción IA : {res['descripcion']}")
        print(f"   Personas detec.: {res['num_personas']}")
        print(f"   Etiquetas      : {', '.join(res['etiquetas'][:15])}")
        print(f"   URL segura SAS : {url_sas}")

    mostradas = len(lista_resultados)
    if total_coincidencias is not None and total_coincidencias > mostradas:
        print(f"\nTotal de imágenes encontradas: {total_coincidencias} (mostrando las {mostradas} más relevantes).")
    else:
        print(f"\nTotal de imágenes encontradas: {mostradas}.")


def ejecutar_consulta_azure(
    texto: str | None,
    vector_queries: list | None,
    filtro_odata: str | None,
    top: int,
) -> tuple[list[dict], int | None]:
    resultados = search_client.search(
        search_text=texto if texto else "*",
        vector_queries=vector_queries,
        filter=filtro_odata,
        select=["nombre_archivo", "blob_name", "descripcion", "etiquetas", "num_personas"],
        top=top,
        include_total_count=True,
    )
    total = resultados.get_count()
    return list(resultados), total


def buscar(
    texto: str | None = None,
    ruta_imagen_referencia: str | None = None,
    incluir: list[str] | None = None,
    incluir_respaldo: list[str] | None = None,
    excluir: list[str] | None = None,
    top: int = 10,
):
    filtro_estricto = construir_filtro_odata(incluir=incluir, excluir=excluir)

    if not texto and not ruta_imagen_referencia and not filtro_estricto:
        raise ValueError("Debes indicar un texto, una imagen de referencia o un filtro.")

    if ruta_imagen_referencia:
        img_bytes = Path(ruta_imagen_referencia).read_bytes()
        vector_queries = [
            VectorizedQuery(
                vector=obtener_vector_imagen(img_bytes),
                k_nearest_neighbors=20,
                fields="vector_imagen",
            )
        ]
        search_text = None
    elif texto:
        vector_queries = [
            VectorizedQuery(
                vector=obtener_vector_texto(texto),
                k_nearest_neighbors=20,
                fields="vector_imagen",
            )
        ]
        search_text = texto
    else:
        vector_queries = None
        search_text = "*"

    print(f"Filtro OData estricto : {filtro_estricto or 'Ninguno'}")
    encontrados, total = ejecutar_consulta_azure(search_text, vector_queries, filtro_estricto, top)

    if encontrados:
        mostrar_resultados(encontrados, total)
        return

    print("\n[Sin coincidencia exacta 100 %] Ninguna imagen cumple todas las condiciones a la vez.")

    if incluir_respaldo is not None and set(incluir or []) != set(incluir_respaldo):
        filtro_color = construir_filtro_odata(incluir=incluir_respaldo, excluir=excluir)
        print(f"Buscando coincidencias parciales respetando color y exclusiones ({filtro_color or 'Ninguno'})...")
        parciales, total_parcial = ejecutar_consulta_azure(search_text, vector_queries, filtro_color, top)
        if parciales:
            mostrar_resultados(parciales, total_parcial)
            return

    print("\nTotal de imágenes encontradas: 0.")

    # Nivel 2: Si había filtros extra además del color, probar manteniendo solo color + exclusiones
    if incluir_respaldo is not None and set(incluir or []) != set(incluir_respaldo):
        filtro_color = construir_filtro_odata(incluir=incluir_respaldo, excluir=excluir)
        print(f"Buscando coincidencias parciales respetando color y exclusiones ({filtro_color or 'Ninguno'})...")
        parciales = ejecutar_consulta_azure(search_text, vector_queries, filtro_color, top)
        if parciales:
            mostrar_resultados(parciales)
            return

    print("No hay imágenes en el repositorio que cumplan los criterios básicos.")


def inspeccionar_indice():
    resultados = search_client.search(
        search_text="*",
        select=["nombre_archivo", "descripcion", "etiquetas", "num_personas"],
        top=50,
    )
    total = 0
    print("\n--- CONTENIDO ACTUAL DEL ÍNDICE ---")
    for doc in resultados:
        total += 1
        print(f"\n• {doc['nombre_archivo']} | Personas: {doc['num_personas']}")
        print(f"  Desc     : {doc['descripcion']}")
        print(f"  Etiquetas: {', '.join(doc['etiquetas'])}")
    print(f"\nTotal documentos indexados: {total}")


# ---------------------------------------------------------------------------
# 4. MENÚ INTERACTIVO EN CONSOLA
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    while True:
        print("\n=== BUSCADOR MULTIMODAL AZURE ===")
        print("1. Crear/actualizar índice")
        print("2. Subir e indexar carpeta local")
        print("3. Buscar por texto técnico + filtros manuales (en inglés)")
        print("4. Buscar por imagen de referencia (parecidas a una foto)")
        print("5. Buscar en lenguaje natural (frase libre en español)")
        print("6. Diagnosticar índice (ver qué detectó la IA en cada foto)")
        print("0. Salir")

        opcion = input("\nElige una opción: ").strip()

        if opcion == "1":
            crear_indice()

        elif opcion == "2":
            carpeta = input("Ruta de la carpeta [./imagenes]: ").strip() or "./imagenes"
            ingestar_carpeta(carpeta)

        elif opcion == "3":
            consulta = input("¿Qué buscas? (en inglés, ej. 'red car outdoors with animals'): ").strip()
            inc_raw = input("Etiquetas obligatorias separadas por coma (Enter para omitir): ").strip()
            exc_raw = input("Etiquetas a EXCLUIR separadas por coma (ej. 'person, snow' o Enter): ").strip()

            incluir = [x.strip() for x in inc_raw.split(",") if x.strip()]
            excluir = [x.strip() for x in exc_raw.split(",") if x.strip()]
            buscar(texto=consulta, incluir=incluir, excluir=excluir, top=3)

        elif opcion == "4":
            ruta_ref = input("Ruta de la imagen de referencia (ej. ./ejemplo.jpg): ").strip()
            exc_raw = input("Etiquetas a EXCLUIR separadas por coma (ej. 'person' o Enter): ").strip()
            excluir = [x.strip() for x in exc_raw.split(",") if x.strip()]
            buscar(ruta_imagen_referencia=ruta_ref, excluir=excluir, top=3)

        elif opcion == "5":
            frase = input(
                "\nDescribe la imagen que buscas en español\n"
                "(ej. 'un coche rojo, al aire libre, con animales y sin personas'): "
            ).strip()
            if frase:
                consulta_en, colores_en, otros_en, exclusiones = interpretar_lenguaje_natural(frase)
                todos_obligatorios = list(dict.fromkeys(colores_en + otros_en))
                print(f"\nBúsqueda semántica EN : '{consulta_en or '(solo filtro)'}'")
                print(f"Filtros obligatorios  : {todos_obligatorios or 'Ninguno'}")
                print(f"Exclusiones extraídas : {exclusiones or 'Ninguna'}")
                buscar(
                    texto=consulta_en,
                    incluir=todos_obligatorios,
                    incluir_respaldo=colores_en,
                    excluir=exclusiones,
                    top=3,
                )

        elif opcion == "6":
            inspeccionar_indice()

        elif opcion == "0":
            break