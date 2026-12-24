"""Merge independent results without changing per-question citation order."""
import re

REF = re.compile(r"\[(\d+)\]")


def merge_parts(parts, fallback):
    sources, positions, lines = [], {}, []
    for question, result, answer in parts:
        local = {}
        for index, source in enumerate(result.sources, 1):
            key = (source.document_id, source.chunk_id)
            if key not in positions:
                sources.append(source)
                positions[key] = len(sources)
            local[index] = positions[key]
        refs = REF.findall(answer)
        if answer == fallback or not result.sources:
            text = fallback
        elif not refs or any(int(ref) not in local for ref in refs):
            text = "Unable to verify the source references for this part."
        else:
            text = REF.sub(lambda m: f"[{local[int(m[1])]}]", answer)
        # Keep user-supplied bracketed numbers out of the citation namespace.
        label = question.replace("[", "(").replace("]", ")")
        lines.append(f"{label}\n{text}")
    return "\n\n".join(lines), sources
