"""Verificación de integridad con la fuente real F-001, siempre sobre copias.

Uso: python tests/test_catalog_inventory.py --source RUTA_AL_EXCEL
"""

import argparse
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("inventory", ROOT / "scripts/catalogo/inventariar_fuente.py")
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)
SOURCE = None
DIGEST = "6188ec5d8952098514e46354ce14c4cd481141e252d5cd0788423e56436644ea"


class InventoryIntegrityTests(unittest.TestCase):
    def setUp(self):
        if SOURCE is None:
            self.skipTest("Indicar --source con la fuente F-001 para la verificación de integración.")
        self.temp = tempfile.TemporaryDirectory(prefix="catalogo-inventario-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / SOURCE.name
        self.source.write_bytes(SOURCE.read_bytes())
        self.storage = self.root / "resguardo"

    def run_inventory(self, expected=DIGEST):
        return inventory.inventory_source(self.source, "F-001", expected, self.storage)

    def test_reconcile_and_repeat_without_modifying_any_evidence(self):
        original_bytes = self.source.read_bytes()
        directory, report = self.run_inventory()
        sheet = report["sheets"][0]
        self.assertEqual(len(report["sheets"]), 1)
        self.assertEqual(sheet["name"], "Hoja Principal")
        self.assertEqual(sheet["rows_after_header"], 12507)
        self.assertEqual(sheet["physical_rows"], 12508)
        self.assertEqual(sheet["nonempty_rows_after_header"], 12507)
        self.assertEqual(sheet["blank_rows_after_header"], 0)
        self.assertEqual(len(sheet["columns"]), 22)
        self.assertEqual(sheet["columns"][0]["types"], {"texto": 12507})
        self.assertEqual(sheet["columns"][0]["text_zero_prefix"], 156)
        self.assertEqual(sheet["columns"][19]["types"], {"fecha_hora": 12216})
        self.assertEqual([c["missing"] for c in sheet["columns"]],
                         [0, 0, 0, 12174, 12507, 0, 0, 2945, 0, 2230, 12507,
                          0, 0, 1932, 0, 0, 0, 0, 11964, 291, 0, 0])
        # Conteo independiente del lector tipado: filas y celdas físicas OOXML.
        with zipfile.ZipFile(self.source) as package:
            xml = ET.fromstring(package.read("xl/worksheets/sheet1.xml"))
        ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        physical_rows = xml.findall("s:sheetData/s:row", ns)
        self.assertEqual(len(physical_rows), sheet["physical_rows"])
        self.assertEqual(len(physical_rows[0].findall("s:c", ns)), len(sheet["columns"]))
        before = {p.relative_to(directory): (p.read_bytes(), p.stat().st_mtime_ns)
                  for p in directory.rglob("*") if p.is_file()}
        repeated_directory, repeated_report = self.run_inventory()
        after = {p.relative_to(directory): (p.read_bytes(), p.stat().st_mtime_ns)
                 for p in directory.rglob("*") if p.is_file()}
        self.assertEqual(repeated_directory, directory)
        self.assertEqual(repeated_report, report)
        self.assertEqual(before, after)
        self.assertEqual(self.source.read_bytes(), original_bytes)
        self.assertEqual((directory / "original" / self.source.name).read_bytes(), original_bytes)

    def test_wrong_source_hash_creates_no_archive(self):
        with self.assertRaises(inventory.InventoryError):
            self.run_inventory("0" * 64)
        self.assertFalse(self.storage.exists())
        self.assertEqual(inventory.sha256(self.source), DIGEST)

    def test_damaged_archive_is_rejected_without_replacement(self):
        directory, _ = self.run_inventory()
        archive = directory / "original" / self.source.name
        damaged = archive.read_bytes() + b"tampered-copy"
        archive.write_bytes(damaged)
        with self.assertRaises(inventory.InventoryError):
            self.run_inventory()
        self.assertEqual(archive.read_bytes(), damaged)
        self.assertEqual(inventory.sha256(self.source), DIGEST)

    def test_conflicting_report_is_not_overwritten(self):
        directory, _ = self.run_inventory()
        report_path = directory / "inventario.json"
        conflicting = json.dumps({"evidence": "changed"}).encode()
        report_path.write_bytes(conflicting)
        with self.assertRaises(inventory.InventoryError):
            self.run_inventory()
        self.assertEqual(report_path.read_bytes(), conflicting)
        self.assertEqual(inventory.sha256(self.source), DIGEST)

    def test_new_content_has_separate_version(self):
        first_dir, _ = self.run_inventory()
        first_manifest = (first_dir / "manifest.json").read_bytes()
        # Cambia solo metadatos del contenedor en una copia temporal de prueba.
        with zipfile.ZipFile(self.source, "a") as package:
            package.comment = b"test-version"
        next_digest = inventory.sha256(self.source)
        next_dir, next_report = self.run_inventory(next_digest)
        self.assertNotEqual(first_dir, next_dir)
        self.assertEqual(next_report["source_sha256"], next_digest)
        self.assertEqual((first_dir / "manifest.json").read_bytes(), first_manifest)
        self.assertEqual(inventory.sha256(first_dir / "original" / self.source.name), DIGEST)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    SOURCE = args.source.resolve(strict=True)
    if inventory.sha256(SOURCE) != DIGEST:
        parser.error("La fuente de integración no coincide con F-001.")
    unittest.main(argv=[__file__], verbosity=2)
