# -*- coding: utf-8 -*-
"""Onde ficam os arquivos do programa.

- PC que PUBLICA (este, com acesso ao banco, rodando pelo código): pastas do projeto
  (dados/, regras/) — é ele que gera os dados e manda para o GitHub privado.
- Demais PCs (o .exe, ou WMC_NUVEM=1): tudo em %APPDATA%\\WMC Vendas, preenchido com o que
  vem do GitHub privado (criptografado). Ninguém precisa de pasta compartilhada.
Orçamentos e o registro de envios são sempre do PC (LOCAL).
"""
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'WMC Vendas')

NUVEM = bool(getattr(sys, 'frozen', False)) or os.environ.get('WMC_NUVEM') == '1'

if NUVEM:
    DADOS = os.path.join(APP, 'dados')
    REGRAS = os.path.join(APP, 'regras')
    LOCAL = APP
else:
    DADOS = os.path.join(BASE, 'dados')
    REGRAS = os.path.join(BASE, 'regras')
    LOCAL = DADOS

ORCAMENTOS = os.path.join(LOCAL, 'orcamentos')
ENVIADOS = os.path.join(LOCAL, 'enviados')
RECURSOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'recursos')
