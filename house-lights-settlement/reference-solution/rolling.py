"""Rolling bank receipts, priced against the settlement on each business date."""
import json
import ghost, series, settle


def alternatives(data):
    seal = len(data['owners'])-1
    options = []
    for damage,seq in settle.closed_histories(data):
        slots, edges, prev, shift = [], [], 0, 0
        row = [0]*data['claims']
        for item in seq:
            if item==seal:
                edges.append([shift,prev,0])
                slots.append(row)
                row = [0]*data['claims']
                prev = 0
                shift += 1
            else:
                row[data['owners'][item]] = item
                edges.append([shift,prev,item])
                prev = item
        options.append(dict(seq=list(seq),damage=damage,slots=slots,edges=edges,
                            awards=[data['credits'][s] for r in slots for s in r],by_start={}))
    return options


def findings(data, options, weights, choice):
    m = len(data['owners'])-1
    support = [[[0]*m for _ in range(data['claims'])] for _ in data['blocks']]
    pairs = [[[0]*m for _ in range(m)] for _ in data['blocks']]
    winner = next(q for q in options if q['seq']==choice)
    risks = [0]*len(winner['awards'])
    handoff = set(map(tuple,winner['edges']))
    breaks = 0
    for q,w in zip(options,weights):
        for i,row in enumerate(q['slots']):
            for slot,symbol in enumerate(row):
                support[i][slot][symbol] += w
        for i,a,b in q['edges']:
            pairs[i][a][b] += w
        for i,v in enumerate(q['awards']):
            risks[i] += abs(winner['awards'][i]-v)*w
        breaks += len(handoff ^ set(map(tuple,q['edges'])))*w
    return dict(count=sum(weights),damage=winner['damage'],choice=choice,
                risks=sorted(risks,reverse=True),breaks=breaks,support=support,pairs=pairs)


def expand(day, original, revised):
    delta, rows = [], []
    for v in sorted(original.venues,key=lambda v:v.id):
        r = revised.venue_by_id[v.id]
        cash = r.payment+r.new_bal-v.payment-v.new_bal
        hold = r.new_hold-v.new_hold
        if cash or hold:
            delta.append([v.id,cash,hold])
        rows_before = day.get(v.id)
        if rows_before is None and not (cash or hold):
            continue
        value = (settle.sls_value(rows_before[5:15]) if rows_before else 0)+cash
        reserve = (int(rows_before[15:24]) if rows_before else 0)+hold
        date = rows_before[24:32] if rows_before else original.bus_date
        if value or reserve:
            rows.append(f'{v.id}{value:+010d}{reserve:09d}{date}')
    return tuple(rows),delta


class Night:
    def __init__(self, path, delivery):
        self.path = path
        self.data = json.loads((path/'RECOVERY.JSON').read_bytes())
        self.options = alternatives(self.data)
        self.before = json.loads((path/'GATES.JSON').read_bytes())
        self.gates = ghost.solve(self.before)
        self.closed = delivery is not None
        late = delivery['late'] if self.closed else []
        self.amended = dict(batches=self.before['batches']+late)
        self.final = ghost.solve(self.amended) if late else self.gates

    def price(self, rows, opt, replacements):
        def new():
            b = settle.Settlement(self.path)
            b.returned_venues = replacements
            b.initialize(carry_rows=rows)
            return b
        item = (self.data,dict(choice=opt['seq']))
        owners = {}
        if self.closed and (self.gates['refunds'] or self.final['refunds']):
            sales = new().validate(item,dict(batches=[]),{})
            owners = {s[4][1:]:s[1] for s in sales if s[4].startswith('T') and s[5]=='S'}
        def calculate(data,report):
            b = new()
            b.settle(b.validate(item,data,owners,report))
            b.idle_venues()
            return b
        original = calculate(self.before,self.gates)
        credits = [[row[3:12],int(row[29:39]),row[41:46]] for row in original.ach if row[0]=='6']
        if not self.closed:
            return (),credits,[],original
        revised = calculate(self.amended,self.final) if self.gates['refunds']!=self.final['refunds'] else original
        original.carry_forward()
        issued = {row[:5]:row for row in original.carry_out.text().splitlines()}
        after,delta = expand(issued,original,revised)
        return after,credits,delta,original


def roll(directory,request):
    dates = [Night(directory/'CLOSED'/f'{i:02d}',q) for i,q in enumerate(request['closes'])]
    dates.append(Night(directory,None))
    outgoing, rows_by_day = {}, {}
    for name,indices in request.get('returns',{}).items():
        day = request['references'][name][0]
        feed = (dates[day+1].path/'RETURNS.DAT').read_bytes()
        offset = 28*indices[0]+20
        outgoing[day] = (name,int(feed[offset:offset+5].hex()[:-1]))
        rows_by_day[day+1] = indices

    def settle_one(i,rows,owner,option):
        replacements = dict.fromkeys(rows_by_day.get(i,()),owner)
        return dates[i].price(rows,option,replacements)

    def price(i,rows,owner,index):
        return settle_one(i,rows,owner,dates[i].options[index])[:2]

    verdict = series.solve(dict(request,days=[dict(options=d.options) for d in dates],
                                outgoing=outgoing,price=price))
    if verdict is None:
        raise ValueError('no supported chain')
    selected = dict(zip(sorted(outgoing),verdict['owners'],strict=True))
    rows = None
    for i,(day,seq) in enumerate(zip(dates,verdict['choice'])):
        selection = next(q for q in day.options if q['seq']==seq)
        rows,_,delta,settlement = settle_one(i,rows,selected.get(i-1),selection)
        if i==len(dates)-2:
            changes = delta
    def evidence(i):
        day = dates[i]
        return findings(day.data,day.options,verdict['support'][i],verdict['choice'][i])
    settlement.findings = evidence(-1)
    statement = dict(postings=changes,closed=dates[-2].final,closed_recovery=evidence(-2),
                     **{k:verdict[k] for k in ('credit','gap','histories')})
    if 'returns' in request:
        statement['returns'] = [[outgoing[i][0],owner] for i,owner in selected.items()]
    assert settle.bank_credit(settlement)==statement['credit']
    return settlement,statement
