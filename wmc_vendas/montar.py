# -*- coding: utf-8 -*-
"""Junta tudo: pedido bruto da planilha -> pedidos prontos, com a empresa certa.

Para cada item resolve o produto (NCM, preço, estoque) e a empresa de lançamento
(coluna Empresa se preenchida; senão a tabela de regras pela UF do cliente).
Quando o mesmo pedido tem itens de empresas diferentes, divide em um pedido por empresa.
Valida cliente, produto, estoque e preço mínimo e acumula avisos/erros — nada é enviado aqui.
"""
from .catalogo import Catalogo, exige_oc
from .colunas import EMPRESAS
from .regras import Regras


class Montador:
    def __init__(self, catalogo=None, regras=None):
        self.cat = catalogo or Catalogo()
        self.regras = regras or Regras()
        self.regras.fiscal = self.cat.fiscal   # empresa pelo CST do ERP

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

        if cliente is not None and exige_oc(cliente) and not str(pb.get('oc') or '').strip():
            erros.append('Este cliente exige o número da OC (ordem de compra) — preencha o campo OC.')

        if cliente is not None and not (_int(pb.get('cpagto')) or cliente.get('CODCPAGTO')):
            erros.append('Cliente sem condição de pagamento no cadastro — escolha a condição.')

        vendedor = _int(pb.get('vendedor'))
        if vendedor is None:
            erros.append('Falta o vendedor.')

        # vendedor de distribuição da Cable Box / CB Freedom (211, 213, 214, 216): pedido todo por essa empresa
        emp_forcada = pb.get('empresa')
        fixa = self.cat.empresa_fixa_do_vendedor(vendedor)
        if fixa and emp_forcada in (None, ''):
            emp_forcada = fixa

        # resolve itens e agrupa por empresa
        por_empresa = {}
        for it in pb.get('itens', []):
            r = self._resolver_item(it, uf, emp_forcada, cliente, vendedor)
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
                v2 = self.cat.vendedor_na_empresa(vendedor, emp, uf)
                if v2:
                    vend_emp = v2
                else:
                    nome_emp = EMPRESAS.get(emp, f'empresa {emp}')
                    avisos_emp.append(f'Vendedor sem cadastro em {nome_emp} — inclua na tabela "Vendedores por Empresa".')
            # regras de bloqueio do ERP (BLOQPRODS): com o vendedor FINAL desta empresa -> não envia
            erros_emp = list(erros)
            for i in itens:
                b = self.cat.bloqueio(i['produto_cod'], cod_cli, vend_emp, pb.get('tipo') or 'V')
                if b:
                    i['bloqueio'] = b
                    erros_emp.append(f"Produto {i['produto_cod']} bloqueado pela regra {b[0]} ({b[1]}) "
                                     f"— o WMC recusa; tire o item do pedido.")
            # ICMS-ST / FCP-ST estimados (mesmas regras do ERP), sobre o valor com o desconto do pedido
            pct = float(pb.get('desconto') or 0)
            contrib = str((cliente or {}).get('CONTRIBUINTE') or 'T').upper() != 'F'
            for i in itens:
                prod = self.cat.produto(i['produto_cod']) or {}
                x = self.cat.fiscal.calcular(i['produto_cod'], prod.get('CODCLASSFISCAL'), emp, uf,
                                             i['qtde'] * i['preco'] * (1 - pct / 100), contrib)
                i['st'], i['fcp'], i['mva'], i['aliq_st'], i['fcp_perc'] = \
                    x['st'], x['fcp'], x['mva'], x['aliq_st'], x['fcp_perc']
            sem_regra = self.cat.fiscal.ok and any(not self.cat.fiscal.regra(
                i['produto_cod'], (self.cat.produto(i['produto_cod']) or {}).get('CODCLASSFISCAL'), emp, uf, contrib)
                for i in itens)
            if sem_regra:
                avisos_emp.append(f'Algum produto sem regra de ICMS para {uf} em {EMPRESAS.get(emp, emp)} '
                                  '— o ERP pode recusar a nota; confira a classificação fiscal.')
            total = round(sum(i['qtde'] * i['preco'] for i in itens), 2)
            liquido = round(total * (1 - pct / 100), 2)
            st_tot = round(sum(i['st'] for i in itens), 2)
            fcp_tot = round(sum(i['fcp'] for i in itens), 2)
            saida.append({
                'st': st_tot, 'fcp': fcp_tot, 'liquido': liquido,
                'total_nota': round(liquido + st_tot + fcp_tot, 2),
                'origem': pb.get('origem'), 'vendedor': vend_emp,
                'cliente': cod_cli, 'cliente_nome': (cliente or {}).get('NOME', '?'),
                'cliente_cnpj': str((cliente or {}).get('CNPJ') or '').strip(),
                'uf': uf, 'empresa': emp, 'empresa_nome': EMPRESAS.get(emp, f'empresa {emp}'),
                'cpagto': _int(pb.get('cpagto')) or (cliente or {}).get('CODCPAGTO'),
                'portador': _int(pb.get('portador')) or 2,   # padrão BOLETO (não vem do cadastro)
                'tipo': (pb.get('tipo') or 'V'), 'oc': pb.get('oc') or '', 'obs': pb.get('obs') or '',
                'frete': pb.get('frete'), 'entrega': pb.get('entrega'),
                'desconto': pb.get('desconto') or 0, 'rendimento': pb.get('rendimento', 1),
                'itens': itens, 'avisos': avisos_emp,
                'erros': erros_emp,
                'dividido': multi,
                'total': total,
            })
        if erros and not saida:  # pedido sem nenhum item válido: ainda reporta o erro
            saida.append({'origem': pb.get('origem'), 'vendedor': vendedor, 'cliente': cod_cli,
                          'cliente_nome': (cliente or {}).get('NOME', '?'), 'uf': uf,
                          'empresa': None, 'empresa_nome': '-', 'itens': [], 'avisos': avisos,
                          'erros': erros, 'dividido': False, 'total': 0})
        return saida

    def _referencia(self, cod, prod, cliente, vendedor):
        """Preço de referência do item, na mesma ordem da tela: promoção > lista do cliente > sistema.
        Devolve (preço sugerido, piso para aviso, texto do piso). Piso None = não avisa (promoção)."""
        promo = self.cat.promocao_do_item(cod, cliente, vendedor) if cliente else None
        if promo:
            return promo[1], None, ''
        if cliente:
            lista = self.cat.lista_do_cliente(cliente.get('CODCLIENTE'))
            pl = self.cat.preco_na_lista(cod, lista)
            if pl is not None:
                return pl, pl, f'da lista {self.cat.nome_lista(lista)}'
        pmin = _f(prod.get('PRECOMINIMO'))
        return _f(prod.get('PRECOVENDA')) or pmin or 0, pmin, 'mínimo'

    def _resolver_item(self, it, uf, empresa_forcada, cliente=None, vendedor=None):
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
        sugerido, piso, txt_piso = self._referencia(cod, prod, cliente, vendedor)
        if preco in (None, '', 0):
            preco = sugerido
        aviso = ''
        if piso and float(preco) < float(piso) - 0.005:
            aviso = f'preço {float(preco):.2f} abaixo do {txt_piso} ({float(piso):.2f})'
        estoque = _f(prod.get('ESTOQUEATUAL'))
        if estoque is not None and qtde > estoque:
            aviso = (aviso + ' · ' if aviso else '') + f'estoque {estoque:.0f} menor que a quantidade {qtde:.0f}'

        # empresa: forçada na planilha, ou pela regra
        if empresa_forcada not in (None, ''):
            emp = _int(empresa_forcada)
            categoria = '(informada na planilha)'
        else:
            contrib = str((cliente or {}).get('CONTRIBUINTE') or 'T').upper() != 'F'
            dec = self.regras.empresa(uf, ncm=prod.get('COD_NCM'), codgrupo=prod.get('CODGRUPO'),
                                      codfamilia=prod.get('CODFAMILIA'), codclasse=prod.get('CODCLASSFISCAL'),
                                      contribuinte=contrib)
            if dec['empresa'] is None:
                return {**base, 'erro': f"Produto {cod}: {dec.get('motivo')}"}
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
