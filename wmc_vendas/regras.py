# -*- coding: utf-8 -*-
"""Cérebro das regras de lançamento: decide por qual empresa cada item é lançado.

Lê a planilha editável 'regras/Regras de Lancamento.xlsx' (que o usuário mantém)
e resolve, para um produto (NCM/grupo/família) e a UF do cliente, a empresa certa.

Ordem de classificação da categoria (cascata):
  1. NCM (4 dígitos) -> categoria        (aba "NCM -> Categoria")
  2. se indefinida, grupo do produto     (aba "Grupo -> Categoria")
  3. se indefinida, família do produto   (aba "Familia -> Categoria")
  4. se ainda indefinida -> matriz (2) com aviso "conferir ICMS".

Depois, pela categoria + UF do cliente (aba "Categoria x Estado"):
  FREEDOM -> matriz (empresa 2)   ·   FILIAL -> filial da UF (aba "Empresas por UF")
  PR e demais estados -> sempre matriz.
"""
import os

from openpyxl import load_workbook

SEM_CATEGORIA = '(sem categoria - conferir)'
ESTADOS_COM_REGRA = ('SP', 'RS', 'SC', 'RJ')


class Regras:
    def __init__(self, caminho_xlsx=None):
        if caminho_xlsx is None:
            from .locais import REGRAS
            caminho_xlsx = os.path.join(REGRAS, 'Regras de Lancamento.xlsx')
        self.caminho = caminho_xlsx
        self._carregar()

    def _carregar(self):
        wb = load_workbook(self.caminho, data_only=True)
        # Categoria x Estado -> {categoria: {UF: 'FREEDOM'|'FILIAL'}}
        self.cat_estado = {}
        ws = wb['Categoria x Estado']
        cabec = [ws.cell(4, c).value for c in range(1, 6)]  # Categoria, SP, RS, SC, RJ
        for r in range(5, ws.max_row + 1):
            cat = ws.cell(r, 1).value
            if not cat:
                continue
            self.cat_estado[str(cat).strip()] = {
                uf: str(ws.cell(r, c).value or 'FREEDOM').strip().upper()
                for c, uf in zip(range(2, 6), ('SP', 'RS', 'SC', 'RJ'))}
        # Empresas por UF -> {UF: codempresa}
        self.uf_empresa = {}
        ws = wb['Empresas por UF']
        for r in range(4, ws.max_row + 1):
            uf = ws.cell(r, 1).value
            cod = ws.cell(r, 2).value
            if uf and cod is not None:
                self.uf_empresa[str(uf).strip().upper()] = int(cod)
        self.matriz = self.uf_empresa.get('PR', 2)
        # de-paras NCM/Grupo/Família -> categoria
        self.ncm_cat = self._ler_depara(wb, 'NCM -> Categoria')
        self.grupo_cat = self._ler_depara(wb, 'Grupo -> Categoria')
        self.fam_cat = self._ler_depara(wb, 'Familia -> Categoria')

    @staticmethod
    def _ler_depara(wb, aba):
        """Lê (código na col 1 -> categoria na col 4) de uma aba de de-para."""
        d = {}
        if aba not in wb.sheetnames:
            return d
        ws = wb[aba]
        for r in range(5, ws.max_row + 1):
            cod = ws.cell(r, 1).value
            cat = ws.cell(r, 4).value
            if cod is None or not cat:
                continue
            chave = str(cod).strip()
            d[chave] = str(cat).strip()
        return d

    # ------------------------------------------------------------------ API
    def categoria_do_produto(self, ncm=None, codgrupo=None, codfamilia=None):
        """Classifica em cascata: NCM -> grupo -> família. Devolve a categoria ou SEM_CATEGORIA."""
        def ok(c):
            return c and c != SEM_CATEGORIA
        if ncm:
            c = self.ncm_cat.get(str(ncm)[:4].strip())
            if ok(c):
                return c
        if codgrupo is not None:
            c = self.grupo_cat.get(str(codgrupo).strip())
            if ok(c):
                return c
        if codfamilia is not None:
            c = self.fam_cat.get(str(codfamilia).strip())
            if ok(c):
                return c
        return SEM_CATEGORIA

    fiscal = None   # Fiscal do catálogo: com ele, quem decide a empresa é o CST do ERP

    def empresa(self, uf_cliente, ncm=None, codgrupo=None, codfamilia=None, codclasse=None, contribuinte=True):
        """Devolve dict: empresa (código), categoria, origem, aviso.
        Com self.fiscal e codclasse: a EMPRESA vem do ERP (CST 299/999 = bloqueio; ver fiscal.empresa_lancamento);
        a planilha fica só para a categoria (exibição). Empresa None = bloqueado para faturar.
        uf_cliente: sigla do estado do cliente (ex. 'SP'). Vazio/None -> tratado como 'Outros'.
        """
        uf = (uf_cliente or '').strip().upper()
        categoria = self.categoria_do_produto(ncm, codgrupo, codfamilia)
        aviso = ''
        if self.fiscal is not None and self.fiscal.ok and codclasse not in (None, ''):
            filial = self.uf_empresa.get(uf) if uf in ESTADOS_COM_REGRA else None
            if filial == self.matriz:
                filial = None
            emp, motivo = self.fiscal.empresa_lancamento(codclasse, uf, filial, self.matriz, contribuinte)
            quem = 'BLOQUEADO' if emp is None else ('FREEDOM' if emp == self.matriz else 'FILIAL')
            return {'empresa': emp, 'categoria': categoria, 'quem': quem, 'aviso': '', 'motivo': motivo}

        if categoria == SEM_CATEGORIA:
            aviso = 'Produto sem categoria na tabela — lançado pela matriz; confira o ICMS.'
            return {'empresa': self.matriz, 'categoria': categoria, 'quem': 'FREEDOM', 'aviso': aviso}

        if uf in ESTADOS_COM_REGRA:
            quem = self.cat_estado.get(categoria, {}).get(uf, 'FREEDOM')
        else:
            quem = 'FREEDOM'  # PR e demais estados: sempre matriz

        if quem == 'FILIAL':
            emp = self.uf_empresa.get(uf, self.matriz)
        else:  # FREEDOM = matriz (empresa 2) — o normal, sem aviso.
            # CB Freedom (4) e Cable Box (1) NUNCA entram sozinhas: só quando escolhidas no topo.
            emp = self.matriz
        return {'empresa': emp, 'categoria': categoria, 'quem': quem, 'aviso': aviso}


if __name__ == '__main__':
    # autoteste rápido com exemplos
    r = Regras()
    print('categorias na matriz:', len(r.cat_estado), '| UF->empresa:', r.uf_empresa)
    for uf in ('SP', 'RS', 'SC', 'RJ', 'PR', 'MG'):
        print(uf, '| óculos 9004 ->', r.empresa(uf, ncm='9004'))
    print('tabaco 2402 em SP ->', r.empresa('SP', ncm='2402'))
    print('presentes 6505 em SC ->', r.empresa('SC', ncm='6505'))
