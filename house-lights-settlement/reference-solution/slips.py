"""Joint evidence from partial remittances, priced before award voting."""
from itertools import combinations


def credits(ach, day):
    return tuple((day, row[3:12], int(row[29:39])) for row in ach if row.startswith("6"))


def _matches(window, day, routing):
    first, last, mask, _ = window
    return first <= day <= last and all(a == "?" or a == b for a, b in zip(mask, routing))


def _choices(window, entries):
    valid = [(1 << ix, amount) for ix, (day, route, amount) in enumerate(entries)
             if _matches(window, day, route)]
    target = window[3]
    rows = [(target, 0, 0)]
    rows.extend((abs(target-cents), mark, cents) for mark, cents in valid)
    rows.extend((abs(target-a-b), m|n, a+b) for (m,a), (n,b) in combinations(valid,2))
    return sorted(rows)


def _residual(other, taken):
    # Each entry is indivisible. Equal routing numbers, amounts or traces
    # still occupy separate positions in the full population of payments.
    return next(error for error, used, _ in other if not taken & used)


def _worst(a, b):
    return (a, b) if a >= b else (b, a)


class Evidence:
    def __init__(self, request, issued):
        self.windows = request.get("windows", ())
        self.bank = request["bank"]
        self.issued = issued

    def _menus(self, opened):
        entries = self.issued + opened
        menus = [_choices(w, entries) for w in self.windows]
        while len(menus) < 2:
            menus.append([(0,0,0)])
        return menus

    @staticmethod
    def _minimum(left, right):
        return min(_worst(delta, _residual(right, used)) for delta, used, _ in left)

    def profile(self, opened):
        return self._minimum(*self._menus(opened))[:len(self.windows)]

    def _score(self, amount, profile):
        # The existing journal engine accepts a nonnegative distance. Each
        # window covers at most two 10-digit entries, so this preserves the
        # full order and ties of (bank distance, largest error, smaller error).
        result = abs(amount-self.bank)
        for error in profile:
            result = result * 20_000_000_000 + error
        return result

    def price(self, ach):
        entries = credits(ach, 1)
        return self._score(sum(p[2] for p in entries), self.profile(entries))

    def bulk(self, subtotal, fixed_ach, active_route):
        # Only the selling venue's ACH row can vary. For each possible
        # companion it has, the other window's best disjoint subset is fixed.
        fixed = credits(fixed_ach, 1)
        offset = sum(p[2] for p in fixed)
        menus = self._menus(fixed)
        best_fixed = self._minimum(*menus)
        terms = set()
        for i, window in enumerate(self.windows):
            if _matches(window, 1, active_route):
                for _, used, total in menus[i]:
                    if used.bit_count() < 2:
                        terms.add((window[3]-total, _residual(menus[1-i], used)))
        width = len(self.windows)

        def price(gross):
            total = subtotal(gross)
            sale = total-offset
            best = best_fixed
            if sale:
                for goal, other in terms:
                    pair = _worst(abs(goal-sale), other)
                    if pair < best:
                        best = pair
            return self._score(total, best[:width])
        return price
