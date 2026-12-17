"""Pruebas de particiones, claves, selección y preservación de evidencia.

python tests/test_catalog_exploration.py --manifest RUTA_AL_MANIFIESTO_F001
"""

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("exploration", ROOT / "scripts/catalogo/explorar_fuente.py")
exploration = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(exploration)
MANIFEST = None


def record(row, **values):
    defaults = {field: None for field in exploration.EXCERPT_FIELDS}
    defaults.update({"CODIGO": str(row), "PRODUCTO": "BUJE"})
    defaults.update(values)
    return {"source_id": "F-001", "sheet": "Hoja Principal", "row": row, "values": defaults}


class ExplorationRulesTests(unittest.TestCase):
    def test_keys_preserve_identity_characters(self):
        key = exploration.comparison_key
        self.assertEqual(key("  buje\t delantero "), "BUJE DELANTERO")
        self.assertEqual(key("ＡＢＣ"), "ABC")
        for left, right in [("21", "00021"), ("21", "21(P)"), ("21/R", "21-R"), ("CAÑO", "CANO")]:
            self.assertNotEqual(key(left), key(right))

    def test_missing_does_not_include_zero_boolean_or_spaces(self):
        self.assertTrue(exploration.is_missing(None))
        self.assertTrue(exploration.is_missing(""))
        for value in [0, False, "0", "S", "N", " "]:
            self.assertFalse(exploration.is_missing(value))
        self.assertEqual(exploration.bucket(None), exploration.bucket(""))
        self.assertNotEqual(exploration.bucket(None), exploration.bucket("SIN DATO"))

    def test_description_relations_are_exclusive(self):
        cases = [(None, "missing"), ("", "missing"), (" ", "whitespace_only"),
                 ("BUJE", "same_raw"), (" buje ", "same_key"),
                 ("BUJE DELANTERO", "contains_name"), ("MEDIDA ESPECIAL", "different_text")]
        for description, expected in cases:
            with self.subTest(description=description):
                self.assertEqual(exploration.description_relation({"PRODUCTO": "BUJE", "DESCRIPCION": description}), expected)

    def test_partitions_overlap_and_originals(self):
        records = [record(2, CODIGO="21", PROVEEDOR="P1"),
                   record(3, CODIGO="00021", PROVEEDOR="P1", MARCA="M1", DESCRIPCION="BUJE"),
                   record(4, CODIGO="21(P)", PROVEEDOR=None, MARCA="M1", RUBRO="R1", DESCRIPCION=" buje "),
                   record(5, CODIGO="21/R", PROVEEDOR="SIN DATO", DESCRIPCION="")]
        before = deepcopy(records)
        report, _ = exploration.build_map(records)
        self.assertEqual(records, before)
        self.assertEqual(report["records"], 4)
        self.assertEqual(report["names"]["exact_repeated"]["rows_in_groups"], 4)
        self.assertEqual(sum(r["count"] for r in report["crosses"]["PROVEEDOR_MARCA"]), 4)
        self.assertEqual(len(report["segments"]["PROVEEDOR"]), 3)
        self.assertEqual(report["missing_breakdown"]["DESCRIPCION"], {"null": 1, "empty_text": 1, "whitespace_only": 0})
        # Varias señales pueden pertenecer a una misma fila; no forman una partición.
        self.assertGreater(sum(r["count"] for r in report["overlapping_patterns"]), 4)
        codes = report["codes"]["CODIGO"]["exclusive_formats"]
        self.assertEqual(sum(r["count"] for r in codes), 4)

    def test_examples_are_deterministic_cover_groups_and_keep_reasons(self):
        records = [record(i, PROVEEDOR="P" + str(i % 3), MARCA="M" + str(i % 4), RUBRO=None if i % 2 else "R") for i in range(2, 32)]
        patterns = {"common": records, "rare": records[:3]}
        selected = exploration.select_examples(records, patterns)
        reversed_selection = exploration.select_examples(list(reversed(records)), {key: list(reversed(value)) for key, value in patterns.items()})
        self.assertEqual(selected, reversed_selection)
        self.assertEqual(len({(r["sheet"], r["row"]) for r in selected["records"]}), selected["unique_records"])
        reasons = [reason for r in selected["records"] for reason in r["selection_reasons"]]
        self.assertEqual(sum(r.get("pattern") == "common" for r in reasons), 5)
        self.assertEqual(sum(r.get("pattern") == "rare" for r in reasons), 3)
        for field in exploration.SEGMENTS:
            for key in exploration.segment_groups(records, field):
                label = exploration.bucket_label(key)
                self.assertEqual(sum(r.get("kind") == "segment" and r.get("field") == field and r.get("missing") == label["missing"] and r.get("value") == label["value"] for r in reasons), 2)

    def test_detail_signals_count_rows_not_repeated_occurrences(self):
        records = [record(2, PRODUCTO="ENGRANAJE Z31 Z31 20 MM", DESCRIPCION="Z31"), record(3, PRODUCTO="BUJE")]
        rules, hits, evidence = exploration.detail_patterns(records)
        self.assertEqual(len(hits["teeth_notation"]), 1)
        self.assertIn("explicit_measure_unit", rules)
        for item in evidence:
            for fragment in item["fragments"]:
                self.assertEqual(item["original_value"][fragment["start"]:fragment["end"]], fragment["text"])

    def test_detail_requires_review_before_any_source_or_output_access(self):
        with self.assertRaisesRegex(exploration.ExplorationError, "revisión"):
            exploration.run(Path("does-not-exist.json"), "detalle")

    def test_product_keeps_measure_context_and_code_boundaries(self):
        item = record(2, **{"CODIGO": "21", "CODIGO EXTERNO": "00021",
                            "PRODUCTO": 'BUJE EMB.10 MM L80MM TURØ77MM NPT 1 3/4" Z33/36 MOD. NUEVO/N.H. 00021 21,50'})
        fragments = exploration.product_fragments(item)
        self.assertEqual([f["text"] for f in fragments["medida"]], ["10 MM", "L80MM", "Ø77MM", '1 3/4"'])
        self.assertEqual([f["text"] for f in fragments["referencia_propia"]], ["00021"])
        self.assertEqual(fragments["referencia_propia"][0]["fields"], ["CODIGO EXTERNO"])
        self.assertEqual(fragments["dientes_estrias"][0]["text"], "Z33/36")
        self.assertEqual(fragments["modelo"][0]["text"], "MOD. NUEVO")
        for group in fragments.values():
            for fragment in group:
                self.assertEqual(item["values"]["PRODUCTO"][fragment["start"]:fragment["end"]], fragment["text"])
        self.assertNotIn("medida", exploration.product_fragments(record(3, PRODUCTO="BUJE 16 X 2,50 X 40")))

    def test_product_evaluation_excludes_development_names(self):
        records = [record(i, PRODUCTO=f"BUJE {i} MM") for i in range(2, 27)]
        records.append(record(27, PRODUCTO="  buje   2 mm "))
        report, sample = exploration.build_product(records, {("F-001", "Hoja Principal", 2)})
        _, repeat = exploration.build_product(records, {("F-001", "Hoja Principal", 2)})
        self.assertEqual(sample, repeat)
        self.assertEqual(report["records"], 26)
        development = {exploration.comparison_key(r["values"]["PRODUCTO"]) for r in sample["development"]}
        for example in sample["evaluation"]:
            self.assertNotIn(exploration.comparison_key(example["values"]["PRODUCTO"]), development)
        measure_hits = [e for e in sample["evaluation"] if e["rule"] == "medida" and e["detected"]]
        self.assertEqual(len(measure_hits), 10)

    def test_detail_keeps_crosses_and_suffixes_as_evidence(self):
        records = [
            record(2, **{"CODIGO": "21", "CODIGO EXTERNO": "21", "PRODUCTO": "VARILLA"}),
            record(3, **{"CODIGO": "00021", "CODIGO EXTERNO": "21", "PRODUCTO": "EXTREMO"}),
            record(4, **{"CODIGO": "21(P)", "CODIGO EXTERNO": "otro", "PRODUCTO": "VARILLA"}),
            record(5, **{"CODIGO": "22", "CODIGO EXTERNO": "22"}),
            record(6, **{"CODIGO": "AB-2", "CODIGO EXTERNO": "AB-2"}),
            record(7, **{"CODIGO": "23", "CODIGO EXTERNO": " ab-2 "}),
        ]
        snapshot = deepcopy(records)
        report, examples = exploration.build_detail(records)
        groups = {g["key"]: g for g in report["reference_groups"]}
        self.assertNotIn("22", groups)
        self.assertEqual(groups["21"]["signals"]["exact_cross_row_pairs"], 1)
        self.assertEqual(groups["AB-2"]["signals"]["exact_cross_row_pairs"], 0)
        self.assertEqual(groups["AB-2"]["signals"]["auxiliary_only_cross_row_pairs"], 1)
        self.assertEqual({r["values"]["CODIGO"] for r in groups["21"]["records"]}, {"21", "00021"})
        self.assertEqual([r["values"]["CODIGO"] for r in report["suffix_groups"][0]["records"]], ["21", "21(P)"])
        self.assertEqual(report["code_comparison"]["totals"]["leading_zero_only"], 1)
        self.assertEqual(records, snapshot)
        self.assertTrue(all("PROVEEDOR" not in r["values"] for r in examples["records"]))
        self.assertTrue(all(reason["kind"] == "pattern" for r in examples["records"] for reason in r["selection_reasons"]))

    def test_tampered_or_wrong_source_review_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            result = base / "mapa.json"
            result.write_text(json.dumps({"block": "mapa", "source_sha256": "a" * 64}), encoding="utf-8")
            review = base / "revision.json"
            receipt = {"status": "reviewed", "source_sha256": "a" * 64,
                       "decision_reference": "fixture only", "map_result_path": "mapa.json", "map_result_sha256": "b" * 64}
            review.write_text(json.dumps(receipt), encoding="utf-8")
            with self.assertRaisesRegex(exploration.ExplorationError, "corresponde"):
                exploration.review_receipt(review, base, "a" * 64)
            receipt["map_result_sha256"] = exploration.inventory.sha256(result)
            review.write_text(json.dumps(receipt), encoding="utf-8")
            accepted, _ = exploration.review_receipt(review, base, "a" * 64)
            self.assertEqual(accepted, receipt)
            with self.assertRaisesRegex(exploration.ExplorationError, "fuente"):
                exploration.review_receipt(review, base, "c" * 64)


class ExplorationIntegrationTests(unittest.TestCase):
    def setUp(self):
        if MANIFEST is None:
            self.skipTest("Indicar --manifest para ejecutar integración.")
        self.temp = tempfile.TemporaryDirectory(prefix="catalogo-exploracion-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.manifest = self.base / "manifest.json"
        metadata = json.loads(MANIFEST.read_text(encoding="utf-8"))
        for relative in ("manifest.json", metadata["inventory_path"], metadata["archive_path"]):
            target = self.base / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((MANIFEST.parent / relative).read_bytes())

    def test_real_map_reconciles_examples_and_repeats_without_touching_stage1(self):
        protected = [p for p in self.base.rglob("*") if p.is_file()]
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in protected}
        directory, result, selection = exploration.run(self.manifest, "mapa")
        report = result["report"]
        self.assertEqual(report["records"], 12507)
        self.assertEqual(report["names"]["exact_repeated"]["groups"], 426)
        self.assertEqual(report["names"]["exact_repeated"]["rows_in_groups"], 1670)
        self.assertEqual(report["missing_counts"]["MARCA"], 2945)
        self.assertEqual(len(report["segments"]["PROVEEDOR"]), 54)
        files_before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in directory.iterdir()}
        again, result2, selection2 = exploration.run(self.manifest, "mapa")
        self.assertEqual((directory, result, selection), (again, result2, selection2))
        self.assertEqual(files_before, {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in directory.iterdir()})
        self.assertEqual(before, {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in protected})
        archive_path = json.loads(self.manifest.read_text(encoding="utf-8"))["archive_path"]
        archive = self.base / archive_path
        import openpyxl
        with archive.open("rb") as stream:
            book = openpyxl.load_workbook(stream, read_only=True)
            try:
                headers = [cell.value for cell in next(book.active.iter_rows())]
                by_row = {r["row"]: r for r in selection["records"]}
                checked = 0
                for row_index, values in enumerate(book.active.iter_rows(values_only=True), 1):
                    if row_index in by_row:
                        source_values = dict(zip(headers, values))
                        self.assertEqual(by_row[row_index]["values"], {field: source_values.get(field) for field in exploration.EXCERPT_FIELDS})
                        checked += 1
                self.assertEqual(checked, selection["unique_records"])
            finally:
                book.close()

    def test_incompatible_baseline_rejected_before_outputs(self):
        path = self.base / "inventario.json"
        content = json.loads(path.read_text(encoding="utf-8"))
        content["sheets"][0]["rows_after_header"] -= 1
        path.write_text(json.dumps(content), encoding="utf-8")
        with self.assertRaisesRegex(exploration.ExplorationError, "etapa 1"):
            exploration.run(self.manifest, "mapa")
        self.assertFalse((self.base / "etapa-02").exists())

    def test_changed_source_hash_and_external_path_rejected(self):
        metadata = json.loads(self.manifest.read_text(encoding="utf-8"))
        metadata["sha256"] = "0" * 64
        self.manifest.write_text(json.dumps(metadata), encoding="utf-8")
        with self.assertRaisesRegex(exploration.ExplorationError, "huella"):
            exploration.run(self.manifest, "mapa")
        external = self.base.parent / "outside-catalog-test.tmp"
        with self.assertRaises((exploration.ExplorationError, FileNotFoundError)):
            exploration.contained_file(self.base, "../" + external.name)
        self.assertFalse((self.base / "etapa-02").exists())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    MANIFEST = args.manifest.resolve(strict=True) if args.manifest else None
    unittest.main(argv=[__file__], verbosity=2)
