# -*- coding: utf-8 -*-
"""Lançador da janela: garante o caminho do projeto no sys.path e abre o app.
Pode ser chamado de qualquer lugar (o .bat aponta para cá por caminho absoluto)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# o programa pega dados e tabelas da nuvem (o robô do GitHub atualiza 7h e 12h), em qualquer PC
os.environ.setdefault('WMC_NUVEM', '1')
from wmc_vendas.app import main

if __name__ == '__main__':
    main()
