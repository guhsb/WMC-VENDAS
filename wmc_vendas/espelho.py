# -*- coding: utf-8 -*-
"""Espelho do orçamento: uma folha bonita (padrão Freedom) para enviar ao cliente.

Gera um HTML (abre no navegador e dá para imprimir/salvar PDF ou tirar print).
Mostra só o que o cliente precisa ver — nada de empresa de lançamento ou avisos internos.
"""
import base64
import os
from datetime import datetime, timedelta

MARINHO = '#0f1b3d'
ROSA = '#e0457f'

_AQUI = os.path.dirname(os.path.abspath(__file__))
LOGO = os.path.join(_AQUI, 'recursos', 'logo.png')


def _real(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        v = 0.0
    return 'R$ ' + f'{v:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def _esc(s):
    return (str(s or '')).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _impostos(bruto, cat, regras=None):
    """ICMS-ST/FCP-ST por item, pelo MESMO cálculo da conferência do pedido (Montador: empresa de
    cada item + regras do ERP). Devolve {(produto, qtde): [(st, fcp, preco), ...]} na ordem dos itens."""
    try:
        from .montar import Montador
        prontos = Montador(cat, regras).montar([dict(bruto)])
    except Exception:
        return {}
    fila = {}
    for ped in prontos:
        for i in ped.get('itens', []):
            k = (str(i.get('produto_cod')), round(float(i.get('qtde') or 0), 4))
            fila.setdefault(k, []).append((float(i.get('st') or 0), float(i.get('fcp') or 0),
                                           float(i.get('preco') or 0)))
    return fila


def gerar(orc, cat, caminho=None, validade_dias=15, regras=None):
    """Escreve o HTML do espelho e devolve o caminho."""
    bruto = orc.get('bruto', {})
    cli = cat.cliente(orc.get('cliente')) or {}
    vend = cat.vendedores.get(str(bruto.get('vendedor') or '')) or {}
    cpag = cat.cpagtos.get(str(bruto.get('cpagto') or '')) if bruto.get('cpagto') else None
    fila = _impostos(bruto, cat, regras)

    # itens (com ICMS-ST / FCP-ST estimados pelas regras do ERP)
    itens = []
    subtotal = st_tot = fcp_tot = 0.0
    for it in bruto.get('itens', []):
        prod = cat.produto(it.get('produto')) or {}
        qt = float(it.get('qtde') or 0)
        pu = float(it.get('preco') or 0)
        st = fcp = 0.0
        q = fila.get((str(it.get('produto') or '').strip(), round(qt, 4)))
        if q:
            st, fcp, pu_calc = q.pop(0)
            pu = pu or pu_calc
        tot = qt * pu
        subtotal += tot
        st_tot += st
        fcp_tot += fcp
        itens.append((it, prod, qt, pu, tot, st, fcp))

    tem_st, tem_fcp = st_tot > 0.004, fcp_tot > 0.004
    linhas = []
    for it, prod, qt, pu, tot, st, fcp in itens:
        extra = (f'<td class="n">{_real(st) if st else "—"}</td>' if tem_st else '') + \
                (f'<td class="n">{_real(fcp) if fcp else "—"}</td>' if tem_fcp else '')
        linhas.append(f"""<tr>
          <td class="c">{_esc(it.get('produto'))}</td>
          <td>{_esc(prod.get('PRODUTO') or '—')}</td>
          <td class="n">{qt:g}</td>
          <td class="n">{_real(pu)}</td>
          {extra}
          <td class="n">{_real(tot + st + fcp)}</td></tr>""")
    ncol = 5 + tem_st + tem_fcp
    cab_extra = ('<th class="n">ICMS-ST</th>' if tem_st else '') + ('<th class="n">FCP-ST</th>' if tem_fcp else '')

    desc = float(bruto.get('desconto') or 0)
    liquido = subtotal * (1 - desc / 100.0)
    total = liquido + st_tot + fcp_tot
    val = (datetime.now() + timedelta(days=validade_dias)).strftime('%d/%m/%Y')

    bloco_desc = ''
    if desc or tem_st or tem_fcp:
        bloco_desc = f'<div class="lin"><span>Produtos</span><b>{_real(subtotal)}</b></div>'
    if desc:
        bloco_desc += (f'<div class="lin"><span>Desconto ({desc:g}%)</span>'
                       f'<b style="color:{ROSA}">− {_real(subtotal - liquido)}</b></div>')
    if tem_st:
        bloco_desc += f'<div class="lin"><span>ICMS-ST</span><b>{_real(st_tot)}</b></div>'
    if tem_fcp:
        bloco_desc += f'<div class="lin"><span>FCP-ST</span><b>{_real(fcp_tot)}</b></div>'
    nota_st = ('<div class="nota">ICMS-ST e FCP-ST estimados pelas regras fiscais atuais; '
               'o valor da nota pode variar se houver frete ou IPI.</div>') if (tem_st or tem_fcp) else ''

    obs = bruto.get('obs')
    bloco_obs = f'<div class="obs"><b>Observação:</b> {_esc(obs)}</div>' if obs else ''

    logo_tag = ''
    if os.path.exists(LOGO):   # imagem dentro do HTML: aparece mesmo no .exe e se o arquivo for enviado
        with open(LOGO, 'rb') as f:
            logo_tag = f'<img src="data:image/png;base64,{base64.b64encode(f.read()).decode()}" alt="Freedom">'

    uf = cli.get('UF') or ''
    cidade = cli.get('CIDADE') or ''
    local = ' · '.join([x for x in (cidade, uf) if x])

    html = f"""<!DOCTYPE html>
<html lang="pt-br"><head><meta charset="utf-8">
<title>Orçamento {_esc(orc.get('numero'))}</title>
<style>
  *{{box-sizing:border-box}}
  body{{margin:0;background:#eef2f7;color:{MARINHO};
       font:14px/1.45 Roboto,system-ui,-apple-system,"Segoe UI",sans-serif;padding:24px}}
  .folha{{max-width:800px;margin:0 auto;background:#fff;border:1px solid #e1e7ef;border-radius:16px;
         box-shadow:0 2px 10px rgba(15,27,61,.06);overflow:hidden}}
  .topo{{display:flex;align-items:center;gap:16px;padding:20px 24px;border-bottom:3px solid {ROSA}}}
  .topo img{{height:42px}}
  .topo .t{{font-size:22px;font-weight:800}}
  .topo .s{{color:#7b879e;font-size:12px}}
  .topo .num{{margin-left:auto;text-align:right}}
  .topo .num b{{font-size:16px}}
  .dados{{display:flex;flex-wrap:wrap;gap:20px;padding:18px 24px;background:#f6f8fc;border-bottom:1px solid #e1e7ef}}
  .dados .bloco{{min-width:200px}}
  .rot{{font-size:11px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:#7b879e}}
  table{{width:100%;border-collapse:collapse;margin:0}}
  th{{background:{MARINHO};color:#fff;text-align:left;padding:10px 12px;font-size:12px;letter-spacing:.03em}}
  td{{padding:9px 12px;border-bottom:1px solid #eef2f7}}
  td.c{{color:#7b879e;font-variant-numeric:tabular-nums}}
  td.n,th.n{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
  tr:nth-child(even) td{{background:#f9fbfe}}
  .fim{{padding:18px 24px}}
  .lin{{display:flex;justify-content:space-between;padding:4px 0;color:#4b5875}}
  .total{{display:flex;justify-content:space-between;align-items:center;margin-top:8px;
         padding:14px 16px;background:{MARINHO};color:#fff;border-radius:12px}}
  .total b{{font-size:24px;font-weight:800}}
  .nota{{margin-top:8px;color:#7b879e;font-size:12px}}
  .obs{{margin-top:14px;padding:12px 14px;background:#fff6fa;border:1px solid #f6d0e1;border-radius:10px;font-size:13px}}
  .rodape{{padding:14px 24px;color:#7b879e;font-size:12px;border-top:1px solid #e1e7ef;
          display:flex;justify-content:space-between}}
  @media print{{body{{background:#fff;padding:0}}.folha{{border:0;box-shadow:none}}}}
</style></head>
<body><div class="folha">
  <div class="topo">
    {logo_tag}
    <div><div class="t">Orçamento</div><div class="s">Proposta comercial — Grupo Freedom</div></div>
    <div class="num"><div class="rot">Nº</div><b>{_esc(orc.get('numero'))}</b>
      <div class="s">{_esc(orc.get('criado'))}</div></div>
  </div>
  <div class="dados">
    <div class="bloco"><div class="rot">Cliente</div>
      <div><b>{_esc(cli.get('NOME') or orc.get('cliente_nome'))}</b></div>
      <div class="s">Cód. {_esc(orc.get('cliente'))}{(' · CNPJ ' + _esc(cli.get('CNPJ').strip())) if (cli.get('CNPJ') or '').strip() else ''}{(' · ' + _esc(local)) if local else ''}</div></div>
    <div class="bloco"><div class="rot">Vendedor</div><div>{_esc(vend.get('NOME') or '—')}</div></div>
    <div class="bloco"><div class="rot">Condição de pagamento</div><div>{_esc(cpag or '—')}</div></div>
    <div class="bloco"><div class="rot">Validade da proposta</div><div>{val}</div></div>
  </div>
  <table>
    <thead><tr><th>Código</th><th>Produto</th><th class="n">Qtde</th>
      <th class="n">Preço</th>{cab_extra}<th class="n">Total</th></tr></thead>
    <tbody>{''.join(linhas) or f'<tr><td colspan={ncol}>Sem itens</td></tr>'}</tbody>
  </table>
  <div class="fim">
    {bloco_desc}
    <div class="total"><span>Total do orçamento</span><b>{_real(total)}</b></div>
    {nota_st}
    {bloco_obs}
  </div>
  <div class="rodape"><span>Grupo Freedom</span>
    <span>Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}</span></div>
</div></body></html>"""

    if caminho is None:
        from .locais import ORCAMENTOS
        pasta = os.path.join(ORCAMENTOS, 'espelhos')
        os.makedirs(pasta, exist_ok=True)
        caminho = os.path.join(pasta, f"{orc.get('numero', 'orcamento')}.html")
    with open(caminho, 'w', encoding='utf-8') as f:
        f.write(html)
    return caminho
