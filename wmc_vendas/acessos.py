# -*- coding: utf-8 -*-
"""Lê a planilha 'acessos/Acessos.xlsx' e valida o login.

Cada acesso: usuário, senha, nome, tipo ('todos'|'supervisor'|'proprio'), vendedores (lista de códigos).
- tipo 'todos'      -> pode usar/ver qualquer vendedor (administrador).
- tipo 'supervisor' -> os códigos da coluna Vendedores (ex.: 206 = SUPERVISOR - LUANY) e TODOS os
                       vendedores que têm esse código como supervisor no WMC (VENDEDORES.CODSUPERVISOR).
                       A equipe sai do WMC: trocou o supervisor lá, a equipe muda sozinha.
- tipo 'proprio'    -> só os códigos da coluna Vendedores.
"""
import json
import os

from openpyxl import load_workbook


def equipe_de(supervisores):
    """Códigos dos vendedores cujo supervisor (no WMC) está em 'supervisores'. Lê o cache dados/vendedores.json."""
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        dados = json.load(open(os.path.join(base, 'dados', 'vendedores.json'), encoding='utf-8'))
    except Exception:
        return []
    lista = dados.values() if isinstance(dados, dict) else dados
    sup = {int(x) for x in supervisores}
    return sorted(int(v['CODVENDEDOR']) for v in lista
                  if v.get('CODSUPERVISOR') is not None and int(v['CODSUPERVISOR']) in sup)


class Perfil:
    def __init__(self, usuario, nome, tipo, vendedores):
        self.usuario = usuario
        self.nome = nome
        self.tipo = tipo  # 'todos' | 'supervisor' | 'proprio'
        self.vendedores = list(vendedores)  # lista de int
        if tipo == 'supervisor':
            self.vendedores += [c for c in equipe_de(vendedores) if c not in self.vendedores]

    @property
    def todos(self):
        return self.tipo == 'todos'

    def pode_vendedor(self, cod):
        return self.todos or int(cod) in self.vendedores


class Acessos:
    def __init__(self, caminho=None):
        if caminho is None:
            base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            caminho = os.path.join(base, 'acessos', 'Acessos.xlsx')
        self.caminho = caminho
        self._linhas = self._ler()

    def existe(self):
        return os.path.exists(self.caminho) and bool(self._linhas)

    def _ler(self):
        if not os.path.exists(self.caminho):
            return []
        wb = load_workbook(self.caminho, data_only=True)
        ws = wb['Acessos'] if 'Acessos' in wb.sheetnames else wb.active
        # acha a linha de cabeçalho
        cab = None
        for r in range(1, min(ws.max_row, 10) + 1):
            if str(ws.cell(r, 1).value or '').strip().lower() == 'usuário':
                cab = r
                break
        if cab is None:
            return []
        linhas = []
        for r in range(cab + 1, ws.max_row + 1):
            usuario = ws.cell(r, 1).value
            if usuario in (None, ''):
                continue
            vends = str(ws.cell(r, 5).value or '')
            codigos = [int(x) for x in vends.replace(';', ',').split(',') if x.strip().isdigit()]
            linhas.append({
                'usuario': str(usuario).strip(),
                'senha': '' if ws.cell(r, 2).value is None else str(ws.cell(r, 2).value).strip(),
                'nome': str(ws.cell(r, 3).value or usuario).strip(),
                'tipo': str(ws.cell(r, 4).value or 'proprio').strip().lower(),
                'vendedores': codigos,
            })
        return linhas

    def login(self, usuario, senha):
        """Devolve Perfil se usuário+senha baterem, senão None."""
        u = (usuario or '').strip().lower()
        for a in self._linhas:
            if a['usuario'].lower() == u and a['senha'] == (senha or '').strip():
                return Perfil(a['usuario'], a['nome'], a['tipo'], a['vendedores'])
        return None


if __name__ == '__main__':
    ac = Acessos()
    print('planilha existe:', ac.existe(), '| acessos:', len(ac._linhas))
    p = ac.login('admin', 'admin')
    print('login admin:', p and (p.nome, p.tipo))
    p2 = ac.login('mateus', '1234')
    print('login mateus:', p2 and (p2.nome, p2.tipo, p2.vendedores))
