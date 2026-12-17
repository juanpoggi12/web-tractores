"""Pruebas de identidad, evidencia y búsqueda de las fichas de prueba."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/catalogo"))
from piloto_fichas import ExplorationError, build_card, measure, search_cards  # noqa: E402


def row(number, code, product, external=None):
    return {"source_id": "F-001", "sheet": "Hoja Principal", "row": number,
            "estrato": "identidad", "valores": {"CODIGO": code, "CODIGO EXTERNO": external,
                                                   "PRODUCTO": product}}


class PilotTests(unittest.TestCase):
    def test_internal_code_and_shared_reference_use_different_matches(self):
        rows = [row(2, "21", "VARILLA", "21"), row(3, "00021", "EXTREMO", "21")]
        review = {"2": {}, "3": {}}
        queries = [{"fila": 2, "texto": "varilla", "modo": "nombre"},
                   {"fila": 3, "texto": "extremo", "modo": "nombre"}]
        cards, metrics = measure(rows, review, queries, {})
        self.assertEqual([r["codigo"]["valor"] for r in search_cards(cards, "codigo", "00021")], ["00021"])
        self.assertEqual([r["codigo"]["valor"] for r in search_cards(cards, "codigo_externo", "21")], ["21", "00021"])
        self.assertTrue(all(q["unico_correcto"] for q in metrics["codigo"]))
        self.assertEqual(metrics["externo_compartido"], [{"referencia": "21", "filas": [2, 3], "correcto": True}])

    def test_observed_attributes_are_literal_and_pending_stays_empty(self):
        fixture = row(2, "07/B", "BUJE L80MM Z6")
        review = {"tipo": "buje", "tipo_fragmento": "BUJE",
                  "atributos": [["medida", "PRODUCTO", "L80MM", "observado", "Medida escrita."],
                                ["conteo", "PRODUCTO", "Z6", "pendiente", "Dientes o estrías."]]}
        card = build_card(fixture, review, {})
        self.assertEqual(card["atributos"][0]["valor"], "L80MM")
        self.assertIsNone(card["atributos"][1]["valor"])
        self.assertIsNone(card["aplicacion_validada"])
        review["atributos"][0][2] = "81MM"
        with self.assertRaises(ExplorationError):
            build_card(fixture, review, {})

    def test_alias_depends_on_literal_fragment_and_reviewed_type(self):
        aliases = {"SELECT. CBIO": ["eje", "selector cambio"]}
        fixture = row(2, "123", "EJE SELECT. CBIO")
        typed = build_card(fixture, {"tipo": "eje", "tipo_fragmento": "EJE"}, aliases)
        unknown = build_card(fixture, {}, aliases)
        self.assertEqual(typed["nombre_legible"]["valor"], "EJE SELECT. CBIO")
        self.assertEqual(typed["alias_busqueda"][0]["evidencia"]["fragmento"], "SELECT. CBIO")
        self.assertEqual(search_cards([typed, unknown], "nombre", "eje selector cambio"), [typed])

    def test_generic_result_keeps_both_identical_titles(self):
        rows = [row(2, "21", "EJE DE CAJA"), row(3, "21(P)", "EJE DE CAJA")]
        queries = [{"fila": i, "texto": "eje de caja", "modo": "generico", "alternativas": [2, 3]} for i in (2, 3)]
        _, metrics = measure(rows, {"2": {}, "3": {}}, queries, {})
        self.assertTrue(all(q["correcto"] for q in metrics["nombre"]))
        self.assertEqual(metrics["nombre"][0]["resultado"], [2, 3])


if __name__ == "__main__":
    unittest.main(verbosity=2)
