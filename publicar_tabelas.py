# -*- coding: utf-8 -*-
"""Roda a cada 15 min (tarefa do Windows): se você salvou alguma tabela em regras\\*.xlsx,
publica (criptografado) para os outros PCs. Sem mudança, não faz nada."""
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wmc_vendas import nuvem, locais  # noqa: E402

try:
    if nuvem.publicar_se_tabelas_mudaram():
        with open(os.path.join(locais.DADOS, 'atualizacao.log'), 'a', encoding='utf-8') as f:
            f.write(f'{datetime.now():%d/%m/%Y %H:%M} tabelas alteradas publicadas para os outros PCs\n')
except Exception as e:
    with open(os.path.join(locais.DADOS, 'atualizacao.log'), 'a', encoding='utf-8') as f:
        f.write(f'{datetime.now():%d/%m/%Y %H:%M} FALHOU publicar tabelas: {e}\n')
