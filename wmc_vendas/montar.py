# -*- coding: utf-8 -*-
"""Junta tudo: pedido bruto da planilha -> pedidos prontos, com a empresa certa.

Para cada item resolve o produto (NCM, preço, estoque) e a empresa de lançamento
(coluna Empresa se preenchida; senão a tabela de regras pela UF do cliente).
Quando o mesmo pedido tem itens de empresas diferentes, divide em um pedido por empresa.
Valida cliente, produto, estoque e preço mínimo e acumula avisos/erros — nada é enviado aqui.
"""
from .catalogo import Catalogo
from .colunas import EMPRESAS
from .regras import Regras


class Montador:
    def __init__(self, catalogo=None, regras=None):
        self.cat = catalogo or Catalogo()
        self.regras = regras or Regras()

    def montar(self, pedidos_brutos):
        """Devolve lista de pedidos prontos (um por empresa)."""
        prontos = []
        for pb in pedidos_brutos:
            prontos.extend(self._montar_um(pb))
        return prontos

    def _montar_um(self, pb):
        erros, avisos = [], []
        cod_cli = _int(pb.get('cliente'))
        cliente = self.cat.cliente(cod_cli) if cod_cli is not None else None
        uf = (cliente or {}).get('UF') or ''
        if cliente is None:
            erros.append(f"Cliente {pb.get('cliente')} não encontrado.")
        else:
            if str(cliente.get('STATUS_FINAN') or '').upper() == 'B':
                avisos.append('Cliente com financeiro bloqueado.')
            if str(cliente.get('SITUACAO') or 'A').upper() == 'I':
                erros.append('Cliente inativo.')

        vendedor = _int(pb.get('vendedor'))
        if vendedor is None:
            erros.append('Falta o vendedor.')

        # resolve itens e agrupa por empresa
        por_empresa = {}
        for it in pb.get('itens', []):
            r = self._resolver_item(it, uf, pb.get('empresa'))
            if r['erro']:
                erros.append(r['erro'])
                continue
            por_empresa.setdefault(r['empresa'], []).append(r)

        if not por_empresa and not erros:
            erros.append('Pedido sem itens válidos.')

        saida = []
        multi = len(por_empresa) > 1
        for emp, itens in sorted(por_empresa.items()):
            # cada empresa usa o código do mesmo vendedor NAQUELA empresa (ex. 258->259 na SC)
            vend_emp = vendedor
            avisos_emp = list(avisos)
            if vendedor is not None:
                v2 = self.cat.vendedor_na_empresa(vendedor, emp)
                if v2:
                    vend_emp = v2
                else:
                    nome_emp = EMPRESAS.get(emp, f'empresa {emp}')
                    avisos_emp.append(f'Vendedor sem cadastro em {nome_emp} — ajuste na tabela de vendedores.')
            saida.append({
                'origem': pb.get('origem'), 'vendedor': vend_emp,
                'cliente': cod_cli, 'cliente_nome': (cliente or {}).get('NOME', '?'),
                'uf': uf, 'empresa': emp, 'empresa_nome': EMPRESAS.get(emp, f'empresa {emp}'),
                'cpagto': _int(pb.get('cpagto')) or (cliente or {}).get('CODCPAGTO'),
                'portador': _int(pb.get('portador')) or (cliente or {}).get('CODPORTADOR'),
                'tipo': (pb.get('tipo') or 'V'), 'oc': pb.get('oc') or '', 'obs': pb.get('obs') or '',
                'frete': pb.get('frete'), 'entrega': pb.get('entrega'),
                'desconto': pb.get('desconto') or 0, 'rendimento': pb.get('rendimento', 1),
                'itens': itens, 'avisos': avisos_emp,
                'erros': list(erros),
                'dividido': multi,
                'total': round(sum(i['qtde'] * i['preco'] for i in itens), 2),
            })
        if erros and not saida:  # pedido sem nenhum item válido: ainda reporta o erro
            saida.append({'origem': pb.get('origem'), 'vendedor': vendedor, 'cliente': cod_cli,
                          'cliente_nome': (cliente or {}).get('NOME', '?'), 'uf': uf,
                          'empresa': None, 'empresa_nome': '-', 'itens': [], 'avisos': avisos,
                          'erros': erros, 'dividido': False, 'total': 0})
        return saida

    def _resolver_item(self, it, uf, empresa_forcada):
        cod = str(it.get('produto') or '').strip()
        prod = self.cat.produto(cod)
        base = {'produto_cod': cod, 'erro': '', 'aviso': ''}
        if not cod:
            return {**base, 'erro': 'Item sem código de produto.'}
        if prod is None:
            return {**base, 'erro': f'Produto {cod} não encontrado.'}
        qtde = it.get('qtde')
        if not qtde or qtde <= 0:
            return {**base, 'erro': f'Produto {cod}: quantidade inválida.'}

        preco = it.get('preco')
        pmin = _f(prod.get('PRECOMINIMO'))
        if preco in (None, '', 0):
            preco = _f(prod.get('PRECOVENDA')) or pmin or 0
        aviso = ''
        if pmin and preco < pmin:
            aviso = f'preço {preco:.2f} abaixo do mínimo {pmin:.2f}'
        estoque = _f(prod.get('ESTOQUEATUAL'))
        if estoque is not None and qtde > estoque:
            aviso = (aviso + ' · ' if aviso else '') + f'estoque {estoque:.0f} menor que a quantidade {qtde:.0f}'

        # empresa: forçada na planilha, ou pela regra
        if empresa_forcada not in (None, ''):
            emp = _int(empresa_forcada)
            categoria = '(informada na planilha)'
        else:
            dec = self.regras.empresa(uf, ncm=prod.get('COD_NCM'),
                                      codgrupo=prod.get('CODGRUPO'), codfamilia=prod.get('CODFAMILIA'))
            emp = dec['empresa']
            categoria = dec['categoria']
            if dec['aviso']:
                aviso = (aviso + ' · ' if aviso else '') + dec['aviso']
        return {**base, 'descricao': prod.get('PRODUTO'), 'ncm': prod.get('COD_NCM'),
                'qtde': float(qtde), 'preco': float(preco), 'empresa': emp,
                'categoria': categoria, 'aviso': aviso}


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
