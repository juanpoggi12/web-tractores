"""Resguardo exacto e inventario agregado; nunca modifica el libro de origen.

Requiere openpyxl, disponible en el Python del runtime de Codex.
Los archivos comerciales y resultados quedan fuera de Git, en data/catalogo/.
"""

import argparse
from collections import Counter
from datetime import date, datetime, time, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import zipfile
from xml.etree import ElementTree as ET

import openpyxl
from openpyxl.utils import get_column_letter


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_TYPES = {"s": "texto", "inlineStr": "texto", "n": "numero", "d": "fecha_hora",
              "b": "booleano", "f": "formula", "e": "error"}


class InventoryError(Exception):
    """Una precondición falló; no se autoriza reemplazar evidencia existente."""


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def serialize(value):
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    return value


def inventory_workbook(path, source_id, digest):
    """Solo agrega observaciones; conserva referencias por hoja/fila/columna."""
    path = Path(path)
    ns = {"p": "http://schemas.openxmlformats.org/package/2006/relationships"}
    with zipfile.ZipFile(path) as package:
        names = package.namelist()
        external_relationships = 0
        for name in names:
            if name.endswith(".rels"):
                relations = ET.fromstring(package.read(name))
                external_relationships += sum(
                    item.get("TargetMode") == "External"
                    for item in relations.findall("p:Relationship", ns)
                )
        package_info = {
            "real_format": "OOXML",
            "contains_macros": any(name.lower().endswith("vbaproject.bin") for name in names),
            "media_files": sum(name.startswith("xl/media/") and not name.endswith("/") for name in names),
            "external_relationships": external_relationships,
        }

    report = {"schema_version": 1, "source_id": source_id, "source_sha256": digest,
              "package": package_info, "sheets": []}
    with path.open("rb") as stream:
        workbook = openpyxl.load_workbook(stream, read_only=True, data_only=False, keep_links=True)
        try:
            report["external_workbook_links"] = len(workbook._external_links)
            for sheet in workbook:
                declared = {"rows": sheet.max_row, "columns": sheet.max_column}
                # Recorre el contenido físico, incluso si la dimensión declarada es incorrecta.
                sheet.reset_dimensions()
                columns = []
                record_rows = nonempty_rows = blank_rows = formula_cells = error_cells = 0
                last_data_row = last_data_column = 0
                max_physical_row = 0
                for row_index, row in enumerate(sheet.iter_rows(), 1):
                    max_physical_row = row_index
                    while len(columns) < len(row):
                        index = len(columns)
                        columns.append({"position": index + 1, "letter": get_column_letter(index + 1),
                                        "header": None, "header_cell_type": None,
                                        "null": record_rows, "empty_text": 0, "whitespace_only": 0,
                                        "types": Counter(), "distinct": set(),
                                        "text_zero_prefix": 0, "min_date": None, "max_date": None})
                    if row_index == 1:
                        for index, cell in enumerate(row):
                            columns[index]["header"] = serialize(cell.value)
                            columns[index]["header_cell_type"] = cell.data_type
                        continue
                    record_rows += 1
                    has_content = False
                    for index, column in enumerate(columns):
                        cell = row[index] if index < len(row) else None
                        value = cell.value if cell is not None else None
                        if value is None:
                            column["null"] += 1
                            continue
                        column["types"][DATA_TYPES.get(cell.data_type, cell.data_type)] += 1
                        if value == "":
                            column["empty_text"] += 1
                            continue
                        has_content = True
                        last_data_row = row_index
                        last_data_column = max(last_data_column, index + 1)
                        column["distinct"].add((type(value).__name__, str(serialize(value))))
                        if isinstance(value, str):
                            column["whitespace_only"] += bool(value) and not value.strip()
                            column["text_zero_prefix"] += bool(re.match(r"^0\d", value))
                        if isinstance(value, (datetime, date)):
                            text = serialize(value)
                            column["min_date"] = min(column["min_date"] or text, text)
                            column["max_date"] = max(column["max_date"] or text, text)
                        formula_cells += cell.data_type == "f"
                        error_cells += cell.data_type == "e"
                    nonempty_rows += has_content
                    blank_rows += not has_content
                for column in columns:
                    column["missing"] = column["null"] + column["empty_text"]
                    column["nonempty"] = record_rows - column["missing"]
                    column["distinct_nonempty"] = len(column.pop("distinct"))
                    column["types"] = dict(sorted(column["types"].items()))
                report["sheets"].append({
                    "name": sheet.title, "state": sheet.sheet_state,
                    "declared_dimensions": declared, "header_row": 1,
                    "physical_rows": max_physical_row, "rows_after_header": record_rows,
                    "nonempty_rows_after_header": nonempty_rows,
                    "blank_rows_after_header": blank_rows,
                    "last_nonempty_data_row": last_data_row,
                    "last_nonempty_data_column": last_data_column,
                    "formula_cells_after_header": formula_cells,
                    "error_cells_after_header": error_cells, "columns": columns,
                })
        finally:
            workbook.close()
    return report


def ensure_json(path, payload):
    """No reemplaza un informe diferente ni vuelve a escribir uno idéntico."""
    if path.exists():
        if json.loads(path.read_text(encoding="utf-8")) != payload:
            raise InventoryError(f"El resultado existente difiere; conservar y revisar: {path}")
        return
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")


def inventory_source(source, source_id, expected_sha256, storage_root):
    source = Path(source).resolve(strict=True)
    storage_root = Path(storage_root).resolve()
    if not re.fullmatch(r"F-\d{3,}", source_id):
        raise InventoryError("El identificador debe tener formato F-001.")
    if not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
        raise InventoryError("Se necesita una huella SHA-256 de 64 caracteres hexadecimales.")
    if not source.is_file():
        raise InventoryError("La fuente debe ser un archivo.")
    if sha256(source) != expected_sha256:
        raise InventoryError("La fuente no coincide con la huella esperada; no se genera ni reemplaza el resguardo.")

    version_dir = storage_root / source_id / expected_sha256
    original_dir = version_dir / "original"
    original_dir.mkdir(parents=True, exist_ok=True)
    archive = original_dir / source.name
    if archive.exists():
        if sha256(archive) != expected_sha256:
            raise InventoryError("El resguardo existente no coincide; no se sobrescribe.")
    else:
        # Copia temporal verificada y publicación sin sobrescribir archivos existentes.
        descriptor, temp_name = tempfile.mkstemp(prefix=".resguardo-", dir=original_dir)
        try:
            with source.open("rb") as incoming, os.fdopen(descriptor, "wb") as outgoing:
                shutil.copyfileobj(incoming, outgoing)
            if sha256(Path(temp_name)) != expected_sha256:
                raise InventoryError("La fuente cambió durante la copia; resguardo rechazado.")
            os.link(temp_name, archive)
        finally:
            Path(temp_name).unlink(missing_ok=True)

    report = inventory_workbook(archive, source_id, expected_sha256)
    if sha256(archive) != expected_sha256 or sha256(source) != expected_sha256:
        raise InventoryError("La integridad cambió durante la lectura; inventario rechazado.")
    manifest_path = version_dir / "manifest.json"
    manifest = {"schema_version": 1, "source_id": source_id, "sha256": expected_sha256,
                "original_filename": source.name, "bytes": archive.stat().st_size,
                "archive_path": archive.relative_to(version_dir).as_posix(),
                "inventory_path": "inventario.json", "real_format": report["package"]["real_format"],
                "exported_at": None}
    if manifest_path.exists():
        previous = json.loads(manifest_path.read_text(encoding="utf-8"))
        for key, value in manifest.items():
            if previous.get(key) != value:
                raise InventoryError(f"El manifiesto existente difiere en {key}; no se sobrescribe.")
        manifest = previous
    else:
        manifest["archived_at_utc"] = datetime.now(timezone.utc).isoformat()
    ensure_json(version_dir / "inventario.json", report)
    ensure_json(manifest_path, manifest)
    return version_dir, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--expected-sha256", required=True)
    args = parser.parse_args()
    try:
        directory, report = inventory_source(args.source, args.source_id, args.expected_sha256,
                                             PROJECT_ROOT / "data" / "catalogo")
    except (InventoryError, OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"source_id": args.source_id, "sha256": args.expected_sha256,
                      "directory": str(directory), "sheets": len(report["sheets"]),
                      "nonempty_rows_after_header": sum(s["nonempty_rows_after_header"] for s in report["sheets"])},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
