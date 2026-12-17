# Gerador do relatorio Pivot Madrid. Roda no workbench do Composio (usa run_composio_tool).
import base64, hashlib, html, json, re
from datetime import date, datetime, timedelta, timezone
from statistics import median

SHEET_ID = '1IiGHqG1OQxRJ6QdeVMizlREC8LoGUOyL1UQ1XB1vsvQ'
OWNER, REPO = 'canilmeucaoeducado', 'setuppivotmadrid'
URL = 'https://%s.github.io/%s/' % (OWNER, REPO)
VERSAO = '8'
SETUPS = ['Todos', 'Pivot', 'Virada']
CUSTO = 2.5
HORAS = [9, 10, 11, 12]
MESES = ['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez']

def ler_linhas(values):
    head = [str(h).strip().lower() for h in values[0]]
    def col(*nomes):
        for nome in nomes:
            for i, h in enumerate(head):
                if h == nome or h.startswith(nome + ' ('): return i
        raise ValueError('Coluna nao encontrada na aba M1: %s' % ' / '.join(nomes))
    idx = {'data': col('data'), 'hp': col('hora pivot'), 'pivot': col('resultado pivot', 'pivot'), 'hv': col('hora virada'), 'virada': col('resultado virada', 'virada')}
    linhas, erros = [], []
    na = lambda x: '' if x in ('NA', 'na', None) else x
    for n, r in enumerate(values[1:], 2):
        g = lambda k: na(r[idx[k]]) if idx[k] < len(r) else ''
        d, hp, hv, p, v = g('data'), g('hp'), g('hv'), g('pivot'), g('virada')
        if p == '' and v == '':
            continue
        isn = lambda x: isinstance(x, (int, float))
        ok = isn(d) and (p == '' or (isn(p) and isn(hp))) and (v == '' or (isn(v) and isn(hv)))
        if not ok:
            erros.append('linha %d: %r' % (n, [d, hp, p, hv, v])); continue
        mp = None if p == '' else round((hp % 1) * 1440)
        mv = None if v == '' else round((hv % 1) * 1440)
        if any(m is not None and m // 60 not in HORAS for m in (mp, mv)):
            erros.append('linha %d: horario fora de 9h-12h' % n); continue
        linhas.append((date(1899, 12, 30) + timedelta(days=int(d)), mp, None if p == '' else p, None if v == '' else v, mv))
    if erros:
        raise ValueError('Dados com problema na planilha, relatorio nao publicado: ' + '; '.join(erros))
    if not linhas:
        raise ValueError('Planilha sem operacoes')
    return sorted(linhas, key=lambda x: (x[0], min(m for m in (x[1], x[4]) if m is not None)))

def operacoes(linhas):
    ops = []
    for d, mp, p, v, mv in linhas:
        if p is not None: ops.append(dict(d=d, m=mp, s='Pivot', b=p))
        if v is not None: ops.append(dict(d=d, m=mv, s='Virada', b=v))
    return ops

def quando(o):
    return '%s %02d:%02d (%s)' % (o['d'].strftime('%d/%m/%Y'), o['m'] // 60, o['m'] % 60, o['s'])

def drawdown(ops):
    saldo = pico = dd = 0
    q_pico, par = 'início da curva', (None, None)
    for o in ops:
        saldo += o['b'] - CUSTO
        if saldo > pico: pico, q_pico = saldo, quando(o)
        if pico - saldo > dd: dd, par = pico - saldo, (q_pico, quando(o))
    return dd, par[0], par[1]

def stats(ops):
    g = [o['b'] for o in ops if o['b'] > 0]
    p = [-o['b'] for o in ops if o['b'] < 0]
    n = len(ops); bruto = sum(o['b'] for o in ops)
    mg = median(g) if g else None; mp = median(p) if p else None
    dd, pico, fundo = drawdown(ops)
    return dict(n=n, g=len(g), p=len(p), tx=100 * len(g) / n if n else None, bruto=bruto, custo=n * CUSTO,
                liq=bruto - n * CUSTO, mg=mg, mp=mp, gp=mg / mp if g and p else None,
                pf=sum(g) / sum(p) if p else None, dd=dd if n else None, pico=pico, fundo=fundo)

def num(x, casas=None):
    if x is None: return '–'
    if casas is None: casas = 0 if abs(x - round(x)) < 1e-9 else 1
    s = '{:,.{}f}'.format(x, casas).replace(',', '#').replace('.', ',').replace('#', '.')
    return s.replace('-', '−')

def pct(x): return '–' if x is None else num(x, 1) + '%'
def rz(x): return '–' if x is None else num(x, 2)
def pf(s):
    if not s['n']: return '–'
    return 'sem perdas na amostra' if s['pf'] is None else rz(s['pf'])
def esc(x): return html.escape(str(x))

def tabela(head, rows, classe=''):
    h = ''.join('<th>%s</th>' % esc(c) for c in head)
    b = ''.join('<tr>' + ''.join('<td>%s</td>' % esc(c) for c in r) + '</tr>' for r in rows)
    return '<div class="scroll %s"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (classe, h, b)

def barras(titulo, itens):
    return barras_svg(titulo, itens, False) + barras_svg(titulo, itens, True)

def barras_svg(titulo, itens, cel):
    # itens: (rotulo, valor, n)
    W, H, top, bot, left = (360 if cel else max(640, 90 * len(itens))), (300 if cel else 340), 52, 40, (4 if cel else 10)
    hi = max([v for _, v, _ in itens] + [0]); lo = min([v for _, v, _ in itens] + [0])
    if lo < 0: bot = 58
    esc_y = (H - top - bot) / ((hi - lo) or 1)
    y0 = top + hi * esc_y
    slot = (W - 2 * left) / len(itens); bw = min(48, slot * .6)
    out = ['<div class="%s"><svg viewBox="0 0 %d %d" role="img" aria-label="%s">' % ('estreita' if cel else 'larga', W, H, esc(titulo))]
    for i, (rot, v, n) in enumerate(itens):
        cx = left + slot * (i + .5); x = cx - bw / 2; h = abs(v) * esc_y; r = min(4, h)
        if v >= 0:
            path = 'M%.1f %.1f v%.1f q0 -%.1f %.1f -%.1f h%.1f q%.1f 0 %.1f %.1f v%.1f z' % (x, y0, -(h - r), r, r, r, bw - 2 * r, r, r, r, h - r)
            topo = y0 - h
        else:
            path = 'M%.1f %.1f v%.1f q0 %.1f %.1f %.1f h%.1f q%.1f 0 %.1f -%.1f v%.1f z' % (x, y0, h - r, r, r, r, bw - 2 * r, r, r, r, -(h - r))
            topo = y0
        dica = '%s: %s pontos líquidos, N=%d' % (rot, num(v), n)
        out.append('<g><title>%s</title><rect x="%.1f" y="0" width="%.1f" height="%d" fill="transparent"/>' % (esc(dica), cx - slot / 2, slot, H))
        out.append('<path d="%s" class="%s"/>' % (path, 'pos' if v >= 0 else 'neg'))
        out.append('<text x="%.1f" y="%.1f" class="n">N=%d</text>' % (cx, topo - 22, n))
        vy = topo - 7 if v >= 0 else y0 + h + 15
        out.append('<text x="%.1f" y="%.1f" class="v">%s</text>' % (cx, vy, num(v)))
        out.append('<text x="%.1f" y="%d" class="r">%s</text></g>' % (cx, H - 8, esc(rot)))
    out.append('<line x1="0" x2="%d" y1="%.1f" y2="%.1f" class="base"/></svg></div>' % (W, y0, y0))
    return ''.join(out)

COR = {'Combinado': 's1', 'Pivot': 's2', 'Virada': 's3'}

def curva(ops, nomes=('Pivot', 'Virada', 'Combinado')):
    nomes = sorted(nomes, key=lambda k: k != 'Combinado')
    leg = '<p class="leg">' + ''.join('<span><i class="%s"></i>%s</span>' % (COR[k], k) for k in nomes) + '</p>'
    return leg + curva_svg(ops, False, nomes) + curva_svg(ops, True, nomes)

def curva_svg(ops, cel, nomes):
    series = [(k, COR[k], None if k == 'Combinado' else k) for k in nomes]
    pts = {}
    for nome, _, f in series:
        s = 0; l = [0]
        for o in ops:
            if f is None or o['s'] == f: s += o['b'] - CUSTO
            l.append(s)
        pts[nome] = l
    todos = [v for l in pts.values() for v in l]; hi, lo = max(todos), min(todos + [0])
    W, H, L, R, T, B = (360, 300, 46, 50, 12, 28) if cel else (760, 320, 56, 96, 12, 28)
    X = lambda i: L + (W - L - R) * i / max(1, len(ops))
    Y = lambda v: T + (H - T - B) * (hi - v) / ((hi - lo) or 1)
    out = ['<div class="%s"><svg viewBox="0 0 %d %d" role="img" aria-label="Curva acumulada líquida">' % ('estreita' if cel else 'larga', W, H)]
    passo = max(1, 10 ** (len(str(int(hi - lo) or 1)) - 1))
    if (hi - lo) / passo < 3: passo /= 2
    t = (lo // passo) * passo
    while t <= hi:
        if t >= lo: out.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" class="grid"/><text x="%d" y="%.1f" class="eixo">%s</text>' % (L, W - R, Y(t), Y(t), L - 6, Y(t) + 4, num(t)))
        t += passo
    for nome, c, _ in series:
        out.append('<polyline class="l %s" points="%s"/>' % (c, ' '.join('%.1f,%.1f' % (X(i), Y(v)) for i, v in enumerate(pts[nome]))))
        out.append('<text x="%.1f" y="%.1f" class="fim">%s</text>' % (W - R + 6, Y(pts[nome][-1]) + 4, num(pts[nome][-1])))
    for i, o in enumerate(ops, 1):
        dica = quando(o) + ''.join('\n%s: %s' % (k, num(pts[k][i])) for k in nomes)
        out.append('<rect class="hit" x="%.1f" y="%d" width="%.2f" height="%d"><title>%s</title></rect>' % (X(i - .5), T, (W - L - R) / len(ops), H - T - B, esc(dica)))
    out.append('<text x="%d" y="%d" class="r" style="text-anchor:start">%s</text><text x="%d" y="%d" class="r" style="text-anchor:end">%s</text>' % (L, H - 6, ops[0]['d'].strftime('%d/%m/%Y'), W - R, H - 6, ops[-1]['d'].strftime('%d/%m/%Y')))
    out.append('</svg></div>')
    return ''.join(out)

def lideres(d, chave, rot=lambda k: k, minimo=1):
    c = {k: s[chave] for k, s in d.items() if s['n'] >= minimo and s[chave] is not None}
    if not c: return ('–', None)
    m = max(c.values())
    return (' e '.join(rot(k) for k in c if abs(c[k] - m) < 1e-9), m)

def tab_hora(porh, com_liq_label='Líquido'):
    head = ['Faixa', 'Operações', 'Ganhos', 'Perdas', 'Acerto', 'Mediana ganhos', 'Mediana perdas', 'G:P', 'Profit Factor', 'Drawdown máx.', 'Líquido']
    rows = [['%dh' % h, s['n'], s['g'], s['p'], pct(s['tx']), num(s['mg']), num(s['mp']), rz(s['gp']), pf(s), num(s['dd']), num(s['liq']) if s['n'] else '–'] for h, s in porh.items()]
    deitada = [[nome] + [r[i] for r in rows] for i, nome in enumerate(head) if i]
    return tabela(head, rows, 'larga') + tabela(['Indicador'] + [r[0] for r in rows], deitada, 'estreita')

def leitura_hora(porh):
    f = lambda h: '%dh' % h
    li = []
    for nome, chave, fmt in [('Maior resultado líquido', 'liq', num), ('Melhor taxa de acerto', 'tx', pct), ('Melhor relação G:P', 'gp', rz), ('Melhor Profit Factor', 'pf', rz), ('Maior drawdown', 'dd', num)]:
        q, m = lideres(porh, chave, f)
        li.append('<li>%s: <b>%s</b>%s</li>' % (nome, q, '' if m is None else ' (%s)' % fmt(m)))
    for h, s in porh.items():
        if not s['n']: li.append('<li>%dh: nenhuma operação.</li>' % h); continue
        t = '%dh: %d operações, acerto de %s, líquido de %s pontos.' % (h, s['n'], pct(s['tx']), num(s['liq']))
        if s['pf'] is None: t += ' Sem perdas na amostra.'
        if s['n'] < 30: t += ' Amostra pequena: não permite conclusão.'
        li.append('<li>%s</li>' % t)
    return '<ul>%s</ul>' % ''.join(li)

def filtrar(linhas, hs):
    # mantem so as operacoes cujo sinal cai nas horas escolhidas
    out = []
    for d, mp, p, v, mv in linhas:
        if p is not None and mp // 60 not in hs: p, mp = None, None
        if v is not None and mv // 60 not in hs: v, mv = None, None
        if p is not None or v is not None: out.append((d, mp, p, v, mv))
    return out

def combos():
    from itertools import combinations
    return [list(c) for k in range(len(HORAS), 0, -1) for c in combinations(HORAS, k)]

def so_setup(linhas, sel):
    if sel == 'Todos': return linhas
    out = []
    for d, mp, p, v, mv in linhas:
        if sel == 'Pivot': v, mv = None, None
        else: p, mp = None, None
        if p is not None or v is not None: out.append((d, mp, p, v, mv))
    return out

def corpo(linhas, hs, sel='Todos'):
    HORAS = hs
    ops = operacoes(linhas)
    nomes = ('Pivot', 'Virada', 'Combinado') if sel == 'Todos' else (sel,)
    T = nomes[-1]
    setups = {k: [o for o in ops if k == 'Combinado' or o['s'] == k] for k in nomes}
    st = {k: stats(v) for k, v in setups.items()}
    horas = {k: {h: stats([o for o in v if o['m'] // 60 == h]) for h in HORAS} for k, v in setups.items()}
    chaves = sorted({(o['d'].year, o['d'].month) for o in ops})
    ini, fim = linhas[0][0], linhas[-1][0]
    resto = fim + timedelta(1); parcial = False
    while resto.month == fim.month:
        parcial = parcial or resto.weekday() < 5; resto += timedelta(1)
    meses = []
    for k in chaves:
        mo = [o for o in ops if (o['d'].year, o['d'].month) == k]
        liq = {s: stats([o for o in mo if s == 'Combinado' or o['s'] == s]) for s in setups}
        rot = '%s/%02d' % (MESES[k[1] - 1], k[0] % 100)
        if (parcial and k == chaves[-1]) or (k == chaves[0] and ini.day > 7): rot += '*'
        meses.append((rot, liq))
    for s in setups:
        assert sum(x['n'] for x in horas[s].values()) == st[s]['n']
        assert abs(sum(x['liq'] for x in horas[s].values()) - st[s]['liq']) < 1e-6
        assert abs(sum(m[1][s]['liq'] for m in meses) - st[s]['liq']) < 1e-6
    if sel == 'Todos': assert st['Pivot']['n'] + st['Virada']['n'] == st['Combinado']['n']
    else: assert st[sel]['n'] == len(ops)
    sec = [0]
    def h2(t):
        sec[0] += 1; return '<h2>%d. %s</h2>' % (sec[0], t)

    S = []
    c = st[T]
    cards = [('Resultado líquido combinado' if sel == 'Todos' else 'Resultado líquido ' + sel, num(c['liq']), 'pontos por contrato'), ('Operações', num(c['n']), '%d Pivot · %d Virada' % (st['Pivot']['n'], st['Virada']['n']) if sel == 'Todos' else 'só ' + sel),
             ('Taxa de acerto', pct(c['tx']), '%d ganhos · %d perdas' % (c['g'], c['p'])), ('Profit Factor', pf(c), 'sobre pontos brutos'), ('Drawdown máximo', num(c['dd']), 'pontos líquidos')]
    S.append('<div class="cards">%s</div>' % ''.join('<div class="card"><small>%s</small><strong>%s</strong><small>%s</small></div>' % x for x in cards))

    ind = [('Operações', 'n', num), ('Vencedoras', 'g', num), ('Perdedoras', 'p', num), ('Taxa de acerto', 'tx', pct), ('Pontos brutos', 'bruto', num), ('Custos', 'custo', num), ('Resultado líquido', 'liq', num), ('Mediana dos ganhos', 'mg', num), ('Mediana das perdas (absoluta)', 'mp', num), ('Relação G:P', 'gp', rz), ('Profit Factor', None, None), ('Drawdown máximo', 'dd', num)]
    S.append(h2('Resultado geral') + tabela(['Indicador'] + list(nomes), [[n] + [pf(st[s]) if k is None else f(st[s][k]) for s in setups] for n, k, f in ind]))

    S.append(h2('Análise por horário: ' + ('Pivot + Virada' if sel == 'Todos' else sel)) + tab_hora(horas[T]) + '<h3>Resultado líquido por horário (pontos)</h3>' + barras('Líquido por horário', [('%dh' % h, s['liq'], s['n']) for h, s in horas[T].items()]) + leitura_hora(horas[T]))
    for s in (('Pivot', 'Virada') if sel == 'Todos' else ()):
        S.append(h2('%s: análise por horário' % s) + tab_hora(horas[s]) + leitura_hora(horas[s]))
        q1, m1 = lideres(horas[s], 'pf', lambda h: '%dh' % h); q2, m2 = lideres(horas[s], 'liq', lambda h: '%dh' % h)
        S.append('<p>Melhor eficiência (maior Profit Factor calculável): <b>%s</b> (%s). Mais pontos: <b>%s</b> (%s).</p>' % (q1, rz(m1), q2, num(m2)))
        if st[s]['n'] < 60: S.append('<p class="aviso">%s tem só %d operações no total. A divisão por horário gera grupos muito pequenos.</p>' % (s, st[s]['n']))

    S.append(h2('Resultado mensal líquido') + tabela(['Mês'] + list(nomes) + ['N'], [[r] + [num(m[k]['liq']) if m[k]['n'] else '–' for k in nomes] + [m[T]['n']] for r, m in meses] + [['Total'] + [num(st[k]['liq']) for k in nomes] + [c['n']]]))
    S.append('<h3>Resultado líquido mensal %s (pontos por contrato)</h3>' % ('combinado' if sel == 'Todos' else 'do ' + sel) + barras('Líquido mensal', [(r, m[T]['liq'], m[T]['n']) for r, m in meses]))
    notas = []
    if ini.day > 7: notas.append('o primeiro mês é parcial (base começa em %s)' % ini.strftime('%d/%m/%Y'))
    if parcial: notas.append('o mês corrente é parcial (base vai até %s)' % fim.strftime('%d/%m/%Y'))
    if notas: S.append('<p class="aviso">* Mês parcial: %s.</p>' % '; '.join(notas))
    ordm = sorted(meses, key=lambda m: -m[1][T]['liq'])
    d = lambda m: '<b>%s</b> (%s pontos, N=%d)' % (m[0], num(m[1][T]['liq']), m[1][T]['n'])
    li = ['Melhor mês: ' + d(ordm[0])]
    inteiros_ord = [m for m in ordm if not m[0].endswith('*')] or ordm
    pior = inteiros_ord[-1]
    if len(ordm) > 1: li += ['Segundo melhor: ' + d(ordm[1]), 'Pior mês completo: ' + d(pior)]
    negs = [d(m) for m in meses if m[1][T]['liq'] < 0]
    li.append('Meses negativos: ' + (', '.join(negs) if negs else 'nenhum'))
    inteiros = [m for m in meses if not m[0].endswith('*')]
    pares_m = [(a, b) for j, a in enumerate(inteiros) for b in inteiros[j + 1:] if abs(a[1][T]['n'] - b[1][T]['n']) <= 2]
    if pares_m:
        a, b = max(pares_m, key=lambda p: abs(p[0][1][T]['liq'] - p[1][1][T]['liq']))
        li.append('Quantidade parecida de operações, resultados diferentes: %s contra %s' % (d(a), d(b)))
    S.append('<ul>%s</ul>' % ''.join('<li>%s</li>' % x for x in li))

    linhas_dd = [(k, st[k]) for k in nomes] + [('%s isolado %dh' % (T, h), s) for h, s in horas[T].items()]
    S.append(h2('Drawdown máximo') + tabela(['Curva', 'Drawdown (pontos)', 'Pico', 'Fundo'], [[n, num(s['dd']), s['pico'] or '–', s['fundo'] or '–'] for n, s in linhas_dd], 'datas'))
    S.append('<p>O drawdown de um horário isolado pode ser maior que o da curva completa, porque os ganhos dos outros horários não entram naquela curva e não amortecem a queda.</p><h3>Curva acumulada líquida, operação a operação</h3>' + curva(ops, nomes))

    par = [(p, v) for _, _, p, v, _ in linhas if p is not None and v is not None]
    if sel == 'Todos': S.append(h2('Análise dos pares Pivot + Virada'))
    if sel != 'Todos': pass
    elif par:
        n = len(par); tot = [p + v for p, v in par]; pos = sum(t - 2 * CUSTO > 0 for t in tot); neg = sum(t - 2 * CUSTO < 0 for t in tot)
        bruto = sum(tot); liq = bruto - 2 * CUSTO * n
        lp = sum(p for p, _ in par) - CUSTO * n; lv = sum(v for _, v in par) - CUSTO * n
        S.append(tabela(['Indicador', 'Valor'], [['Pares analisados', n], ['Pares positivos (líquido)', pos], ['Pares negativos (líquido)', neg], ['Percentual de positivos', pct(100 * pos / n)], ['Pontos brutos', num(bruto)], ['Custos', num(2 * CUSTO * n)], ['Resultado líquido', num(liq)]]))
        if lp >= 0: frase = 'Nessas linhas o Pivot não teve prejuízo somado, então não havia perda a compensar.'
        elif liq > 0: frase = 'A Virada <b>compensou totalmente</b> as perdas do Pivot nessas linhas.'
        elif lv > 0: frase = 'A Virada <b>compensou só parte</b> das perdas do Pivot nessas linhas.'
        else: frase = 'A Virada <b>não compensou</b>: aumentou a perda nessas linhas.'
        S.append('<p>Líquido do Pivot nessas linhas: <b>%s</b>. Líquido da Virada: <b>%s</b>. Soma: <b>%s</b>. %s</p>' % (num(lp), num(lv), num(liq), frase))
        extra = 'Resultado do par não é a rentabilidade da Virada. A Virada sozinha, em todas as suas %d operações, fez %s pontos líquidos.' % (st['Virada']['n'], num(st['Virada']['liq']))
        if n == st['Virada']['n']: extra += ' Todas as Viradas da base ocorreram em linhas com Pivot.'
        perdeu = sum(p < 0 for p, _ in par)
        if perdeu == n: extra += ' Em todos os pares o Pivot foi perdedor, ou seja, a Virada só aparece depois de um Pivot negativo nesta base.'
        S.append('<p>%s</p>' % extra)
    else:
        S.append('<p>Não há linhas com os dois setups.</p>')

    li = []
    if sel == 'Todos':
        dois = {k: st[k] for k in ('Pivot', 'Virada')}
        for nome, chave, fmt in [('Maior resultado líquido', 'liq', num), ('Melhor taxa de acerto', 'tx', pct), ('Melhor relação G:P', 'gp', rz), ('Melhor Profit Factor', 'pf', rz)]:
            q, m = lideres(dois, chave); li.append('%s: <b>%s</b> (%s)' % (nome, q, fmt(m)))
    for nome, chave, fmt in [('Horário mais eficiente (Profit Factor)', 'pf', rz), ('Horário que gera mais pontos', 'liq', num), ('Horário com maior drawdown', 'dd', num)]:
        q, m = lideres(horas[T], chave, lambda h: '%dh' % h)
        n_ = ', '.join('N=%d' % s['n'] for h, s in horas[T].items() if s[chave] == m)
        li.append('%s: <b>%s</b> (%s; %s)' % (nome, q, fmt(m), n_))
    li.append('Meses: %d de %d positivos; melhor %s, pior mês completo %s' % (sum(m[1][T]['liq'] > 0 for m in meses), len(meses), ordm[0][0], pior[0]))
    if par and sel == 'Todos': li.append('Pares: %d de %d positivos, líquido de %s pontos' % (pos, len(par), num(liq)))
    S.append(h2('Conclusões gerais') + '<ul>%s</ul>' % ''.join('<li>%s</li>' % x for x in li))
    S.append('<p class="aviso">Limitações: grupos com menos de 30 operações são pequenos e podem mudar muito com poucos resultados novos. Este relatório descreve o passado e não justifica mudar a estratégia ou aumentar contratos. É preciso acumular mais operações, principalmente na Virada e nos horários com poucos casos.</p><p>Próximo estudo sugerido: estabilidade em blocos consecutivos de 20 operações.</p>')
    S.append('<h2>Critérios</h2><ul><li>Filtro de setup: Pivot ou Virada mostra só as operações daquele setup; Todos mostra os dois e a curva combinada.</li><li>Filtro de horário: cada operação entra pela hora do candle de sinal. Um par Pivot + Virada só aparece quando as horas dos dois estão selecionadas.</li><li>Pontos por contrato. Custo de 2,5 pontos por operação.</li><li>Ganho ou perda, medianas, G:P e Profit Factor usam pontos brutos. Drawdown e resultado líquido já descontam o custo.</li><li>Cada valor preenchido em Pivot ou Virada é uma operação. A Virada usa a data e a hora da própria linha, com o Pivot antes na curva.</li><li>As colunas "Entrou no close?" não são analisadas.</li></ul>')

    sub = '<p class="sub">WINFUT · %s · operações de %s a %s · pontos por contrato<br>Relatório gerado em %s (horário de Brasília)</p>' % ('setups Pivot e Virada' if sel == 'Todos' else 'só setup ' + sel, ini.strftime('%d/%m/%Y'), fim.strftime('%d/%m/%Y'), AGORA[0].strftime('%d/%m/%Y %H:%M'))
    return sub + ''.join(S), st, horas, meses, par

AGORA = [None]

def montar(linhas, agora, marca):
    AGORA[0] = agora
    blocos, base = [], None
    for sel in SETUPS:
        for hs in combos():
            chave = '-'.join(map(str, hs))
            lf = so_setup(filtrar(linhas, hs), sel)
            if lf:
                html_, st, horas, meses, par = corpo(lf, hs, sel)
            else:
                html_ = '<p class="aviso">Nenhuma operação %scom sinal em %s.</p>' % ('' if sel == 'Todos' else 'de ' + sel + ' ', ', '.join('%dh' % h for h in hs))
            if base is None: base = (st, horas, meses, par)
            blocos.append('<section data-h="%s" data-s="%s"%s>%s</section>' % (chave, sel, '' if hs == HORAS and sel == 'Todos' else ' hidden', html_))
    filtro = ('<div id="filtro"><div class="linha"><span>Setup:</span>' + ''.join('<label><input type="radio" name="setup" value="%s"%s>%s</label>' % (k, ' checked' if k == 'Todos' else '', k) for k in SETUPS) + '</div>'
              '<div class="linha"><span>Horário do sinal:</span>' + ''.join('<label><input type="checkbox" value="%d" checked>%dh</label>' % (h, h) for h in HORAS) + '<button type="button" id="todos">Todos</button></div></div>')
    return '''<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Setup Pivot Madrid 2026</title>
<!-- marca:%s -->
<style>
:root{--bg:#f9f9f7;--sf:#fcfcfb;--tx:#0b0b0b;--t2:#52514e;--ln:#e1e0d9;--pos:#2a78d6;--neg:#e34948;--s2:#eb6834;--s3:#1baf7a}
@media(prefers-color-scheme:dark){:root{--bg:#0d0d0d;--sf:#1a1a19;--tx:#fff;--t2:#c3c2b7;--ln:#2c2c2a;--pos:#3987e5;--neg:#e66767;--s2:#d95926;--s3:#199e70}}
body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1040px;margin:auto;padding:24px 16px 60px}h1{margin:0 0 4px}h2{margin:40px 0 12px;border-bottom:1px solid var(--ln);padding-bottom:6px}h3{font-size:15px;margin:24px 0 8px}
.sub,small{color:var(--t2)}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin-top:20px}
.card{background:var(--sf);border:1px solid var(--ln);border-radius:10px;padding:12px;display:flex;flex-direction:column}.card strong{font-size:26px}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%%;background:var(--sf);font-variant-numeric:tabular-nums;font-size:13.5px}
th,td{padding:7px 9px;border-bottom:1px solid var(--ln);text-align:right}th{color:var(--t2);font-weight:600}th:first-child,td:first-child{text-align:left;white-space:nowrap}
svg{width:100%%;height:auto;display:block;background:var(--sf);border-radius:10px}.pos{fill:var(--pos)}.neg{fill:var(--neg)}.base,.grid{stroke:var(--ln)}
svg text{font-size:12px;text-anchor:middle;fill:var(--tx)}svg text.n,svg text.r{fill:var(--t2)}svg text.v{font-weight:600}svg text.eixo{text-anchor:end;fill:var(--t2)}svg text.fim{text-anchor:start}
.l{fill:none;stroke-width:2}.l.s1{stroke:var(--pos)}.l.s2{stroke:var(--s2)}.l.s3{stroke:var(--s3)}.hit{fill:transparent}.hit:hover{fill:var(--t2);fill-opacity:.25}
.leg span{margin-right:16px}.leg i{display:inline-block;width:14px;height:3px;margin-right:6px;vertical-align:middle}i.s1{background:var(--pos)}i.s2{background:var(--s2)}i.s3{background:var(--s3)}
.aviso{border-left:3px solid var(--s2);padding-left:10px;color:var(--t2)}
[hidden]{display:none!important}
#filtro{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--ln);padding:10px 0;margin-top:12px;display:flex;flex-direction:column;gap:8px}#filtro .linha{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
#filtro span{color:var(--t2);margin-right:4px}#filtro label,#filtro button{border:1px solid var(--ln);background:var(--sf);color:var(--tx);border-radius:999px;padding:5px 12px;font:inherit;cursor:pointer;user-select:none}
#filtro label:has(input:checked){background:var(--pos);border-color:var(--pos);color:#fff}#filtro input{margin:0 6px 0 0}
html{-webkit-text-size-adjust:100%%;text-size-adjust:100%%}.estreita{display:none}
@media(max-width:640px){
.larga{display:none}.estreita{display:block}
main{padding:16px 12px 40px}h1{font-size:23px;line-height:1.25}h2{font-size:18px;margin:32px 0 10px}.sub{font-size:13px}
.cards{grid-template-columns:1fr 1fr;gap:8px;margin-top:14px}.card{padding:10px}.card:first-child{grid-column:1/-1}.card strong{font-size:22px}.card small{font-size:12px;line-height:1.35}
table{font-size:12.5px}th,td{padding:8px 5px}th:first-child,td:first-child{white-space:normal;position:sticky;left:0;background:var(--sf)}
.datas th,.datas td{font-size:11.5px;padding:7px 4px}
svg text{font-size:11px}ul{padding-left:18px}li{margin-bottom:5px}.leg{font-size:13px}
}
</style></head><body><main>
<h1>Setup Pivot Madrid 2026</h1>
%s
%s
<p id="nenhum" class="aviso" hidden>Selecione pelo menos um horário.</p>
</main><script>
(function(){var cx=[].slice.call(document.querySelectorAll('#filtro input[type=checkbox]')),rd=[].slice.call(document.querySelectorAll('#filtro input[type=radio]')),todas=cx.map(function(c){return c.value}).join('-');
function aplicar(){var k=cx.filter(function(c){return c.checked}).map(function(c){return c.value}).join('-'),st=rd.filter(function(r){return r.checked})[0].value,p=[];
[].forEach.call(document.querySelectorAll('section[data-h]'),function(s){s.hidden=s.getAttribute('data-h')!==k||s.getAttribute('data-s')!==st});
document.getElementById('nenhum').hidden=!!k;if(k&&k!==todas)p.push('h='+k);if(st!=='Todos')p.push('s='+st);
history.replaceState(null,'',p.length?'#'+p.join('&'):location.pathname+location.search)}
var m=location.hash.match(/h=([0-9-]+)/);if(m){var q=m[1].split('-');cx.forEach(function(c){c.checked=q.indexOf(c.value)>=0})}
var ms=location.hash.match(/s=(Pivot|Virada)/);if(ms)rd.forEach(function(r){r.checked=r.value===ms[1]});
cx.concat(rd).forEach(function(c){c.addEventListener('change',aplicar)});
document.getElementById('todos').addEventListener('click',function(){cx.forEach(function(c){c.checked=true});aplicar()});aplicar()})();
</script></body></html>''' % (marca, filtro, ''.join(blocos)), base[0], base[1], base[2], base[3]

def gerar():
    r, e = run_composio_tool('GOOGLESHEETS_BATCH_GET', {'spreadsheet_id': SHEET_ID, 'ranges': ['M1!A1:X5000'], 'valueRenderOption': 'UNFORMATTED_VALUE'})
    if e: raise RuntimeError('Falha ao ler a planilha: %s' % e)
    linhas = ler_linhas(r['data']['valueRanges'][0]['values'])
    marca = hashlib.sha256((VERSAO + repr(linhas)).encode()).hexdigest()[:16]
    agora = datetime.now(timezone(timedelta(hours=-3)))
    return linhas, marca, montar(linhas, agora, marca)

def publicar():
    linhas, marca, (pagina, st, horas, meses, par) = gerar()
    r, e = run_composio_tool('GITHUB_GET_REPOSITORY_CONTENT', {'owner': OWNER, 'repo': REPO, 'path': 'index.html'})
    atual = ''
    if not e:
        m = re.search(r'"content":\s*"([A-Za-z0-9+/=\\n]+)"', json.dumps(r))
        if m: atual = base64.b64decode(m.group(1).replace('\\n', '')).decode('utf-8', 'ignore')
    elif '404' not in str(e) and 'Not Found' not in str(e):
        raise RuntimeError('Falha ao ler o GitHub: %s' % e)
    resumo = dict(url=URL, ultima_operacao=linhas[-1][0].strftime('%d/%m/%Y'), linhas=len(linhas),
                  totais={k: dict(operacoes=s['n'], acerto=pct(s['tx']), liquido=num(s['liq']), drawdown=num(s['dd']), profit_factor=pf(s)) for k, s in st.items()})
    if 'marca:' + marca in atual:
        resumo['status'] = 'sem dados novos, nada alterado'
        return resumo
    _, e = run_composio_tool('GITHUB_CREATE_OR_UPDATE_FILE_CONTENTS', {'owner': OWNER, 'repo': REPO, 'path': 'index.html', 'message': 'Atualiza relatorio (dados ate %s)' % resumo['ultima_operacao'], 'content': base64.b64encode(pagina.encode()).decode()})
    if e: raise RuntimeError('Falha ao publicar: %s' % e)
    resumo['status'] = 'relatorio atualizado'
    return resumo
