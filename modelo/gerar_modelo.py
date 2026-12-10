# -*- coding: utf-8 -*-
"""Gera o modelo de Excel para lançar pedidos no Lançador WMC.

Rode:  python modelo/gerar_modelo.py
Saída: modelo/Modelo de Pedidos.xlsx
Visual Freedom: cabeçalho azul-marinho, linha rosa, zebra clara.
"""
import os
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from wmc_vendas.colunas import (COLS_PEDIDOS, COLS_VC_CLIENTES, COLS_VC_ITENS,
                                EMPRESAS, TIPOS)

# --- cores Freedom ---
MARINHO = '0F1B3D'
ROSA = 'E0457F'
ZEBRA = 'F6F8FC'
LINHA = 'E1E7EF'
CINZA_TX = '4B5875'
AMARELO_EX = 'FFF7E6'   # fundo das linhas de exemplo

F_TITULO = Font(name='Roboto', size=16, bold=True, color=MARINHO)
F_SUB = Font(name='Roboto', size=10, color=CINZA_TX)
F_CAB = Font(name='Roboto', size=11, bold=True, color='FFFFFF')
F_TX = Font(name='Roboto', size=10, color='2B3550')
F_EX = Font(name='Roboto', size=10, italic=True, color='9A5A06')
F_SECAO = Font(name='Roboto', size=11, bold=True, color=MARINHO)

FILL_CAB = PatternFill('solid', fgColor=MARINHO)
FILL_ZEBRA = PatternFill('solid', fgColor=ZEBRA)
FILL_EX = PatternFill('solid', fgColor=AMARELO_EX)
FILL_OBRIG = PatternFill('solid', fgColor='FCE4EC')  # rosa bem claro = coluna obrigatória

BORDA = Border(*[Side(style='thin', color=LINHA)] * 4)
CENTRO = Alignment(horizontal='center', vertical='center', wrap_text=True)
ESQ = Alignment(horizontal='left', vertical='center', wrap_text=True)


def cabecalho_tabela(ws, linha, cols, nota_obrig=True):
    """Escreve a linha de cabeçalho a partir de `linha` e devolve a próxima linha."""
    for c, (chave, titulo, obrig, dica) in enumerate(cols, start=1):
        cel = ws.cell(linha, c, titulo + (' *' if obrig else ''))
        cel.font = F_CAB
        cel.fill = FILL_CAB
        cel.alignment = CENTRO
        cel.border = BORDA
        # comentário com a dica
        ws.cell(linha, c).comment = None
    ws.row_dimensions[linha].height = 28
    return linha + 1


def larguras(ws, cols, extra=None):
    for c, (chave, titulo, *_r) in enumerate(cols, start=1):
        w = max(12, len(titulo) + 4)
        if chave in ('obs', 'observacao'):
            w = 32
        ws.column_dimensions[get_column_letter(c)].width = w
    for col, w in (extra or {}).items():
        ws.column_dimensions[col].width = w


def pinta_zebra(ws, ini, fim, ncols):
    for r in range(ini, fim + 1):
        fill = FILL_ZEBRA if (r - ini) % 2 else None
        for c in range(1, ncols + 1):
            cel = ws.cell(r, c)
            cel.border = BORDA
            cel.font = F_TX
            cel.alignment = ESQ
            if fill:
                cel.fill = fill


def validacao_lista(ws, valores, col_letter, ini, fim):
    """Lista suspensa com os valores dados na coluna indicada."""
    txt = '"' + ','.join(valores) + '"'
    dv = DataValidation(type='list', formula1=txt, allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f'{col_letter}{ini}:{col_letter}{fim}')


def aba_dica(ws, cols, linha_cab):
    """Põe a dica de cada coluna como comentário na célula de cabeçalho."""
    from openpyxl.comments import Comment
    for c, (chave, titulo, obrig, dica) in enumerate(cols, start=1):
        texto = ('OBRIGATÓRIO. ' if obrig else 'Opcional. ') + dica
        cm = Comment(texto, 'Freedom')
        cm.width = 260
        cm.height = 120
        ws.cell(linha_cab, c).comment = cm


# ------------------------------------------------------------------ Instruções
def aba_instrucoes(wb):
    ws = wb.active
    ws.title = 'Instruções'
    ws.sheet_view.showGridLines = False
    ws.column_dimensions['A'].width = 3
    ws.column_dimensions['B'].width = 100

    linhas = [
        ('t', 'Lançador de Pedidos WMC — Modelo de Importação'),
        ('s', 'Preencha uma das abas e importe no programa. Nada é enviado sem a sua conferência.'),
        ('', ''),
        ('h', '1) Aba "Pedidos" — lançar um ou vários pedidos, com um ou vários itens'),
        ('p', '• Cada LINHA é um ITEM. Itens com o MESMO número na coluna "Pedido" viram UM pedido só.'),
        ('p', '• Ex.: três linhas com Pedido = 1 formam um pedido com três itens.'),
        ('p', '• Para lançar outro pedido, troque o número da coluna "Pedido" (2, 3, ...).'),
        ('p', '• Colunas com * são obrigatórias. As demais podem ficar em branco (o programa usa o padrão).'),
        ('p', '• Preço em branco = o programa puxa o preço da tabela do cliente.'),
        ('', ''),
        ('h', '2) Abas "Vários clientes" — o MESMO pedido para VÁRIOS clientes'),
        ('p', '• Na aba "Vários - itens" coloque os produtos e quantidades que vão em TODOS os pedidos.'),
        ('p', '• Na aba "Vários - clientes" coloque uma linha por cliente. Cada linha gera um pedido igual.'),
        ('p', '• Serve para promoção, mix obrigatório, lançamento em bloco para a carteira, etc.'),
        ('', ''),
        ('h', '3) Depois de preencher'),
        ('p', '• Salve o arquivo e abra no programa Lançador de Pedidos.'),
        ('p', '• O programa confere cliente, produto, preço e estoque de cada pedido e mostra tudo ANTES de enviar.'),
        ('p', '• Pedidos com erro aparecem em vermelho e não são enviados.'),
        ('', ''),
        ('h', 'Dica'),
        ('p', 'Passe o mouse sobre o título de cada coluna (nas abas) para ver a explicação.'),
        ('p', 'Veja a aba "Códigos" para os números de empresa e os tipos de pedido.'),
    ]
    r = 2
    for tipo, txt in linhas:
        cel = ws.cell(r, 2, txt)
        if tipo == 't':
            cel.font = F_TITULO
            ws.row_dimensions[r].height = 24
        elif tipo == 's':
            cel.font = F_SUB
        elif tipo == 'h':
            cel.font = F_SECAO
        else:
            cel.font = F_TX
        cel.alignment = ESQ
        r += 1
    # linha rosa sob o título
    for c in range(2, 3):
        ws.cell(2, c).border = Border(bottom=Side(style='medium', color=ROSA))


# ------------------------------------------------------------------ Pedidos
def aba_tabela(wb, titulo_aba, cols, exemplos, nlinhas=60):
    ws = wb.create_sheet(titulo_aba)
    ws.sheet_view.showGridLines = False
    cab = cabecalho_tabela(ws, 1, cols)
    aba_dica(ws, cols, 1)
    larguras(ws, cols)
    # exemplos
    r = cab
    for ex in exemplos:
        for c, (chave, *_r) in enumerate(cols, start=1):
            cel = ws.cell(r, c, ex.get(chave, ''))
            cel.font = F_EX
            cel.fill = FILL_EX
            cel.border = BORDA
            cel.alignment = ESQ
        r += 1
    prim_vazia = r
    pinta_zebra(ws, r, cab + nlinhas, len(cols))
    ws.freeze_panes = ws.cell(cab, 1)
    # listas suspensas
    for c, (chave, *_r) in enumerate(cols, start=1):
        L = get_column_letter(c)
        if chave == 'empresa':
            validacao_lista(ws, [str(k) for k in EMPRESAS], L, cab, cab + nlinhas)
        if chave == 'tipo':
            validacao_lista(ws, list(TIPOS), L, cab, cab + nlinhas)
    # nota de exemplo
    ws.cell(prim_vazia + nlinhas + 1, 1,
            'As linhas em amarelo são exemplos — apague-as ou escreva por cima.').font = F_EX
    return ws


def aba_codigos(wb):
    ws = wb.create_sheet('Códigos')
    ws.sheet_view.showGridLines = False
    ws.column_dimensions['A'].width = 14
    ws.column_dimensions['B'].width = 40
    ws.column_dimensions['D'].width = 10
    ws.column_dimensions['E'].width = 28
    ws.cell(1, 1, 'EMPRESAS').font = F_SECAO
    ws.cell(1, 4, 'TIPOS DE PEDIDO').font = F_SECAO
    for i, (c, (chave, titulo)) in enumerate(zip(('A', 'B'), (('cod', 'Código'), ('nome', 'Empresa'))), start=1):
        cel = ws.cell(2, i, titulo)
        cel.font = F_CAB
        cel.fill = FILL_CAB
        cel.border = BORDA
        cel.alignment = CENTRO
    r = 3
    for cod, nome in EMPRESAS.items():
        ws.cell(r, 1, cod).font = F_TX
        ws.cell(r, 2, nome).font = F_TX
        for c in (1, 2):
            ws.cell(r, c).border = BORDA
        r += 1
    for i, titulo in enumerate(('Código', 'Tipo'), start=4):
        cel = ws.cell(2, i, titulo)
        cel.font = F_CAB
        cel.fill = FILL_CAB
        cel.border = BORDA
        cel.alignment = CENTRO
    r = 3
    for cod, nome in TIPOS.items():
        ws.cell(r, 4, cod).font = F_TX
        ws.cell(r, 5, nome).font = F_TX
        for c in (4, 5):
            ws.cell(r, c).border = BORDA
        r += 1


def main():
    wb = Workbook()
    aba_instrucoes(wb)
    aba_tabela(wb, 'Pedidos', COLS_PEDIDOS, [
        {'pedido': 1, 'empresa': 2, 'vendedor': 258, 'cliente': 403, 'produto': 'MOC001', 'qtde': 2, 'obs': 'exemplo: pedido 1 com 2 itens'},
        {'pedido': 1, 'empresa': 2, 'vendedor': 258, 'cliente': 403, 'produto': 'COP0062', 'qtde': 5, 'preco': 19.9},
        {'pedido': 2, 'empresa': 2, 'vendedor': 258, 'cliente': 398, 'produto': 'MOC001', 'qtde': 1, 'tipo': 'V'},
    ])
    aba_tabela(wb, 'Vários - itens', COLS_VC_ITENS, [
        {'produto': 'MOC001', 'qtde': 1},
        {'produto': 'COP0062', 'qtde': 2},
    ], nlinhas=40)
    aba_tabela(wb, 'Vários - clientes', COLS_VC_CLIENTES, [
        {'empresa': 2, 'vendedor': 258, 'cliente': 403, 'obs': 'cada linha = um pedido igual'},
        {'empresa': 2, 'vendedor': 258, 'cliente': 398},
    ])
    aba_codigos(wb)
    saida = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'Modelo de Pedidos.xlsx')
    wb.save(saida)
    print('gerado:', saida)


if __name__ == '__main__':
    main()
