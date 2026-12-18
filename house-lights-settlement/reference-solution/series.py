"""Joint eligibility, exact voting and selection across dates."""
from collections import defaultdict
from itertools import product
from math import lcm


def graph(instance):
    days = instance['days']
    refs = instance['references']
    names = [sorted(k for k, (d, _) in refs.items() if d == i) for i in range(len(days))]
    docs = [[] for day in days]
    for keys, value in instance['receipts']:
        docs[max(refs[name][0] for name in keys)].append((keys, value))
    start = (None,None,((),))
    cost = {start: 0}
    layers = []
    for i,day in enumerate(days):
        returning = instance['outgoing'].get(i)
        prices = {}
        candidates = {}
        rows = defaultdict(list)

        def possible(credits):
            # Project a binding onto what can still affect later dates.
            # Several documentary proofs of the same return stay one branch.
            choices = [[j for j,(route,amount,venue) in enumerate(credits)
                        if all(a=='?' or a==b for a,b in zip(refs[key][1],route))]
                       for key in names[i]]
            options = defaultdict(set)
            for binding in product(*choices):
                if len(set(binding)) != len(binding):
                    continue
                owner = None
                if returning is not None:
                    name, principal = returning
                    _, value, owner = credits[binding[names[i].index(name)]]
                    if value != principal:
                        continue
                options[owner].add(tuple(credits[j][1] for j in binding))
            return options

        for node,damage in cost.items():
            opening,incoming,prior = node
            for option,entry in enumerate(day['options']):
                key = opening,incoming,option
                if key not in prices:
                    after,credits = instance['price'](i,opening,incoming,option)
                    prices[key] = after,sum(r[1] for r in credits),possible(credits)
                after,credit,outcomes = prices[key]
                for owner,amounts in outcomes.items():
                    allowed = []
                    for current in sorted(amounts):
                        for old in prior:
                            pairs = dict(zip((names[i-1] if i else [])+names[i],old+current))
                            if all(sum(pairs[k] for k in keys)==value for keys,value in docs[i]):
                                allowed.append(current)
                                break
                    if not allowed:
                        continue
                    final = i+1 == len(days)
                    new = None if final else (after,owner,tuple(allowed))
                    score = (damage+entry['damage'],abs(instance['bank']-credit) if final else 0)
                    if new not in candidates or score<candidates[new]:
                        candidates[new] = score
                    rows[node].append((option,new,score,credit,owner))
        if not candidates:
            return None
        # A strictly more damaged prefix leading to the same state can never
        # win. Retain every tied incoming edge, even for equal carry files.
        layers.append({node:[(j,k,credit,owner) for j,k,score,credit,owner in edges
                             if score==candidates[k]] for node,edges in rows.items()})
        cost = {node:s[0] for node,s in candidates.items()}
    return start,layers,candidates[None]


def solve(instance):
    g = graph(instance)
    if g is None:
        return None
    start,layers,(damage,gap) = g
    days = instance['days']
    forward = [{(start,0):1}]
    flags = []
    for i,(day,rows) in enumerate(zip(days,layers)):
        options = day['options']
        schedules = [tuple(item['awards']) for item in options]
        assert len(set(schedules)) <= 2
        masks = [(awards!=schedules[0])<<i for awards in schedules]
        flags.append(masks)
        nxt = defaultdict(int)
        for (node,code),amount in forward[-1].items():
            for j,dest,_,owner in rows.get(node,()):
                nxt[dest,code|masks[j]] += amount
        forward.append(nxt)
    counts = sorted(forward[-1].values())
    unit = lcm(*counts)
    votes = unit*len(counts)
    back = {key:unit//amount for key,amount in forward[-1].items()}
    support = [None]*len(days)
    for i in reversed(range(len(days))):
        supports = [0]*len(days[i]['options'])
        prev = defaultdict(int)
        for (node,code),amount in forward[i].items():
            for j,dest,_,owner in layers[i].get(node,()):
                count = back.get((dest,code|flags[i][j]),0)
                supports[j] += count*amount
                prev[node,code] += count
        assert sum(supports)==votes
        support[i] = supports
        back = prev
    assert back[start,0]==votes
    # For fixed global support, merging an identical prefix of risks into
    # two sorted profiles preserves their order, including all later ties.
    ranking = {None:([],0,[],[],None)}
    for i in reversed(range(len(days))):
        options = days[i]['options']
        edges = [set(map(tuple,o['edges'])) for o in options]
        rating = []
        for j,option in enumerate(options):
            risk = [sum(abs(v-other['awards'][slot])*w for w,other in zip(support[i],options))
                    for slot,v in enumerate(option['awards'])]
            breaks = sum(w*len(edges[j]^e) for w,e in zip(support[i],edges))
            rating.append((risk,breaks,option['seq']))
        best = {}
        for node,paths in layers[i].items():
            for j,dest,credit,owner in paths:
                if dest not in ranking:
                    continue
                r,b,q = rating[j]
                risks,total,seqs,owners,final = ranking[dest]
                score = sorted(r+risks,reverse=True),b+total,[q]+seqs,([owner] if owner else [])+owners,credit if dest is None else final
                if node not in best or score<best[node]:
                    best[node] = score
        ranking = best
    risks,breaks,choice,owners,credit = ranking[start]
    return dict(owners=owners,damage=damage, gap=gap, credit=credit, histories=sum(counts), count=votes,
                choice=choice, risks=risks, breaks=breaks, support=support, schedule_counts=counts)
