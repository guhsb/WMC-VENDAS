# -*- coding: utf-8 -*-
"""Espelho do orçamento: uma folha bonita (padrão Freedom) para enviar ao cliente.

Gera um HTML (abre no navegador e dá para imprimir/salvar PDF ou tirar print).
Mostra só o que o cliente precisa ver — nada de empresa de lançamento ou avisos internos.
"""
import os
from datetime import datetime, timedelta

MARINHO = '#0f1b3d'
ROSA = '#e0457f'

_AQUI = os.path.dirname(os.path.abspath(__file__))
LOGO = os.path.join(_AQUI, '..', 'recursos', 'logo.png')


def _real(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        v = 0.0
    return 'R$ ' + f'{v:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def _esc(s):
    return (str(s or '')).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def gerar(orc, cat, caminho=None, validade_dias=15):
    """Escreve o HTML do espelho e devolve o caminho."""
    bruto = orc.get('bruto', {})
    cli = cat.cliente(orc.get('cliente')) or {}
    vend = cat.vendedores.get(str(bruto.get('vendedor') or '')) or {}
    cpag = cat.cpagtos.get(str(bruto.get('cpagto') or '')) if bruto.get('cpagto') else None

    # linhas de item
    linhas = []
    subtotal = 0.0
    for it in bruto.get('itens', []):
        prod = cat.produto(it.get('produto')) or {}
        qt = float(it.get('qtde') or 0)
        pu = float(it.get('preco') or 0)
        tot = qt * pu
        subtotal += tot
        linhas.append(f"""<tr>
          <td class="c">{_esc(it.get('produto'))}</td>
          <td>{_esc(prod.get('PRODUTO') or '—')}</td>
          <td class="n">{qt:g}</td>
          <td class="n">{_real(pu)}</td>
          <td class="n">{_real(tot)}</td></tr>""")

    desc = float(bruto.get('desconto') or 0)
    total = subtotal * (1 - desc / 100.0)
    val = (datetime.now() + timedelta(days=validade_dias)).strftime('%d/%m/%Y')

    bloco_desc = ''
    if desc:
        bloco_desc = (f'<div class="lin"><span>Subtotal</span><b>{_real(subtotal)}</b></div>'
                      f'<div class="lin"><span>Desconto ({desc:g}%)</span>'
                      f'<b style="color:{ROSA}">− {_real(subtotal - total)}</b></div>')

    obs = bruto.get('obs')
    bloco_obs = f'<div class="obs"><b>Observação:</b> {_esc(obs)}</div>' if obs else ''

    logo_tag = ''
    if os.path.exists(LOGO):
        logo_tag = f'<img src="file:///{os.path.abspath(LOGO).replace(os.sep, "/")}" alt="Freedom">'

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
  td.n,th.n{{text-align:right;font-variant-numeric:tabular-nums}}
  tr:nth-child(even) td{{background:#f9fbfe}}
  .fim{{padding:18px 24px}}
  .lin{{display:flex;justify-content:space-between;padding:4px 0;color:#4b5875}}
  .total{{display:flex;justify-content:space-between;align-items:center;margin-top:8px;
         padding:14px 16px;background:{MARINHO};color:#fff;border-radius:12px}}
  .total b{{font-size:24px;font-weight:800}}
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
      <div class="s">Cód. {_esc(orc.get('cliente'))}{(' · ' + _esc(local)) if local else ''}</div></div>
    <div class="bloco"><div class="rot">Vendedor</div><div>{_esc(vend.get('NOME') or '—')}</div></div>
    <div class="bloco"><div class="rot">Condição de pagamento</div><div>{_esc(cpag or '—')}</div></div>
    <div class="bloco"><div class="rot">Validade da proposta</div><div>{val}</div></div>
  </div>
  <table>
    <thead><tr><th>Código</th><th>Produto</th><th class="n">Qtde</th>
      <th class="n">Preço</th><th class="n">Total</th></tr></thead>
    <tbody>{''.join(linhas) or '<tr><td colspan=5>Sem itens</td></tr>'}</tbody>
  </table>
  <div class="fim">
    {bloco_desc}
    <div class="total"><span>Total do orçamento</span><b>{_real(total)}</b></div>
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
