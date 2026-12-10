# -*- coding: utf-8 -*-
"""Gera a tabela EDITÁVEL de regras de lançamento (qual empresa lança cada produto).

Rode:  python regras/gerar_tabela_regras.py
Saída: regras/Regras de Lancamento.xlsx  (3 abas, visual Freedom)
  - "Categoria x Estado": a matriz do PDF (editável): FREEDOM = matriz, FILIAL = filial do estado.
  - "Grupo -> Categoria": de-para dos grupos do WMC para as categorias (pré-preenchido; revise os REVISAR).
  - "Empresas por UF": qual filial atende cada estado.
Os grupos vêm da réplica (auditoria-fiscal/db.py). Se não houver banco, usa uma lista fixa.
"""
import os
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

MARINHO = '0F1B3D'; ROSA = 'E0457F'; ZEBRA = 'F6F8FC'; LINHA = 'E1E7EF'
VERDE = 'E6F4EC'; AMARELO = 'FFF7E6'
F_CAB = Font(name='Roboto', size=11, bold=True, color='FFFFFF')
F_TX = Font(name='Roboto', size=10, color='2B3550')
F_REV = Font(name='Roboto', size=10, bold=True, color='9A5A06')
F_TIT = Font(name='Roboto', size=16, bold=True, color=MARINHO)
F_SUB = Font(name='Roboto', size=10, color='4B5875')
FILL_CAB = PatternFill('solid', fgColor=MARINHO)
FILL_ZEBRA = PatternFill('solid', fgColor=ZEBRA)
FILL_REV = PatternFill('solid', fgColor=AMARELO)
BORDA = Border(*[Side(style='thin', color=LINHA)] * 4)
CENTRO = Alignment(horizontal='center', vertical='center', wrap_text=True)
ESQ = Alignment(horizontal='left', vertical='center')

# --- Matriz do PDF: categoria -> (SP, RS, SC, RJ). F=FREEDOM(matriz), L=FILIAL. PR/outros sempre matriz.
MATRIZ = [
    ('Fumos',                 'L', 'L', 'L', 'L'),
    ('Charutos',              'L', 'L', 'L', 'L'),
    ('Cigarrilhas',           'L', 'L', 'L', 'L'),
    ('Palheiros',             'L', 'L', 'L', 'L'),
    ('Cigarros',              'L', 'L', 'L', 'L'),
    ('Sedas',                 'F', 'L', 'F', 'F'),
    ('Acessórios de celular', 'F', 'F', 'F', 'L'),
    ('Palhetas',              'L', 'F', 'F', 'L'),
    ('Cosméticos',            'F', 'L', 'F', 'L'),
    ('Presentes',             'F', 'F', 'L', 'L'),
    ('Filtros',               'F', 'F', 'F', 'F'),
    ('Piteiras',              'F', 'F', 'F', 'F'),
    ('Dichavadores',          'F', 'F', 'F', 'F'),
    ('Isqueiros',             'F', 'F', 'F', 'F'),
    ('Aromatizantes',         'F', 'F', 'F', 'F'),
    ('Óculos',                'F', 'F', 'F', 'F'),
    ('Chaveiros',             'F', 'F', 'F', 'F'),
    ('Pelúcias',              'F', 'F', 'F', 'F'),
    ('Carrinhos',             'F', 'F', 'F', 'F'),
    ('Brinquedos',            'F', 'F', 'F', 'F'),
    ('Lixeira',               'F', 'F', 'F', 'F'),
    ('Pendrive',              'F', 'F', 'F', 'F'),
    ('Porta DC',              'F', 'F', 'F', 'F'),
]
CATEGORIAS = [m[0] for m in MATRIZ] + ['(sem categoria - conferir)']

UF_FILIAL = [('SP', 9, 'FREEDOM TECH SP'), ('RS', 6, 'FREEDOM TECH RS'),
             ('SC', 8, 'FREEDOM TECH SC'), ('RJ', 10, 'FREEDOM TECH RJ'),
             ('PR', 2, 'FREEDOM TECH matriz'), ('Outros', 2, 'FREEDOM TECH matriz (inclui CE)')]

# palavra no nome do grupo -> categoria (ordem importa: mais específico primeiro)
KEYWORDS = [
    ('CIGARRILHA', 'Cigarrilhas'), ('CHARUTO', 'Charutos'), ('PALHEIRO', 'Palheiros'),
    ('CIGARRO', 'Cigarros'), ('FUMO', 'Fumos'), ('SEDA', 'Sedas'), ('PALHETA', 'Palhetas'),
    ('FILTRO', 'Filtros'), ('PITEIRA', 'Piteiras'), ('DICHAVADOR', 'Dichavadores'),
    ('ISQUEIRO', 'Isqueiros'), ('FLUIDO', 'Isqueiros'), ('AROMATIZANTE', 'Aromatizantes'),
    ('OCULOS', 'Óculos'), ('CHAVEIRO', 'Chaveiros'), ('PELUCIA', 'Pelúcias'),
    ('CARRINHO', 'Carrinhos'), ('BRINQUEDO', 'Brinquedos'), ('LIXEIRA', 'Lixeira'),
    ('PENDRIVE', 'Pendrive'), ('PRESENTE', 'Presentes'), ('COSMETICO', 'Cosméticos'),
    ('SHAMPOO', 'Cosméticos'), ('CREME', 'Cosméticos'), ('PERFUME', 'Cosméticos'),
    ('COLORA', 'Cosméticos'), ('BEAUTY', 'Cosméticos'), ('ESTETICA', 'Cosméticos'),
    ('ACESSORIOS DE CELULAR', 'Acessórios de celular'), ('CABO', 'Acessórios de celular'),
    ('SMARTPHONE', 'Acessórios de celular'), ('PORTA DC', 'Porta DC'),
]


# Meu palpite para grupos sem palavra-chave clara (usuário confere; ficam em amarelo).
# '(sem categoria - conferir)' = não arrisquei; cai na matriz com aviso de ICMS.
CHUTES = {
    'ACESSORIOS ALDO': 'Acessórios de celular',   # contém cabos
    'BARALHO': 'Presentes', 'BOLSAS': 'Presentes', 'BONÉ': 'Presentes',
    'COBERTORES': 'Presentes', 'CORDAO': 'Presentes', 'FIGURINHAS': 'Presentes',
    'JOIAS': 'Presentes', 'LINHA TRUCK': 'Presentes', 'LIVROS': 'Presentes',
    'NAO PERSONALIZADOS': 'Presentes', 'PERSONALIZADOS': 'Presentes',
    'TOALHAS': 'Presentes', 'TOUCA': 'Presentes',
    'CARVÃO': '(sem categoria - conferir)', 'DISPLAY DE FERRO': '(sem categoria - conferir)',
    'DISPLAYS': '(sem categoria - conferir)', 'FRETE': '(sem categoria - conferir)',
    'IMPORTACAO': '(sem categoria - conferir)', 'IMPOSTO': '(sem categoria - conferir)',
    'LÂMPADA': '(sem categoria - conferir)', 'OUTLET': '(sem categoria - conferir)',
    'PLASTICO': '(sem categoria - conferir)', 'RAÇÃO PARA PET': '(sem categoria - conferir)',
    'TABACARIA': '(sem categoria - conferir)', 'TRIBUTAÇÃO': '(sem categoria - conferir)',
    'UTENSILIOS TABACARIA': '(sem categoria - conferir)', 'VIBEX': '(sem categoria - conferir)',
}


# De-para por NCM (4 primeiros dígitos) -> categoria. É a classificação PRINCIPAL
# (fiscal, cobre 100% dos produtos). 'conf' = confiança alta; 'chute' = conferir.
NCM_CATEGORIA = {
    # tabaco -> sempre filial
    '2402': ('Cigarros', 'conf'), '2403': ('Fumos', 'conf'), '2401': ('Fumos', 'conf'),
    # sedas / filtros / piteiras
    '4813': ('Sedas', 'conf'), '5601': ('Filtros', 'conf'),
    '8210': ('Dichavadores', 'conf'),
    # cosméticos
    '3304': ('Cosméticos', 'conf'), '3305': ('Cosméticos', 'conf'), '3306': ('Cosméticos', 'conf'),
    '3307': ('Cosméticos', 'conf'), '3401': ('Cosméticos', 'conf'), '8510': ('Cosméticos', 'chute'),
    # acessórios de celular
    '8544': ('Acessórios de celular', 'conf'), '8504': ('Acessórios de celular', 'conf'),
    '8517': ('Acessórios de celular', 'conf'), '8518': ('Acessórios de celular', 'conf'),
    '3920': ('Acessórios de celular', 'conf'), '8471': ('Acessórios de celular', 'chute'),
    '8543': ('Acessórios de celular', 'chute'),
    # pendrive / óculos / isqueiros
    '8523': ('Pendrive', 'conf'), '9003': ('Óculos', 'conf'), '9004': ('Óculos', 'conf'),
    '9613': ('Isqueiros', 'conf'), '3606': ('Isqueiros', 'conf'),
    # brinquedos (todos matriz)
    '9503': ('Brinquedos', 'conf'), '9505': ('Brinquedos', 'chute'), '1704': ('Brinquedos', 'chute'),
    # presentes (variam por estado -> conferir com atenção)
    '6505': ('Presentes', 'conf'), '9617': ('Presentes', 'conf'), '7117': ('Presentes', 'conf'),
    '6601': ('Presentes', 'conf'), '4202': ('Presentes', 'conf'), '4201': ('Presentes', 'conf'),
    '6301': ('Presentes', 'conf'), '6302': ('Presentes', 'conf'), '6109': ('Presentes', 'conf'),
    '6307': ('Presentes', 'chute'), '6912': ('Presentes', 'chute'), '8306': ('Presentes', 'chute'),
    '9404': ('Presentes', 'chute'), '3924': ('Presentes', 'chute'), '3926': ('Presentes', 'chute'),
    '7323': ('Presentes', 'chute'), '4901': ('Presentes', 'chute'), '4903': ('Presentes', 'chute'),
    # sem categoria clara -> matriz + aviso de ICMS
    '8512': ('(sem categoria - conferir)', 'chute'), '3909': ('(sem categoria - conferir)', 'chute'),
    '4402': ('(sem categoria - conferir)', 'chute'), '8505': ('(sem categoria - conferir)', 'chute'),
    '8509': ('(sem categoria - conferir)', 'chute'), '8513': ('(sem categoria - conferir)', 'chute'),
    '8516': ('(sem categoria - conferir)', 'chute'), '8539': ('(sem categoria - conferir)', 'chute'),
    '8301': ('(sem categoria - conferir)', 'chute'), '8308': ('(sem categoria - conferir)', 'chute'),
    '9401': ('(sem categoria - conferir)', 'chute'), '9403': ('(sem categoria - conferir)', 'chute'),
    '5607': ('(sem categoria - conferir)', 'chute'), '5609': ('(sem categoria - conferir)', 'chute'),
    '8205': ('(sem categoria - conferir)', 'chute'), '8213': ('(sem categoria - conferir)', 'chute'),
    '8414': ('(sem categoria - conferir)', 'chute'), '8479': ('(sem categoria - conferir)', 'chute'),
    '4419': ('(sem categoria - conferir)', 'chute'), '0000': ('(sem categoria - conferir)', 'chute'),
}


def classificar(nome):
    """Devolve (categoria, confianca) — confianca 'auto' (palavra-chave) ou 'chute'."""
    n = (nome or '').upper()
    for kw, cat in KEYWORDS:
        if kw in n:
            return cat, 'auto'
    if (nome or '').strip() in CHUTES:
        return CHUTES[(nome or '').strip()], 'chute'
    return '(sem categoria - conferir)', 'chute'


def _consultar(sql):
    base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    sys.path.insert(0, os.path.join(base, 'auditoria-fiscal'))
    import db
    return db.consultar(db.conectar(), sql)


def ler_grupos():
    """(codgrupo, nome, nº produtos ativos) da réplica; lista vazia se não houver banco."""
    try:
        return [(r['CODGRUPO'], r['DESCRICAO'], r['N']) for r in _consultar("""
            select g.CODGRUPO, g.DESCRICAO, count(p.CODPRODUTO) n
            from GRUPOS g left join PRODUTOS p on p.CODGRUPO=g.CODGRUPO and p.SITUACAO='A'
            group by 1,2 having count(p.CODPRODUTO) > 0 order by g.DESCRICAO""")]
    except Exception as e:
        print('(sem banco):', e)
        return []


def ler_familias():
    try:
        return [(r['CODFAMILIA'], r['DESCRICAO'], r['N']) for r in _consultar("""
            select f.CODFAMILIA, f.DESCRICAO, count(p.CODPRODUTO) n
            from FAMILIAS f left join PRODUTOS p on p.CODFAMILIA=f.CODFAMILIA and p.SITUACAO='A'
            group by 1,2 having count(p.CODPRODUTO) > 0 order by f.DESCRICAO""")]
    except Exception as e:
        print('(sem banco):', e)
        return []


def ler_ncms():
    """(ncm4, descrição, nº produtos ativos)."""
    try:
        return [(r['NCM4'], r['EX'], r['N']) for r in _consultar("""
            select substring(cf.COD_NCM from 1 for 4) ncm4, count(*) n, max(cf.DESCRICAO) ex
            from PRODUTOS p join CLASSFISCAL cf on cf.CODCLASSFISCAL=p.CODCLASSFISCAL
            where p.SITUACAO='A' group by 1 order by 1""")]
    except Exception as e:
        print('(sem banco):', e)
        return []


def estilo_cab(ws, titulos, linha=1):
    for c, t in enumerate(titulos, start=1):
        cel = ws.cell(linha, c, t)
        cel.font = F_CAB; cel.fill = FILL_CAB; cel.alignment = CENTRO; cel.border = BORDA
    ws.row_dimensions[linha].height = 26


def main():
    wb = Workbook()

    # Aba 1: Categoria x Estado
    ws = wb.active; ws.title = 'Categoria x Estado'; ws.sheet_view.showGridLines = False
    ws.cell(1, 1, 'Quem lança cada categoria, por estado do cliente').font = F_TIT
    ws.cell(2, 1, 'FREEDOM = Freedom matriz (empresa 2) · FILIAL = filial do estado · PR e demais estados = sempre matriz').font = F_SUB
    estilo_cab(ws, ['Categoria', 'SP', 'RS', 'SC', 'RJ'], linha=4)
    mapa = {'F': 'FREEDOM', 'L': 'FILIAL'}
    r = 5
    for cat, sp, rs, sc, rj in MATRIZ:
        ws.cell(r, 1, cat).font = F_TX
        for c, v in enumerate((sp, rs, sc, rj), start=2):
            cel = ws.cell(r, c, mapa[v]); cel.font = F_TX; cel.alignment = CENTRO
        for c in range(1, 6):
            ws.cell(r, c).border = BORDA
            if r % 2:
                ws.cell(r, c).fill = FILL_ZEBRA
        r += 1
    ws.column_dimensions['A'].width = 26
    for col in 'BCDE':
        ws.column_dimensions[col].width = 11
    dv = DataValidation(type='list', formula1='"FREEDOM,FILIAL"', allow_blank=False)
    ws.add_data_validation(dv); dv.add(f'B5:E{r-1}')
    ws.freeze_panes = 'A5'

    # Abas 2 e 3: de-para por Grupo e por Família (mesma estrutura)
    lista = '"' + ','.join(CATEGORIAS) + '"'

    def aba_depara(titulo, itens, rotulo):
        ws = wb.create_sheet(titulo); ws.sheet_view.showGridLines = False
        ws.cell(1, 1, f'A qual categoria pertence cada {rotulo} do WMC').font = F_TIT
        ws.cell(2, 1, 'Linhas em AMARELO são palpites meus — confira. Use a lista suspensa na coluna Categoria.').font = F_SUB
        estilo_cab(ws, [f'Cód. {rotulo}', f'{rotulo} (WMC)', 'Nº produtos', 'Categoria', 'Como defini'], linha=4)
        r = 5; nchute = 0
        for cod, nome, n in itens:
            cat, origem = classificar(nome)
            chute = origem == 'chute'
            nchute += chute
            ws.cell(r, 1, cod).font = F_TX
            ws.cell(r, 2, nome).font = F_TX
            ws.cell(r, 3, n).font = F_TX
            ws.cell(r, 4, cat).font = F_REV if chute else F_TX
            ws.cell(r, 5, 'palpite - conferir' if chute else 'automático').font = F_TX
            for c in range(1, 6):
                ws.cell(r, c).border = BORDA
                if chute:
                    ws.cell(r, c).fill = FILL_REV
            r += 1
        for col, w in zip('ABCDE', (11, 36, 12, 26, 18)):
            ws.column_dimensions[col].width = w
        dv = DataValidation(type='list', formula1=lista, allow_blank=True)
        ws.add_data_validation(dv); dv.add(f'D5:D{max(r,6)}')
        ws.freeze_panes = 'A5'
        return nchute

    # Aba NCM -> Categoria (a PRINCIPAL: fiscal, cobre todos os produtos)
    def aba_ncm(itens):
        ws = wb.create_sheet('NCM -> Categoria'); ws.sheet_view.showGridLines = False
        ws.cell(1, 1, 'Classificação principal: a qual categoria pertence cada NCM').font = F_TIT
        ws.cell(2, 1, 'O NCM é a classificação fiscal do produto. Linhas AMARELAS são palpites — confira.').font = F_SUB
        estilo_cab(ws, ['NCM', 'Descrição (exemplo)', 'Nº produtos', 'Categoria', 'Como defini'], linha=4)
        r = 5; nch = 0
        for ncm, desc, n in itens:
            cat, origem = NCM_CATEGORIA.get(ncm, ('(sem categoria - conferir)', 'chute'))
            chute = origem == 'chute'; nch += chute
            ws.cell(r, 1, ncm).font = F_TX
            ws.cell(r, 2, str(desc)[:60]).font = F_TX
            ws.cell(r, 3, n).font = F_TX
            ws.cell(r, 4, cat).font = F_REV if chute else F_TX
            ws.cell(r, 5, 'palpite - conferir' if chute else 'automático').font = F_TX
            for c in range(1, 6):
                ws.cell(r, c).border = BORDA
                if chute:
                    ws.cell(r, c).fill = FILL_REV
            r += 1
        for col, w in zip('ABCDE', (9, 46, 12, 26, 18)):
            ws.column_dimensions[col].width = w
        dv = DataValidation(type='list', formula1=lista, allow_blank=True)
        ws.add_data_validation(dv); dv.add(f'D5:D{max(r,6)}')
        ws.freeze_panes = 'A5'
        return nch

    ncms = ler_ncms()
    nch_ncm = aba_ncm(ncms)
    grupos = ler_grupos()
    familias = ler_familias()
    nchute = aba_depara('Grupo -> Categoria', grupos, 'Grupo')
    aba_depara('Familia -> Categoria', familias, 'Família')

    # Aba 4: Empresas por UF
    ws3 = wb.create_sheet('Empresas por UF'); ws3.sheet_view.showGridLines = False
    ws3.cell(1, 1, 'Qual filial atende cada estado (para o FILIAL da tabela)').font = F_TIT
    estilo_cab(ws3, ['Estado', 'Empresa (código)', 'Nome'], linha=3)
    r = 4
    for uf, cod, nome in UF_FILIAL:
        ws3.cell(r, 1, uf).font = F_TX
        ws3.cell(r, 2, cod).font = F_TX
        ws3.cell(r, 3, nome).font = F_TX
        for c in range(1, 4):
            ws3.cell(r, c).border = BORDA
        r += 1
    ws3.column_dimensions['A'].width = 10
    ws3.column_dimensions['B'].width = 18
    ws3.column_dimensions['C'].width = 34

    saida = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'Regras de Lancamento.xlsx')
    wb.save(saida)
    print('gerado:', saida)
    print(f'NCMs: {len(ncms)} (palpites: {nch_ncm}) | grupos: {len(grupos)} (palpites: {nchute}) | famílias: {len(familias)}')


if __name__ == '__main__':
    main()
