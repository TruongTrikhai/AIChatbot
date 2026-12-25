"""Pre-D34. Show the generator whole clauses in legal order instead of loose fragments.

The corpus stores one row per article heading, clause or point. The ranking is unchanged; it
only decides which clauses to show. A chosen point brings its clause lead and its sibling
points, because the parts of a rule are usually needed together. Penalty decrees are left
out unless the question is about a fine. Effective dates are not shown, since the passages
are already filtered by date and the model tended to repeat dates that nobody asked for.
"""

import re

from src.rag.query_rewriter import normalize
from src.utils.full_generation_d25 import active

PENALTY = {"283/2026/NĐ-CP", "12/2022/NĐ-CP"}
FINE = re.compile(r"\bphạt\b|\bxử lý\b|\bchế tài\b|\bvi phạm hành chính\b")
CLAUSE = re.compile(r"^(.+?_D[^_]+)(_K[^_]+)?")


def place(chunk):
    """Article id and clause id of a row; the article heading has no clause."""
    match = CLAUSE.match(chunk["provision_id"])
    if match is None:
        return chunk["provision_id"], chunk["provision_id"]
    return match[1], match[1] + (match[2] or "")


class Library:
    def __init__(self, chunks):
        self.chunks = chunks
        self.articles, self.clauses = {}, {}
        for chunk in chunks.values():
            article, clause = place(chunk)
            self.articles.setdefault(article, []).append(chunk)
            self.clauses.setdefault(clause, []).append(chunk)
        for rows in [*self.articles.values(), *self.clauses.values()]:
            rows.sort(key=lambda c: (c["start"], c["chunk_id"]))

    def select(self, ranked, question, day, count, budget, whole=0):
        """Chunk ids to show, in ranking order of their clauses, within `budget` tokens.

        An article of at most `whole` tokens is shown completely.
        """
        fine = FINE.search(normalize(question))
        chosen, used = [], 0
        for cid in ranked:
            chunk = self.chunks[cid]
            if cid in chosen or (chunk["doc_number"] in PENALTY and not fine):
                continue
            article, clause = place(chunk)
            heading = [c for c in self.clauses.get(article, []) if active(c, day)]
            full = [c for c in self.articles[article] if active(c, day)]
            part = heading + [c for c in self.clauses[clause] if active(c, day)]
            options = [part, heading + [chunk], [chunk]]
            if whole and count("\n".join(c["verbatim_text"] for c in full)) <= whole:
                options.insert(0, full)
            for option in options:
                new = [c for c in {c["chunk_id"]: c for c in option}.values() if c["chunk_id"] not in chosen]
                size = count("\n".join(c["verbatim_text"] for c in new)) if new else 0
                if used + size <= budget:
                    chosen += [c["chunk_id"] for c in new]
                    used += size
                    break
        return chosen

    def render(self, chosen):
        """Articles in order of first choice; rows inside an article in legal order."""
        groups = {}
        for cid in chosen:
            groups.setdefault(place(self.chunks[cid])[0], []).append(self.chunks[cid])
        blocks = []
        for rows in groups.values():
            rows.sort(key=lambda c: (c["start"], c["chunk_id"]))
            title = rows[0]["doc_title"].split(" (")[0].split(" quy định")[0]
            number = next(h for h in rows[0]["hierarchy_path"] if h.startswith("Điều")) if any(
                h.startswith("Điều") for h in rows[0]["hierarchy_path"]
            ) else ""
            body = "\n".join(" ".join(c["verbatim_text"].split()) for c in rows)
            blocks.append(f"[{title}, {number}]\n{body}")
        return "\n\n".join(blocks)
