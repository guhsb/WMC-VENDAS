# -*- coding: utf-8 -*-
"""Rodado pelo robô do GitHub (repositório privado WMC-VENDAS-DADOS, 7h e 12h):
baixa tudo do banco (pelo túnel) e publica criptografado para os PCs. Credenciais vêm dos segredos."""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wmc_vendas import locais, nuvem  # noqa: E402
from wmc_vendas.catalogo import gerar_cache  # noqa: E402

gerar_cache()
agora = datetime.now(timezone(timedelta(hours=-3)))
with open(os.path.join(locais.DADOS, 'ultima_atualizacao.txt'), 'w', encoding='utf-8') as f:
    f.write(f'{agora:%d/%m/%Y %H:%M}')
print('publicado:', nuvem.publicar_dados() // 1024, 'KB')
