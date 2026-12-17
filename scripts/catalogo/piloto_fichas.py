"""Prepara muestras y mide fichas locales de F-001."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys
import unicodedata

from explorar_fuente import (
    ExplorationError, comparison_key, digest_json, identity, inventory, is_missing,
    locator, read_source,
)

SEED = "F-001-piloto-3-v1"
STRATA = ("identidad", "nombre_repetido", "atributo", "ambiguo", "descripcion", "claro")
SOURCE_FIELDS = ("CODIGO", "CODIGO EXTERNO", "PRODUCTO", "MARCA", "RUBRO", "DESCRIPCION")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def rank(value):
    return digest_json([SEED, value])


def sample_rows(records, detail, product, reviewed_product):
    indexed = {identity(r): r for r in records}
    names = {key: comparison_key(r["values"]["PRODUCTO"]) for key, r in indexed.items()}
    relation_groups = [
        {identity(member) for member in group["records"]}
        for group in detail["reference_groups"] + detail["suffix_groups"]
    ]
    related = defaultdict(set)
    for group in relation_groups:
        for key in group:
            related[key].update(group)

    unavailable, prior_names = set(), set()
    round_results = {}
    signals = defaultdict(set)
    for row in product["fragment_evidence"]:
        for signal in row["signals"]:
            signals[signal].add(identity(row))
    strong = set(related)
    repeated = [g for g in detail["repeated_names"]["items"] if g["count"] > 1]
    repeated_keys = {identity(r) for g in repeated for r in g["records"]}
    ambiguous = {identity(r) for r in reviewed_product["evaluation_reviews"]
                 if r["lectura"] in ("ambiguo", "fragmento_incorrecto")}
    descriptions = defaultdict(set)
    for row in reviewed_product["description_reviews"]:
        descriptions[row["lectura"]].add(identity(row))

    for round_name in ("ajuste", "evaluacion"):
        selected, selected_names = {}, set()

        def eligible(key):
            return (key in indexed and key not in unavailable and key not in selected
                    and names[key] not in prior_names and names[key] not in selected_names)

        def add(keys, stratum, reason):
            for key in keys:
                record = indexed[key]
                selected[key] = {**locator(record), "estrato": stratum, "motivo": reason,
                                 "valores": {f: record["values"].get(f) for f in SOURCE_FIELDS}}
                selected_names.add(names[key])

        def pick(keys, limit, stratum, reason):
            added = 0
            for key in sorted(set(keys), key=rank):
                if limit == added:
                    break
                if eligible(key):
                    add([key], stratum, reason)
                    added += 1
            if limit != added:
                raise ExplorationError(f"El estrato {stratum} solo cubre {added} de {limit} filas ({reason}).")

        def pair(groups, stratum, reason, excluded=()):
            for group in sorted(groups, key=lambda g: rank(g["key"])):
                available = [identity(row) for row in group["records"]
                             if eligible(identity(row)) and identity(row) not in excluded]
                if len(available) >= 2:
                    add(sorted(available, key=rank)[:2], stratum, reason)
                    return
            raise ExplorationError(f"No hay pares disponibles para {reason}.")

        pair(detail["reference_groups"], "identidad", "referencia compartida")
        pair(detail["suffix_groups"], "identidad", "base de código con sufijo")
        pick((identity(r) for r in detail["code_comparison"]["discrepancies"] if identity(r) not in strong),
             1, "identidad", "diferencia de ceros iniciales")
        pair(repeated, "nombre_repetido", "nombre compartido", strong)
        pair(repeated, "nombre_repetido", "nombre compartido", strong)
        pick(repeated_keys - strong, 1, "nombre_repetido", "otra denominación repetida")
        for signal in ("medida", "rosca", "dientes_estrias", "orientacion", "juego_reparacion"):
            pick(signals[signal] - ambiguous - strong, 1, "atributo", signal)
        pick(ambiguous - strong, 5, "ambiguo", "interpretación ambigua o captura incompleta en 2B")
        for reason, count in (("aporta_dimensiones", 3), ("diferencia_de_codificacion", 1), ("descripcion_mas_corta", 1)):
            pick(descriptions[reason] - strong, count, "descripcion", reason)
        pick((key for key, name in names.items() if len(name.split()) >= 3 and key not in strong | repeated_keys | ambiguous
              and not re.search(r"\b(?:LISTA|FLETE|SERVICIO)\b", name)), 5, "claro", "control con nombre descriptivo")

        assert Counter(r["estrato"] for r in selected.values()) == dict.fromkeys(STRATA, 5)
        unavailable.update(selected)
        unavailable.update(other for key in selected for other in related[key])
        prior_names.update(selected_names)
        round_results[round_name] = list(selected.values())
    return round_results


def evidence(row, field, fragment=None):
    original = row["valores"][field]
    text = original if fragment is None else fragment
    if not isinstance(original, str) or not isinstance(text, str) or not text or text not in original:
        raise ExplorationError(f"La evidencia de {field} en la fila {row['row']} no es literal.")
    start = original.index(text)
    return {**locator(row), "campo": field, "fragmento": text, "inicio": start, "fin": start + len(text)}


def observed(row, field):
    value = row["valores"].get(field)
    return None if is_missing(value) else {"valor": value, "estado": "observado", "evidencia": evidence(row, field)}


def build_card(row, review, aliases):
    raw = row["valores"]["PRODUCTO"]
    name = " ".join(raw.split())
    search_aliases = []
    if review.get("tipo"):
        token = review["tipo_fragmento"]
        proposed_type = {"valor": review["tipo"], "estado": "provisional", "evidencia": evidence(row, "PRODUCTO", token)}
        for short, (kind, expansion) in aliases.items():
            match = re.search(r"(?<!\w)" + re.escape(short) + r"(?![^\W\d_])", raw)
            if kind == proposed_type["valor"] and match:
                search_aliases.append({"valor": expansion, "estado": "provisional",
                                       "evidencia": evidence(row, "PRODUCTO", match.group())})
    else:
        proposed_type = None

    attributes = []
    for label, field, fragment, status, note in review.get("atributos", []):
        if status not in ("observado", "pendiente"):
            raise ExplorationError(f"Estado inválido del atributo {label}.")
        attributes.append({"atributo": label, "valor": fragment if status == "observado" else None,
                           "estado": status, "evidencia": evidence(row, field, fragment), "nota": note})
    return {"id_piloto": locator(row), "estrato": row["estrato"],
            "codigo": observed(row, "CODIGO"), "codigo_externo": observed(row, "CODIGO EXTERNO"),
            "producto_original": observed(row, "PRODUCTO"), "descripcion_original": observed(row, "DESCRIPCION"),
            "marca_original": observed(row, "MARCA"), "rubro_original": observed(row, "RUBRO"),
            "nombre_legible": {"valor": name, "estado": "provisional" if name != raw else "observado",
                               "evidencia": evidence(row, "PRODUCTO")},
            "tipo_provisional": proposed_type, "alias_busqueda": search_aliases, "atributos": attributes,
            "aplicacion_validada": None, "pendiente": review.get("pendiente")}


def name_tokens(text):
    folded = unicodedata.normalize("NFKD", text.casefold())
    return set(re.findall(r"[^\W_]+", "".join(c for c in folded if not unicodedata.combining(c))))


def search_cards(cards, mode, query):
    if mode in ("codigo", "codigo_externo"):
        return [c for c in cards if c[mode] and c[mode]["valor"] == query]
    if mode not in ("nombre", "generico"):
        raise ExplorationError(f"Modo de búsqueda inválido: {mode}")
    words = name_tokens(query)
    matches = []
    for c in cards:
        title = c["nombre_legible"]["valor"]
        label = c["tipo_provisional"]["valor"] if c["tipo_provisional"] else ""
        aliases = " ".join(a["valor"] for a in c["alias_busqueda"])
        visible = name_tokens(f"{title} {label} {c['producto_original']['valor']} {aliases}")
        if words and words <= visible:
            matches.append((len(visible - words), c["id_piloto"]["row"], c))
    return [card for _, _, card in sorted(matches)]


def measure(rows, reviews, queries, aliases):
    by_row = {int(key): review for key, review in reviews.items()}
    expected = {r["row"] for r in rows}
    if expected != set(by_row):
        raise ExplorationError("Cada fila de la muestra debe tener una revisión.")
    cards = [build_card(r, by_row[r["row"]], aliases) for r in rows]
    code_results = []
    for card in cards:
        query = card["codigo"]["valor"]
        found = search_cards(cards, "codigo", query)
        code_results.append({"fila": card["id_piloto"]["row"], "codigo": query,
                             "unico_correcto": len(found) == 1 and found[0] == card})

    if len(queries) != len(rows) or {q["fila"] for q in queries} != expected:
        raise ExplorationError("Se requiere una consulta de nombre o genérica por ficha.")
    search_results = []
    for query in queries:
        if query["modo"] not in ("nombre", "generico") or not name_tokens(query["texto"]):
            raise ExplorationError("La consulta de piloto debe tener texto y modo de nombre o genérico.")
        found = [card["id_piloto"]["row"] for card in search_cards(cards, query["modo"], query["texto"])]
        if query["modo"] == "generico":
            alternatives = set(query["alternativas"])
            if len(alternatives) < 2 or query["fila"] not in alternatives or not alternatives <= expected:
                raise ExplorationError("Una consulta genérica debe incluir la fila y al menos otra alternativa de la muestra.")
            success = alternatives <= set(found)
        else:
            success = query["fila"] in found[:5]
        search_results.append({**query, "resultado": found, "correcto": success})

    shared = defaultdict(list)
    for card in cards:
        external = card["codigo_externo"]
        if external:
            shared[external["valor"]].append(card["id_piloto"]["row"])
    external_results = [{"referencia": value, "filas": group,
                         "correcto": set(group) == {c["id_piloto"]["row"] for c in search_cards(cards, "codigo_externo", value)}}
                        for value, group in sorted(shared.items()) if len(group) > 1]
    return cards, {"codigo": code_results, "nombre": search_results, "externo_compartido": external_results}


def prepare(manifest_path, detail_path, product_path, review_path):
    manifest, base, records, protected = read_source(manifest_path)
    for path in (detail_path, product_path, review_path):
        protected[str(Path(path))] = inventory.sha256(path)
    detail, product, reviewed_product = map(read_json, (detail_path, product_path, review_path))
    if (detail["block"], product["block"]) != ("detalle", "producto") or any(
            item["source_sha256"] != manifest["sha256"] for item in (detail, product, reviewed_product)):
        raise ExplorationError("Los análisis de entrada deben corresponder a la misma fuente.")
    if reviewed_product["results_sha256"] != inventory.sha256(product_path):
        raise ExplorationError("La revisión de PRODUCTO no coincide con su resultado.")
    samples = sample_rows(records, detail["report"], product["report"], reviewed_product)
    if any(inventory.sha256(Path(path)) != checksum for path, checksum in protected.items()):
        raise ExplorationError("La evidencia de origen cambió durante la selección.")
    run_id = digest_json({"source_sha256": manifest["sha256"], "seed": SEED, "script_sha256": inventory.sha256(Path(__file__)),
                          "evidence_sha256": [inventory.sha256(p) for p in (detail_path, product_path, review_path)]})
    directory = base / "etapa-03" / run_id
    directory.mkdir(parents=True, exist_ok=True)
    for name, rows in samples.items():
        inventory.ensure_json(directory / f"muestra-{name}.json", {
            "id_piloto": run_id, "source_sha256": manifest["sha256"], "ronda": name, "filas": rows,
        })
    return directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="comando", required=True)
    select = commands.add_parser("seleccionar")
    for arg in ("manifest", "detalle", "producto", "revision-producto"):
        select.add_argument(f"--{arg}", type=Path, required=True)
    evaluate = commands.add_parser("medir")
    for arg in ("muestra", "revision"):
        evaluate.add_argument(f"--{arg}", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.comando == "seleccionar":
            directory = prepare(args.manifest, args.detalle, args.producto, args.revision_producto)
            print(json.dumps({"directorio": str(directory)}, ensure_ascii=False))
        else:
            sample, review = map(read_json, (args.muestra, args.revision))
            if review["muestra_sha256"] != inventory.sha256(args.muestra):
                raise ExplorationError("La revisión no corresponde a la muestra indicada.")
            cards, metrics = measure(sample["filas"], review["fichas"], review["consultas"], review["alias"])
            version = review["version"]
            if not re.fullmatch(r"v[1-9]\d*", version) or sample["ronda"] not in ("ajuste", "evaluacion", "control"):
                raise ExplorationError("Ronda o versión inválida.")
            output = args.muestra.parent / f"medicion-{sample['ronda']}-{version}.json"
            inventory.ensure_json(output, {"version": version, "muestra_sha256": review["muestra_sha256"],
                                           "revision_sha256": inventory.sha256(args.revision), "fichas": cards, "metricas": metrics})
            print(json.dumps({"resultado": str(output), "fichas": len(cards)}, ensure_ascii=False))
    except (ExplorationError, inventory.InventoryError, OSError, KeyError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
