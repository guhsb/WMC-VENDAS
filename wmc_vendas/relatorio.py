# -*- coding: utf-8 -*-
"""Gera a tela de conferência (HTML, identidade Freedom) dos pedidos montados.

Mostra, para cada pedido, a empresa que o programa escolheu, os itens e os avisos.
É só conferência — nada é enviado ao WMC.
"""
import datetime
import html
import os

LOGO = 'https://raw.githubusercontent.com/guhsb/APPS-FREEDOM/main/comum/src/main/assets/logo.png'


def _real(v):
    return 'R$ ' + f'{v:,.2f}'.replace(',', '§').replace('.', ',').replace('§', '.')


def _esc(v):
    return html.escape(str(v if v is not None else ''))


def gerar(pedidos, caminho_saida, nome_arquivo=''):
    ok = [p for p in pedidos if not p['erros']]
    com_erro = [p for p in pedidos if p['erros']]
    total_geral = sum(p['total'] for p in ok)
    # resumo por empresa
    por_emp = {}
    for p in ok:
        por_emp.setdefault((p['empresa'], p['empresa_nome']), {'n': 0, 'total': 0})
        por_emp[(p['empresa'], p['empresa_nome'])]['n'] += 1
        por_emp[(p['empresa'], p['empresa_nome'])]['total'] += p['total']

    agora = datetime.datetime.now().strftime('%d/%m/%Y %H:%M')
    cards = ''.join(_card(p, i) for i, p in enumerate(pedidos, 1))
    chips_emp = ''.join(
        f'<div class="tile"><div class="rotulo">{_esc(nome)}</div>'
        f'<div class="num">{d["n"]}</div><div class="leg">{_real(d["total"])}</div></div>'
        for (cod, nome), d in sorted(por_emp.items()))

    doc = _HTML.format(
        logo=LOGO, agora=agora, arquivo=_esc(nome_arquivo),
        n_excel='', n_total=len(pedidos), n_ok=len(ok), n_erro=len(com_erro),
        total=_real(total_geral), chips_emp=chips_emp or '<div class="leg">—</div>',
        cards=cards)
    with open(caminho_saida, 'w', encoding='utf-8') as f:
        f.write(doc)
    return caminho_saida


def _card(p, i):
    erro = bool(p['erros'])
    selo = ('<span class="chip erro">✗ erro</span>' if erro else
            ('<span class="chip div">⎇ dividido por empresa</span>' if p['dividido']
             else '<span class="chip ok">✓ ok</span>'))
    itens = ''
    for it in p['itens']:
        av = (f'<div class="itaviso">⚠ {_esc(it["aviso"])}</div>' if it.get('aviso') else '')
        itens += (
            f'<div class="item"><div class="icod">{_esc(it["produto_cod"])}</div>'
            f'<div class="idesc">{_esc(str(it.get("descricao",""))[:46])}'
            f'<span class="icat">{_esc(it.get("categoria",""))}</span>{av}</div>'
            f'<div class="iqt">{it["qtde"]:g} × {_real(it["preco"])}</div></div>')
    avisos = ''.join(f'<div class="aviso">⚠ {_esc(a)}</div>' for a in p['avisos'])
    erros = ''.join(f'<div class="aviso err">✗ {_esc(e)}</div>' for e in p['erros'])
    emp = (f'<div class="empresa">{_esc(p["empresa"])} · {_esc(p["empresa_nome"])}</div>'
           if p['empresa'] is not None else '<div class="empresa">—</div>')
    return f"""
    <div class="card{' cerro' if erro else ''}">
      <div class="chead">
        <div><span class="pnum">#{i}</span> <span class="porig">{_esc(p['origem'])}</span></div>
        {selo}
      </div>
      <div class="cli">Cliente <b>{_esc(p['cliente'])}</b> {_esc(p['cliente_nome'])}
        {('· CNPJ ' + _esc(p['cliente_cnpj'])) if p.get('cliente_cnpj') else ''}
        <span class="uf">{_esc(p['uf'] or '?')}</span> · Vendedor {_esc(p['vendedor'])}</div>
      <div class="emprow"><span class="rotulo">Lançar pela empresa</span>{emp}
        <span class="tot">{_real(p['total'])}</span></div>
      <div class="itens">{itens}</div>
      {avisos}{erros}
    </div>"""


_HTML = """<!DOCTYPE html><html lang="pt-br"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Conferência de pedidos · Freedom</title>
<style>
:root{{--bg:#eef2f7;--sf:#fff;--sf2:#f6f8fc;--sf3:#e8edf5;--ln:#e1e7ef;--tx:#0f1b3d;--tx2:#4b5875;--tx3:#7b879e;
--rosa:#e0457f;--verde:#0e9f6e;--laranja:#d97706;--vermelho:#dc2626;
--sombra:0 1px 2px rgba(15,27,61,.05),0 2px 10px rgba(15,27,61,.04)}}
*{{box-sizing:border-box}}
body{{margin:0;padding:0 16px 40px;background:var(--bg);color:var(--tx);
font:15px/1.4 Roboto,system-ui,-apple-system,"Segoe UI",sans-serif}}
.wrap{{max-width:820px;margin:0 auto}}
header{{display:flex;align-items:center;gap:12px;padding:18px 0 10px}}
header img{{height:34px}}
header .ti{{font-size:19px;font-weight:700}}
header .sub{{font-size:12px;color:var(--tx3)}}
.resumo{{background:var(--sf);border:1px solid var(--ln);border-radius:16px;padding:16px;margin-bottom:12px;box-shadow:var(--sombra)}}
.grande{{font-size:30px;font-weight:800;letter-spacing:-.6px}}
.rotulo{{font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--tx3)}}
.tiles{{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}}
.tile{{flex:1;min-width:120px;background:var(--sf2);border:1px solid var(--ln);border-radius:12px;padding:10px}}
.tile .num{{font-size:21px;font-weight:800}}
.tile .leg{{font-size:12px;color:var(--tx2)}}
.linha{{display:flex;gap:14px;flex-wrap:wrap;margin-top:6px;font-size:13px;color:var(--tx2)}}
.linha b{{color:var(--tx)}}
.card{{background:var(--sf);border:1px solid var(--ln);border-radius:16px;padding:14px 16px;margin-bottom:12px;box-shadow:var(--sombra)}}
.card.cerro{{border-color:rgba(220,38,38,.4)}}
.chead{{display:flex;justify-content:space-between;align-items:center}}
.pnum{{font-weight:800;color:var(--rosa)}} .porig{{font-size:13px;color:var(--tx3)}}
.chip{{border-radius:999px;padding:4px 10px;font-size:12px;font-weight:700}}
.chip.ok{{background:rgba(14,159,110,.1);color:#067a54}}
.chip.div{{background:rgba(224,69,127,.1);color:#b4235c}}
.chip.erro{{background:rgba(220,38,38,.1);color:#b91c1c}}
.cli{{margin:8px 0;font-size:14px}} .cli .uf{{background:var(--sf3);border-radius:6px;padding:1px 7px;font-weight:700;font-size:12px}}
.emprow{{display:flex;align-items:center;gap:10px;background:var(--sf2);border:1px solid var(--ln);border-radius:12px;padding:10px 12px;margin:4px 0 10px}}
.empresa{{font-weight:800;color:var(--tx)}} .emprow .tot{{margin-left:auto;font-weight:800}}
.item{{display:flex;gap:10px;align-items:flex-start;padding:7px 0;border-top:1px dashed var(--ln)}}
.icod{{font-weight:700;min-width:84px;font-size:13px}}
.idesc{{flex:1;font-size:13px}} .icat{{display:block;color:var(--tx3);font-size:11.5px}}
.iqt{{font-weight:700;white-space:nowrap;font-size:13px}}
.itaviso,.aviso{{background:rgba(217,119,6,.1);border:1px solid rgba(217,119,6,.3);color:#9a5a06;
border-radius:8px;padding:5px 9px;font-size:12px;margin-top:5px}}
.aviso.err,.err{{background:rgba(220,38,38,.1);border-color:rgba(220,38,38,.3);color:#b91c1c}}
</style></head><body><div class="wrap">
<header><img src="{logo}" alt="Freedom"><div>
  <div class="ti">Conferência de pedidos</div>
  <div class="sub">{arquivo} · gerado em {agora} · nada foi enviado ainda</div>
</div></header>
<div class="resumo">
  <div class="rotulo">Pedidos prontos para lançar</div>
  <div class="grande">{n_total}</div>
  <div class="linha"><span><b>{n_ok}</b> ok</span><span><b>{n_erro}</b> com erro</span>
    <span>Total <b>{total}</b></span></div>
  <div class="tiles">{chips_emp}</div>
</div>
{cards}
</div></body></html>"""
