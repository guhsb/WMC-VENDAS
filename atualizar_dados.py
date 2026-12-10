# -*- coding: utf-8 -*-
"""Atualiza os dados do WMC Vendas (vendedores, supervisores, clientes, produtos, listas,
promoções, condições de pagamento) a partir do banco. Roda sozinho todo dia (tarefa agendada
"Freedom - WMC Vendas atualizar dados") ou com dois cliques em "Atualizar dados.bat".

Precisa do túnel do banco ligado neste PC. Se falhar, os dados antigos continuam valendo.
"""
import os
import sys
import traceback
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
LOG = os.path.join(BASE, 'dados', 'atualizacao.log')
MARCA = os.path.join(BASE, 'dados', 'ultima_atualizacao.txt')


def _log(txt):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    linha = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {txt}"
    print(linha)
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write(linha + '\n')


def main():
    _log('início da atualização')
    try:
        from wmc_vendas.catalogo import gerar_cache
        gerar_cache()
    except Exception as e:
        _log(f'FALHOU (dados antigos continuam valendo): {e}')
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(traceback.format_exc() + '\n')
        return 1
    with open(MARCA, 'w', encoding='utf-8') as f:
        f.write(f"{datetime.now():%d/%m/%Y %H:%M}")
    _log('dados atualizados neste PC')
    # publica (criptografado) no GitHub privado para os outros PCs
    try:
        from wmc_vendas import nuvem
        kb = nuvem.publicar_dados() // 1024
        _log(f'publicado para os outros PCs ({kb} KB)')
    except Exception as e:
        _log(f'FALHOU ao publicar para os outros PCs: {e}')
        return 2
    _log('ok')
    return 0


if __name__ == '__main__':
    sys.exit(main())
