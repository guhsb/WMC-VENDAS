# -*- coding: utf-8 -*-
"""Gera 'regras/Mesma Pessoa.xlsx' — quais códigos de vendedor são da MESMA pessoa quando o nome
no WMC não deixa claro (ex. 100 'LUCAS FREEDOM FILIAL RS' é do LUCAS SUPERVISOR, código 21).

Sem linha aqui, o programa agrupa pelo nome (tira FREEDOM, FILIAL, RS...). Com linha, vale a
pessoa escrita na planilha. A planilha é do usuário: este script NÃO sobrescreve uma existente
(use --refazer para gerar de novo, perdendo as edições).
"""
import os
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAIDA = os.path.join(BASE, 'regras', 'Mesma Pessoa.xlsx')
MARINHO = '0F1B3D'

INICIAL = [
    (100, 'LUCAS SUPERVISOR', 'LUCAS FREEDOM FILIAL RS = Lucas supervisor na filial RS (junto com o 21)'),
]


def main():
    if os.path.exists(SAIDA) and '--refazer' not in sys.argv:
        print('Já existe:', SAIDA, '\n(não sobrescrevo; use --refazer para gerar de novo)')
        return
    wb = Workbook(); ws = wb.active; ws.title = 'Mesma pessoa'
    ws['A1'] = 'Códigos de vendedor que são da mesma pessoa'
    ws['A1'].font = Font(bold=True, size=14, color=MARINHO)
    ws['A2'] = ('Use quando o nome no WMC não mostra de quem é o código. Escreva em "Pessoa" o mesmo nome '
                'da pessoa nos outros códigos, sem empresa/filial/estado (ex. LUCAS SUPERVISOR). '
                'O programa troca o vendedor de empresa (matriz ↔ filial) dentro da mesma pessoa.')
    ws['A2'].alignment = Alignment(wrap_text=True, vertical='top'); ws.merge_cells('A2:C2')
    ws.row_dimensions[2].height = 48
    for i, (t, w) in enumerate(zip(['Código do vendedor', 'Pessoa', 'Observação'], [20, 28, 70]), 1):
        c = ws.cell(4, i, t); c.font = Font(bold=True, color='FFFFFF')
        c.fill = PatternFill('solid', fgColor=MARINHO); c.alignment = Alignment(horizontal='center')
        ws.column_dimensions[c.column_letter].width = w
    for n, r in enumerate(INICIAL, 5):
        for i, val in enumerate(r, 1):
            ws.cell(n, i, val)
    ws.freeze_panes = 'A5'
    wb.save(SAIDA)
    print('gerado:', SAIDA, '|', len(INICIAL), 'linhas')


if __name__ == '__main__':
    main()
