"""Silver: lex and parse a .si file, run its deltas and write the exports it asks for."""
import json
import keyword
import re
from dataclasses import dataclass, field
from pathlib import Path

VERSION = "3.0.0"
TYPES = ("Text", "Number", "Bool", "List")
EXTENSIONS = {"json": ".json", "yaml": ".yaml", "raw": ".txt", "base": ".base",
              "ts": ".ts", "schema": ".schema.json", "pydantic": ".py"}


class SilverError(Exception):
    pass


@dataclass
class Field:
    name: str
    type: str = None
    delta: str = None


@dataclass
class Struct:
    name: str
    fields: list
    line: int


@dataclass
class Instance:
    struct: Struct
    line: int
    values: dict = field(default_factory=dict)

    def ordered(self):
        return [(f.name, self.values.get(f.name, "")) for f in self.struct.fields]


@dataclass
class Ref:
    key: str
    line: int


@dataclass
class Program:
    structs: dict
    data: dict
    exports: list


@dataclass
class Token:
    kind: str  # str, num, name, op, end
    text: str
    line: int


TOKEN = re.compile(r"""
    (?P<skip>\s+|//[^\n]*)
  | (?P<str>'[^'\n]*'|"[^"\n]*")
  | (?P<num>\d+(?:\.\d+)?(?![\w.]))
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>[{}\[\]():,=+\-*/])
""", re.X)


def lex(text):
    tokens, pos, line = [], 0, 1
    while pos < len(text):
        m = TOKEN.match(text, pos)
        if not m:
            what = "unclosed string" if text[pos] in "'\"" else f"unexpected `{text[pos]}`"
            raise SilverError(f"line {line}: {what}")
        # Not m.lastgroup: Brython, which runs the browser playground, lacks it.
        kind = next(k for k, v in m.groupdict().items() if v is not None)
        if kind != "skip":
            tokens.append(Token(kind, m.group(), line))
        line += m.group().count("\n")
        pos = m.end()
    tokens.append(Token("end", "end of file", line))
    return tokens


class Parser:
    def __init__(self, text, base, chain=()):
        self.tokens, self.i = lex(text), 0
        self.base, self.chain, self.imported = Path(base), chain, set()
        self.structs, self.data, self.exports, self.anonymous = {}, {}, [], []

    def peek(self):
        return self.tokens[self.i]

    def next(self):
        tok = self.tokens[self.i]
        self.i = min(self.i + 1, len(self.tokens) - 1)
        return tok

    def fail(self, message, tok=None):
        raise SilverError(f"line {(tok or self.peek()).line}: {message}")

    def at(self, text):
        tok = self.peek()
        return tok.kind == "op" and tok.text == text

    def accept(self, text):
        if self.at(text):
            self.next()
            return True
        return False

    def expect(self, text):
        if not self.accept(text):
            self.fail(f"expected `{text}`, found `{self.peek().text}`")

    def name(self):
        if self.peek().kind != "name":
            self.fail(f"expected a name, found `{self.peek().text}`")
        return self.next().text

    def words(self, what):
        """A field name: one or more words, so `year of birth` is one name."""
        parts = []
        while self.peek().kind in ("name", "num"):
            parts.append(self.next().text)
        if not parts:
            self.fail(f"expected {what}, found `{self.peek().text}`")
        return " ".join(parts)

    def listed(self, close, item):
        """Reads `item, item, ...` up to `close`; a trailing comma is fine."""
        while not self.accept(close):
            if self.peek().kind == "end":
                self.fail(f"missing `{close}`")
            item()
            if not self.accept(","):
                self.expect(close)
                break

    def program(self):
        while self.peek().kind != "end":
            word = self.peek().text
            if word == "struct":
                self.struct()
            elif word == "import":
                self.import_()
            elif self.accept("{"):
                self.listed("}", self.entry)
            elif word == "export":
                self.next()
                self.export()
                while self.accept(","):
                    self.export()
            else:
                self.fail(f"unexpected `{word}`; expected `struct`, `import`, `{{` or `export`")
        data = {"ano": self.anonymous, **self.data} if self.anonymous else self.data
        return Program(self.structs, data, self.exports)

    def import_(self):
        """Takes the structs of another .si file, by a path relative to this one."""
        self.next()
        tok = self.next()
        if tok.kind != "str":
            self.fail(f"expected a file name in quotes after `import`, found `{tok.text}`", tok)
        path = (self.base / tok.text[1:-1]).resolve()
        if path in self.chain:
            self.fail(f"`{tok.text[1:-1]}` imports itself through {' -> '.join(p.name for p in self.chain)}", tok)
        if path in self.imported:
            return
        self.imported.add(path)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            self.fail(f"cannot read `{tok.text[1:-1]}`", tok)
        try:
            other = Parser(text, path.parent, self.chain + (path,)).program()
        except SilverError as e:
            self.fail(f"in `{tok.text[1:-1]}`: {e}", tok)
        for name, struct in other.structs.items():
            if name in self.structs:
                self.fail(f"struct `{name}` from `{tok.text[1:-1]}` is already declared", tok)
            self.structs[name] = struct

    def export(self):
        tok = self.peek()
        kind = self.name()
        if kind not in EXTENSIONS:
            self.fail(f"unknown export `{kind}`; valid exports are {', '.join(EXTENSIONS)}", tok)
        self.exports.append(kind)

    def struct(self):
        self.next()
        tok = self.peek()
        struct = Struct(self.name(), [], tok.line)
        if struct.name in self.structs:
            self.fail(f"struct `{struct.name}` is declared twice", tok)

        def field():
            f = Field(self.words("a field name"))
            if self.accept(":"):
                f.type = self.name()
            if self.accept("="):
                f.delta = self.expr(struct)
            struct.fields.append(f)

        self.expect("{")
        self.listed("}", field)
        self.structs[struct.name] = struct
        for f in struct.fields:
            if f.delta:
                check_fields(f.delta, struct)

    def entry(self):
        tok = self.peek()
        key = self.next().text[1:-1] if tok.kind == "str" else self.name()
        self.expect(":")
        value = self.value()
        if key == "ano":
            self.anonymous.append(value)
        elif key in self.data:
            self.fail(f"key `{key}` is set twice", tok)
        else:
            self.data[key] = value

    def value(self):
        tok = self.next()
        if tok.kind == "str":
            return tok.text[1:-1]
        if tok.kind == "num":
            return number(tok.text)
        if tok.kind == "op" and tok.text == "-" and self.peek().kind == "num":
            return -number(self.next().text)
        if tok.kind == "op" and tok.text == "[":
            items = []
            self.listed("]", lambda: items.append(self.value()))
            return items
        if tok.kind == "name":
            if tok.text in ("true", "false"):
                return tok.text == "true"
            if self.at("{"):
                return self.instance(tok)
            return Ref(tok.text, tok.line)
        self.fail(f"expected a value, found `{tok.text}`", tok)

    def instance(self, tok):
        struct = self.structs.get(tok.text)
        if not struct:
            self.fail(f"unknown struct `{tok.text}`", tok)
        names = [f.name for f in struct.fields]
        inst = Instance(struct, tok.line)

        def assign():
            ftok = self.peek()
            fname = self.words("a field name")
            if fname not in names:
                self.fail(f"`{fname}` is not a field of `{struct.name}`; fields are {', '.join(names)}", ftok)
            if fname in inst.values:
                self.fail(f"`{fname}` is set twice", ftok)
            self.expect(":")
            inst.values[fname] = self.value()

        self.expect("{")
        self.listed("}", assign)
        return inst

    # Defaults: sum > product > unary > atom, parsed once into a tree.
    def expr(self, struct):
        node = self.product(struct)
        while self.peek().kind == "op" and self.peek().text in ("+", "-"):
            op = self.next().text
            node = ("bin", op, node, self.product(struct))
        return node

    def product(self, struct):
        node = self.unary(struct)
        while self.peek().kind == "op" and self.peek().text in ("*", "/"):
            op = self.next().text
            node = ("bin", op, node, self.unary(struct))
        return node

    def unary(self, struct):
        if self.accept("-"):
            return ("neg", self.unary(struct))
        return self.atom(struct)

    def atom(self, struct):
        tok = self.peek()
        if self.accept("("):
            node = self.expr(struct)
            self.expect(")")
            return node
        if tok.kind == "num":
            return ("lit", number(self.next().text))
        if tok.kind == "str":
            return ("lit", self.next().text[1:-1])
        if tok.kind == "name":
            # A name is one of this struct's fields if it spells one, else a key from the data.
            name = self.words("a name")
            if name in [f.name for f in struct.fields] or " " in name:
                return ("field", name, tok.line)
            return ("key", name, tok.line)
        self.fail(f"expected a value, found `{tok.text}`", tok)


def number(text):
    return float(text) if "." in text else int(text)


def check_fields(node, struct):
    if node[0] == "field" and node[1] not in [f.name for f in struct.fields]:
        raise SilverError(f"line {node[2]}: `{node[1]}` is not a field of `{struct.name}`")
    for child in node[1:]:
        if isinstance(child, tuple):
            check_fields(child, struct)


def parse(text, path=None):
    """Parses Silver source; `import` paths are relative to the file at `path`, or to the working directory."""
    if path is None:
        program = Parser(text, ".").program()
    else:
        path = Path(path).resolve()
        program = Parser(text, path.parent, (path,)).program()
    resolve(program)
    return program


def type_name(v):
    if isinstance(v, bool):
        return "Bool"
    if isinstance(v, (int, float)):
        return "Number"
    if isinstance(v, str):
        return "Text"
    if isinstance(v, list):
        return "List"
    return v.struct.name


def resolve(program):
    """Replaces references to earlier keys, fills deltas and checks field types."""

    def walk(v, path):
        if isinstance(v, Ref):
            if v.key not in program.data or v.key == path[0]:
                raise SilverError(f"line {v.line}: `{v.key}` is not a key defined in this file")
            return walk(program.data[v.key], (v.key,))
        if isinstance(v, list):
            return [walk(x, path) for x in v]
        if isinstance(v, Instance):
            for k in list(v.values):
                v.values[k] = walk(v.values[k], path)
            fill(v)
        return v

    def fill(inst):
        pending = [f for f in inst.struct.fields if f.name not in inst.values]
        while pending:
            progress = False
            for f in list(pending):
                if f.delta is None and f.type:
                    raise SilverError(f"line {inst.line}: `{inst.struct.name}.{f.name}` is {f.type} but has no value")
                if f.delta is None:
                    inst.values[f.name] = ""
                else:
                    value = evaluate(f.delta, inst, program)
                    if value is WAIT:
                        continue
                    inst.values[f.name] = value
                pending.remove(f)
                progress = True
            if not progress:
                names = ", ".join(f.name for f in pending)
                raise SilverError(f"line {inst.line}: deltas in `{inst.struct.name}` depend on each other: {names}")
        for f in inst.struct.fields:
            value = inst.values[f.name]
            if f.type and type_name(value) != f.type:
                raise SilverError(
                    f"line {inst.line}: `{inst.struct.name}.{f.name}` must be {f.type}, got {type_name(value)} {show(value)}")

    for s in program.structs.values():
        for f in s.fields:
            if f.type and f.type not in TYPES and f.type not in program.structs:
                raise SilverError(f"line {s.line}: `{s.name}.{f.name}` has unknown type `{f.type}`")
    for key in list(program.data):
        program.data[key] = walk(program.data[key], (key,))


WAIT = object()


def evaluate(node, inst, program):
    """Evaluates a delta tree. Returns WAIT if it needs a field that isn't filled yet."""
    kind = node[0]
    if kind == "lit":
        return node[1]
    if kind == "field":
        return inst.values.get(node[1], WAIT)
    if kind == "key":
        value = program.data.get(node[1])
        if value is None or isinstance(value, Ref):
            raise SilverError(f"line {node[2]}: `{node[1]}` is not a key defined before it is used")
        return value
    args = [evaluate(n, inst, program) for n in (node[2:] if kind == "bin" else node[1:])]
    if WAIT in args:
        return WAIT
    if "" in args:
        return ""
    try:
        if kind == "neg":
            return -args[0]
        a, b = args
        result = {"+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b, "/": lambda: a / b}[node[1]]()
    except TypeError:
        raise SilverError(f"line {inst.line}: delta in `{inst.struct.name}` mixes text and numbers")
    except ZeroDivisionError:
        raise SilverError(f"line {inst.line}: delta in `{inst.struct.name}` divides by zero")
    return int(result) if isinstance(result, float) and result.is_integer() else result


def plain(v):
    if isinstance(v, Instance):
        return {k: plain(x) for k, x in v.ordered()}
    if isinstance(v, list):
        return [plain(x) for x in v]
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    return v


def show(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, Instance):
        return "[ " + ", ".join(show(x) for _, x in v.ordered()) + " ]"
    if isinstance(v, list):
        return "[ " + ", ".join(show(x) for x in v) + " ]"
    return str(v)


SAFE_YAML = re.compile(r"[A-Za-z][\w .-]*")


def yaml_scalar(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        safe = SAFE_YAML.fullmatch(v) and v.lower() not in ("true", "false", "yes", "no", "null", "on", "off")
        return v if safe and not v.endswith(" ") else json.dumps(v)
    return str(v)


def yaml_lines(v, indent):
    pad = "  " * indent
    if isinstance(v, dict):
        if not v:
            return [pad + "{}"]
        out = []
        for k, x in v.items():
            key = yaml_scalar(k)
            if isinstance(x, (dict, list)) and x:
                out += [f"{pad}{key}:"] + yaml_lines(x, indent + 1)
            else:
                out.append(f"{pad}{key}: {yaml_inline(x)}")
        return out
    if isinstance(v, list):
        out = []
        for x in v:
            if isinstance(x, (dict, list)) and x:
                inner = yaml_lines(x, indent + 1)
                out.append(pad + "- " + inner[0].lstrip())
                out += inner[1:]
            else:
                out.append(f"{pad}- {yaml_inline(x)}")
        return out
    return [pad + yaml_scalar(v)]


def yaml_inline(v):
    if v == []:
        return "[]"
    if v == {}:
        return "{}"
    return yaml_scalar(v)


def base_type(v):
    if isinstance(v, list):
        return "[ " + ", ".join(base_type(x) for x in v) + " ] : List"
    return type_name(v)


# Shapes: what each struct, and the whole data chunk, looks like once exported.
# A shape is a type name (Text, Number, Bool, List, Any or a struct) or ("array", [shapes]).


def value_shape(v):
    if isinstance(v, list):
        items = []
        for x in v:
            s = value_shape(x)
            if s not in items:
                items.append(s)
        return ("array", items)
    return type_name(v)


def shapes(program):
    """Returns {name: {field: shape}} for each struct, then for the data chunk as `Data`."""
    out = {s.name: {f.name: f.type or "Any" for f in s.fields} for s in program.structs.values()}
    if program.data:
        if "Data" in out:
            raise SilverError(
                f"line {program.structs['Data'].line}: a struct named `Data` clashes with the type exported for the data chunk")
        out["Data"] = {k: value_shape(v) for k, v in program.data.items()}
    return out


TS = {"Text": "string", "Number": "number", "Bool": "boolean", "List": "unknown[]", "Any": "unknown"}
PY = {"Text": "str", "Number": "int | float", "Bool": "bool", "List": "list", "Any": "Any"}
SCHEMA = {"Text": {"type": "string"}, "Number": {"type": "number"}, "Bool": {"type": "boolean"},
          "List": {"type": "array"}, "Any": {}}
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def ts_type(shape):
    if isinstance(shape, tuple):
        items = [ts_type(s) for s in shape[1]]
        if not items:
            return "unknown[]"
        return (items[0] if len(items) == 1 else "(" + " | ".join(items) + ")") + "[]"
    return TS.get(shape, shape)


def py_type(shape):
    if isinstance(shape, tuple):
        return "list[" + " | ".join(py_type(s) for s in shape[1]) + "]" if shape[1] else "list"
    return PY.get(shape, shape)


def schema_of(shape):
    if isinstance(shape, tuple):
        items = [schema_of(s) for s in shape[1]]
        if not items:
            return {"type": "array"}
        return {"type": "array", "items": items[0] if len(items) == 1 else {"anyOf": items}}
    return SCHEMA[shape] if shape in SCHEMA else {"$ref": f"#/$defs/{shape}"}


def object_schema(fields):
    return {"type": "object", "properties": {k: schema_of(s) for k, s in fields.items()},
            "required": list(fields), "additionalProperties": False}


def render_ts(program):
    blocks = []
    for name, fields in shapes(program).items():
        lines = [f"  {k if IDENT.fullmatch(k) else json.dumps(k)}: {ts_type(s)};" for k, s in fields.items()]
        blocks.append(f"export interface {name} {{\n" + "\n".join(lines) + "\n}\n")
    return "\n".join(blocks)


def render_schema(program):
    all_shapes = shapes(program)
    root = all_shapes.pop("Data", {})
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", **object_schema(root)}
    if all_shapes:
        schema["$defs"] = {name: object_schema(fields) for name, fields in all_shapes.items()}
    return json.dumps(schema, indent=4) + "\n"


def py_name(k):
    name = re.sub(r"\W+", "_", k).strip("_") or "field"
    if name[0].isdigit() or keyword.iskeyword(name):
        name = "f_" + name
    return name


def render_pydantic(program):
    all_shapes, blocks = shapes(program), []
    for name, fields in all_shapes.items():
        lines = [f"class {name}(BaseModel):", '    model_config = ConfigDict(extra="forbid")', ""]
        for k, s in fields.items():
            attr = py_name(k)
            alias = f" = Field(alias={json.dumps(k)})" if attr != k else ""
            lines.append(f"    {attr}: {py_type(s)}{alias}")
        blocks.append("\n".join(lines) + "\n")
    body = "\n\n".join(blocks)
    head = "from __future__ import annotations\n\n"
    if re.search(r"\bAny\b", body):
        head += "from typing import Any\n\n"
    names = "BaseModel, ConfigDict, Field" if "= Field(" in body else "BaseModel, ConfigDict"
    # Structs can name each other in any order, so annotations resolve once every class exists.
    rebuild = "".join(f"{name}.model_rebuild()\n" for name in all_shapes)
    return head + f"from pydantic import {names}\n\n\n" + body + "\n\n" + rebuild


def json_type(v):
    if isinstance(v, dict):
        return "Object"
    if v is None:
        return "null"
    return type_name(v)


def mismatches(v, shape, structs, where):
    """Lists how a JSON value differs from a shape; empty when it fits."""
    if isinstance(shape, tuple):
        if not isinstance(v, list):
            return [f"{where}: expected List, got {json_type(v)}"]
        out = []
        for i, x in enumerate(v):
            tries = [mismatches(x, s, structs, f"{where}[{i}]") for s in shape[1]]
            if tries and all(tries):
                # An object that can only be one struct gets that struct's own complaints.
                objects = [t for s, t in zip(shape[1], tries) if s in structs]
                if isinstance(x, dict) and len(objects) == 1:
                    out += objects[0]
                else:
                    kinds = " or ".join(s if isinstance(s, str) else "List" for s in shape[1])
                    out.append(f"{where}[{i}]: expected {kinds}, got {json_type(x)}")
        return out
    if shape == "Any":
        return []
    if shape in structs:
        if not isinstance(v, dict):
            return [f"{where}: expected {shape}, got {json_type(v)}"]
        fields = structs[shape]
        out = [f"{where}: missing `{k}`" for k in fields if k not in v]
        out += [f"{where}: `{k}` is not a field of {shape}" for k in v if k not in fields]
        for k, s in fields.items():
            if k in v:
                out += mismatches(v[k], s, structs, f"{where}.{k}")
        return out
    if json_type(v) != shape:
        return [f"{where}: expected {shape}, got {json_type(v)}"]
    return []


def check_json(value, program, struct=None):
    """Checks parsed JSON against a struct (an object or a list of them) or, without one, the data chunk."""
    structs = shapes(program)
    if struct is None:
        return mismatches(value, "Data", structs, "Data")
    if struct not in program.structs:
        raise SilverError(f"no struct `{struct}`; structs are {', '.join(program.structs)}")
    if isinstance(value, list):
        return [m for i, x in enumerate(value) for m in mismatches(x, struct, structs, f"[{i}]")]
    return mismatches(value, struct, structs, struct)


def render(program, kind):
    data = program.data
    if kind == "ts":
        return render_ts(program)
    if kind == "schema":
        return render_schema(program)
    if kind == "pydantic":
        return render_pydantic(program)
    if kind == "json":
        return json.dumps(plain(data), indent=4) + "\n"
    if kind == "yaml":
        return "\n".join(yaml_lines(plain(data), 0)) + "\n"
    if kind == "raw":
        return "{\n" + ",\n".join(f"\t{k} : {show(v)}" for k, v in data.items()) + "\n}\n"
    lines = [
        f"{s.name} [ " + ", ".join(f"{f.name} : {f.type or 'Any'}" for f in s.fields) + " ] : Struct"
        for s in program.structs.values()
    ]
    entries = [f"{k} {base_type(v)}" if isinstance(v, list) else f"{k} : {base_type(v)}" for k, v in data.items()]
    return "\n".join(lines + ["[ " + ", ".join(entries) + " ]"]) + "\n"


def run(path):
    """Parses the file and writes each export next to it. Returns the written paths."""
    path = Path(path)
    program = parse(path.read_text(encoding="utf-8"), path)
    written = []
    for kind in program.exports:
        out = path.with_name(path.stem + EXTENSIONS[kind])
        out.write_text(render(program, kind), encoding="utf-8")
        written.append(out)
    return written
