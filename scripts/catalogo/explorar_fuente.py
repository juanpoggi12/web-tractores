"""Exploración reproducible: mapa (2A) y detalle (2B, con revisión previa).

Solo lee la fuente. Los valores originales nunca se sustituyen por claves de
comparación. Los resultados comerciales se guardan junto a la fuente, fuera de Git.
"""

import argparse
from collections import Counter, defaultdict
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import re
import sys
import unicodedata

import openpyxl

HELPER_PATH = Path(__file__).with_name("inventariar_fuente.py")
_spec = importlib.util.spec_from_file_location("catalog_inventory", HELPER_PATH)
inventory = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(inventory)

SEGMENTS = ("PROVEEDOR", "MARCA", "RUBRO")
MISSING_FIELDS = ("MARCA", "RUBRO", "DESCRIPCION", "PROVEEDOR", "CODIGO EXTERNO")
EXCERPT_FIELDS = ("CODIGO", "PRODUCTO", "MARCA", "RUBRO", "PROVEEDOR", "CODIGO EXTERNO", "DESCRIPCION")
DETAIL_FIELDS = ("CODIGO", "CODIGO EXTERNO", "PRODUCTO", "DESCRIPCION", "MARCA")
PRODUCT_FIELDS = DETAIL_FIELDS + ("RUBRO", "SUB RUBRO")
CODE_FIELDS = ("CODIGO", "CODIGO EXTERNO")
VARIANT_SUFFIX = re.compile(r"(?:\((?:P|B)\)|/[RE])$")
CONFIG = {"schema_version": 1, "seed": "orlandini-etapa02-20261215", "examples_per_segment": 2,
          "examples_per_pattern": 5, "comparison_key": "NFKC-uppercase-trim-collapse-spaces",
          "description_relation_order": ["missing", "whitespace_only", "same_raw", "same_key", "contains_name", "different_text"]}


class ExplorationError(Exception):
    pass


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest_json(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def is_missing(value):
    return value is None or value == ""


def comparison_key(value):
    if is_missing(value):
        return ""
    if not isinstance(value, str):
        return canonical({"type": type(value).__name__, "value": inventory.serialize(value)})
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value).upper().strip())


def percentage(numerator, denominator):
    return round(100 * numerator / denominator, 6) if denominator else None


def bucket(value):
    # El marcador de ausencia no colisiona con ningún texto que parezca una etiqueta.
    return ("missing", "") if is_missing(value) else (type(value).__name__, canonical(inventory.serialize(value)))


def bucket_label(key):
    return {"missing": key[0] == "missing", "value": None if key[0] == "missing" else json.loads(key[1])}


def locator(record):
    return {k: record[k] for k in ("source_id", "sheet", "row")}


def identity(record):
    return record["source_id"], record["sheet"], record["row"]


def excerpt(record, fields=EXCERPT_FIELDS):
    return {**locator(record), "values": {k: record["values"].get(k) for k in fields}}


def description_relation(values):
    description = values.get("DESCRIPCION")
    name = values.get("PRODUCTO")
    if is_missing(description):
        return "missing"
    if isinstance(description, str) and not description.strip():
        return "whitespace_only"
    if description == name:
        return "same_raw"
    desc_key, name_key = comparison_key(description), comparison_key(name)
    if desc_key == name_key:
        return "same_key"
    if name_key and name_key in desc_key:
        return "contains_name"
    return "different_text"


def frequency(counter, denominator):
    return [{"value": value, "count": count, "denominator": denominator,
             "percent": percentage(count, denominator)}
            for value, count in sorted(counter.items(), key=lambda item: (-item[1], str(item[0])))]


def name_groups(records, normalized=False):
    groups = defaultdict(list)
    for record in records:
        value = record["values"].get("PRODUCTO")
        if not is_missing(value):
            key = comparison_key(value) if normalized else canonical([type(value).__name__, value])
            groups[key].append(record)
    repeated = []
    for key, group in groups.items():
        if len(group) > 1:
            repeated.append({"key": key if normalized else group[0]["values"]["PRODUCTO"],
                             "count": len(group), "records": [locator(r) for r in group]})
    return {"groups": len(repeated), "rows_in_groups": sum(g["count"] for g in repeated),
            "excess_rows": sum(g["count"] - 1 for g in repeated),
            "items": sorted(repeated, key=lambda g: (-g["count"], str(g["key"])))}


def code_profile(records, field):
    mutually_exclusive = Counter()
    markers = Counter({k: 0 for k in ("leading_zero", "space", "slash", "hyphen", "parentheses", "other_sign")})
    suffixes = {k: Counter() for k in ("parenthesized", "after_last_slash", "after_last_hyphen")}
    for record in records:
        value = record["values"].get(field)
        if is_missing(value):
            mutually_exclusive["missing"] += 1
            continue
        if not isinstance(value, str):
            mutually_exclusive["non_text"] += 1
            continue
        if re.fullmatch(r"[0-9]+", value):
            kind = "digits_only"
        elif value.isalpha():
            kind = "letters_only"
        elif value.isalnum():
            kind = "alphanumeric_without_separators"
        else:
            kind = "text_with_separators_or_signs"
        mutually_exclusive[kind] += 1
        markers["leading_zero"] += bool(re.match(r"^0\d", value))
        markers["space"] += bool(re.search(r"\s", value))
        markers["slash"] += "/" in value
        markers["hyphen"] += "-" in value
        markers["parentheses"] += "(" in value or ")" in value
        markers["other_sign"] += bool(re.search(r"[^\w\s/()\-]", value))
        match = re.search(r"(\([^()]+\))$", value)
        if match:
            suffixes["parenthesized"][match.group(1)] += 1
        for separator, label in (("/", "after_last_slash"), ("-", "after_last_hyphen")):
            if separator in value and value.rsplit(separator, 1)[1]:
                suffixes[label][value.rsplit(separator, 1)[1]] += 1
    n = len(records)
    return {"field": field, "exclusive_formats": frequency(mutually_exclusive, n),
            "overlapping_markers": frequency(markers, n),
            "suffixes": {key: frequency(value, n) for key, value in suffixes.items()}}


def segment_groups(records, field):
    groups = defaultdict(list)
    for record in records:
        groups[bucket(record["values"].get(field))].append(record)
    return groups


def segments_profile(records, field):
    n = len(records)
    rows = []
    for key, group in segment_groups(records, field).items():
        missing = {name: sum(is_missing(r["values"].get(name)) for r in group) for name in MISSING_FIELDS}
        rows.append({**bucket_label(key), "count": len(group), "denominator": n,
                     "percent": percentage(len(group), n), "missing_counts": missing,
                     "missing_denominator": len(group),
                     "missing_percent": {name: percentage(count, len(group)) for name, count in missing.items()},
                     "description_relations": dict(sorted(Counter(description_relation(r["values"]) for r in group).items()))})
    return sorted(rows, key=lambda item: (-item["count"], canonical(item["value"])))


def cross_profile(records, left, right):
    counts = Counter((bucket(r["values"].get(left)), bucket(r["values"].get(right))) for r in records)
    return [{"left": bucket_label(a), "right": bucket_label(b), "count": count,
             "denominator": len(records), "percent": percentage(count, len(records))}
            for (a, b), count in sorted(counts.items(), key=lambda item: (-item[1], canonical(item[0])))]


def map_patterns(records):
    repeated_keys = {g["key"] for g in name_groups(records)["items"]}
    patterns = defaultdict(list)
    for record in records:
        values = record["values"]
        name, code = values.get("PRODUCTO"), values.get("CODIGO")
        flags = {
            "repeated_exact_name": name in repeated_keys,
            "short_name_up_to_two_whitespace_tokens": bool(comparison_key(name)) and len(comparison_key(name).split()) <= 2,
            "name_contains_suspect_encoding_character": isinstance(name, str) and any(c in name for c in ("Ð", "�", "Ã", "Â")),
            "code_leading_zero": isinstance(code, str) and bool(re.match(r"^0\d", code)),
            "code_with_slash": isinstance(code, str) and "/" in code,
            "code_with_hyphen": isinstance(code, str) and "-" in code,
            "code_with_parentheses": isinstance(code, str) and ("(" in code or ")" in code),
            "different_description_text": description_relation(values) in ("contains_name", "different_text"),
        }
        for field in MISSING_FIELDS:
            flags["missing_" + field] = is_missing(values.get(field))
        for key, flag in flags.items():
            if flag:
                patterns[key].append(record)
    return dict(sorted(patterns.items()))


def select_examples(records, patterns, seed=CONFIG["seed"], *, segments=SEGMENTS, fields=EXCERPT_FIELDS):
    selected = {}
    def rank(record):
        return hashlib.sha256(canonical([seed, *identity(record)]).encode("utf-8")).hexdigest()
    def choose(group, count, reason):
        for record in sorted(group, key=lambda r: (rank(r), identity(r)))[:count]:
            key = identity(record)
            entry = selected.setdefault(key, {**excerpt(record, fields), "selection_reasons": []})
            entry["selection_reasons"].append(reason)
    for field in segments:
        for key, group in sorted(segment_groups(records, field).items()):
            choose(group, CONFIG["examples_per_segment"], {"kind": "segment", "field": field, **bucket_label(key)})
    for pattern, group in sorted(patterns.items()):
        choose(group, CONFIG["examples_per_pattern"], {"kind": "pattern", "pattern": pattern})
    result = [selected[key] for key in sorted(selected)]
    for entry in result:
        entry["selection_reasons"].sort(key=canonical)
    return {"purpose": "diagnostic_examples_not_error_rate_sample", "seed": seed,
            "unique_records": len(result), "records": result}


def build_map(records):
    n = len(records)
    if not n:
        raise ExplorationError("La fuente no tiene filas para explorar.")
    lengths, token_lengths, first_terms, bigrams = Counter(), Counter(), Counter(), Counter()
    for record in records:
        value = record["values"].get("PRODUCTO")
        if isinstance(value, str):
            lengths[len(value)] += 1
        tokens = comparison_key(value).split()
        token_lengths[len(tokens)] += 1
        if tokens:
            first_terms[tokens[0]] += 1
            bigrams.update(set(" ".join(pair) for pair in zip(tokens, tokens[1:])))
    patterns = map_patterns(records)
    report = {
        "records": n,
        "missing_counts": {field: sum(is_missing(r["values"].get(field)) for r in records) for field in MISSING_FIELDS},
        "missing_breakdown": {field: {
            "null": sum(r["values"].get(field) is None for r in records),
            "empty_text": sum(r["values"].get(field) == "" for r in records),
            "whitespace_only": sum(isinstance(r["values"].get(field), str) and bool(r["values"][field]) and not r["values"][field].strip() for r in records)
        } for field in MISSING_FIELDS},
        "segments": {field: segments_profile(records, field) for field in SEGMENTS},
        "crosses": {"PROVEEDOR_MARCA": cross_profile(records, "PROVEEDOR", "MARCA"),
                    "PROVEEDOR_RUBRO": cross_profile(records, "PROVEEDOR", "RUBRO")},
        "names": {"character_length_histogram": frequency(lengths, n),
                  "whitespace_token_histogram": frequency(token_lengths, n),
                  "first_terms": frequency(first_terms, n),
                  "adjacent_terms_row_frequency": frequency(bigrams, n),
                  "exact_repeated": name_groups(records), "key_repeated": name_groups(records, normalized=True)},
        "descriptions": frequency(Counter(description_relation(r["values"]) for r in records), n),
        "codes": {field: code_profile(records, field) for field in ("CODIGO", "CODIGO EXTERNO")},
        "overlapping_patterns": [{"pattern": name, "count": len(group), "denominator": n,
                                  "percent": percentage(len(group), n)} for name, group in patterns.items()],
    }
    validate_map(report)
    return report, select_examples(records, patterns)


def validate_map(report):
    n = report["records"]
    for table in [*report["segments"].values(), *report["crosses"].values(), report["descriptions"],
                  report["names"]["character_length_histogram"], report["names"]["whitespace_token_histogram"]]:
        if sum(row["count"] for row in table) != n:
            raise ExplorationError("Una partición no concilia con el total de filas.")
    for field, groups in report["segments"].items():
        for missing_field in MISSING_FIELDS:
            if sum(g["missing_counts"][missing_field] for g in groups) != report["missing_counts"][missing_field]:
                raise ExplorationError(f"Los faltantes por {field} no concilian.")
    for profile in report["codes"].values():
        if sum(row["count"] for row in profile["exclusive_formats"]) != n:
            raise ExplorationError("Los formatos de código no concilian.")


def detail_patterns(records):
    # Señales textuales solamente: ninguna captura se convierte en un atributo.
    rules = {
        "explicit_measure_unit": r'(?i)\d+(?:[.,/]\d+)?\s*(?:(?:MM|CM|PULG|BAR|PSI|AH|VOLT(?:S)?)\b|["″])',
        "teeth_notation": r"(?i)\bZ\s*[=:\-]?\s*\d+",
        "orientation_word": r"(?i)\b(?:DER\.?|DERECH\w*|IZQ\.?|IZQUIERD\w*)\b",
        "set_or_repair_word": r"(?i)\b(?:(?:JGO|JUEGO|KIT|REPARACI[ÓO]N)\b|REP\.)",
        "thread_notation": r"(?i)\b(?:ROSCA|UNF|UNC|NPT|BSP|ORFS)\b",
        "explicit_model_label": r"(?i)\b(?:MOD(?:ELO)?\.?)\s+[A-Z0-9][A-Z0-9/-]*",
        "abbreviation": r"(?i)\b(?:BBA|JGO|ENG|CALC|EMB|REP|DER|IZQ)\.",
        "administrative_word": r"(?i)\b(?:LISTA|FLETE|SERVICIO|DESCUENTO)\b",
        "slash_in_description_or_name": r"/",
        "parentheses_in_description_or_name": r"[()]",
        "suspect_encoding_character": r"[Ð�ÃÂ]",
    }
    hits = {key: [] for key in rules}
    evidence = []
    for record in records:
        for field in ("PRODUCTO", "DESCRIPCION"):
            value = record["values"].get(field)
            if not isinstance(value, str):
                continue
            for rule_id, pattern in rules.items():
                matches = list(re.finditer(pattern, value))
                if matches:
                    hits[rule_id].append(record)
                    evidence.append({**locator(record), "field": field, "pattern": rule_id,
                                     "original_value": value,
                                     "fragments": [{"text": m.group(), "start": m.start(), "end": m.end()} for m in matches]})
    return rules, {key: list({identity(r): r for r in group}.values()) for key, group in hits.items()}, evidence


def code_relation(internal, external):
    if is_missing(external):
        return "external_missing"
    if is_missing(internal):
        return "internal_missing"
    if bucket(internal) == bucket(external):
        return "exact"
    if comparison_key(external) and comparison_key(internal) == comparison_key(external):
        return "auxiliary_only"
    if (isinstance(internal, str) and isinstance(external, str)
            and re.fullmatch(r"[0-9]+", internal) and re.fullmatch(r"[0-9]+", external)
            and internal.lstrip("0") == external.lstrip("0")):
        return "leading_zero_only"
    return "different"


def compare_codes(records):
    totals = Counter()
    providers = defaultdict(Counter)
    discrepancies = []
    for record in records:
        values = record["values"]
        internal, external = (values.get(field) for field in CODE_FIELDS)
        relation = code_relation(internal, external)
        totals[relation] += 1
        provider = providers[bucket(values.get("PROVEEDOR"))]
        provider[relation] += 1
        provider["rows"] += 1
        if isinstance(internal, str):
            provider["digits_only"] += bool(re.fullmatch(r"[0-9]+", internal))
            provider["slash"] += "/" in internal
            provider["hyphen"] += "-" in internal
        if relation not in ("exact", "external_missing"):
            discrepancies.append({**excerpt(record, DETAIL_FIELDS), "relationship": relation,
                                  "provider_recorded": not is_missing(values.get("PROVEEDOR"))})
    return {"totals": dict(totals), "rows": len(records),
            "external_informed": len(records) - totals["external_missing"],
            "by_provider": [{**bucket_label(key), "counts": dict(counts)}
                            for key, counts in sorted(providers.items())],
            "discrepancies": discrepancies}


def reference_groups(records):
    """Agrupa señales por referencia y mantiene separadas las filas originales."""
    index = defaultdict(lambda: defaultdict(set))
    record_index = {identity(record): record for record in records}
    for loc, record in record_index.items():
        for field in CODE_FIELDS:
            value = record["values"].get(field)
            key = comparison_key(value)
            if key:
                index[key][(field, bucket(value))].add(loc)

    groups = []
    for key, raw_references in sorted(index.items()):
        internal, external = (set().union(*(rows for (observed, _), rows in raw_references.items()
                                            if observed == field)) for field in CODE_FIELDS)
        members = internal | external
        if len(members) < 2:
            continue
        raw_internal = {value: rows for (field, value), rows in raw_references.items() if field == CODE_FIELDS[0]}
        raw_external = {value: rows for (field, value), rows in raw_references.items() if field == CODE_FIELDS[1]}
        exact_cross = sum(len(rows) * len(raw_external[value]) - len(rows & raw_external[value])
                          for value, rows in raw_internal.items() if value in raw_external)
        cross = len(internal) * len(external) - len(internal & external)
        signals = {"exact_internal": any(len(rows) > 1 for rows in raw_internal.values()),
                   "exact_external": any(len(rows) > 1 for rows in raw_external.values()),
                   "auxiliary_internal": len(raw_internal) > 1 and len(internal) > 1,
                   "auxiliary_external": len(raw_external) > 1 and len(external) > 1,
                   "exact_cross_row_pairs": exact_cross, "auxiliary_only_cross_row_pairs": cross - exact_cross}
        groups.append({"key": key, "signals": signals,
                       "records": [excerpt(record_index[loc], DETAIL_FIELDS) for loc in sorted(members)]})
    return groups


def suffix_groups(records):
    bases = defaultdict(list)
    for record in records:
        code = record["values"].get("CODIGO")
        key = comparison_key(code) if isinstance(code, str) else ""
        if not key:
            continue
        match = VARIANT_SUFFIX.search(key)
        base = key[:match.start()].rstrip() if match else key
        if base:
            bases[base].append((record, key, match.group() if match else None))
    return [{"key": base, "records": [{**excerpt(record, DETAIL_FIELDS), "observed_suffix": suffix}
                                      for record, _, suffix in group]}
            for base, group in sorted(bases.items())
            if len({key for _, key, _ in group}) > 1 and any(suffix for _, _, suffix in group)]


def build_detail(records):
    rules, patterns, evidence = detail_patterns(records)
    references = reference_groups(records)
    suffixes = suffix_groups(records)
    names = name_groups(records, normalized=True)
    code_rows = {identity(r) for group in references + suffixes for r in group["records"]}
    name_rows = {identity(r) for group in names["items"] for r in group["records"]}
    name_only = name_rows - code_rows
    patterns["repeated_name_without_code_signal"] = [r for r in records if identity(r) in name_only]
    report = {
        "records": len(records), "rules": rules, "textual_signals_not_validated_attributes": True,
        "pattern_counts": [{"pattern": key, "count": len(group), "denominator": len(records)} for key, group in patterns.items()],
        "pattern_evidence": evidence, "code_comparison": compare_codes(records),
        "reference_groups": references, "suffix_groups": suffixes, "repeated_names": names,
        "candidate_rows": {"code_signals": len(code_rows), "name_only": len(name_only),
                           "overlap": len(name_rows & code_rows), "total_unique": len(code_rows | name_rows)},
    }
    return report, select_examples(records, patterns, segments=(), fields=DETAIL_FIELDS)


PRODUCT_RULES = {
    "medida": r'(?:(?<![\w,/])(?<!\d\.)L?|Ø)(?:\d+\s+)?\d+(?:[.,/]\d+)?\s*(?:(?:MM|CM|PULG(?:ADAS)?)\b|["″])',
    "dientes_estrias": r"\b(?:Z\s*[=:\-]?\s*\d+(?:\s*/\s*\d+)?|\d+\s*(?:DIENTES?|ESTRIAS?))\b",
    "rosca": r"\b(?:ROSCA|UNF|UNC|NPT|BSP|ORFS)\b",
    "orientacion": r"\b(?:DER|IZQ|DERECH[AO]S?|IZQUIERD[AO]S?)\b\.?",
    "modelo": r"\bMOD(?:ELO)?\.?\s+(?:NUEV[OA]\b|VIEJ[OA]\b|[A-Z0-9][A-Z0-9-]*)",
    "juego_reparacion": r"\b(?:JGO|JUEGO|KIT|REPARACI[ÓO]N|REP(?=\.))\b\.?",
    "abreviatura": r"\b(?:BBA|CALC|ENG|EMB|REF|ESTR|DIR|HID|REP)\.",
}
PRODUCT_NEGATIVE_CUES = {
    "medida": r"\d", "dientes_estrias": r"\d", "rosca": r'\d\s*(?:/|["″]|[X×])',
    "orientacion": r"\b(?:LADO|DELANTER\w*|TRASER\w*|DIR|ROSCA)\b",
    "modelo": r"\b[A-Z]{1,5}\s*\d{2,}", "juego_reparacion": r"\b(?:JUNTA|BOMBA|CONJUNTO|DISCO|COMPLET\w*)\b",
    "abreviatura": r"\b[A-Z]{2,5}\.", "referencia_propia": r"\d",
}


def product_fragments(record):
    name = record["values"].get("PRODUCTO")
    if not isinstance(name, str):
        return {}
    def spans(matches):
        return [{"text": m.group(), "start": m.start(), "end": m.end()} for m in matches]
    observed = {key: spans(re.finditer(pattern, name, re.IGNORECASE)) for key, pattern in PRODUCT_RULES.items()}
    references = {}
    for field in CODE_FIELDS:
        code = record["values"].get(field)
        if not isinstance(code, str) or not code.strip():
            continue
        for match in re.finditer(rf"(?<![\w/\-])(?<!\d[.,]){re.escape(code)}(?![\w/\-]|[.,]\d)", name):
            references.setdefault(match.span(), []).append(field)
    observed["referencia_propia"] = [
        {"text": name[start:end], "start": start, "end": end, "fields": fields}
        for (start, end), fields in sorted(references.items())
    ]
    return {key: values for key, values in observed.items() if values}


def product_sample(records, limit, excluded):
    sampled, seen = [], set(excluded)
    ranked = sorted(records, key=lambda r: digest_json([CONFIG["seed"], "producto", *identity(r)]))
    for record in ranked:
        name = comparison_key(record["values"].get("PRODUCTO"))
        if name and name not in seen:
            sampled.append(record)
            seen.add(name)
            if len(sampled) == limit:
                break
    return sampled


def build_product(records, detail_locators):
    n = len(records)
    first, phrases = Counter(), {2: Counter(), 3: Counter()}
    prefixes, hits, negatives = defaultdict(list), defaultdict(list), defaultdict(list)
    evidence, descriptions, context = {}, [], Counter()
    development = [r for r in records if identity(r) in detail_locators]
    for record in records:
        values = record["values"]
        raw_name = values.get("PRODUCTO")
        name = comparison_key(raw_name)
        terms = name.split() if isinstance(raw_name, str) else []
        if terms:
            first[terms[0]] += 1
            prefixes[terms[0]].append(record)
        for size, counts in phrases.items():
            counts.update({" ".join(terms[i:i + size]) for i in range(len(terms) - size + 1)})
        for field in ("MARCA", "RUBRO", "SUB RUBRO"):
            value = comparison_key(values.get(field))
            if value:
                context[f"{field}_informado"] += 1
                context[f"{field}_literal_en_nombre"] += bool(
                    re.search(rf"(?<!\w){re.escape(value)}(?!\w)", name))
        if not is_missing(values.get("DESCRIPCION")) and values["DESCRIPCION"] != raw_name:
            descriptions.append(excerpt(record, PRODUCT_FIELDS))
        signals = product_fragments(record)
        if signals:
            evidence[identity(record)] = {**locator(record), "field": "PRODUCTO", "signals": signals}
        for key, cue in PRODUCT_NEGATIVE_CUES.items():
            if key in signals:
                hits[key].append(record)
            elif isinstance(raw_name, str) and re.search(cue, raw_name, re.IGNORECASE):
                negatives[key].append(record)

    development_names = {comparison_key(r["values"].get("PRODUCTO")) for r in development}
    frequent = frequency(first, n)
    added = []
    for item in frequent[:10]:
        group = product_sample(prefixes[item["value"]], 3, development_names)
        added.extend(group)
        development_names.update(comparison_key(r["values"].get("PRODUCTO")) for r in group)

    evaluation = []
    for key in PRODUCT_NEGATIVE_CUES:
        for detected, pool, limit in ((True, hits[key], 10), (False, negatives[key], 5)):
            for record in product_sample(pool, limit, development_names):
                event = evidence.get(identity(record), {})
                evaluation.append({**excerpt(record, PRODUCT_FIELDS), "rule": key, "detected": detected,
                                   "fragments": event.get("signals", {}).get(key, [])})

    report = {
        "records": n, "first_terms": frequent,
        "phrases": {str(size): frequency(counts, n) for size, counts in phrases.items()},
        "context": dict(context), "descriptions_different_from_name": descriptions,
        "rule_coverage": [{"rule": key, "rows": len(hits[key]), "denominator": n} for key in PRODUCT_NEGATIVE_CUES],
        "fragment_evidence": list(evidence.values()),
    }
    selection = {
        "purpose": "diagnostic_review_not_population_accuracy",
        "previous_detail_examples": len(development), "added_by_first_term": len(added),
        "development": [excerpt(r, PRODUCT_FIELDS) for r in development + added],
        "evaluation": evaluation,
        "unique_records": len({identity(r) for r in development + added + evaluation}),
    }
    return report, selection


def load_detail_selection(selection_path, source_sha, records):
    path = Path(selection_path).resolve(strict=True)
    result_path = path.with_name("resultados.json")
    protected = {str(p): inventory.sha256(p) for p in (path, result_path)}
    selection = json.loads(path.read_text(encoding="utf-8"))
    result = json.loads(result_path.read_text(encoding="utf-8"))
    if result.get("source_sha256") != source_sha or result.get("block") != "detalle" or (
            selection.get("analysis_id") != result.get("analysis_id")):
        raise ExplorationError("La selección de detalle no corresponde al análisis 2B de esta fuente.")
    indexed = {identity(record): record["values"] for record in records}
    locators = set()
    for example in selection["records"]:
        loc = identity(example)
        if loc not in indexed or any(indexed[loc].get(key) != value for key, value in example["values"].items()):
            raise ExplorationError("Un ejemplo de 2B no coincide con la fuente.")
        locators.add(loc)
    if len(locators) != selection["unique_records"]:
        raise ExplorationError("Los localizadores de la selección 2B no concilian.")
    return locators, protected


def contained_file(base, relative):
    candidate = (base / relative).resolve(strict=True)
    if not candidate.is_relative_to(base.resolve()) or not candidate.is_file():
        raise ExplorationError("El manifiesto referencia un archivo fuera de su directorio.")
    return candidate


def read_source(manifest_path):
    manifest_path = Path(manifest_path).resolve(strict=True)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base = manifest_path.parent
    if not re.fullmatch(r"F-\d{3,}", manifest["source_id"]) or not re.fullmatch(r"[a-f0-9]{64}", manifest["sha256"]):
        raise ExplorationError("Identificación de fuente inválida.")
    archive = contained_file(base, manifest["archive_path"])
    baseline_path = contained_file(base, manifest["inventory_path"])
    before = {str(p): inventory.sha256(p) for p in (manifest_path, baseline_path, archive)}
    if before[str(archive)] != manifest["sha256"]:
        raise ExplorationError("La fuente no coincide con su huella.")
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    observed = inventory.inventory_workbook(archive, manifest["source_id"], manifest["sha256"])
    if observed != baseline:
        raise ExplorationError("La estructura o el inventario no concilian con etapa 1.")
    records = []
    with archive.open("rb") as stream:
        workbook = openpyxl.load_workbook(stream, read_only=True, data_only=False)
        try:
            for sheet in workbook:
                sheet.reset_dimensions()
                rows = sheet.iter_rows(values_only=True)
                headers = tuple(next(rows))
                if len(set(headers)) != len(headers) or any(field not in headers for field in EXCERPT_FIELDS):
                    raise ExplorationError("Encabezados incompatibles con la exploración.")
                for row_index, row in enumerate(rows, 2):
                    values = {field: inventory.serialize(row[i]) if i < len(row) else None for i, field in enumerate(headers)}
                    records.append({"source_id": manifest["source_id"], "sheet": sheet.title, "row": row_index, "values": values})
        finally:
            workbook.close()
    if len(records) != sum(sheet["rows_after_header"] for sheet in baseline["sheets"]):
        raise ExplorationError("Las filas leídas no concilian con etapa 1.")
    return manifest, base, records, before


def review_receipt(path, base, source_sha):
    if path is None:
        raise ExplorationError("El bloque detalle requiere la revisión documentada de 2A (--revision).")
    path = Path(path).resolve(strict=True)
    review = json.loads(path.read_text(encoding="utf-8"))
    if review.get("status") != "reviewed" or review.get("source_sha256") != source_sha or not review.get("decision_reference"):
        raise ExplorationError("La revisión debe identificar la fuente y la decisión real de revisión.")
    map_path = contained_file(base, review["map_result_path"])
    if inventory.sha256(map_path) != review.get("map_result_sha256"):
        raise ExplorationError("La revisión no corresponde al resultado 2A indicado.")
    previous = json.loads(map_path.read_text(encoding="utf-8"))
    if previous.get("block") != "mapa" or previous.get("source_sha256") != source_sha:
        raise ExplorationError("El resultado revisado no es el mapa de esta fuente.")
    return review, inventory.sha256(path)


def render_map(result, selection):
    """Tablas deterministas del mapa; no emite importes ni datos de costos."""
    report = result["report"]
    n = report["records"]
    lines = ["# Etapa 2A — Tablas reproducibles", "",
             f"Fuente: {result['source_id']}. Filas analizadas: {n}.", "",
             f"SHA-256 de fuente: `{result['source_sha256']}`.", "",
             f"Identificador de análisis: `{result['analysis_id']}`.", "",
             "Máximo de veinte filas por tabla de frecuencias. El JSON local conserva el detalle completo.",
             "Las etiquetas son valores del origen; no categorías ni marcas finales.", ""]
    def cell(value):
        return str(value).replace("|", "\\|").replace("\n", " ").replace("\r", " ")
    def pct(value):
        return "n.a." if value is None else f"{value:.2f} %"
    def table(title, headers, rows):
        lines.extend(["## " + title, "", "| " + " | ".join(headers) + " |",
                      "| " + " | ".join("---" for _ in headers) + " |"])
        lines.extend("| " + " | ".join(cell(v) for v in row) + " |" for row in rows)
        lines.append("")
    table("Faltantes globales", ["Campo", "Faltantes", "Denominador", "%"],
          [[field, count, n, pct(percentage(count, n))] for field, count in report["missing_counts"].items()])
    for field in SEGMENTS:
        groups = report["segments"][field]
        table("Distribución: " + field, ["Valor original", "Filas", "Denominador", "%"],
              [["Sin dato" if row["missing"] else row["value"], row["count"], n, pct(row["percent"])] for row in groups[:20]])
        table("Faltantes por " + field, ["Valor original", "Filas del grupo", *["% sin " + f for f in MISSING_FIELDS]],
              [["Sin dato" if row["missing"] else row["value"], row["count"],
                *[pct(row["missing_percent"][f]) for f in MISSING_FIELDS]] for row in groups[:20]])
        lines.extend(["Cada porcentaje de faltantes usa como denominador las filas de su grupo.", ""])
    for name, rows in report["crosses"].items():
        table("Cruce: " + name, ["Proveedor", "Etiqueta original", "Filas", "Denominador", "%"],
              [["Sin dato" if r["left"]["missing"] else r["left"]["value"],
                "Sin dato" if r["right"]["missing"] else r["right"]["value"], r["count"], n, pct(r["percent"])] for r in rows[:20]])
    description_labels = {"missing": "Sin descripción", "whitespace_only": "Solo espacios", "same_raw": "Igual al nombre original",
                          "same_key": "Igual por clave auxiliar", "contains_name": "Incluye el nombre y otro texto", "different_text": "Texto diferente"}
    table("Relación entre descripción y nombre", ["Relación textual", "Filas", "Denominador", "%"],
          [[description_labels[r["value"]], r["count"], n, pct(r["percent"])] for r in report["descriptions"]])
    lines.extend(["Texto diferente no demuestra información adicional correcta ni utilidad técnica.", ""])
    for key, title in (("first_terms", "Primer término del nombre"), ("adjacent_terms_row_frequency", "Pares de términos adyacentes")):
        table(title, ["Texto", "Filas", "Denominador", "%"],
              [[r["value"], r["count"], n, pct(r["percent"])] for r in report["names"][key][:20]])
    lines.extend(["Los términos se separan por espacios tras NFKC y mayúsculas. Se conservan signos y abreviaturas.",
                  "Cada par cuenta como máximo una vez por fila; distintos pares pueden solaparse.", ""])
    for key, title in (("exact_repeated", "Nombres originales repetidos"), ("key_repeated", "Nombres repetidos por clave auxiliar")):
        data = report["names"][key]
        lines.extend([f"## {title}", "", f"{data['groups']} grupos; {data['rows_in_groups']} filas involucradas; {data['excess_rows']} filas por encima de un registro por nombre.", ""])
        table("Grupos más frecuentes: " + key, ["Nombre o clave", "Filas", "Denominador", "%"],
              [[r["key"], r["count"], n, pct(percentage(r["count"], n))] for r in data["items"][:20]])
    for field, data in report["codes"].items():
        table("Formatos excluyentes: " + field, ["Formato observado", "Filas", "Denominador", "%"],
              [[r["value"], r["count"], n, pct(r["percent"])] for r in data["exclusive_formats"]])
        table("Marcas de formato que se solapan: " + field, ["Señal", "Filas", "Denominador", "%"],
              [[r["value"], r["count"], n, pct(r["percent"])] for r in data["overlapping_markers"]])
        for suffix, rows in data["suffixes"].items():
            table("Terminaciones textuales: " + field + " / " + suffix, ["Fragmento sin interpretar", "Filas", "Denominador", "%"],
                  [[r["value"], r["count"], n, pct(r["percent"])] for r in rows[:20]])
    for key, title in (("character_length_histogram", "Longitud del nombre en caracteres"), ("whitespace_token_histogram", "Longitud del nombre en términos")):
        table(title, ["Longitud", "Filas", "Denominador", "%"],
              [[r["value"], r["count"], n, pct(r["percent"])] for r in report["names"][key][:20]])
    table("Patrones observados que se solapan", ["Patrón", "Filas", "Denominador", "%"],
          [[r["pattern"], r["count"], n, pct(r["percent"])] for r in report["overlapping_patterns"]])
    lines.extend(["## Selección diagnóstica", "", f"{selection['unique_records']} filas únicas seleccionadas.", "",
                  "Dos por valor de proveedor, marca y rubro; cinco por patrón, o todos si hay menos.",
                  "La semilla fija y los localizadores determinan la selección; los motivos se conservan al deduplicar.",
                  "No es una muestra para estimar tasas globales de error ni el piloto de etapa 3.", ""])
    return "\n".join(lines)


def run(manifest_path, block, revision=None, detail_selection=None):
    if block not in ("mapa", "detalle", "producto"):
        raise ExplorationError("Bloque inválido.")
    if block == "detalle" and revision is None:
        raise ExplorationError("La entrega 2B no se ejecuta sin revisión documentada de 2A.")
    if block == "producto" and detail_selection is None:
        raise ExplorationError("Indicar la selección diagnóstica anterior de 2B (--seleccion-detalle).")
    manifest, base, records, before = read_source(manifest_path)
    review, review_hash = (review_receipt(revision, base, manifest["sha256"]) if block == "detalle" else (None, None))
    metadata = {"source_id": manifest["source_id"], "source_sha256": manifest["sha256"],
                "block": block, "config": CONFIG,
                "script_sha256": inventory.sha256(Path(__file__)),
                "inventory_helper_sha256": inventory.sha256(HELPER_PATH),
                "baseline_sha256": inventory.sha256(base / manifest["inventory_path"]),
                "runtime": {"python": platform.python_version(), "openpyxl": openpyxl.__version__, "unicode": unicodedata.unidata_version},
                "review_receipt_sha256": review_hash}
    if block == "producto":
        locators, detail_hashes = load_detail_selection(detail_selection, manifest["sha256"], records)
        before.update(detail_hashes)
        metadata["detail_evidence_sha256"] = {Path(path).name: digest for path, digest in detail_hashes.items()}
        report, examples = build_product(records, locators)
    else:
        report, examples = build_map(records) if block == "mapa" else build_detail(records)
    analysis_id = digest_json(metadata)
    if any(inventory.sha256(Path(path)) != digest for path, digest in before.items()):
        raise ExplorationError("La evidencia de etapa 1 cambió durante la exploración.")
    result = {**metadata, "analysis_id": analysis_id, "report": report}
    if review is not None:
        result["review"] = review
    directory = base / "etapa-02" / analysis_id
    payloads = {"resultados.json": result, "seleccion.json": {"analysis_id": analysis_id, **examples}}
    texts = {"resumen.md": render_map(result, examples)} if block == "mapa" else {}
    # Revisa todos los conflictos antes de escribir un resultado nuevo.
    for name, payload in payloads.items():
        target = directory / name
        if target.exists() and json.loads(target.read_text(encoding="utf-8")) != payload:
            raise ExplorationError(f"Resultado existente diferente; no se sobrescribe: {target}")
    for name, content in texts.items():
        target = directory / name
        if target.exists() and target.read_text(encoding="utf-8") != content:
            raise ExplorationError(f"Resumen existente diferente; no se sobrescribe: {target}")
    directory.mkdir(parents=True, exist_ok=True)
    for name, payload in payloads.items():
        inventory.ensure_json(directory / name, payload)
    for name, content in texts.items():
        target = directory / name
        if not target.exists():
            with target.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(content)
    return directory, result, payloads["seleccion.json"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--bloque", choices=("mapa", "detalle", "producto"), required=True)
    parser.add_argument("--revision", type=Path)
    parser.add_argument("--seleccion-detalle", type=Path)
    args = parser.parse_args()
    try:
        directory, result, examples = run(args.manifest, args.bloque, args.revision, args.seleccion_detalle)
    except (ExplorationError, inventory.InventoryError, OSError, ValueError, KeyError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"directory": str(directory), "analysis_id": result["analysis_id"],
                      "block": args.bloque, "records": result["report"]["records"],
                      "diagnostic_examples": examples["unique_records"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
