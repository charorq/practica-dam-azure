"""Taxonomia unificada y reprocesado seguro de imagenes ya almacenadas.

Uso desde la carpeta del proyecto:
    python dam_azure_etiquetas_v2.py
    python dam_azure_etiquetas_v2.py --limit 3 --confirm

Sin --confirm solo muestra cuantas imagenes se seleccionarian. Para probar
un reprocesado real de pocas imagenes, usa --limit antes de confirmar.
"""

from __future__ import annotations

import argparse
import base64
import importlib
import re
import time
import unicodedata
from pathlib import Path
from typing import Any


# etiqueta canonica: (categoria, alias en ingles y espanol)
TAXONOMIA: dict[str, tuple[str, tuple[str, ...]]] = {
    "red": ("color", ("red", "rojo", "roja", "rojos", "rojas")),
    "blue": ("color", ("blue", "azul", "azules")),
    "black": ("color", ("black", "negro", "negra", "negros", "negras")),
    "white": ("color", ("white", "blanco", "blanca", "blancos", "blancas")),
    "gray": ("color", ("gray", "grey", "gris", "grises")),
    "green": ("color", ("green", "verde", "verdes")),
    "yellow": ("color", ("yellow", "amarillo", "amarilla", "amarillos", "amarillas")),
    "brown": ("color", ("brown", "marron", "marrones")),
    "orange": ("color", ("orange", "naranja", "naranjas")),
    "pink": ("color", ("pink", "rosa", "rosas")),
    "purple": ("color", ("purple", "morado", "morada", "violeta")),
    "silver": ("color", ("silver", "plateado", "plateada", "plata")),
    "outdoor": ("scene", ("outdoor", "outdoors", "aire libre", "exterior", "exteriores")),
    "indoor": ("scene", ("indoor", "indoors", "interior", "interiores")),
    "animal": ("object", ("animal", "animales")),
    "dog": ("animal", ("dog", "dogs", "perro", "perros")),
    "cat": ("animal", ("cat", "cats", "gato", "gatos")),
    "horse": ("animal", ("horse", "horses", "caballo", "caballos")),
    "zebra": ("animal", ("zebra", "zebras", "cebra", "cebras")),
    "deer": ("animal", ("deer", "ciervo", "ciervos")),
    "bird": ("animal", ("bird", "birds", "pajaro", "pajaros", "ave", "aves")),
    "person": ("object", ("person", "people", "persona", "personas", "humano", "humanos",
                          "conductor", "conductores", "peaton", "peatones")),
    "car": ("object", ("car", "cars", "coche", "coches", "auto", "autos")),
    "sports car": ("object", ("sports car", "sports cars", "coche deportivo",
                              "coches deportivos")),
    "supercar": ("object", ("supercar", "supercars")),
    "truck": ("object", ("truck", "trucks", "camion", "camiones")),
    "van": ("object", ("van", "vans", "furgoneta", "furgonetas")),
    "suv": ("object", ("suv", "suvs")),
    "road": ("scene", ("road", "roads", "carretera", "carreteras")),
    "street": ("scene", ("street", "streets", "calle", "calles")),
    "beach": ("scene", ("beach", "beaches", "playa", "playas")),
    "mountain": ("scene", ("mountain", "mountains", "montana", "montanas")),
    "snow": ("weather", ("snow", "nieve")),
    "city": ("scene", ("city", "cities", "ciudad", "ciudades")),
    "night": ("lighting", ("night", "nighttime", "at night", "de noche", "noche",
                           "nocturno", "nocturna", "nocturnos", "nocturnas")),
    "rain": ("weather", ("rain", "rainy", "raining", "rainfall", "lluvia", "lluvioso",
                         "lluviosa", "lloviendo", "bajo la lluvia")),
    "monochrome": ("style", ("monochrome", "monochromatic", "grayscale", "greyscale",
                             "black and white", "en blanco y negro", "blanco y negro",
                             "blanca y negra", "monocromo", "monocroma", "monocromatica")),
}


def _normalizar_texto(texto: str) -> str:
    sin_acentos = unicodedata.normalize("NFKD", texto.casefold())
    ascii_texto = sin_acentos.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", ascii_texto).strip()


def _crear_mapa_aliases() -> dict[str, str]:
    mapa: dict[str, str] = {}
    for canonica, (_, alias) in TAXONOMIA.items():
        mapa[_normalizar_texto(canonica)] = canonica
        for termino in alias:
            mapa[_normalizar_texto(termino)] = canonica
    return mapa


_ALIAS_A_ETIQUETA = _crear_mapa_aliases()
_ALIAS_ORDENADOS = sorted(_ALIAS_A_ETIQUETA, key=len, reverse=True)
_PATRONES_ALIAS = tuple(
    (
        re.compile(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])"),
        _ALIAS_A_ETIQUETA[alias],
    )
    for alias in _ALIAS_ORDENADOS
)


def normalizar_etiqueta(etiqueta: str) -> str:
    """Devuelve la etiqueta canonica o normaliza una etiqueta desconocida."""
    texto = _normalizar_texto(etiqueta)
    if texto in _ALIAS_A_ETIQUETA:
        return _ALIAS_A_ETIQUETA[texto]

    palabras = texto.split()
    if len(palabras) == 1 and len(texto) > 3:
        if texto.endswith("ies"):
            texto = texto[:-3] + "y"
        elif texto.endswith("s") and not texto.endswith(("ss", "us")):
            texto = texto[:-1]
    return _ALIAS_A_ETIQUETA.get(texto, texto)


def extraer_etiquetas_concepto(texto: str) -> list[str]:
    """Extrae conceptos canonicos de una descripcion o consulta positiva."""
    normalizado = _normalizar_texto(texto)
    etiquetas = {
        canonica
        for patron, canonica in _PATRONES_ALIAS
        if patron.search(normalizado)
    }
    if "monochrome" in etiquetas:
        etiquetas.difference_update({"black", "white"})
    return sorted(etiquetas)


def categoria_etiqueta(etiqueta: str) -> str | None:
    """Devuelve la dimension semantica de una etiqueta conocida."""
    canonica = normalizar_etiqueta(etiqueta)
    concepto = TAXONOMIA.get(canonica)
    return concepto[0] if concepto else None


def _cargar_backend() -> Any:
    """Importa la aplicacion existente solo cuando se necesita acceder a Azure."""
    return importlib.import_module("dam_azure")


def analizar_imagen(image_bytes: bytes, backend: Any | None = None) -> dict[str, Any]:
    """Analiza una imagen y devuelve metadatos compatibles con el indice actual."""
    if backend is None:
        backend = _cargar_backend()

    resultado = backend.vision_client.analyze(
        image_data=image_bytes,
        visual_features=[
            backend.VisualFeatures.CAPTION,
            backend.VisualFeatures.DENSE_CAPTIONS,
            backend.VisualFeatures.TAGS,
            backend.VisualFeatures.OBJECTS,
            backend.VisualFeatures.PEOPLE,
        ],
    )

    frases: list[str] = []
    frases_vistas: set[str] = set()

    def agregar_frase(texto: str | None) -> None:
        if not texto:
            return
        limpia = texto.strip().rstrip(".")
        clave = _normalizar_texto(limpia)
        if clave and clave not in frases_vistas:
            frases_vistas.add(clave)
            frases.append(limpia)

    if resultado.caption:
        agregar_frase(resultado.caption.text)

    dense_captions = getattr(resultado, "dense_captions", None)
    if dense_captions:
        for caption in dense_captions.list:
            if caption.confidence >= 0.60:
                agregar_frase(caption.text)

    descripcion = ". ".join(frases)
    etiquetas: set[str] = set()
    etiquetas_ruido = {
        "outdoor", "indoors", "ground", "grass", "sky", "standing",
        "sitting", "walking", "mammal", "terrestrial animal",
        "land vehicle", "vehicle", "transport",
    }

    def agregar_etiqueta(nombre: str) -> None:
        canonica = normalizar_etiqueta(nombre)
        if canonica and canonica not in etiquetas_ruido:
            etiquetas.add(canonica)

    if resultado.tags:
        for tag in resultado.tags.list:
            if tag.confidence >= 0.60:
                agregar_etiqueta(tag.name)

    if resultado.objects:
        for objeto in resultado.objects.list:
            for tag in objeto.tags or []:
                if tag.confidence >= 0.55:
                    agregar_etiqueta(tag.name)

    etiquetas.update(extraer_etiquetas_concepto(descripcion))

    num_personas = 0
    if resultado.people:
        num_personas = sum(
            1 for persona in resultado.people.list if persona.confidence >= 0.75
        )

    return {
        "descripcion": descripcion,
        "etiquetas": sorted(etiquetas),
        "num_personas": num_personas,
        "vector_imagen": backend.obtener_vector_imagen(image_bytes),
    }


def _subir_lote(backend: Any, documentos: list[dict[str, Any]]) -> list[str]:
    resultados = backend.search_client.merge_or_upload_documents(documents=documentos)
    if len(resultados) != len(documentos):
        raise RuntimeError(
            f"Azure AI Search devolvio {len(resultados)} resultados para "
            f"{len(documentos)} documentos."
        )

    fallos = []
    for documento, resultado in zip(documentos, resultados):
        if not resultado.succeeded:
            fallos.append(
                f"{documento['nombre_archivo']}: "
                f"{resultado.error_message or 'fallo de indexacion sin detalle'}"
            )
    return fallos


def reprocesar_blobs(
    *,
    confirmar: bool = False,
    limite: int | None = None,
    pausa_segundos: float = 6.5,
) -> dict[str, int]:
    """Reanaliza los blobs de imagen y actualiza sus documentos existentes."""
    if limite is not None and limite < 1:
        raise ValueError("El limite debe ser mayor que cero.")
    if pausa_segundos < 0:
        raise ValueError("La pausa no puede ser negativa.")

    backend = _cargar_backend()
    container = backend.blob_service.get_container_client(backend.CONTAINER_NAME)
    extensiones = {".jpg", ".jpeg", ".png", ".webp"}
    nombres = sorted(
        blob.name for blob in container.list_blobs()
        if Path(blob.name).suffix.lower() in extensiones
    )
    if limite is not None:
        nombres = nombres[:limite]

    if not confirmar:
        print(f"[SIMULACION] Se seleccionarian {len(nombres)} imagenes.")
        print("Para escribir cambios en Azure, vuelve a ejecutar con --confirm.")
        return {"seleccionadas": len(nombres), "procesadas": 0, "fallidas": 0}

    fallos: list[str] = []
    procesadas = 0
    lote: list[dict[str, Any]] = []
    tamano_lote = 10

    for posicion, nombre in enumerate(nombres, start=1):
        print(f"[{posicion}/{len(nombres)}] Procesando {nombre}...")
        image_bytes = container.get_blob_client(nombre).download_blob().readall()
        metadatos = analizar_imagen(image_bytes, backend)
        doc_id = base64.urlsafe_b64encode(nombre.encode("utf-8")).decode("ascii")
        lote.append(
            {
                "id": doc_id,
                "nombre_archivo": nombre,
                "blob_name": nombre,
                "descripcion": metadatos["descripcion"],
                "etiquetas": metadatos["etiquetas"],
                "num_personas": metadatos["num_personas"],
                "vector_imagen": metadatos["vector_imagen"],
            }
        )
        procesadas += 1

        if len(lote) >= tamano_lote or posicion == len(nombres):
            fallos.extend(_subir_lote(backend, lote))
            lote.clear()

        if pausa_segundos and posicion < len(nombres):
            time.sleep(pausa_segundos)

    resultado = {
        "seleccionadas": len(nombres),
        "procesadas": procesadas,
        "fallidas": len(fallos),
    }
    print(
        f"[RESUMEN] {procesadas} procesadas; "
        f"{len(fallos)} documentos con errores de indexacion."
    )
    for fallo in fallos:
        print(f"[ERROR] {fallo}")
    if fallos:
        raise RuntimeError(
            f"Fallaron {len(fallos)} documentos; revisa los errores anteriores."
        )
    return resultado


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Normaliza etiquetas y reprocesa imagenes ya almacenadas en Azure."
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Ejecuta el analisis y actualiza documentos en Azure AI Search.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        help="Limita el reprocesado a las primeras N imagenes (util para una prueba).",
    )
    parser.add_argument(
        "--delay-seconds",
        type=float,
        default=6.5,
        help="Pausa entre imagenes; por defecto 6.5 segundos.",
    )
    args = parser.parse_args()
    reprocesar_blobs(
        confirmar=args.confirm,
        limite=args.limit,
        pausa_segundos=args.delay_seconds,
    )


if __name__ == "__main__":
    main()
