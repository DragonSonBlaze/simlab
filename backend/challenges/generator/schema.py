"""Call 1's reply schema, built from the sim card at run time, and a small checker for it (G1).

Strict structured output: every property is listed in `required`, no extra properties, and the card's own
names are enums, so the model can't name a control, readout or tool the sim doesn't have. Field order is the
order the model writes (GENERATE_CALL §4, prompts/generate_challenge_v1/03_what_you_return.md): every
explanation before the decision it supports.

Only keywords the structured-output API accepts are used (type, properties, required, additionalProperties,
items, enum, anyOf). Counts and lengths are checked in code (LIMITS, and the gate), not asked of the API.

sim_setup can't be "any subset of the controls" under strict mode (every property is required), so it lists
every control of the card, each a number, a text, or null for "not set". `convert.without_unset` drops the
nulls before anything else reads it.
"""

CANDIDATES_PER_SLOT = 2  # decision D4
KINDS = ("predict", "experiment", "measure", "explain")

# Counts checked by G1, by path (G3 owns the counts inside an answer block, G13 the goals).
LIMITS = {
    "facts": (2, 6),
    "slots.*.candidates": (CANDIDATES_PER_SLOT, CANDIDATES_PER_SLOT),
    "slots.*.candidates.*.meta.concepts": (1, 3),
    "slots.*.candidates.*.text.references": (1, 2),
    "slots.*.candidates.*.algebra.derivation": (2, 6),
}


def string():
    return {"type": "string"}


def array(items):
    return {"type": "array", "items": items}


def obj(**properties):
    """An object whose properties are all required, in the order given."""
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def nullable(schema):
    return {"anyOf": [schema, {"type": "null"}]}


def candidate_schema(card):
    controls = [c["name"] for c in card.controls]
    observables = [o["name"] for o in card.observables]
    if not observables:
        raise ValueError("The card has no readouts or tools, so nothing can be observed.")
    return obj(
        goal={"type": "integer"},
        facts_used=array(string()),
        scenario=string(),
        controls_used=array({"type": "string", "enum": controls}),
        observes=array({"type": "string", "enum": observables}),
        sim_setup=obj(**{name: {"type": ["number", "string", "null"]} for name in controls}),
        setup_instructions=string(),
        measured_with={"type": "string", "enum": observables + [""]},
        kind={"type": "string", "enum": list(KINDS)},
        prompt=string(),
        choice=nullable(
            obj(
                options=array(obj(misconception=string(), text=string(), feedback=string())),
                why_right=string(),
                answer={"type": "integer"},
            )
        ),
        text=nullable(obj(points=array(obj(fact=string(), point=string())), references=array(string()))),
        algebra=nullable(obj(symbols=array(string()), derivation=array(string()), answer=string())),
        meta=obj(topic=string(), concepts=array(string())),
    )


def reply_schema(card):
    """The whole reply: the plan (facts, goals, title, statement) then one entry per slot, two candidates each."""
    return obj(
        facts=array(obj(id=string(), quote=string(), fact=string())),
        learning_goals=array(string()),
        storyline=string(),
        title=string(),
        statement=string(),
        slots=array(obj(slot={"type": "integer"}, candidates=array(candidate_schema(card)))),
    )


# --- A small checker for these schemas (jsonschema isn't installed, and only this subset is used) ---


class Issue:
    """One thing wrong with a reply. kind: type, missing, extra or enum (only the first two block later checks)."""

    def __init__(self, path, kind, message):
        self.path, self.kind, self.message = path, kind, message

    def __repr__(self):
        return f"Issue({self.path!r}, {self.kind!r}, {self.message!r})"


def is_type(value, name):
    if name == "null":
        return value is None
    if name == "object":
        return isinstance(value, dict)
    if name == "array":
        return isinstance(value, list)
    if name == "string":
        return isinstance(value, str)
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return False


def check(value, schema, path=""):
    """The issues (Issue list) of `value` against `schema`; [] when it matches."""
    if "anyOf" in schema:
        branches = schema["anyOf"]
        if value is None and any(b.get("type") == "null" for b in branches):
            return []
        real = [b for b in branches if b.get("type") != "null"]
        return check(value, real[0], path) if real else []
    types = schema.get("type")
    types = types if isinstance(types, list) else [types]
    if not any(is_type(value, t) for t in types):
        return [Issue(path, "type", f"{path or 'the reply'} must be {' or '.join(types)}")]
    issues = []
    if "enum" in schema and value not in schema["enum"]:
        issues.append(Issue(path, "enum", f"{path}: {value!r} isn't one of the card's names"))
    if isinstance(value, dict) and "properties" in schema:
        for name, sub in schema["properties"].items():
            where = f"{path}.{name}" if path else name
            if name not in value:
                issues.append(Issue(where, "missing", f"{where} is missing"))
            else:
                issues += check(value[name], sub, where)
        for name in value:
            if name not in schema["properties"]:
                issues.append(Issue(f"{path}.{name}" if path else name, "extra", f"{name} isn't a field of {path or 'the reply'}"))
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            issues += check(item, schema["items"], f"{path}.{i}" if path else str(i))
    return issues


def leaf_paths(schema, prefix="", collapse=("sim_setup",)):
    """Dotted paths of every leaf field, "*" for an array item ("slots.*.candidates.*.choice.options.*.text").

    Under a name in `collapse` the properties are card-specific, so they become one "*" (sim_setup.*)."""
    if "anyOf" in schema:
        found = []
        for branch in schema["anyOf"]:
            if branch.get("type") != "null":
                found += leaf_paths(branch, prefix, collapse)
        return found
    if schema.get("type") == "object":
        name = prefix.rstrip(".").rsplit(".", 1)[-1]
        if name in collapse:
            return [f"{prefix}*"]
        return [p for key, sub in schema["properties"].items() for p in leaf_paths(sub, f"{prefix}{key}.", collapse)]
    if schema.get("type") == "array":
        return leaf_paths(schema["items"], f"{prefix}*.", collapse)
    return [prefix.rstrip(".")]
