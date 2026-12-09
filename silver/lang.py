"""Silver: parse a .si file, fill in deltas and write the exports it asks for."""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

VERSION = "3.0.0"
TYPES = ("Text", "Number", "Bool", "List")
EXTENSIONS = {"json": ".json", "yaml": ".yaml", "raw": ".txt", "base": ".base"}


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


@dataclass
class Instance:
    struct: Struct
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


class Reader:
    def __init__(self, text):
        self.text, self.pos = text, 0

    @property
    def line(self):
        return self.text.count("\n", 0, self.pos) + 1

    def fail(self, message):
        raise SilverError(f"line {self.line}: {message}")

    def skip(self):
        while self.pos < len(self.text):
            if self.text[self.pos].isspace():
                self.pos += 1
            elif self.text.startswith("//", self.pos):
                end = self.text.find("\n", self.pos)
                self.pos = len(self.text) if end < 0 else end
            else:
                return

    def peek(self):
        self.skip()
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def expect(self, s):
        self.skip()
        if not self.text.startswith(s, self.pos):
            found = self.text[self.pos:self.pos + 12].split("\n")[0] or "end of file"
            self.fail(f"expected `{s}`, found `{found}`")
        self.pos += len(s)

    def accept(self, s):
        self.skip()
        if self.text.startswith(s, self.pos):
            self.pos += len(s)
            return True
        return False

    def until(self, stops):
        """Reads text up to the first of `stops`, trimmed. Field names may hold spaces."""
        self.skip()
        start = self.pos
        while self.pos < len(self.text) and not any(self.text.startswith(s, self.pos) for s in stops):
            self.pos += 1
        return self.text[start:self.pos].strip()

    def word(self):
        self.skip()
        m = re.compile(r"[A-Za-z_][A-Za-z0-9_]*").match(self.text, self.pos)
        if not m:
            self.fail("expected a name")
        self.pos = m.end()
        return m.group()


def parse(text):
    r = Reader(text)
    structs, data, exports, anonymous = {}, {}, [], []
    while r.peek():
        c = r.peek()
        if c == "<":
            s = parse_struct(r)
            if s.name in structs:
                r.fail(f"struct `{s.name}` is declared twice")
            structs[s.name] = s
        elif c == "{":
            parse_chunk(r, structs, data, anonymous)
        elif r.accept("export"):
            kind = r.word()
            if kind not in EXTENSIONS:
                r.fail(f"unknown export `{kind}`; valid exports are {', '.join(EXTENSIONS)}")
            exports.append(kind)
        else:
            r.fail(f"unexpected `{c}`")
    if anonymous:
        data = {"ano": anonymous, **data}
    program = Program(structs, data, exports)
    resolve(program)
    return program


def parse_struct(r):
    r.expect("<")
    name = r.word()
    r.expect(":")
    fields = []
    while not r.accept(">"):
        f = Field(r.until((",", ".", "=>", ">")))
        if not f.name:
            r.fail(f"empty field name in struct `{name}`")
        if r.accept("."):
            f.type = r.word()
        if r.accept("=>"):
            r.expect("(")
            depth, start = 1, r.pos
            while depth:
                if r.pos >= len(r.text):
                    r.fail(f"unclosed `(` in delta of `{f.name}`")
                depth += {"(": 1, ")": -1}.get(r.text[r.pos], 0)
                r.pos += 1
            f.delta = r.text[start:r.pos - 1].strip()
        fields.append(f)
        if not r.accept(","):
            r.expect(">")
            break
    return Struct(name, fields)


def parse_chunk(r, structs, data, anonymous):
    r.expect("{")
    while not r.accept("}"):
        if r.peek() in "'\"":
            key = parse_string(r)
        else:
            key = r.word()
        r.expect(":")
        value = parse_value(r, structs, data)
        if key == "ano":
            anonymous.append(value)
        else:
            if key in data:
                r.fail(f"key `{key}` is set twice")
            data[key] = value
        if not r.accept(","):
            r.expect("}")
            break


def parse_string(r):
    quote = r.peek()
    r.pos += 1
    end = r.text.find(quote, r.pos)
    if end < 0:
        r.fail("unclosed string")
    value, r.pos = r.text[r.pos:end], end + 1
    return value


NUMBER = re.compile(r"-?\d+(\.\d+)?(?![\w.])")


def parse_value(r, structs, data):
    c = r.peek()
    if c in "'\"":
        return parse_string(r)
    if c == "[":
        r.pos += 1
        items = []
        while not r.accept("]"):
            if not r.peek():
                r.fail("unclosed `[`")
            items.append(parse_value(r, structs, data))
            r.accept(",")
        return items
    m = NUMBER.match(r.text, r.pos)
    if m:
        r.pos = m.end()
        return float(m.group()) if m.group(1) else int(m.group())
    line = r.line
    name = r.word()
    if name.lower() in ("true", "false"):
        return name.lower() == "true"
    if r.peek() == "[":
        return parse_instance(r, name, structs, data)
    return Ref(name, line)


def parse_instance(r, name, structs, data):
    struct = structs.get(name)
    if not struct:
        r.fail(f"unknown struct `{name}`")
    names = [f.name for f in struct.fields]
    r.expect("[")
    inst = Instance(struct)
    while not r.accept("]"):
        fname = r.until(("=", "]"))
        if fname not in names:
            r.fail(f"`{fname}` is not a field of `{name}`; fields are {', '.join(names)}")
        r.expect("=")
        inst.values[fname] = parse_value(r, structs, data)
        if not r.accept("|"):
            r.expect("]")
            break
    return inst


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
                raise SilverError(f"deltas in `{inst.struct.name}` depend on each other: {names}")
        for f in inst.struct.fields:
            value = inst.values[f.name]
            if f.type and value != "" and type_name(value) != f.type:
                raise SilverError(
                    f"`{inst.struct.name}.{f.name}` must be {f.type}, got {type_name(value)} {show(value)}")

    for s in program.structs.values():
        for f in s.fields:
            if f.type and f.type not in TYPES and f.type not in program.structs:
                raise SilverError(f"`{s.name}.{f.name}` has unknown type `{f.type}`")
    for key in list(program.data):
        program.data[key] = walk(program.data[key], (key,))


WAIT = object()
OPERAND = re.compile(r"\s*([+\-*/()])\s*")


def evaluate(expr, inst, program):
    """Evaluates + - * / over numbers, strings, keys and `Struct.field`. Returns WAIT if a field isn't filled yet."""
    tokens = [t for t in OPERAND.split(expr) if t.strip()]
    values = {}
    for i, tok in enumerate(tokens):
        tok = tok.strip()
        if tok in "+-*/()":
            continue
        if NUMBER.fullmatch(tok):
            values[i] = float(tok) if "." in tok else int(tok)
        elif tok[0] in "'\"" and tok[-1] == tok[0]:
            values[i] = tok[1:-1]
        elif tok.startswith(inst.struct.name + "."):
            fname = tok[len(inst.struct.name) + 1:]
            if fname not in [f.name for f in inst.struct.fields]:
                raise SilverError(f"delta `{expr}`: `{fname}` is not a field of `{inst.struct.name}`")
            if fname not in inst.values:
                return WAIT
            values[i] = inst.values[fname]
        elif tok in program.data and not isinstance(program.data[tok], Ref):
            values[i] = program.data[tok]
        else:
            raise SilverError(f"delta `{expr}`: unknown name `{tok}`")
    if any(v == "" for v in values.values()):
        return ""
    pos = 0

    def atom():
        nonlocal pos
        tok = tokens[pos].strip()
        if tok == "(":
            pos += 1
            v = sum_()
            pos += 1
            return v
        if tok == "-":
            pos += 1
            return -atom()
        v = values[pos]
        pos += 1
        return v

    def product():
        nonlocal pos
        v = atom()
        while pos < len(tokens) and tokens[pos].strip() in "*/":
            op = tokens[pos].strip()
            pos += 1
            rhs = atom()
            v = v * rhs if op == "*" else v / rhs
        return v

    def sum_():
        nonlocal pos
        v = product()
        while pos < len(tokens) and tokens[pos].strip() in "+-":
            op = tokens[pos].strip()
            pos += 1
            rhs = product()
            v = v + rhs if op == "+" else v - rhs
        return v

    try:
        result = sum_()
    except TypeError:
        raise SilverError(f"delta `{expr}` mixes text and numbers")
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


def render(program, kind):
    data = program.data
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
    program = parse(path.read_text(encoding="utf-8"))
    written = []
    for kind in program.exports:
        out = path.with_suffix(EXTENSIONS[kind])
        out.write_text(render(program, kind), encoding="utf-8")
        written.append(out)
    return written
