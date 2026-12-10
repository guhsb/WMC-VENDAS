# -*- coding: utf-8 -*-
"""Definição única das colunas das planilhas de lançamento.

O gerador do modelo (modelo/gerar_modelo.py) e o leitor (planilha.py) usam
estas mesmas definições, para o modelo e a importação nunca saírem de sincronia.
"""

# Empresas (tabela EMPRESAS do WMC). 5 inativa; 7 (CE) inativa mas ainda tem vendedor.
EMPRESAS = {
    1: 'CABLE BOX',
    2: 'FREEDOM TECH LTDA (matriz PR)',
    4: 'CB FREEDOM',
    6: 'FREEDOM TECH RS',
    7: 'FREEDOM TECH CE',
    8: 'FREEDOM TECH SC',
    9: 'FREEDOM TECH SP',
    10: 'FREEDOM TECH RJ',
}

# Empresa matriz da Freedom e empresas que entram na decisão/validação automática.
# CB Freedom (4) e Cable Box (1) ficam de fora: só manuais, raramente erram.
MATRIZ = 2
EMPRESAS_AUTO = {2, 6, 7, 8, 9, 10}

# Tipos de pedido (coluna TIPO). O padrão, quando em branco, é V (Venda).
TIPOS = {
    'V': 'Venda',
    'B': 'Bonificação',
    'P': 'Brinde',
    'C': 'Comodato',
    'A': 'Amostra grátis',
    '5': 'Remessa consignação',
    'M': 'Carga',
    'Q': 'Depósito',
    'D': 'Devolução de compra',
    'T': 'Troca',
}

# Tipo do frete (campo freteporconta da NF-e/pedido).
FRETE = {
    0: '0 - Emitente (CIF)',
    1: '1 - Destinatário (FOB)',
    2: '2 - Terceiros',
    9: '9 - Sem frete',
}

# Uma coluna: (chave interna, título na planilha, obrigatória?, dica)
# chave = nome usado no código; título = cabeçalho que aparece no Excel.

# Aba "Pedidos" — uma linha por ITEM; itens com o mesmo nº de Pedido viram 1 pedido.
COLS_PEDIDOS = [
    ('pedido',    'Pedido',      True,  'Agrupa itens do mesmo pedido. Use 1, 2, 3... Itens com o mesmo número viram um pedido só.'),
    ('empresa',   'Empresa',     True,  'Código da empresa de lançamento (veja a aba Códigos).'),
    ('vendedor',  'Vendedor',    True,  'Código do vendedor (o pedido sai no nome dele).'),
    ('cliente',   'Cliente',     True,  'Código do cliente.'),
    ('produto',   'Produto',     True,  'Código do produto.'),
    ('qtde',      'Qtde',        True,  'Quantidade.'),
    ('preco',     'Preço',       False, 'Deixe em branco para usar o preço da tabela do cliente.'),
    ('cpagto',    'Cond. Pagto', False, 'Código da condição de pagamento. Em branco = a do cliente.'),
    ('portador',  'Portador',    False, 'Código do portador. Em branco = o do cliente.'),
    ('tipo',      'Tipo',        False, 'Tipo do pedido. Em branco = V (Venda).'),
    ('entrega',   'Entrega',     False, 'Data de entrega (dd/mm/aaaa). Em branco = hoje.'),
    ('oc',        'OC',          False, 'Número da ordem de compra / pedido do cliente.'),
    ('obs',       'Observação',  False, 'Observação do pedido.'),
]

# Aba "Varios - itens" — itens que vão em TODOS os pedidos gerados.
COLS_VC_ITENS = [
    ('produto', 'Produto', True,  'Código do produto.'),
    ('qtde',    'Qtde',    True,  'Quantidade.'),
    ('preco',   'Preço',   False, 'Em branco = preço da tabela do cliente.'),
]

# Aba "Varios - clientes" — um pedido (com os itens acima) por linha.
COLS_VC_CLIENTES = [
    ('empresa',  'Empresa',     True,  'Código da empresa de lançamento.'),
    ('vendedor', 'Vendedor',    True,  'Código do vendedor.'),
    ('cliente',  'Cliente',     True,  'Código do cliente.'),
    ('cpagto',   'Cond. Pagto', False, 'Em branco = a do cliente.'),
    ('portador', 'Portador',    False, 'Em branco = o do cliente.'),
    ('tipo',     'Tipo',        False, 'Em branco = V (Venda).'),
    ('entrega',  'Entrega',     False, 'dd/mm/aaaa. Em branco = hoje.'),
    ('oc',       'OC',          False, 'Ordem de compra.'),
    ('obs',      'Observação',  False, 'Observação do pedido.'),
]
