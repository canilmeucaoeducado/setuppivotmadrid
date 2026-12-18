# Gerador da AREA DO ALUNO do PVM (link dos alunos pagantes). Roda no workbench do Composio (usa run_composio_tool).
# Igual a pagina publica (gerador_pvm.py), mas mostra a hora de cada operacao e quantas houve no dia.
# A pagina e publicada CRIPTOGRAFADA (AES-GCM, chave PBKDF2-SHA256 da senha) em diegolimatrader/pvm, pasta aluno/.
# O repositorio e publico: o texto aberto nunca pode ir para o GitHub. A senha fica na planilha
# "Senha da area do aluno PVM" (Drive do Diego, celula B1) e nunca neste arquivo.
import base64, hashlib, html, json, os, re
from datetime import date, datetime, timedelta, timezone

SHEET_ID = '1IiGHqG1OQxRJ6QdeVMizlREC8LoGUOyL1UQ1XB1vsvQ'
OWNER, REPO = 'diegolimatrader', 'pvm'
URL = 'https://%s.github.io/%s/aluno/' % (OWNER, REPO)
CAMINHO = 'aluno/index.html'
SENHA_ID = '10lKLN-_oYZySWvJzRYbc_oxDxXhr1wCLZw2eVBxP_X4'
ITER = 300000
VERSAO = 'aluno-2'
CUSTO = 2.5
HORAS_VALIDAS = [9, 10, 11, 12]
HORAS_PUBLICAS = [10, 11]
MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']
PROIBIDAS = ['pivot', 'virada', 'madrid', 'canil']


def ler_ops(values):
    head = [str(h).strip().lower() for h in values[0]]

    def col(*nomes):
        for nome in nomes:
            for i, h in enumerate(head):
                if h == nome or h.startswith(nome + ' ('):
                    return i
        raise ValueError('Coluna nao encontrada na aba M1: %s' % ' / '.join(nomes))

    idx = {'data': col('data'), 'hp': col('hora pivot'), 'p': col('resultado pivot', 'pivot'),
           'hv': col('hora virada'), 'v': col('resultado virada', 'virada')}
    na = lambda x: '' if x in ('NA', 'na', None) else x
    isn = lambda x: isinstance(x, (int, float))
    ops, erros = [], []
    for n, r in enumerate(values[1:], 2):
        g = lambda k: na(r[idx[k]]) if idx[k] < len(r) else ''
        d = g('data')
        for hk, rk in (('hp', 'p'), ('hv', 'v')):
            h, b = g(hk), g(rk)
            if b == '':
                continue
            if not (isn(d) and isn(h) and isn(b)):
                erros.append('linha %d: %r' % (n, [d, h, b]))
                continue
            m = round((h % 1) * 1440)
            if m // 60 not in HORAS_VALIDAS:
                erros.append('linha %d: horario fora de 9h-12h' % n)
                continue
            ops.append(dict(d=date(1899, 12, 30) + timedelta(days=int(d)), m=m, b=b))
    if erros:
        raise ValueError('Dados com problema na planilha, pagina nao publicada: ' + '; '.join(erros))
    ops = [o for o in ops if o['m'] // 60 in HORAS_PUBLICAS]
    if not ops:
        raise ValueError('Planilha sem operacoes das 10h as 11h59')
    return sorted(ops, key=lambda o: (o['d'], o['m']))


def num(x, casas=None):
    if casas is None:
        casas = 0 if abs(x - round(x)) < 1e-9 else 1
    s = '{:,.{}f}'.format(x, casas).replace(',', '#').replace('.', ',').replace('#', '.')
    return s.replace('-', '−')


def sinal(x): return ('+' if x > 0 else '') + num(x)
def hora(o): return '%02d:%02d' % (o['m'] // 60, o['m'] % 60)
def quando(o): return o['d'].strftime('%d/%m/%Y') + ' ' + hora(o)  # area do aluno: com hora
def mes(d): return '%s/%02d' % (MESES[d.month - 1], d.year % 100)
def classe(x): return 'g' if x > 0 else ('p' if x < 0 else '')


def stats(ops):
    liq = [o['b'] - CUSTO for o in ops]
    g = [x for x in liq if x > 0]
    p = [-x for x in liq if x < 0]
    saldo = pico = dd = 0
    q_pico, par = 'o início', (None, None)
    for o, x in zip(ops, liq):
        saldo += x
        if saldo > pico:
            pico, q_pico = saldo, quando(o)
        if pico - saldo > dd:
            dd, par = pico - saldo, (q_pico, quando(o))
    mg = sum(g) / len(g) if g else None
    mp = sum(p) / len(p) if p else None
    return dict(n=len(ops), pregoes=len({o['d'] for o in ops}), g=len(g), p=len(p), liq=sum(liq),
                tx=100 * len(g) / len(ops), pf=sum(g) / sum(p) if p else None, mg=mg, mp=mp,
                gp=mg / mp if mg and mp else None, dd=dd, dd_de=par[0], dd_ate=par[1])


def curva_svg(ops, cel):
    W, H, L, R, T, B = (360, 300, 46, 50, 12, 30) if cel else (760, 320, 56, 70, 12, 30)
    pts = [0]
    for o in ops:
        pts.append(pts[-1] + o['b'] - CUSTO)
    hi, lo = max(pts), min(pts)
    X = lambda i: L + (W - L - R) * i / len(ops)
    Y = lambda v: T + (H - T - B) * (hi - v) / ((hi - lo) or 1)
    out = ['<div class="%s"><svg viewBox="0 0 %d %d" role="img" aria-label="Curva acumulada">' % ('estreita' if cel else 'larga', W, H)]
    passo = max(1, 10 ** (len(str(int(hi - lo) or 1)) - 1))
    if (hi - lo) / passo < 3:
        passo /= 2
    t = (lo // passo) * passo
    while t <= hi:
        if t >= lo:
            out.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" class="grid"/><text x="%d" y="%.1f" class="eixo">%s</text>' % (L, W - R, Y(t), Y(t), L - 6, Y(t) + 4, num(t)))
        t += passo
    out.append('<polyline class="l" points="%s"/>' % ' '.join('%.1f,%.1f' % (X(i), Y(v)) for i, v in enumerate(pts)))
    out.append('<text x="%.1f" y="%.1f" class="fim">%s</text>' % (W - R + 6, Y(pts[-1]) + 4, num(pts[-1])))
    for i, o in enumerate(ops, 1):
        out.append('<rect class="hit" x="%.1f" y="%d" width="%.2f" height="%d"><title>%s: %s · acumulado %s</title></rect>'
                   % (X(i - .5), T, (W - L - R) / len(ops), H - T - B + 2, quando(o), sinal(o['b']), num(pts[i])))
    out.append('<text x="%d" y="%d" class="r" style="text-anchor:start">%s</text><text x="%d" y="%d" class="r" style="text-anchor:end">%s</text></svg></div>'
               % (L, H - 6, ops[0]['d'].strftime('%d/%m/%Y'), W - R, H - 6, ops[-1]['d'].strftime('%d/%m/%Y')))
    return ''.join(out)


def barras_svg(itens, cel):
    W, H, top, bot, left = (360 if cel else max(640, 90 * len(itens))), (300 if cel else 340), 52, 40, (4 if cel else 10)
    hi = max([v for _, v, _ in itens] + [0])
    lo = min([v for _, v, _ in itens] + [0])
    if lo < 0:
        bot = 58
    k = (H - top - bot) / ((hi - lo) or 1)
    y0 = top + hi * k
    slot = (W - 2 * left) / len(itens)
    bw = min(48, slot * .6)
    out = ['<div class="%s"><svg viewBox="0 0 %d %d" role="img" aria-label="Resultado mensal">' % ('estreita' if cel else 'larga', W, H)]
    for i, (rot, v, n) in enumerate(itens):
        cx = left + slot * (i + .5)
        h = abs(v) * k
        y = y0 - h if v >= 0 else y0
        out.append('<g><title>%s: %s pontos líquidos, %d %s</title>' % (rot, num(v), n, 'operação' if n == 1 else 'operações'))
        out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="3" class="%s"/>' % (cx - bw / 2, y, bw, h, 'pos' if v >= 0 else 'neg'))
        if v >= 0:
            yn, yv = y0 - h - 22, y0 - h - 7
        else:
            yn, yv = y0 + h + 30, y0 + h + 15
        out.append('<text x="%.1f" y="%.1f" class="n">%d op.</text>' % (cx, yn, n))
        out.append('<text x="%.1f" y="%.1f" class="v">%s</text>' % (cx, yv, num(v)))
        out.append('<text x="%.1f" y="%d" class="r">%s</text></g>' % (cx, H - 8, rot))
    out.append('<line x1="0" x2="%d" y1="%.1f" y2="%.1f" class="base"/></svg></div>' % (W, y0, y0))
    return ''.join(out)


CSS = (':root{--bg:#f4f6f8;--sf:#fff;--tx:#111418;--t2:#5b636e;--ln:#dde2e8;--az:#0077c8;--neg:#d0343a}\n'
       'body{margin:0;background:var(--bg);color:var(--tx);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-text-size-adjust:100%}\n'
       'main{max-width:960px;margin:auto;padding:24px 16px 60px}h1{margin:0 0 4px;letter-spacing:.5px}h1 b{color:var(--az)}h2{margin:36px 0 12px;border-bottom:1px solid var(--ln);padding-bottom:6px;font-size:19px}\n'
       '.sub,small{color:var(--t2)}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin-top:20px}\n'
       '.card{background:var(--sf);border:1px solid var(--ln);border-radius:10px;padding:12px;display:flex;flex-direction:column;box-shadow:0 1px 2px rgba(0,0,0,.04)}.card strong{font-size:26px}.card:first-child strong{color:var(--az)}\n'
       'table{border-collapse:collapse;width:100%;background:var(--sf);font-variant-numeric:tabular-nums;font-size:14px}th,td{padding:7px 10px;border-bottom:1px solid var(--ln);text-align:right}th{color:var(--t2);font-weight:600}th:first-child,td:first-child{text-align:left}\n'
       'td.g{color:var(--az)}td.p{color:var(--neg)}.lista{max-height:520px;overflow-y:auto;border:1px solid var(--ln);border-radius:10px}.lista th{position:sticky;top:0;background:var(--sf)}\n'
       'svg{width:100%;height:auto;display:block;background:var(--sf);border-radius:10px}.pos{fill:var(--az)}.neg{fill:var(--neg)}.base,.grid{stroke:var(--ln)}\n'
       'svg text{font-size:12px;text-anchor:middle;fill:var(--tx)}svg text.n,svg text.r{fill:var(--t2)}svg text.v{font-weight:600}svg text.eixo{text-anchor:end;fill:var(--t2)}svg text.fim{text-anchor:start;fill:var(--az);font-weight:600}\n'
       '.l{fill:none;stroke:var(--az);stroke-width:2}.hit{fill:transparent}.hit:hover{fill:var(--t2);fill-opacity:.2}\n'
       '.aviso{border-left:3px solid var(--az);padding-left:10px;color:var(--t2)}.estreita{display:none}\n'
       '@media(max-width:640px){.larga{display:none}.estreita{display:block}main{padding:16px 12px 40px}h1{font-size:24px}.cards{grid-template-columns:1fr 1fr;gap:8px}.card:first-child{grid-column:1/-1}.card strong{font-size:22px}.card small{font-size:12px}table{font-size:13px}th,td{padding:8px 6px}svg text{font-size:11px}}')

MODELO = '''<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>PVM | Área do aluno</title>
<!-- marca:{marca} -->
<style>
{css}
</style></head><body><main>
<h1><b>PVM</b> · Área do aluno</h1>
<p class="sub">Mini índice (WINFUT) · operações com entrada das 10h às 11h59 · de {ini} a {fim} · pontos por contrato<br>Atualizado em {agora} (horário de Brasília)</p>
<div class="cards">{cards}</div>
<h2>Resultado acumulado, operação a operação</h2>{curva}
<h2>Resultado por mês</h2>{barras}
<table><thead><tr><th>Mês</th><th>Operações</th><th>Líquido (pontos)</th></tr></thead><tbody>{tmes}</tbody></table>
<h2>Uma ou duas operações por dia</h2>
<table><thead><tr><th></th><th>Operações</th><th>Taxa de acerto</th><th>Líquido (pontos)</th></tr></thead><tbody>{tdia}</tbody></table>
<p class="sub">{pdia}</p>
<h2>Todas as operações</h2>
<p class="sub">Da mais recente para a mais antiga. Ganhos e perdas, sem exceção. Hora = horário do candle de sinal (1 minuto). Resultado bruto em pontos.</p>
<div class="lista"><table><thead><tr><th>Data</th><th>Hora</th><th>Trades no dia</th><th>Resultado (pontos)</th></tr></thead><tbody>{lista}</tbody></table></div>
<h2>Como ler</h2>
<ul><li>Resultado em pontos por contrato. No mini índice, cada ponto vale R$ 0,20 por contrato.</li><li>O resultado líquido, a curva e a tabela mensal descontam 2,5 pontos de custo por operação. A lista mostra o resultado bruto de cada operação.</li><li>Taxa de acerto, fator de lucro e relação ganho/perda usam o resultado líquido de cada operação.</li><li>Drawdown máximo: a maior perda acumulada do pico ao fundo, {dd}.</li></ul>
<p class="aviso">Conteúdo exclusivo de alunos. Não compartilhe este link nem a senha.</p>
<p class="aviso">Este não é um grupo de call nem recomendação de investimento. Resultado passado não garante resultado futuro.</p>
</main></body></html>'''


def montar(ops, agora, marca):
    s = stats(ops)
    card = lambda t, v, d: '<div class="card"><small>%s</small><strong>%s</strong><small>%s</small></div>' % (t, v, d)
    cards = ''.join([
        card('Resultado líquido total', num(s['liq']), 'pontos por contrato, já descontado o custo'),
        card('Operações', s['n'], 'em %d pregões' % s['pregoes']),
        card('Taxa de acerto', num(s['tx'], 1) + '%', '%d ganhos e %d perdas' % (s['g'], s['p'])),
        card('Fator de lucro', '–' if s['pf'] is None else num(s['pf'], 2), 'soma dos ganhos ÷ soma das perdas'),
        card('Drawdown máximo', num(s['dd']), 'pontos, do pico ao fundo'),
        card('Relação ganho/perda', '–' if s['gp'] is None else num(s['gp'], 2),
             'ganho médio %s · perda média %s' % (num(round(s['mg'] or 0)), num(round(s['mp'] or 0))))])
    pm = {}
    for o in ops:
        k = (o['d'].year, o['d'].month)
        n, v = pm.get(k, (0, 0))
        pm[k] = (n + 1, v + o['b'] - CUSTO)
    itens = [(mes(date(y, m, 1)), v, n) for (y, m), (n, v) in sorted(pm.items())]
    tmes = ''.join('<tr><td>%s</td><td>%d</td><td class="%s">%s</td></tr>' % (r, n, classe(v), sinal(v)) for r, v, n in itens)
    tmes += '<tr><td><b>Total</b></td><td><b>%d</b></td><td><b>%s</b></td></tr>' % (s['n'], sinal(s['liq']))
    tot = {}
    for o in ops:
        tot[o['d']] = tot.get(o['d'], 0) + 1
    vistos, ordem = {}, []
    for o in ops:
        vistos[o['d']] = vistos.get(o['d'], 0) + 1
        ordem.append(vistos[o['d']])
    lista = ''.join('<tr><td>%s</td><td>%s</td><td>%d/%d</td><td class="%s">%s</td></tr>' % (o['d'].strftime('%d/%m/%Y'), hora(o), k, tot[o['d']], classe(o['b']), sinal(o['b']))
                    for o, k in reversed(list(zip(ops, ordem))))
    tdia = ''
    for k in sorted(set(ordem)):
        sub = [o for o, kk in zip(ops, ordem) if kk == k]
        liqk = [o['b'] - CUSTO for o in sub]
        tdia += '<tr><td>%dª operação do dia</td><td>%d</td><td>%s%%</td><td class="%s">%s</td></tr>' % (
            k, len(sub), num(100 * sum(1 for x in liqk if x > 0) / len(sub), 1), classe(sum(liqk)), sinal(sum(liqk)))
    nd = {}
    for d, n in tot.items():
        nd[n] = nd.get(n, 0) + 1
    pdia = 'De %d pregões com operação: ' % len(tot) + ', '.join('%d com %d %s' % (nd[n], n, 'operação' if n == 1 else 'operações') for n in sorted(nd)) + '.'
    dd = 'de %s a %s' % (s['dd_de'], s['dd_ate']) if s['dd_ate'] else 'sem queda no período'
    pagina = MODELO.format(marca=marca, css=CSS, ini=ops[0]['d'].strftime('%d/%m/%Y'), fim=ops[-1]['d'].strftime('%d/%m/%Y'),
                           agora=agora.strftime('%d/%m/%Y %H:%M'), cards=cards, curva=curva_svg(ops, False) + curva_svg(ops, True),
                           barras=barras_svg(itens, False) + barras_svg(itens, True), tmes=tmes, lista=lista, dd=dd, tdia=tdia, pdia=pdia)
    return pagina, s


CADEADO = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>PVM | Área do aluno</title>
<!-- marca:%(marca)s -->
<style>body{margin:0;background:#f4f6f8;color:#111418;font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;display:flex;min-height:100vh;align-items:center;justify-content:center}
form{background:#fff;border:1px solid #dde2e8;border-radius:12px;padding:28px 24px;max-width:340px;width:90%%;box-shadow:0 1px 3px rgba(0,0,0,.06)}h1{margin:0 0 6px;font-size:22px}h1 b{color:#0077c8}
p{color:#5b636e;margin:0 0 16px}input{width:100%%;box-sizing:border-box;font-size:16px;padding:10px;border:1px solid #dde2e8;border-radius:8px}button{margin-top:12px;width:100%%;padding:10px;font-size:16px;border:0;border-radius:8px;background:#0077c8;color:#fff;cursor:pointer}
#erro{color:#d0343a;min-height:1.5em;margin:10px 0 0}</style></head><body>
<form id="f"><h1><b>PVM</b> · Área do aluno</h1><p>Digite a senha que está na sua área de membros.</p>
<input id="s" type="password" autocomplete="current-password" placeholder="Senha" autofocus><button>Entrar</button><p id="erro"></p></form>
<script>
const D={salt:"%(salt)s",iv:"%(iv)s",ct:"%(ct)s",it:%(it)d};
const b=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
async function abrir(senha){
  const k0=await crypto.subtle.importKey("raw",new TextEncoder().encode(senha),"PBKDF2",false,["deriveKey"]);
  const k=await crypto.subtle.deriveKey({name:"PBKDF2",salt:b(D.salt),iterations:D.it,hash:"SHA-256"},k0,{name:"AES-GCM",length:256},false,["decrypt"]);
  const t=await crypto.subtle.decrypt({name:"AES-GCM",iv:b(D.iv)},k,b(D.ct));
  const h=new TextDecoder().decode(t);document.open();document.write(h);document.close();
}
const g=localStorage.getItem("pvm_aluno");if(g){abrir(g).catch(()=>localStorage.removeItem("pvm_aluno"));}
document.getElementById("f").onsubmit=async e=>{e.preventDefault();const s=document.getElementById("s").value.trim();
  document.getElementById("erro").textContent="Abrindo...";
  try{localStorage.setItem("pvm_aluno",s);await abrir(s);}catch(x){localStorage.removeItem("pvm_aluno");document.getElementById("erro").textContent="Senha incorreta. Confira na área de membros: a senha muda todo mês.";}};
</script></body></html>"""


def ler_senha():
    r, e = run_composio_tool('GOOGLESHEETS_BATCH_GET', {'spreadsheet_id': SENHA_ID, 'ranges': ['B1'], 'valueRenderOption': 'UNFORMATTED_VALUE'})
    if e:
        raise RuntimeError('Falha ao ler a planilha da senha: %s' % e)
    try:
        senha = str(r['data']['valueRanges'][0]['values'][0][0]).strip()
    except (KeyError, IndexError):
        senha = ''
    if len(senha) < 10:
        raise RuntimeError('Senha da area do aluno vazia ou curta demais (minimo 10 caracteres). Pagina nao publicada.')
    return senha


def trancar(pagina, senha, marca):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    salt, iv = os.urandom(16), os.urandom(12)
    chave = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(senha.encode())
    ct = AESGCM(chave).encrypt(iv, pagina.encode(), None)
    b = lambda x: base64.b64encode(x).decode()
    return CADEADO % dict(marca=marca, salt=b(salt), iv=b(iv), ct=b(ct), it=ITER)


def gerar():
    r, e = run_composio_tool('GOOGLESHEETS_BATCH_GET', {'spreadsheet_id': SHEET_ID, 'ranges': ['M1!A1:X5000'], 'valueRenderOption': 'UNFORMATTED_VALUE'})
    if e:
        raise RuntimeError('Falha ao ler a planilha: %s' % e)
    ops = ler_ops(r['data']['valueRanges'][0]['values'])
    senha = ler_senha()
    marca = hashlib.sha256((VERSAO + repr([(o['d'], o['m'], o['b']) for o in ops]) + hashlib.sha256(senha.encode()).hexdigest()).encode()).hexdigest()[:16]
    pagina, s = montar(ops, datetime.now(timezone(timedelta(hours=-3))), marca)
    vaz = [w for w in PROIBIDAS if w in pagina.lower()]
    if vaz:
        raise RuntimeError('Pagina do aluno contem palavra proibida: %s' % vaz)
    trancada = trancar(pagina, senha, marca)
    aberto = re.sub(r'"(salt|iv|ct)":?"[^"]*"|(salt|iv|ct):"[^"]*"', '', trancada)
    if re.search(r'\b\d{1,2}:\d{2}\b', aberto) or 'Resultado' in aberto:
        raise RuntimeError('Texto aberto vazou na pagina trancada. Nada publicado.')
    return ops, marca, trancada, s


def publicar():
    ops, marca, pagina, s = gerar()
    r, e = run_composio_tool('GITHUB_GET_REPOSITORY_CONTENT', {'owner': OWNER, 'repo': REPO, 'path': CAMINHO})
    atual = ''
    if not e:
        m = re.search(r'"content":\s*"([A-Za-z0-9+/=\\n]+)"', json.dumps(r))
        if m:
            atual = base64.b64decode(m.group(1).replace('\\n', '')).decode('utf-8', 'ignore')
    elif '404' not in str(e) and 'Not Found' not in str(e):
        raise RuntimeError('Falha ao ler o GitHub: %s' % e)
    resumo = dict(url=URL, ultima_operacao=quando(ops[-1]), operacoes=s['n'], liquido=num(s['liq']), acerto=num(s['tx'], 1) + '%')
    if 'marca:' + marca in atual:
        resumo['status'] = 'sem dados novos, nada alterado'
        return resumo
    _, e = run_composio_tool('GITHUB_CREATE_OR_UPDATE_FILE_CONTENTS', {'owner': OWNER, 'repo': REPO, 'path': CAMINHO,
                             'message': 'Atualiza area do aluno (dados ate %s)' % ops[-1]['d'].strftime('%d/%m/%Y'),
                             'content': base64.b64encode(pagina.encode()).decode()})
    if e:
        raise RuntimeError('Falha ao publicar: %s' % e)
    resumo['status'] = 'pagina atualizada'
    return resumo
