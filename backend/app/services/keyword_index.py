"""BM25 keyword search over the stored chunks.

Embeddings find passages with the same meaning but can miss exact terms such
as module names, codes and numbers. BM25 finds those; the retriever fuses both.
"""

import math
import re
from collections import Counter

# Words too common to say anything about a passage (en, de, fr, es).
STOPWORDS = frozenset("""
a an and are as at be but by do does for from has have how i in is it its me my of on or
our so that the their them there these they this to was we were what when where which who
why will with you your about tell much many can could would should
der die das den dem des ein eine einer eines einem einen und oder aber ist sind war waren
wird werden hat haben ich du er sie es wir ihr mir mich von vom zu zum zur mit auf aus bei
für im in an am als auch nicht nur wie was wer wo wann warum welche welcher welches dass
über unter nach vor durch um sich man kann
le la les un une des du de et ou mais est sont a ont je tu il elle nous vous ils elles que
qui quoi dans sur pour par avec ce cette ces au aux en ne pas plus comment quel quelle
el los las uno una unos unas y o pero es son ha han yo tú él ella nosotros que qué en con
por para del al se no más cómo cuál este esta estos estas su sus lo
""".split())

_TOKEN = re.compile(r"\w+", re.UNICODE)
_HYPHENATED = re.compile(r"\w+(?:-\w+)+", re.UNICODE)

# Credit points are written "LP" in German regulations but asked about as
# "Leistungspunkte", "credits" or "ECTS"; all map to one extra token.
_SYNONYMS = {
    word: "creditpoints"
    for word in (
        "lp", "leistungspunkt", "leistungspunkte", "leistungspunkten",
        "ects", "credit", "credits", "kreditpunkte", "cp",
    )
}


def tokenize(text: str) -> list[str]:
    text = text.lower()
    tokens = [
        token
        for token in _TOKEN.findall(text)
        if token not in STOPWORDS and len(token) > 1
    ]
    # German writes compounds both ways ("Master-Arbeit" / "Masterarbeit"),
    # so a hyphenated word also counts as its joined form.
    tokens += [word.replace("-", "") for word in _HYPHENATED.findall(text)]
    # Abbreviations a question rarely uses the same way as the document.
    tokens += [_SYNONYMS[token] for token in tokens if token in _SYNONYMS]
    return tokens


class KeywordIndex:
    K1 = 1.5
    B = 0.75

    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        self.term_counts = [Counter(tokenize(chunk["text"])) for chunk in chunks]
        self.lengths = [sum(counts.values()) for counts in self.term_counts]
        self.average_length = (sum(self.lengths) / len(chunks)) if chunks else 0.0

        containing = Counter()
        for counts in self.term_counts:
            containing.update(counts.keys())
        total = len(chunks)
        self.idf = {
            term: math.log(1 + (total - n + 0.5) / (n + 0.5))
            for term, n in containing.items()
        }

    def search(
        self,
        query: str,
        document_id: int | None = None,
        n_results: int = 20,
    ) -> list[dict]:
        """Chunks sharing meaningful words with the query, best first. Non-matches are left out."""
        terms = [term for term in set(tokenize(query)) if term in self.idf]
        if not terms:
            return []

        scored = []
        for chunk, counts, length in zip(self.chunks, self.term_counts, self.lengths):
            if document_id is not None and chunk["document_id"] != document_id:
                continue
            score = 0.0
            for term in terms:
                frequency = counts.get(term, 0)
                if frequency:
                    norm = 1 - self.B + self.B * length / self.average_length
                    score += self.idf[term] * frequency * (self.K1 + 1) / (
                        frequency + self.K1 * norm
                    )
            if score > 0:
                scored.append((score, chunk))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [chunk for _, chunk in scored[:n_results]]
