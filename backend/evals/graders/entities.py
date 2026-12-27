"""Entities: names and aliases compared after normalising case, articles and punctuation."""

from app.bible.models import EntityBase
from evals.cases import Entities, ExpectedEntity
from evals.graders.matching import Grade, same_name, similar_name


def _match(expected: Entities, entity: EntityBase) -> ExpectedEntity | None:
    """The name decides before the aliases: a shared family name must not lead to a relative."""
    for names in ([entity.name], entity.aliases):
        for e in expected.expected:
            if same_name(names, e.names):
                return e
    return None


def grade(expected: Entities, found: list[EntityBase]) -> Grade:
    """A second entry for the same element is a false alarm: the author would have to merge
    it. The type is only noted."""
    result = Grade()
    hits: dict[str, str] = {}
    unknown = []
    for entity in found:
        match = _match(expected, entity)
        if match is None:
            unknown.append(entity)
        elif match.names[0] in hits:
            result.false_alarms.append(f"{entity.name} (again: {match.names[0]})")
        else:
            hits[match.names[0]] = entity.name
            if entity.type != match.type:
                result.notes.append(f"{entity.name}: {entity.type}, expected {match.type}")
    for e in expected.expected:
        (result.found if e.names[0] in hits else result.missed).append(e.names[0])
    for entity in unknown:
        names = [entity.name, *entity.aliases]
        if same_name(names, expected.tolerated):
            continue
        close = [
            e.names[0]
            for e in expected.expected
            if e.names[0] not in hits and similar_name(names, e.names)
        ]
        if close:
            result.doubtful += [(name, entity.name) for name in close]
        else:
            result.false_alarms.append(entity.name)
    return result
