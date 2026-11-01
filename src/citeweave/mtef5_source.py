"""Independent bounded MTEF5 reader: Unicode characters and postfix scripts.

Format reference: Design Science, MathType MTEF v5 (1999-08-09), original
specification preserved at https://rtf2latex2e.sourceforge.net/MTEF5.html .
Unsupported records, private character codes and ambiguous slots stay unsupported.
No natural-language/formula inference or mathematical evaluation is performed.
"""

import unicodedata
from xml.etree import ElementTree as ET

NS = "http://www.w3.org/1998/Math/MathML"
REVISION = "mtef5-unicode-postfix-scripts-v1"


class Reader:
    def __init__(self, data):
        if not 12 <= len(data) <= 65536:
            raise ValueError("mtef5_size")
        self.data, self.index, self.records = data, 0, 0
        self.fonts, self.encodings = [], []
        self.styles = []

    def take(self, count):
        if count < 0 or self.index + count > len(self.data):
            raise ValueError("mtef5_truncated")
        out = self.data[self.index : self.index + count]
        self.index += count
        return out

    def byte(self):
        return self.take(1)[0]

    def uint(self):
        first = self.byte()
        return int.from_bytes(self.take(2), "little") if first == 255 else first

    def signed(self):
        first = self.byte()
        return int.from_bytes(self.take(2), "little") - 32768 if first == 255 else first - 128

    def string(self):
        start = self.index
        while self.byte() != 0:
            if self.index - start > 512:
                raise ValueError("mtef5_string_limit")
        return self.data[start : self.index - 1]

    def dimensions(self):
        count = self.byte()
        cursor = self.index * 2

        def nibble():
            nonlocal cursor
            if cursor // 2 >= len(self.data):
                raise ValueError("mtef5_dimensions_truncated")
            result = (self.data[cursor // 2] >> (4 if cursor % 2 == 0 else 0)) & 15
            cursor += 1
            return result

        for _ in range(count):
            if nibble() > 4:
                raise ValueError("mtef5_dimension_unit")
            digits = 0
            while True:
                n = nibble()
                if n == 15:
                    break
                if n > 11 or digits > 128:
                    raise ValueError("mtef5_dimension_value")
                digits += 1
        if cursor % 2 and nibble() != 0:
            raise ValueError("mtef5_dimension_padding")
        self.index = cursor // 2

    def nudge(self, options):
        if options & 8:
            value = self.take(2)
            if value == b"\x80\x80":
                self.take(4)

    @staticmethod
    def node(name, *children, text=None):
        element = ET.Element("{" + NS + "}" + name)
        element.text = text
        element.extend(children)
        return element

    def items(self, depth=0):
        if depth > 64:
            raise ValueError("mtef5_depth")
        nodes: list[ET.Element] = []
        while True:
            self.records += 1
            if self.records > 4096:
                raise ValueError("mtef5_record_limit")
            kind = self.byte()
            if kind == 0:
                return nodes
            if kind == 19:
                self.encodings.append(self.string())
            elif kind == 17:
                encoding = self.uint()
                if not 1 <= encoding <= 4 + len(self.encodings):
                    raise ValueError("mtef5_encoding_reference")
                self.fonts.append((encoding, self.string()))
            elif kind == 18:
                if self.byte() != 0:
                    raise ValueError("mtef5_preferences_options")
                self.dimensions()
                self.dimensions()
                self.styles = []
                for _ in range(self.byte()):
                    font = self.uint()
                    if font:
                        if font > len(self.fonts):
                            raise ValueError("mtef5_font_reference")
                        self.styles.append((font, self.byte()))
                    else:
                        self.styles.append(None)
            elif 10 <= kind <= 14:
                pass  # Typesize metadata, not mathematical contents.
            elif kind == 1:
                options = self.byte()
                if options & ~1:
                    raise ValueError("mtef5_line_options")
                self.nudge(options)
                if options & 4:
                    self.take(2)
                children = [] if options & 1 else self.items(depth + 1)
                nodes.append(self.node("mrow", *children))
            elif kind == 2:
                options = self.byte()
                if options & ~20 or options & 4 and options & 16:
                    raise ValueError("mtef5_character_options")
                self.nudge(options)
                face = self.signed()  # Typeface never substitutes for an absent MTCode.
                if (
                    not 1 <= face <= len(self.styles)
                    or self.styles[face - 1] is None
                    or self.styles[face - 1][1] & ~2
                ):
                    raise ValueError("mtef5_unsupported_font_style")
                code = int.from_bytes(self.take(2), "little")
                if options & 4:
                    self.take(1)
                if options & 16:
                    self.take(2)
                char = chr(code)
                if unicodedata.category(char) in {"Cc", "Cs", "Co", "Cn"}:
                    raise ValueError("mtef5_nonunicode_character")
                name = "mn" if char.isdigit() else "mo" if unicodedata.category(char) == "Sm" else "mi"
                nodes.append(self.node(name, text=char))
            elif kind == 3:
                options = self.byte()
                if options:
                    raise ValueError("mtef5_template_options")
                self.nudge(options)
                selector = self.byte()
                variation = self.byte()
                if variation & 128:
                    variation = (variation & 127) | (self.byte() << 8)
                template_options = self.byte()
                slots = self.items(depth + 1)
                if (
                    selector not in {27, 28, 29}
                    or variation
                    or template_options
                    or len(slots) != 2
                    or not nodes
                ):
                    raise ValueError("mtef5_template_unsupported")
                if any(n.tag != "{" + NS + "}mrow" for n in slots):
                    raise ValueError("mtef5_script_slots")
                sub, sup = slots
                base = nodes.pop()
                if selector == 27 and len(sub) and not len(sup):
                    nodes.append(self.node("msub", base, sub))
                elif selector == 28 and not len(sub) and len(sup):
                    nodes.append(self.node("msup", base, sup))
                elif selector == 29 and len(sub) and len(sup):
                    nodes.append(self.node("msubsup", base, sub, sup))
                else:
                    raise ValueError("mtef5_ambiguous_script")
            else:
                raise ValueError("mtef5_record_unsupported")


def to_mathml(data):
    reader = Reader(data)
    version, platform, product, major, minor = reader.take(5)
    if version != 5 or platform not in {0, 1} or product not in {0, 1}:
        raise ValueError("mtef5_header")
    app = reader.string()
    if reader.byte() & ~1:
        raise ValueError("mtef5_equation_options")
    nodes = reader.items()
    if reader.index != len(data) or len(nodes) != 1 or nodes[0].tag != "{" + NS + "}mrow":
        raise ValueError("mtef5_complete_stream_required")
    ET.register_namespace("", NS)
    raw = ET.tostring(reader.node("math", nodes[0]), encoding="utf-8", xml_declaration=True)
    return raw, dict(
        revision=REVISION,
        version=version,
        platform=platform,
        product=product,
        application_key_hex=app.hex(),
        application_version=[major, minor],
        records=reader.records,
        supported_syntax="Unicode tokens, lines, postfix sub/superscripts; other syntax refused",
    )
