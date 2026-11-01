"""Local Equation.3 representation via a pinned MathType -> MathML converter.

No Equation Editor COM server, OCR, formula evaluation or network source reads.
The original OOXML object and converted MathML remain separate source records.
"""

import hashlib
import io
import json
import os
import struct
import subprocess
import tempfile
import time
from pathlib import Path
from xml.etree import ElementTree as ET

PARSER_REVISION = "native-ooxml-source-locators-v4-equation-native-v1"
REPRESENTATION = "EQUATION_NATIVE_MATHML_EXPRESSION_V1"
NS = "http://www.w3.org/1998/Math/MathML"
MAX_OBJECTS = 2048
MAX_OBJECT_BYTES = 1024 * 1024
MAX_MATHML_BYTES = 256 * 1024
MAX_CONVERSION_SECONDS = 600
REQUIRED_BINARIES = {"soffice.com", "soffice.bin", "smlo.dll", "mergedlo.dll"}


def digest(value):
    return hashlib.sha256(value).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def mathml_expression(data):
    """Serialize presentation syntax; preserve explicit grouping and script roles."""
    if not 0 < len(data) <= MAX_MATHML_BYTES or b"<!" in data.replace(b"\x00", b""):
        raise ValueError("equation_mathml_bytes_or_declaration")
    root = ET.fromstring(data)
    if root.tag != "{" + NS + "}math":
        raise ValueError("equation_mathml_namespace")
    count = [0]

    def render(node, depth=0):
        count[0] += 1
        if depth > 64 or count[0] > 10000 or not node.tag.startswith("{" + NS + "}"):
            raise ValueError("equation_mathml_tree_limit_or_namespace")
        name = node.tag[len(NS) + 2 :]
        children = list(node)
        if name in {"mi", "mn", "mo", "mtext"}:
            if children or len(node.text or "") > 4096:
                raise ValueError("equation_mathml_token_shape")
            return node.text or ""
        if name == "annotation":
            # An annotation is retained in raw MathML, never treated as formula.
            if children or node.attrib.get("encoding") != "StarMath 5.0":
                raise ValueError("equation_mathml_annotation_shape")
            return ""
        if name == "semantics":
            actual = [c for c in children if c.tag != "{" + NS + "}annotation"]
            if len(actual) != 1:
                raise ValueError("equation_mathml_semantics_shape")
            return render(actual[0], depth + 1)
        values = [render(child, depth + 1) for child in children]
        if name in {"math", "mrow", "mstyle", "mtd"}:
            if (node.text or "").strip() or any((c.tail or "").strip() for c in children):
                raise ValueError("equation_mathml_mixed_text")
            return " ".join(v for v in values if v)
        if name in {"msub", "msup", "munder", "mover", "mfrac", "mroot"}:
            if len(values) != 2 or any(not v for v in values):
                raise ValueError("equation_mathml_binary_arity")
            base, script = values
            return {
                "msub": lambda: "(" + base + ")_{" + script + "}",
                "msup": lambda: "(" + base + ")^{" + script + "}",
                "munder": lambda: "underset(" + script + "," + base + ")",
                "mover": lambda: "overset(" + script + "," + base + ")",
                "mfrac": lambda: "(" + base + ")/(" + script + ")",
                "mroot": lambda: "root(" + script + "," + base + ")",
            }[name]()
        if name in {"msubsup", "munderover"}:
            if len(values) != 3 or any(not v for v in values):
                raise ValueError("equation_mathml_ternary_arity")
            if name == "msubsup":
                return "(" + values[0] + ")_{" + values[1] + "}^{" + values[2] + "}"
            return "under_over(" + ",".join(values) + ")"
        if name == "msqrt" and values:
            return "sqrt(" + " ".join(values) + ")"
        if name == "mtr" and values and all(c.tag == "{" + NS + "}mtd" for c in children):
            return "[" + ",".join(values) + "]"
        if name == "mtable" and values and all(c.tag == "{" + NS + "}mtr" for c in children):
            widths = {len(c) for c in children}
            if len(widths) != 1:
                raise ValueError("equation_mathml_matrix_shape")
            return "matrix[" + ";".join(values) + "]"
        raise ValueError("equation_mathml_unsupported_element")

    result = render(root)
    if not result.strip():
        raise ValueError("equation_mathml_empty")
    return result


class MathTypeDecoder:
    """Server-configured, bounded local executable. User text supplies no command."""

    def __init__(self, manifest_path):
        path = Path(manifest_path)
        if path.is_symlink() or not path.is_file():
            raise ValueError("equation_converter_manifest_unavailable")
        value = json.loads(path.read_bytes())
        if value.get("revision") != "libreoffice-mathtype-local-v1" or value.get("network") != "NONE":
            raise ValueError("equation_converter_manifest_invalid")
        self.directory = Path(value["program_directory"]).resolve()
        if set(value["binaries"]) != REQUIRED_BINARIES:
            raise ValueError("equation_converter_binary_set")
        for name, expected in value["binaries"].items():
            binary = self.directory / name
            if binary.is_symlink() or not binary.is_file() or digest(binary.read_bytes()) != expected:
                raise ValueError("equation_converter_binary_identity")
        self.identity = digest(
            canonical({k: v for k, v in value.items() if k not in {"cache", "cache_only"}}).encode("utf8")
        )
        self.cache_only = value.get("cache_only", False)
        if type(self.cache_only) is not bool:
            raise ValueError("equation_converter_cache_policy")
        self.provenance = dict(
            revision=value["revision"],
            manifest_sha256=digest(path.read_bytes()),
            converter_identity=self.identity,
            package_sha256=value["package_sha256"],
            version=value["version"],
            binaries=dict(value["binaries"]),
            method="MathType 3.x -> MathML XML (Math)",
            network="NONE",
            conversion_policy="VERIFIED_CACHE_ONLY" if self.cache_only else "BOUNDED_LOCAL_CONVERSION",
        )
        self.cached = {}
        if cache_ref := value.get("cache"):
            index = Path(cache_ref["manifest_path"])
            if index.is_symlink() or digest(index.read_bytes()) != cache_ref["sha256"]:
                raise ValueError("equation_cache_manifest_identity")
            cache = json.loads(index.read_bytes())
            if cache.get("converter_identity") != self.identity or len(cache["objects"]) > MAX_OBJECTS:
                raise ValueError("equation_cache_converter_identity")
            for key, record in cache["objects"].items():
                file = (index.parent / record["file"]).resolve()
                if (
                    not file.is_relative_to(index.parent.resolve())
                    or file.is_symlink()
                    or file.stat().st_size > MAX_MATHML_BYTES
                ):
                    raise ValueError("equation_cache_path_or_size")
                raw = file.read_bytes()
                if digest(raw) != record["mathml_sha256"]:
                    raise ValueError("equation_cache_output_identity")
                expression = mathml_expression(raw)
                self.cached[key] = dict(
                    mathml=raw.decode("utf8"),
                    mathml_sha256=digest(raw),
                    source_expression=expression,
                    conversion=dict(self.provenance),
                    object_sha256=key,
                )

    def decode(self, objects):
        if not objects or len(objects) > MAX_OBJECTS:
            raise ValueError("equation_object_count")
        if any(
            key != digest(payload)
            or not 0 < len(payload) <= MAX_OBJECT_BYTES
            or not payload.startswith(bytes.fromhex("d0cf11e0a1b11ae1"))
            for key, payload in objects.items()
        ):
            raise ValueError("equation_object_identity_or_format")
        results = {key: value for key, value in self.cached.items() if key in objects}
        import olefile

        from citeweave import mtef5_source

        for key, payload in objects.items():
            if key in results:
                continue
            try:
                with olefile.OleFileIO(io.BytesIO(payload)) as container:
                    if (
                        not container.exists("Equation Native")
                        or container.get_size("Equation Native") > 65536 + 28
                    ):
                        continue
                    native = container.openstream("Equation Native").read()
                if len(native) < 40 or int.from_bytes(native[:4], "little") != 28 or native[28] != 5:
                    continue
                raw, proof = mtef5_source.to_mathml(native[28:])
                expression = mathml_expression(raw)
                conversion = dict(
                    revision=proof["revision"],
                    method="Bounded MTEF5 Unicode/postfix-script parser",
                    implementation_sha256=digest(Path(mtef5_source.__file__).read_bytes()),
                    native_stream_sha256=digest(native),
                    record_proof=proof,
                    network="NONE",
                )
                results[key] = dict(
                    mathml=raw.decode("utf8"),
                    mathml_sha256=digest(raw),
                    source_expression=expression,
                    conversion=conversion,
                    object_sha256=key,
                )
            except (ValueError, OSError, struct.error, ET.ParseError):
                continue
        if self.cache_only:
            return results
        started = time.monotonic()
        # The private generated directory has no source or historical data.
        with tempfile.TemporaryDirectory(prefix="citeweave-equation-") as temporary:
            root = Path(temporary).resolve()
            if root.parent != Path(tempfile.gettempdir()).resolve() or not root.name.startswith(
                "citeweave-equation-"
            ):
                raise ValueError("equation_conversion_temporary_directory")
            output = root / "output"
            output.mkdir()
            keys = [key for key in objects if key not in results]
            for index in range(0, len(keys), 32):
                batch = keys[index : index + 32]
                files = []
                for key in batch:
                    file = root / (key + ".ole")
                    file.write_bytes(objects[key])
                    files.append(str(file))
                remaining = MAX_CONVERSION_SECONDS - (time.monotonic() - started)
                if remaining <= 0:
                    break
                command = [
                    str(self.directory / "soffice.com"),
                    "-env:UserInstallation=" + (root / "profile").as_uri(),
                    "--headless",
                    "--norestore",
                    "--nodefault",
                    "--infilter=MathType 3.x",
                    "--convert-to",
                    "mml:MathML XML (Math)",
                    "--outdir",
                    str(output),
                    *files,
                ]
                process = subprocess.Popen(
                    command,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                    env={
                        **os.environ,
                        "http_proxy": "",
                        "https_proxy": "",
                        "HTTP_PROXY": "",
                        "HTTPS_PROXY": "",
                        "ALL_PROXY": "",
                    },
                )
                try:
                    process.communicate(timeout=min(90, remaining))
                except subprocess.TimeoutExpired:
                    # Only this newly created converter and its descendants.
                    import psutil

                    owner = psutil.Process(process.pid)
                    for child in reversed(owner.children(recursive=True)):
                        child.kill()
                    owner.kill()
                    process.communicate(timeout=5)
                    break
                for key in batch:
                    file = output / (key + ".mml")
                    if not file.is_file() or file.is_symlink() or file.stat().st_size > MAX_MATHML_BYTES:
                        continue
                    raw = file.read_bytes()
                    try:
                        expression = mathml_expression(raw)
                    except (ValueError, ET.ParseError):
                        continue
                    results[key] = dict(
                        mathml=raw.decode("utf8"),
                        mathml_sha256=digest(raw),
                        source_expression=expression,
                        conversion=dict(self.provenance),
                        object_sha256=key,
                    )
        return results


def validate_equation_source(entry):
    converted = entry["converted_source"]
    raw = converted["mathml"].encode("utf8")
    if (
        entry.get("representation") != REPRESENTATION
        or digest(raw) != converted["mathml_sha256"]
        or converted["object_sha256"] != entry["object_sha256"]
        or digest(canonical(entry["tree"]).encode("utf8")) != entry["canonical_tree_sha256"]
        or mathml_expression(raw) != entry["source_expression"]
        or digest(entry["source_expression"].encode("utf8")) != entry["serialized_representation_sha256"]
    ):
        raise ValueError("equation_source_binding_mismatch")
    return entry["source_expression"]
