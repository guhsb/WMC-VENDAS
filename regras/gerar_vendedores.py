# -*- coding: utf-8 -*-
"""Gera 'regras/Vendedores por Empresa.xlsx' — qual CÓDIGO de vendedor usar para cada pessoa,
em cada empresa e (opcional) estado do cliente. Pré-preenchida pelo histórico de pedidos.

A planilha é do usuário: depois de gerada, ele edita no Excel. Este script NÃO sobrescreve
uma planilha existente (use --refazer para gerar de novo do zero, perdendo as edições).
"""
import os
import sys
from collections import Counter, defaultdict

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
SAIDA = os.path.join(BASE, 'regras', 'Vendedores por Empresa.xlsx')
DESDE = '2026-06-01'

MARINHO, ROSA, AMARELO = '0F1B3D', 'E0457F', 'FFF6E0'


def linhas():
    """Uma linha por pessoa x empresa: o código do cadastro daquela empresa.
    Código com estado no fim do nome (ex. 'PAULA FREEDOM SC', cadastrado na matriz) vale para a
    FILIAL daquele estado. Sem exceção por estado do cliente: a empresa vem da tabela do produto
    e o vendedor acompanha a empresa (a coluna 'Estado do cliente' fica para uso manual)."""
    import re
    from wmc_vendas.catalogo import Catalogo, _consultar, nome_base
    from wmc_vendas.colunas import EMPRESAS
    cat = Catalogo()
    uf_emp = {'SP': 9, 'RS': 6, 'SC': 8, 'RJ': 10, 'CE': 7, 'PR': 2}
    hist = {r['CODVENDEDOR']: r['N'] for r in _consultar(
        f"select CODVENDEDOR, count(*) N from PEDIDOS where DATA >= '{DESDE}' group by 1")}
    grupos = defaultdict(list)   # (pessoa, empresa) -> [códigos]
    for cod, v in cat.vendedores.items():
        cod = int(cod); nome = v.get('NOME') or ''
        emp = v.get('CODEMPRESA')
        m = re.search(r'\b(SP|RS|SC|RJ|CE|PR)\s*$', nome)
        if m and uf_emp[m.group(1)] != emp:
            emp = uf_emp[m.group(1)]          # nome manda: 'PAULA FREEDOM SC' -> filial SC
        if emp is None:
            continue
        grupos[(cat.pessoa_de.get(str(cod)) or nome_base(nome), emp)].append(cod)
    saida = []
    for (p, emp), cods in sorted(grupos.items()):
        cod = max(cods, key=lambda c: (hist.get(c, 0), -c))
        obs = (f'mais de um código nesta empresa ({", ".join(map(str, sorted(cods)))}) — confira'
               if len(cods) > 1 else '')
        if cat.vendedores[str(cod)].get('CODEMPRESA') != emp:
            obs = 'cadastrado em outra empresa, mas o nome indica esta'
        saida.append((p, emp, EMPRESAS.get(emp, emp), '', cod, cat.vendedores[str(cod)].get('NOME'),
                      hist.get(cod, 0), obs))
    return saida


def main():
    if os.path.exists(SAIDA) and '--refazer' not in sys.argv:
        print('Já existe:', SAIDA, '\n(não sobrescrevo; use --refazer para gerar de novo)')
        return
    wb = Workbook(); ws = wb.active; ws.title = 'Vendedores'
    ws['A1'] = 'Qual código de vendedor usar em cada empresa'
    ws['A1'].font = Font(bold=True, size=14, color=MARINHO)
    ws['A2'] = ('Quando o item sai por uma empresa, o programa troca o vendedor pelo código da mesma pessoa '
                'nessa empresa. "Estado do cliente" vazio = vale para todos; preenchido (SP, SC, RJ...) = só '
                'para clientes daquele estado (uso manual, raro). Linhas amarelas = confira.')
    ws['A2'].alignment = Alignment(wrap_text=True, vertical='top'); ws.merge_cells('A2:H2')
    ws.row_dimensions[2].height = 48
    cab = ['Pessoa', 'Empresa', 'Nome da empresa', 'Estado do cliente', 'Código do vendedor',
           'Nome no WMC', 'Pedidos desde 06/2026', 'Observação']
    larg = [22, 10, 30, 16, 18, 32, 20, 34]
    for i, (t, w) in enumerate(zip(cab, larg), 1):
        c = ws.cell(4, i, t); c.font = Font(bold=True, color='FFFFFF')
        c.fill = PatternFill('solid', fgColor=MARINHO); c.alignment = Alignment(horizontal='center')
        ws.column_dimensions[c.column_letter].width = w
    dados = linhas()
    varios = Counter((r[0], r[1]) for r in dados)
    for n, r in enumerate(dados, 5):
        for i, val in enumerate(r, 1):
            c = ws.cell(n, i, val)
            if r[7]:
                c.fill = PatternFill('solid', fgColor=AMARELO)
    dv = DataValidation(type='list', formula1='"SP,RS,SC,RJ,PR,CE,MG,GO,MT,MS,BA,ES,DF"', allow_blank=True)
    ws.add_data_validation(dv); dv.add(f'D5:D{4 + len(dados) + 200}')
    ws.freeze_panes = 'A5'
    wb.save(SAIDA)
    print('gerado:', SAIDA, '|', len(dados), 'linhas')


if __name__ == '__main__':
    main()
