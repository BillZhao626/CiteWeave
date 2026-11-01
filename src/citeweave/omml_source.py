"""Exact, self-contained OMML source syntax; no formula evaluation or interpretation."""

import copy
import hashlib
import json
import re
from collections import Counter

REPRESENTATION = "OMML_SOURCE_TREE_EXPRESSION_V1"
PARSER_REVISION = "native-ooxml-source-locators-v3-local-property-definitions"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NAMESPACES = {"m": M, "w": W}
SAFE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.:-]*\Z")
PROPERTY_NAME = re.compile(r"P[0-9]+\Z")
MAX_CHARACTERS = 10_000_000
MAX_NODES = 2_000_000
MAX_DEPTH = 128


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(value.encode("utf8")).hexdigest()


def _name(value):
    for prefix, uri in NAMESPACES.items():
        if value.startswith("{" + uri + "}"):
            return prefix + ":" + value[len(uri) + 2 :]
    return value


def _full_name(value):
    prefix, colon, local = value.partition(":")
    return "{" + NAMESPACES[prefix] + "}" + local if colon and prefix in NAMESPACES else value


def _attributes(value):
    if type(value) is not dict or any(type(k) is not str or type(v) is not str for k, v in value.items()):
        raise ValueError("omml_source_invalid_attributes")
    return value


def _tree_shape(tree, depth=1, counter=None):
    counter = [0] if counter is None else counter
    counter[0] += 1
    if counter[0] > MAX_NODES or depth > MAX_DEPTH:
        raise ValueError("omml_source_tree_limit")
    if (
        type(tree) is not dict
        or set(tree) != {"tag", "attributes", "text", "children"}
        or type(tree["tag"]) is not str
        or tree["text"] is not None
        and type(tree["text"]) is not str
        or type(tree["children"]) is not list
    ):
        raise ValueError("omml_source_invalid_tree")
    _attributes(tree["attributes"])
    size, deepest = 1, 1
    for child in tree["children"]:
        if (
            type(child) is not dict
            or set(child) != {"value", "tail"}
            or child["tail"] is not None
            and type(child["tail"]) is not str
        ):
            raise ValueError("omml_source_invalid_child")
        count, height = _tree_shape(child["value"], depth + 1, counter)
        size += count
        deepest = max(deepest, height + 1)
    return size, deepest


def encode_math_tree(tree):
    _tree_shape(tree)
    instances: dict[str, dict] = {}
    counts: Counter[str] = Counter()

    def inventory(node):
        if node["tag"] == "{" + W + "}rPr":
            key = canonical(node)
            counts[key] += 1
            instances.setdefault(key, node)
            # Treat an outer property subtree as one exact value. Nested properties
            # stay inside it, avoiding unused/overlapping definitions for unknown XML.
            return
        for child in node["children"]:
            inventory(child["value"])

    inventory(tree)
    repeated = [key for key in instances if counts[key] > 1]
    names = {key: "P" + str(index) for index, key in enumerate(repeated)}

    def render(node, refs=True):
        if refs and node["tag"] == "{" + W + "}rPr":
            key = canonical(node)
            if key in names:
                return "&" + canonical(names[key])
        token = _name(node["tag"])
        out = [token if SAFE_NAME.fullmatch(token) else canonical(token), "("]
        if node["attributes"]:
            out.extend(["@", canonical({_name(k): v for k, v in node["attributes"].items()})])
        if node["text"] is not None:
            out.extend(["#", canonical(node["text"])])
        for child in node["children"]:
            out.append(render(child["value"], refs))
            if child["tail"] is not None:
                out.extend(["~", canonical(child["tail"])])
        out.append(")")
        return "".join(out)

    prefix = "".join("!" + canonical(names[key]) + render(instances[key], False) for key in repeated)
    result = prefix + (";" if prefix else "") + render(tree)
    if len(result) > MAX_CHARACTERS:
        raise ValueError("omml_source_character_limit")
    if decode_math_tree(result) != tree:
        raise ValueError("omml_source_roundtrip_mismatch")
    return result


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("omml_source_duplicate_attribute")
        result[key] = value
    return result


def decode_math_tree(value):
    if type(value) is not str or not 0 < len(value) <= MAX_CHARACTERS:
        raise ValueError("omml_source_character_limit")
    position, parsed_nodes, expanded_nodes = 0, 0, 0
    definitions: dict[str, dict] = {}
    shapes: dict[str, tuple[int, int]] = {}
    usages: Counter[str] = Counter()
    decoder = json.JSONDecoder(object_pairs_hook=_unique_pairs)

    def read_json():
        nonlocal position
        item, position = decoder.raw_decode(value, position)
        return item

    def read_string():
        item = read_json()
        if type(item) is not str:
            raise ValueError("omml_source_string_required")
        return item

    def node(depth, allow_refs):
        nonlocal position, parsed_nodes, expanded_nodes
        if depth > MAX_DEPTH or position >= len(value):
            raise ValueError("omml_source_tree_limit")
        if value[position] == "&":
            if not allow_refs:
                raise ValueError("omml_source_nested_property_reference")
            position += 1
            key = read_string()
            if key not in definitions:
                raise ValueError("omml_source_unbound_property_reference")
            size, height = shapes[key]
            expanded_nodes += size
            if expanded_nodes > MAX_NODES or depth + height - 1 > MAX_DEPTH:
                raise ValueError("omml_source_tree_limit")
            usages[key] += 1
            return copy.deepcopy(definitions[key])
        parsed_nodes += 1
        expanded_nodes += bool(allow_refs)
        if parsed_nodes > MAX_NODES or expanded_nodes > MAX_NODES:
            raise ValueError("omml_source_tree_limit")
        if value[position] == '"':
            tag = read_string()
        else:
            end = value.index("(", position)
            tag, position = value[position:end], end
            if not SAFE_NAME.fullmatch(tag):
                raise ValueError("omml_source_invalid_name")
        if value[position] != "(":
            raise ValueError("omml_source_missing_open")
        position += 1
        attributes, text, children = {}, None, []
        if position < len(value) and value[position] == "@":
            position += 1
            raw = _attributes(read_json())
            attributes = {_full_name(k): v for k, v in raw.items()}
            if len(attributes) != len(raw):
                raise ValueError("omml_source_attribute_namespace_collision")
        if position < len(value) and value[position] == "#":
            position += 1
            text = read_string()
        while position < len(value) and value[position] != ")":
            child = node(depth + 1, allow_refs)
            tail = None
            if position < len(value) and value[position] == "~":
                position += 1
                tail = read_string()
            children.append(dict(value=child, tail=tail))
        if position >= len(value):
            raise ValueError("omml_source_missing_close")
        position += 1
        return dict(tag=_full_name(tag), attributes=attributes, text=text, children=children)

    try:
        while position < len(value) and value[position] == "!":
            position += 1
            key = read_string()
            if not PROPERTY_NAME.fullmatch(key) or key in definitions:
                raise ValueError("omml_source_invalid_property_definition")
            definition = node(1, False)
            if definition["tag"] != "{" + W + "}rPr":
                raise ValueError("omml_source_wrong_property_kind")
            definitions[key], shapes[key] = definition, _tree_shape(definition)
        if definitions:
            if position >= len(value) or value[position] != ";":
                raise ValueError("omml_source_missing_definition_separator")
            position += 1
        result = node(1, True)
        if position != len(value) or set(usages) != set(definitions) or any(n < 2 for n in usages.values()):
            raise ValueError("omml_source_incomplete_property_closure")
        _tree_shape(result)
        return result
    except (IndexError, RecursionError, TypeError, json.JSONDecodeError):
        raise ValueError("omml_source_invalid_expression") from None


def validate_math_source(entry):
    from citeweave.equation_source import REPRESENTATION as EQUATION_REPRESENTATION
    from citeweave.equation_source import validate_equation_source

    if entry.get("representation") == EQUATION_REPRESENTATION:
        return validate_equation_source(entry)
    if (
        entry.get("representation") != REPRESENTATION
        or digest(entry["source_expression"]) != entry["serialized_representation_sha256"]
        or digest(canonical(entry["tree"])) != entry["canonical_tree_sha256"]
        or decode_math_tree(entry["source_expression"]) != entry["tree"]
    ):
        raise ValueError("omml_source_sidecar_identity_mismatch")
    return entry["source_expression"]
