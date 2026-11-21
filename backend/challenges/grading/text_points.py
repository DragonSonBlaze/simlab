"""What the text grader reads from a question: its points, its misconceptions, its hidden numbers.

The points are the teacher's rubric lines, one per line, in order. The metadata made on Save may add
optional extras per point; if it's missing, failed, or doesn't line up with the rubric, it's ignored.
"""

from ..checks import number_tokens


def references(question):
    """The reference answers: a list of strings, or a single string from older data."""
    answer = question.answer
    if isinstance(answer, str):
        return [answer]
    if isinstance(answer, list):
        return [r for r in answer if isinstance(r, str)]
    return []


def metadata_data(question):
    """The metadata's data, only when the call that made it succeeded."""
    metadata = question.metadata if isinstance(question.metadata, dict) else {}
    data = metadata.get("data")
    if metadata.get("status") == "ok" and isinstance(data, dict):
        return data
    return {}


def text_field(extra, key):
    """A trimmed string from a metadata item, or "" when it's missing or not text."""
    if isinstance(extra, dict) and isinstance(extra.get(key), str):
        return extra[key].strip()
    return ""


def points_for(question):
    """One dict per rubric line, ids from 1. Extras come from the metadata only if it lines up."""
    lines = [line.strip() for line in (question.rubric or "").splitlines() if line.strip()]
    extras = metadata_data(question).get("points")
    if not isinstance(extras, list) or len(extras) != len(lines):
        extras = [{}] * len(lines)
    points = []
    for i, (line, extra) in enumerate(zip(lines, extras)):
        points.append(
            {
                "id": i + 1,
                "text": line,
                "marks": 1,  # equal marks for now; the score formula already uses this
                "partial_if": text_field(extra, "partial_if"),
                "not_enough": text_field(extra, "not_enough"),
                # A hint reaches a student only if the metadata checks marked it usable.
                "hint": text_field(extra, "hint") if isinstance(extra, dict) and extra.get("hint_usable") is True else "",
            }
        )
    return points


def misconceptions_for(question, point_count):
    """{id: misconception} for the well-formed metadata items. The first of a duplicate id wins."""
    items = metadata_data(question).get("misconceptions")
    if not isinstance(items, list):
        return {}
    found = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        mid, point = item.get("id"), item.get("breaks_point")
        if not isinstance(mid, str) or not mid or mid in found:
            continue
        # bool is a subclass of int in Python, so True would otherwise pass as point 1.
        if not isinstance(point, int) or isinstance(point, bool) or not 1 <= point <= point_count:
            continue
        found[mid] = {
            "id": mid,
            "statement": text_field(item, "statement"),
            "breaks_point": point,
            "feedback": text_field(item, "feedback") if item.get("feedback_usable") is True else "",
        }
    return found


def hidden_numbers(question):
    """Numbers in the sim's hidden physics model, which must never reach a student."""
    if question.challenge_id is None:
        return set()  # unsaved questions (tests, the eval): no database access
    simulation = question.challenge.simulation
    if simulation is None:
        return set()
    return number_tokens(simulation.physics_model or "")
