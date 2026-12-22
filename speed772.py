"""Index subtitle overlap without changing score, source order or quote limits."""
from collections import Counter, defaultdict
from difflib import SequenceMatcher


class SubtitleIndex:
    def __init__(self, sources, ngrams):
        self.sources = sources
        self.grams = ngrams
        self.by_phrase = {4: defaultdict(list), 5: defaultdict(list)}
        self.bits = {}
        self.buckets = defaultdict(list)
        for pos, (_, source) in enumerate(sources):
            words = source.split()
            for count, table in self.by_phrase.items():
                for phrase in ngrams(words, count):
                    table[phrase].append(pos)
            self.buckets[len(source)].append((pos, self._mask(source)))

    def _mask(self, text):
        # A bit identifies (character, occurrence number), so the number of set
        # bits in an intersection is a strict upper bound on matched characters.
        if len(text) > 2048:
            return None
        mask = 0
        for ch, count in Counter(text).items():
            for i in range(count):
                key = (ch, i)
                if key not in self.bits:
                    if len(self.bits) >= 8192:
                        return None
                    self.bits[key] = len(self.bits)
                mask |= 1 << self.bits[key]
        return mask

    def split_match(self, line, words):
        key = tuple(words[:4])
        for pos in self.by_phrase[4].get(key, ()):
            cid, source = self.sources[pos]
            if len(source) > len(line) + 2 and f' {line} ' in f' {source} ':
                return cid, round(len(line) / len(source), 3)
        return None

    def overlap(self, words, size, minimum):
        grams = self.grams(words, size)
        table = self.by_phrase[size]
        hits = Counter(i for g in grams for i in table.get(g, ()))
        winner, score = None, 0.
        # Keep the historical rounded tie behaviour in original cue order.
        for i in sorted(hits):
            fraction = hits[i] / len(grams)
            if fraction >= minimum and fraction > score:
                winner, score = self.sources[i][0], round(fraction, 3)
        return (winner, score) if winner else None

    def fuzzy(self, line, threshold):
        mask = self._mask(line)
        length = len(line)
        gap = max(10, length * .45)
        best, answer = len(self.sources), None
        for size, entries in self.buckets.items():
            total = size + length
            if abs(size-length) > gap or 2.0 * min(size, length) / total < threshold:
                continue
            for pos, other in entries:
                if pos >= best:
                    break
                if mask is not None and other is not None:
                    if 2.0 * (other & mask).bit_count() / total < threshold:
                        continue
                cid, source = self.sources[pos]
                score = SequenceMatcher(None, line, source).ratio()
                if score >= threshold:
                    best, answer = pos, (cid, round(score, 3))
                    break
        return answer
