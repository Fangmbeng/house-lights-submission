"""Apply signed bank evidence and carry corrected liabilities across dates."""

from collections import defaultdict
from itertools import combinations, product
from math import lcm, prod
import json

from finance import Night, packed
from gates import Desk
from recovery import Journal, Votes


def load_day(directory, late=None, journal=True):
    def read(name):
        return json.loads((directory / name).read_text(encoding="utf-8"))

    desk = Desk()
    desk.deliver(read("GATES.JSON")["batches"])
    corrected = Desk()
    if late is not None:
        corrected.deliver(read("GATES.JSON")["batches"])
        corrected.deliver(late)
    recovery = Journal(read("RECOVERY.JSON")) if journal else None
    return Night(directory), desk, corrected, recovery


def corrections(night, original, corrected):
    changed = []
    keys = original.carry.keys() | corrected.carry.keys() | original.paid.keys() | corrected.paid.keys()
    for key in sorted(keys):
        old, old_hold, _ = original.carry.get(key, (0, 0, night.date))
        new, new_hold, _ = corrected.carry.get(key, (0, 0, night.date))
        cash = new + corrected.paid.get(key, 0) - old - original.paid.get(key, 0)
        hold = new_hold - old_hold
        if cash or hold:
            changed.append([key, cash, hold])
    return changed


def adjusted(carry, postings, date):
    result = carry.copy()
    for key, cash_delta, hold_delta in postings:
        cash, hold, day = result.get(key, (0, 0, date))
        cash, hold = cash + cash_delta, hold + hold_delta
        if cash or hold:
            result[key] = cash, hold, day
        else:
            result.pop(key, None)
    return result


def matches(routing, pattern):
    return all(a == b or b == "?" for a, b in zip(routing, pattern))


def window_errors(windows, closed, opened):
    if not windows:
        return ()
    credits = [(date, routing, cents) for date, payments in enumerate((closed, opened))
               for routing, cents in payments.values()
               if any(first <= date <= last and matches(routing, pattern)
                      for first, last, pattern, _ in windows)]
    subsets = []
    for first, last, pattern, target in windows:
        candidates = [(1 << index, cents) for index, (date, routing, cents) in enumerate(credits)
                      if first <= date <= last and matches(routing, pattern)]
        choices = [(abs(target), 0)]
        choices.extend((abs(target - cents), mask) for mask, cents in candidates)
        choices.extend((abs(target - ca - cb), a | b)
                       for (a, ca), (b, cb) in combinations(candidates, 2))
        subsets.append(sorted(choices))
    if len(subsets) == 1:
        return (subsets[0][0][0],)
    result = (max(windows[0][3], windows[1][3]), min(windows[0][3], windows[1][3]))
    for error, mask in subsets[0]:
        if error > result[0]:
            break
        for other, used in subsets[1]:
            if not mask & used:
                result = min(result, (max(error, other), min(error, other)))
                break
    return result


def schedule(history):
    return tuple(option.awards for option in history)


def damage(history):
    return sum(option.cost for option in history)


def vote_list(journals, candidates):
    groups = defaultdict(list)
    for histories, payload in candidates:
        groups[tuple(map(schedule, histories))].append((histories, payload))
    scale = lcm(*(len(group) for group in groups.values()))
    votes = Votes(journals)
    votes.count = len(groups) * scale
    for group in groups.values():
        weight = scale // len(group)
        for histories, _ in group:
            index = 0
            for history in histories:
                for option in history:
                    votes.add(index, option, weight)
                    index += 1
    votes.score()

    def key(candidate):
        histories, _ = candidate
        risks, breaks = votes.measure((option for h in histories for option in h), 0)
        return tuple(sorted(risks, reverse=True)), breaks, tuple(
            journal.sequence(h) for journal, h in zip(journals, histories))

    chosen, payload = min(candidates, key=key)
    return chosen, payload, votes.records(chosen)


def paired(directory, night, desk, journal, evidence):
    sealed = evidence.get("sealed")
    previous, first, corrected, closed_journal = load_day(
        directory / "CLOSED", evidence["late"], journal=sealed is not None)
    closed_options = []
    closed_histories = closed_journal.all_histories() if sealed is not None else [()]
    for history in closed_histories:
        rows = closed_journal.rows(history) if closed_journal else []
        original = previous.settle(rows, first, closed=True)
        if sealed is not None:
            if (original.totals["check_count"]
                    or [[key, cents] for key, (_, cents) in sorted(original.ach.items())] != sealed["ach"]
                    or sum(row[0] for row in original.carry.values()) != sealed["cash"]
                    or sum(row[1] for row in original.carry.values()) != sealed["reserve"]):
                continue
        changed = previous.settle(rows, corrected, closed=True)
        postings = corrections(previous, original, changed)
        carry = adjusted(original.carry if sealed else night.carry, postings, previous.date)
        closed_options.append((history, original.ach, postings, carry))
    least = min(damage(option[0]) for option in closed_options)
    closed_options = [option for option in closed_options if damage(option[0]) == least]
    windows = evidence.get("windows", [])
    journals = [closed_journal, journal] if sealed else [journal]
    if evidence["bulk"]:
        chosen, payload, records, count = bulk_vote(night, desk, journals, closed_options,
                                                    evidence["bank"], windows)
    else:
        open_histories = list(journal.minimum_histories())
        best = None
        eligible = []
        for closed, ach, postings, carry in closed_options:
            for opened in open_histories:
                settlement = night.settle(journal.rows(opened), desk, carry)
                gap = abs(settlement.credit - evidence["bank"])
                if best is not None and gap > best[0]:
                    continue
                errors = window_errors(windows, ach, settlement.ach)
                score = gap, errors
                if best is None or score < best:
                    best, eligible = score, []
                if score == best:
                    histories = (closed, opened) if sealed else (opened,)
                    eligible.append((histories, (postings, carry, errors)))
        chosen, payload, records = vote_list(journals, eligible)
        count = len(eligible)
    postings, carry, errors = payload
    settlement = night.settle(journal.rows(chosen[-1]), desk, carry, report=True)
    record = dict(gap=abs(settlement.credit - evidence["bank"]), histories=count,
                  credit=settlement.credit, postings=postings, closed=corrected.snapshot())
    if "windows" in evidence:
        record["window_errors"] = errors
    if sealed:
        record["closed_recovery"] = records[0]
    return settlement, records[-1], record


def freeze(carry):
    return tuple(sorted(carry.items()))


def rolling(directory, night, desk, journal, evidence):
    days = [load_day(directory / "CLOSED" / f"{index:02}", close["late"])
            for index, close in enumerate(evidence["closes"])]
    days.append((night, desk, None, journal))
    journals = [day[3] for day in days]
    n = len(days)
    names = [[] for _ in days]
    dates = {}
    for name, (day, pattern) in evidence["references"].items():
        dates[name] = day
        names[day].append((name, pattern))
    documents = [[] for _ in days]
    for refs, cents in evidence["receipts"]:
        documents[max(dates[name] for name in refs)].append((refs, cents))
    returned = [None] * n
    for name, rows in evidence.get("returns", {}).items():
        day = dates[name]
        returned[day] = name, rows, packed(days[day + 1][0].returns[rows[0]][20:25])

    # Keep the set of feasible prior-date name amounts for each history.
    # Documents on later dates can distinguish these amounts, while multiple
    # assignments with the same sequence and returned owner count only once.
    initial = freeze(days[0][0].carry), (), ((),)
    states = {initial}
    graph = []
    for index, (batch, original_desk, corrected_desk, recovery) in enumerate(days):
        histories = [(options, recovery.rows(options), damage(options))
                     for options in recovery.all_histories()]
        edges = {}
        following = set()
        previous_names = names[index - 1] if index else ()
        current_names = names[index]
        return_info = returned[index]
        financial_cache = {}
        for state in states:
            opening, patches, previous_amounts = state
            outgoing = []
            for options, rows, cost in histories:
                key = opening, patches, options
                if key not in financial_cache:
                    original = batch.settle(rows, original_desk, dict(opening), patches,
                                            closed=index < n - 1)
                    postings, next_carry = [], ()
                    if corrected_desk is not None:
                        corrected = batch.settle(rows, corrected_desk, dict(opening), patches, closed=True)
                        postings = corrections(batch, original, corrected)
                        next_carry = freeze(adjusted(original.carry, postings, batch.date))
                    financial_cache[key] = original.ach, original.credit, postings, next_carry
                ach, credit, postings, next_carry = financial_cache[key]
                candidates = [
                    [(venue, amount) for venue, (routing, amount) in ach.items()
                     if matches(routing, pattern) and
                     (return_info is None or name != return_info[0] or amount == return_info[2])]
                    for name, pattern in current_names
                ]
                possible = defaultdict(set)
                for picked in product(*candidates):
                    if len(picked) == 2 and picked[0][0] == picked[1][0]:
                        continue
                    amounts = tuple(amount for _, amount in picked)
                    current = dict(zip((name for name, _ in current_names), amounts))
                    for old in previous_amounts:
                        values = current | dict(zip((name for name, _ in previous_names), old))
                        if all(sum(values[name] for name in refs) == cents
                               for refs, cents in documents[index]):
                            owner = ""
                            if return_info:
                                owner = next(venue for (name, _), (venue, _) in
                                             zip(current_names, picked) if name == return_info[0])
                            possible[owner].add(amounts)
                            break
                for owner, amounts in possible.items():
                    if index == n - 1:
                        end = abs(credit - evidence["bank"])
                    else:
                        next_patches = tuple((row, owner) for row in return_info[1]) if return_info else ()
                        end = next_carry, next_patches, tuple(sorted(amounts))
                    following.add(end)
                    outgoing.append((end, options, owner, cost, postings))
            if outgoing:
                edges[state] = outgoing
        graph.append(edges)
        states = following
    future = {gap: (0, gap) for gap in states}
    for edges in reversed(graph):
        current = {}
        for state, outgoing in list(edges.items()):
            ranked = [((cost + future[end][0], future[end][1]), item)
                      for item in outgoing for end, _, _, cost, _ in [item] if end in future]
            if ranked:
                score = min(row[0] for row in ranked)
                current[state] = score
                edges[state] = [item for ranking, item in ranked if ranking == score]
            else:
                del edges[state]
        future = current

    schedule_sets = [sorted({schedule(options) for outgoing in edges.values()
                             for _, options, _, _, _ in outgoing}) for edges in graph]
    elected, records, total = series_vote(journals, graph, initial, schedule_sets)
    state = initial
    owners = []
    for index, (end, options, owner, _, postings) in enumerate(elected):
        if owner:
            owners.append([returned[index][0], owner])
        if index == n - 2:
            last_postings = postings
        if index == n - 1:
            opening, patches, _ = state
            settlement = night.settle(journal.rows(options), desk, dict(opening), patches, report=True)
        state = end
    record = dict(gap=abs(settlement.credit - evidence["bank"]), histories=total,
                  credit=settlement.credit, postings=last_postings, closed=days[-2][2].snapshot(),
                  closed_recovery=records[-2])
    if "returns" in evidence:
        record["returns"] = owners
    return settlement, records[-1], record


def series_vote(journals, graph, initial, schedule_sets):
    """Count paths per complete award schedule, then score eligible paths."""
    votes = Votes(journals)
    offsets = []
    offset = 0
    for journal in journals:
        offsets.append(offset)
        offset += len(journal.layers)
    populations = []
    total = 0
    for awards in product(*schedule_sets):
        forward = [{initial: 1}]
        layers = []
        for edges, award in zip(graph, awards):
            following = defaultdict(int)
            selected = {}
            for state, count in forward[-1].items():
                choices = [item for item in edges.get(state, ()) if schedule(item[1]) == award]
                if choices:
                    selected[state] = choices
                for end, *_ in choices:
                    following[end] += count
            if not following:
                break
            layers.append(selected)
            forward.append(following)
        else:
            population = sum(forward[-1].values())
            total += population
            populations.append((population, layers, forward))
    scale = lcm(*(population for population, _, _ in populations))
    votes.count = scale * len(populations)
    for population, layers, forward in populations:
        suffix = {end: 1 for end in forward[-1]}
        weight = scale // population
        for index in range(len(layers) - 1, -1, -1):
            current = {}
            for state, outgoing in layers[index].items():
                paths = 0
                for end, options, *_ in outgoing:
                    count = suffix.get(end, 0)
                    if count:
                        paths += count
                        for position, option in enumerate(options, offsets[index]):
                            votes.add(position, option, weight * count * forward[index][state])
                if paths:
                    current[state] = paths
            suffix = current
    votes.score()
    winner = None
    for _, layers, forward in populations:
        best = {end: ((), 0, (), (), ()) for end in forward[-1]}
        for index in range(len(layers) - 1, -1, -1):
            current = {}
            for state, outgoing in layers[index].items():
                for item in outgoing:
                    end, options, owner, _, _ = item
                    if end not in best:
                        continue
                    risks, breaks, sequences, owners, path = best[end]
                    local, penalty = votes.measure(options, offsets[index])
                    score = (tuple(sorted(local + risks, reverse=True)), penalty + breaks,
                             (journals[index].sequence(options),) + sequences,
                             ((owner,) if owner else ()) + owners, (item,) + path)
                    if state not in current or score[:4] < current[state][:4]:
                        current[state] = score
            best = current
        candidate = best[initial]
        if winner is None or candidate[:4] < winner[:4]:
            winner = candidate
    path = winner[4]
    return path, votes.records([item[1] for item in path]), total


def reconcile(directory, night, desk, journal, evidence):
    if "closes" in evidence:
        return rolling(directory, night, desk, journal, evidence)
    return paired(directory, night, desk, journal, evidence)


def bit_values(bits):
    """Iterate the set positions without walking the gaps between them."""
    offset = 0
    while bits:
        low = bits & -bits
        shift = low.bit_length()
        yield offset + shift - 1
        bits >>= shift
        offset += shift


def bulk_vote(night, desk, journals, closed_options, bank, windows):
    journal = journals[-1]
    graph = journal.minimum_graph()
    # Each surviving pair occupies two fixed transaction positions per shift.
    template = journal.records[1][0]
    key, day = template[10:15], template[15:23]
    venue = night.venues[key]
    steps = []
    baseline = 0
    for shift, layer in enumerate(journal.layers):
        amounts = {
            option: sum(int(journal.records[symbol][shift * 3 + position][31:41])
                        for position, symbol in enumerate(option.sequence[:-1]))
            for option in layer
        }
        minimum = min(amounts.values())
        baseline += minimum
        steps.append({option: gross - minimum for option, gross in amounts.items()})

    schedules = []

    def collect(index, credit, layers, possible):
        if index == len(graph):
            schedules.append((layers, possible))
            return
        for target, options in graph[index].get(credit, ()):
            choices = tuple((option, steps[index][option]) for option in options)
            shifted = 0
            for _, delta in choices:
                shifted |= possible << delta
            collect(index + 1, target, layers + (choices,), shifted)

    collect(0, 0, (), 1)
    reachable = 0
    for _, amounts in schedules:
        reachable |= amounts
    gross_values = list(bit_values(reachable))
    costs = []
    for delta in gross_values:
        net = baseline + delta
        fee = night.fee(venue, 2 * len(graph), net, 0, 0)
        tax, _ = night.tax(venue, day, net)
        costs.append((net, fee, tax))
    closest = None
    finalists = []
    for closed, original, postings, carry in closed_options:
        opening = night.settle([], desk, carry).ach
        fixed_ach = {name: payment for name, payment in opening.items() if name != key}
        fixed_credit = sum(amount for _, amount in fixed_ach.values())
        cash, hold, _ = carry.get(key, (0, 0, night.date))
        tied = defaultdict(list)
        for delta, (net, fee, tax) in zip(gross_values, costs):
            _, _, _, _, paid, _, _ = night.disposition(venue, cash, hold, net, fee, tax)
            payment = paid if venue.ach else 0
            error = abs(fixed_credit + payment - bank)
            if closest is None or error < closest:
                closest, finalists = error, []
                tied.clear()
            if error == closest:
                tied[payment].append(delta)
        if tied:
            finalists.append((closed, original, postings, carry, fixed_ach, tied))

    scored = []
    best_window = None
    for closed, original, postings, carry, fixed_ach, tied in finalists:
        terminal = bytearray((reachable.bit_length() + 7) // 8)
        for payment, deltas in tied.items():
            ach = fixed_ach | ({key: (venue.routing, payment)} if payment else {})
            window = window_errors(windows, original, ach)
            if best_window is None or window < best_window:
                best_window, scored = window, []
                terminal = bytearray(len(terminal))
            if window == best_window:
                for delta in deltas:
                    terminal[delta >> 3] |= 1 << (delta & 7)
        accepted = int.from_bytes(terminal, "little")
        if accepted:
            scored.append((closed, postings, carry, accepted))

    votes = Votes(journals)
    offset = len(closed_options[0][0])
    populations = []
    schedule_sizes = defaultdict(int)
    cached_counts = {}
    for closed, postings, carry, accepted in scored:
        for layers, reachable in schedules:
            targets = reachable & accepted
            if not targets:
                continue
            if targets == reachable:
                count = 1
                for choices in layers:
                    count *= len(choices)
                selection = None
            else:
                increments = tuple(tuple(sorted(delta for _, delta in choices)) for choices in layers)
                cache_key = increments, targets
                if cache_key not in cached_counts:
                    cached_counts[cache_key] = bulk_counts(increments, targets)
                count, selection = cached_counts[cache_key]
            awards = schedule(closed), tuple(choices[0][0].awards for choices in layers)
            schedule_sizes[awards] += count
            populations.append((closed, layers, targets, count, selection, postings, carry, awards))
    scale = lcm(*schedule_sizes.values())
    votes.count = len(schedule_sizes) * scale
    for closed, layers, _, count, selection, _, _, awards in populations:
        weight = scale // schedule_sizes[awards]
        for index, option in enumerate(closed):
            votes.add(index, option, weight * count)
        for index, choices in enumerate(layers, offset):
            for option, delta in choices:
                paths = count // len(choices) if selection is None else selection[index - offset][delta]
                if paths:
                    votes.add(index, option, weight * paths)
    votes.score()
    winner = None
    for closed, layers, targets, _, _, postings, carry, _ in populations:
        closed_risks, closed_breaks = votes.measure(closed, 0)
        representatives = [next(option for option, _ in choices
                                if votes.weights[index][option])
                           for index, choices in enumerate(layers, offset)]
        open_risks, _ = votes.measure(representatives, offset)
        profile = tuple(sorted(closed_risks + open_risks, reverse=True))
        if winner is not None and profile > winner[0][0]:
            continue
        preferred = []
        lower_bound = 0
        for index, choices in enumerate(layers, offset):
            scoring = votes.scores[index]
            choices = [(option, delta) for option, delta in choices if option in scoring]
            least = min(scoring[option][1] for option, _ in choices)
            lower_bound += least
            preferred.append(sorted(
                ((option, delta) for option, delta in choices if scoring[option][1] == least),
                key=lambda choice: choice[0].sequence))
        if winner is not None and (profile, closed_breaks + lower_bound) > winner[0][:2]:
            continue
        masks = bulk_masks(preferred, targets)
        if masks[0] & 1:
            opened = []
            gross = 0
            for choices, mask in zip(preferred, masks[1:]):
                option, delta = next((option, delta) for option, delta in choices
                                     if (mask >> (gross + delta)) & 1)
                opened.append(option)
                gross += delta
            breaks = lower_bound
            opened = tuple(opened)
        else:
            breaks, opened = bulk_best(layers, targets, votes, offset)
        choices = (closed, opened) if offset else (opened,)
        score = profile, closed_breaks + breaks, tuple(
            journal.sequence(history) for journal, history in zip(journals, choices))
        if winner is None or score < winner[0]:
            winner = score, choices, postings, carry
    _, chosen, postings, carry = winner
    return chosen, (postings, carry, best_window), votes.records(chosen), sum(schedule_sizes.values())


def bulk_masks(layers, targets):
    masks = [targets]
    for choices in reversed(layers):
        previous = 0
        for _, delta in choices:
            previous |= masks[-1] >> delta
        masks.append(previous)
    return list(reversed(masks))


def bulk_counts(increments, targets):
    """Count selected coefficients of the gross-sales generating polynomial.

    Pack the coefficients into a single integer with enough bits per digit
    for every path. Multiplication by a shift's polynomial is a few shifts
    and adds. Selecting digits and reducing modulo base minus one sums
    the selected coefficients without iterating over individual gross totals.
    """
    width = (prod(map(len, increments)).bit_length() + 8) // 8
    bits = width * 8
    modulus = (1 << bits) - 1
    mask_table = [b"".join(bytes([255 if byte & (1 << index) else 0]) * width
                           for index in range(8)) for byte in range(256)]
    target_bytes = targets.to_bytes((targets.bit_length() + 7) // 8, "little")
    mask = int.from_bytes(b"".join(mask_table[byte] for byte in target_bytes), "little")
    factors = [tuple(delta * bits for delta in choices) for choices in increments]

    limit = (1 << mask.bit_length()) - 1
    prefix = [1]
    for shifts in factors:
        prefix.append(sum(prefix[-1] << shift for shift in shifts) & limit)
    count = (prefix[-1] & mask) % modulus
    marginal = []
    for index, shifts in enumerate(factors):
        polynomial = prefix[index]
        for later in factors[index + 1:]:
            polynomial = sum(polynomial << shift for shift in later) & limit
        marginal.append({shift // bits: ((polynomial << shift) & mask) % modulus
                         for shift in set(shifts)})
    return count, marginal


def bulk_best(layers, targets, votes, offset):
    masks = bulk_masks(layers, targets)
    reachable = [1]
    for choices, mask in zip(layers, masks[1:]):
        following = 0
        for _, delta in choices:
            following |= reachable[-1] << delta
        reachable.append(following & mask)
    future = dict.fromkeys(bit_values(reachable[-1]), 0)
    branches = []
    for index in range(len(layers) - 1, -1, -1):
        choices = sorted((option for option, _ in layers[index]
                          if option in votes.scores[index + offset]), key=lambda option: option.sequence)
        alternatives = [(option, delta, votes.scores[index + offset][option][1])
                        for option in choices for candidate, delta in layers[index] if candidate is option]
        bucket = {}
        current = {}
        for gross in bit_values(reachable[index]):
            best = None
            for option, delta, cost in alternatives:
                end = gross + delta
                if end in future:
                    score = cost + future[end]
                    if best is None or score < best:
                        best = score
                        bucket[gross] = option, end
            current[gross] = best
        future = current
        branches.append(bucket)
    path = []
    gross = 0
    for bucket in reversed(branches):
        option, gross = bucket[gross]
        path.append(option)
    return future[0], tuple(path)
