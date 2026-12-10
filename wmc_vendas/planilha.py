# -*- coding: utf-8 -*-
"""Lê o 'Modelo de Pedidos.xlsx' e devolve pedidos brutos (ainda sem validar/resolver).

Cada pedido bruto: dict com vendedor, cliente, empresa (pode ser None), cpagto,
portador, tipo, entrega, oc, obs e itens [{produto, qtde, preco}].
Aceita as duas formas: aba 'Pedidos' (item a item) e 'Vários - itens'/'Vários - clientes'.
"""
from openpyxl import load_workbook

from .colunas import COLS_PEDIDOS, COLS_VC_CLIENTES, COLS_VC_ITENS


def _mapa_colunas(ws, cols):
    """Acha a linha de cabeçalho e devolve {chave: índice de coluna (1-based)}."""
    titulos = {t.rstrip(' *').strip().lower(): chave for chave, t, *_ in cols}
    for r in range(1, min(ws.max_row, 10) + 1):
        achados = {}
        for c in range(1, ws.max_column + 1):
            v = ws.cell(r, c).value
            if v and str(v).rstrip(' *').strip().lower() in titulos:
                achados[titulos[str(v).rstrip(' *').strip().lower()]] = c
        if 'produto' in achados or 'cliente' in achados:
            return r, achados
    return None, {}


def _linhas(ws, cols):
    """Gera dicts {chave: valor} das linhas de dados (ignora exemplos em branco)."""
    cab, mapa = _mapa_colunas(ws, cols)
    if not mapa:
        return
    for r in range(cab + 1, ws.max_row + 1):
        linha = {chave: ws.cell(r, c).value for chave, c in mapa.items()}
        if any(v not in (None, '') for v in linha.values()):
            linha['_linha'] = r
            yield linha


def _num(v):
    if v in (None, ''):
        return None
    if isinstance(v, str):
        v = v.replace('.', '').replace(',', '.') if v.count(',') == 1 and v.count('.') > 1 else v.replace(',', '.')
    try:
        return float(v)
    except (TypeError, ValueError):
        return v


def ler(caminho):
    """Devolve (pedidos, erros_de_leitura)."""
    wb = load_workbook(caminho, data_only=True)
    pedidos = []
    erros = []

    # --- aba Pedidos: agrupa por (pedido) ---
    if 'Pedidos' in wb.sheetnames:
        grupos = {}
        for ln in _linhas(wb['Pedidos'], COLS_PEDIDOS):
            chave = ln.get('pedido')
            if chave in (None, ''):
                erros.append(f"Pedidos linha {ln['_linha']}: falta o número do Pedido.")
                continue
            g = grupos.setdefault(str(chave), {
                'origem': f"Pedidos (nº {chave})",
                'vendedor': ln.get('vendedor'), 'cliente': ln.get('cliente'),
                'empresa': ln.get('empresa'), 'cpagto': ln.get('cpagto'),
                'portador': ln.get('portador'), 'tipo': ln.get('tipo'),
                'entrega': ln.get('entrega'), 'oc': ln.get('oc'), 'obs': ln.get('obs'),
                'itens': []})
            g['itens'].append({'produto': ln.get('produto'), 'qtde': _num(ln.get('qtde')),
                               'preco': _num(ln.get('preco')), '_linha': ln['_linha']})
        pedidos.extend(grupos.values())

    # --- abas Vários: um pedido por cliente, com os itens padrão ---
    if 'Vários - itens' in wb.sheetnames and 'Vários - clientes' in wb.sheetnames:
        itens = [{'produto': ln.get('produto'), 'qtde': _num(ln.get('qtde')),
                  'preco': _num(ln.get('preco')), '_linha': ln['_linha']}
                 for ln in _linhas(wb['Vários - itens'], COLS_VC_ITENS)]
        clientes = list(_linhas(wb['Vários - clientes'], COLS_VC_CLIENTES))
        if itens and clientes:
            for ln in clientes:
                pedidos.append({
                    'origem': f"Vários clientes (linha {ln['_linha']})",
                    'vendedor': ln.get('vendedor'), 'cliente': ln.get('cliente'),
                    'empresa': ln.get('empresa'), 'cpagto': ln.get('cpagto'),
                    'portador': ln.get('portador'), 'tipo': ln.get('tipo'),
                    'entrega': ln.get('entrega'), 'oc': ln.get('oc'), 'obs': ln.get('obs'),
                    'itens': [dict(i) for i in itens]})
    return pedidos, erros
