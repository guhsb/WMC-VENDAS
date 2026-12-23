# -*- coding: utf-8 -*-
"""Envio de pedidos ao WMC pelo mesmo caminho do app de celular (exportar.php).

Descoberto em 10/12/2026 capturando o envio real do celular (testes/captura/pedido_celular.json):
- pedido novo vai com "nropedido": 0 no cabeçalho E nos itens -> o servidor gera o número
  e liga os itens (com outro valor os itens falham com "PED_PRODS.NROPEDIDO null");
- o servidor identifica o pedido por CHAVEANDROID = codvendedor-id, então o "id" local
  precisa ser único por vendedor: o PC usa uma faixa própria (a partir de 500000) e
  confere no servidor (nropedido.php) antes de usar;
- o "aparelho" é o SERIAL já cadastrado no vendedor (VENDEDORES.SERIAL) — o PC não cadastra serial;
- KM não é exigida pelo servidor (é trava só do app de celular).
"""
import json
import os
import urllib.parse
from datetime import datetime, timedelta

import requests

URL = 'http://mobileopt.wmcsistemas.com.br:8081/cable_box/'
UA = 'Dalvik/2.1.0 (Linux; U; Android 13; WMC Vendas PC)'
ID_INICIAL = 500000
PASTA_APP = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'WMC Vendas')
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from .locais import ENVIADOS as PASTA_LOG  # noqa: E402


class ErroEnvio(Exception):
    pass


def _java(v):
    """org.json do Android: 1.0 vira 1."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def json_android(linhas):
    linhas = [{k: _java(v) for k, v in d.items()} for d in linhas]
    return json.dumps(linhas, ensure_ascii=False, separators=(',', ':')).replace('/', '\\/')


def serial_valido(s):
    s = (s or '').replace('-', '').strip()
    return len(s) >= 16


class Enviador:
    def __init__(self, catalogo, url=URL, timeout=90, lancado_por='', na_obs=True):
        self.cat = catalogo
        # quem está usando o programa (login) -> PEDIDOS.REQUISITANTE (80 letras); o vendedor não muda
        self.lancado_por = ' '.join(str(lancado_por or '').upper().split())[:80]
        # o WMC não mostra o requisitante na tela -> vai também no fim da observação
        self.na_obs = na_obs
        self.url = url
        self.timeout = timeout
        self.s = requests.Session()
        self.h = {'User-Agent': UA, 'Accept-Encoding': 'gzip', 'Cache-Control': 'no-cache'}
        self._autorizados = {}

    # ------------------------------------------------------------ servidor
    def _post(self, pagina, corpo=b'', tipo=None):
        h = dict(self.h)
        if tipo:
            h['Content-Type'] = tipo
        r = self.s.post(self.url + pagina, data=corpo, headers=h, timeout=self.timeout)
        r.raise_for_status()
        return r.content.decode('iso-8859-1')

    def serial_do(self, codvendedor):
        v = self.cat.vendedor(codvendedor) or {}
        s = (v.get('SERIAL') or '').strip()
        if not serial_valido(s):
            raise ErroEnvio(f'Vendedor {codvendedor} não tem aparelho (serial) cadastrado no WMC.')
        return s

    def autorizar(self, codvendedor):
        """Igual ao app: imei2.php com o serial do vendedor. Guarda o resultado por sessão."""
        if codvendedor in self._autorizados:
            return self._autorizados[codvendedor]
        serial = self.serial_do(codvendedor)
        txt = self._post(f'imei2.php?codvendedor={codvendedor}&serial={serial}')
        try:
            d = json.loads(txt)
            d = d[0] if isinstance(d, list) else d
            aut = str(d.get('autorizacao', ''))
        except Exception:
            aut = txt[:80]
        if aut != 'autorizado':
            raise ErroEnvio(f'Vendedor {codvendedor} não autorizado no WMC ({aut}).')
        self._autorizados[codvendedor] = serial
        return serial

    def numero_oficial(self, id_local, codvendedor):
        txt = self._post(f'nropedido.php?idpedido={id_local}&codvendedor={codvendedor}').strip()
        if not txt:
            return None
        try:
            d = json.loads(txt)
            return int(d[0]['NROPEDIDO'])
        except Exception:
            return None

    # ------------------------------------------------------------ id local
    def _arq_ids(self):
        os.makedirs(PASTA_APP, exist_ok=True)
        return os.path.join(PASTA_APP, 'ids_pedidos.json')

    def proximo_id(self, codvendedor):
        """Próximo id livre para o vendedor (faixa do PC), conferido no servidor."""
        arq = self._arq_ids()
        try:
            ids = json.load(open(arq, encoding='utf-8'))
        except Exception:
            ids = {}
        n = int(ids.get(str(codvendedor), ID_INICIAL - 1)) + 1
        if self.numero_oficial(n, codvendedor) is None:
            return n
        # ocupado (outro PC já usou): salta 1, 2, 4, 8... até achar livre e volta ao 1º livre
        ocupado, passo = n, 1
        while True:
            cand = ocupado + passo
            if self.numero_oficial(cand, codvendedor) is None:
                livre = cand
                break
            ocupado, passo = cand, passo * 2
            if passo > 2 ** 20:
                raise ErroEnvio('Não achei número livre para o pedido.')
        while livre - ocupado > 1:
            meio = (ocupado + livre) // 2
            if self.numero_oficial(meio, codvendedor) is None:
                livre = meio
            else:
                ocupado = meio
        return livre

    def _gravar_id(self, codvendedor, n):
        arq = self._arq_ids()
        try:
            ids = json.load(open(arq, encoding='utf-8'))
        except Exception:
            ids = {}
        ids[str(codvendedor)] = max(int(ids.get(str(codvendedor), 0)), n)
        json.dump(ids, open(arq, 'w', encoding='utf-8'))

    # ------------------------------------------------------------ pacote
    def _obs(self, obs, agrupar=''):
        quem = f'Lançado por: {self.lancado_por}' if self.lancado_por and self.na_obs else ''
        return ' | '.join(x for x in (str(obs or '').strip(), agrupar or '', quem) if x)

    def montar_pacote(self, p, id_local, agora=None):
        """Pedido montado (montar.py) -> lista JSON igual à do celular."""
        agora = agora or datetime.now()
        hoje = agora.strftime('%Y-%m-%d')
        vend = int(p['vendedor'])
        cli = self.cat.cliente(p['cliente']) or {}
        itens = p['itens']
        valprods = round(sum(i['qtde'] * i['preco'] for i in itens), 2)
        pct = float(p.get('desconto') or 0)
        valdesc = round(valprods * pct / 100, 2)
        frete = p.get('frete')
        # ICMS-ST / FCP-ST igual ao celular (pedido 124145/124415): item leva o seu ST e FCP;
        # cabeçalho leva a soma do ST, FCP zerado, e o valtotal = produtos - desconto + ST + FCP
        st_tot = round(sum(float(i.get('st') or 0) for i in itens), 2)
        fcp_tot = round(sum(float(i.get('fcp') or 0) for i in itens), 2)
        cab = {
            'tabela': 'pedidos', 'id': id_local, 'nropedido': 0,
            'data': hoje, 'idcliente': int(cli.get('ID') or p['cliente']), 'codcliente': int(p['cliente']),
            'totqtde': sum(i['qtde'] for i in itens), 'situacao': 7,
            'dataentrega': p.get('entrega') or hoje,
            'codcpagto': int(p['cpagto']) if p.get('cpagto') not in (None, '') else 0,
            'valprods': valprods, 'percdesconto': pct, 'valdesconto': valdesc,
            'valtotal': round(valprods - valdesc + st_tot + fcp_tot, 2), 'tipo': p.get('tipo') or 'V',
            'obs': self._obs(p.get('obs'), p.get('agrupar_txt')), 'valipi': 0, 'status': 'E',
            'datahora': agora.strftime('%Y-%m-%d %H:%M'), 'horaped': agora.strftime('%H:%M'),
            'codvendedor': vend,
            'codportador': int(p['portador']) if p.get('portador') not in (None, '') else 2,  # padrão BOLETO
            'rendimento': 1 if p.get('rendimento', 1) else 0,
            'chavefsda': '', 'freteporconta': 0 if frete in (None, '', -1) else int(frete),  # padrão 0 = Emitente
            'valflexpedido': 0, 'visitarota': 'F', 'valicmssubst': st_tot, 'nrodocumento': 0, 'nroserie': 0,
            'oc': p.get('oc') or '', 'comprador': '', 'requisitante': self.lancado_por,
            'codempresa': int(p['empresa']) if p.get('empresa') else 0,
            'sittroca': 'A', 'percdevol': 0, 'valtroca': 0, 'tipodoc': '', 'dados_nfce': 'T',
            'lancou_imp_ped': 'F', 'valservico': 0, 'valorfrete': 0, 'padrao_pedido': 'P',
            'emite_nota_devol': 'I', 'idvend_km': 0, 'idpedido_ven': 0, 'codatendente': 0,
            'tot_rentab': 0, 'idorc': 0, 'nroorc': 0, 'valdespoutras': 0, 'calculoudespoutras': 'F',
            'valfcpst': 0, 'nropedido_nfref': 0, 'requer_expedicao': 'F', 'qtde_cestos_recolher': 0,
            'descontopermitido': 0, 'descontoaplicado': 0, 'percdescontopermitido': 0,
            'percdescontoaplicado': 0, 'edicao_wmcmobile': 'F', 'cilindros_validados': 'F',
            'percdesc_finan': 0, 'percdesc_log': 0, 'pesobruto': 0,
        }
        linhas = [cab]
        for n, it in enumerate(itens, 1):
            prod = self.cat.produto(it['produto_cod']) or {}
            preco = float(it['preco'])
            linhas.append({
                'tabela': 'ped_prods', 'codvendedor': vend, 'id': id_local, 'nropedido': 0,
                'nroitem': n, 'codproduto': it['produto_cod'],
                'descricao': (prod.get('PRODUTO') or it.get('descricao') or '')[:120],
                'qtde': float(it['qtde']), 'preco': preco,
                'precominimo': float(prod.get('PRECOMINIMO') or 0),
                'valtotal': round(it['qtde'] * preco, 2), 'preco_s_desc': preco, 'valdesconto': 0,
                'precodigitado': preco, 'percdigitado': 0, 'valflex': 0, 'valicmssubst': round(float(it.get('st') or 0), 2),
                'nropromocao': 0, 'codlista': int(it.get('codlista') or 0), 'nrodesc_': 0,
                'valacumulaflexbonif': 0, 'nrocombo': 0, 'obs': '', 'valorfrete': 0,
                'precomaximo': float(prod.get('PRECOMAXIMO') or 0), 'codbonif': 0, 'codbonif_ind': 0,
                'un': prod.get('UN') or 'UN', 'qtde_bonif': 0, 'undig': '', 'bonifdescvenda': 'T',
                'valdescbonif': 0, 'valacumulaflexvenda': 0, 'nroverba': 0, 'qtdecombos': 1,
                'naogeraverba': 'F', 'rentabilidade': 0, 'preco_baseflex': preco, 'qtdeaux': 0,
                'valdespoutras': 0, 'consig_cli': int(p['cliente']), 'consig_tipo': 'V', 'valfcpst': round(float(it.get('fcp') or 0), 2),
                'nrocomboprod': 0, 'bonific': 'F', 'valipi': 0, 'percipi': 0, 'coddesconto': 0,
                'descontarflex': 'T', 'aplicarflex': 'T', 'sucata': 0, 'valor_sucata': 0,
                'descontopermitido': 0, 'descontoaplicado': 0, 'nrofaixa': 0,
                'percdescontopermitido': 0, 'percdescontoaplicado': 0, 'nroitemped_nfe': 0,
                'perc_desc_sup': 0, 'perc_desc_ger': 0,
            })
        # linha final que o app manda (baixa de estoque)
        linhas.append({'tabela': 'pedidos', 'nropedido': 0, 'id': id_local, 'codvendedor': vend, 'estoque': 2})
        return linhas

    # ------------------------------------------------------------ envio
    def enviar(self, p):
        """Envia um pedido montado. Devolve {'id', 'nropedido', 'vendedor'}; levanta ErroEnvio."""
        if os.environ.get('WMC_TELA_TESTE') == '1':
            raise ErroEnvio('Versão de teste: nada é enviado ao WMC.')
        if p.get('erros'):
            raise ErroEnvio('Pedido com erro na conferência: ' + '; '.join(p['erros']))
        if not p.get('itens'):
            raise ErroEnvio('Pedido sem itens.')
        vend = int(p['vendedor'])
        serial = self.autorizar(vend)
        # tentativa anterior sem resposta (queda de rede)? confere se entrou antes de mandar de novo
        ja = self._ja_entrou(p, vend)
        if ja:
            return ja
        id_local = self.proximo_id(vend)
        linhas = self.montar_pacote(p, id_local)
        corpo = 'HTTP_JSON=' + urllib.parse.quote_plus(json_android(linhas), encoding='iso-8859-1')
        self._pendente(p, vend, id_local)        # anota ANTES: se a resposta se perder, sabemos qual conferir
        try:
            resp = self._post(f'exportar.php?imei=&serial={serial}', corpo.encode('ascii'),
                              'application/x-www-form-urlencoded')
        except Exception as e:
            self._log(vend, id_local, linhas, f'SEM RESPOSTA: {e}')
            try:
                nro = self.numero_oficial(id_local, vend)
            except Exception:
                nro = None
            if nro:
                self._gravar_id(vend, id_local); self._pendente(p, vend, None)
                return {'id': id_local, 'nropedido': nro, 'vendedor': vend}
            raise ErroEnvio('Sem resposta do WMC (internet/servidor). O pedido PODE ter entrado: clique em '
                            '"Reenviar" — o programa confere antes e não manda duas vezes.')
        self._log(vend, id_local, linhas, resp)
        if 'importado com sucesso' not in resp:
            self._pendente(p, vend, None)
            raise ErroEnvio('O WMC recusou: ' + resp.strip()[:300])
        self._gravar_id(vend, id_local)
        self._pendente(p, vend, None)
        nro = self.numero_oficial(id_local, vend)
        return {'id': id_local, 'nropedido': nro, 'vendedor': vend}

    # ------------------------------------------------------------ envios sem resposta
    # pendentes.json: {assinatura do pedido: {'vend', 'id', 'quando'}} — vale 2 dias.
    @staticmethod
    def _assinatura(p, vend):
        itens = sorted((str(i['produto_cod']), round(float(i['qtde']), 3), round(float(i['preco']), 2))
                       for i in p.get('itens', []))
        return f"{vend}|{p.get('cliente')}|{p.get('empresa')}|{itens}"

    def _arq_pend(self):
        os.makedirs(PASTA_APP, exist_ok=True)
        return os.path.join(PASTA_APP, 'pendentes.json')

    def _pendentes(self):
        try:
            d = json.load(open(self._arq_pend(), encoding='utf-8'))
        except Exception:
            return {}
        limite = (datetime.now() - timedelta(days=2)).isoformat()
        return {k: v for k, v in d.items() if v.get('quando', '') >= limite}

    def _pendente(self, p, vend, id_local):
        d = self._pendentes(); k = self._assinatura(p, vend)
        if id_local is None:
            d.pop(k, None)
        else:
            d[k] = {'vend': vend, 'id': id_local, 'quando': datetime.now().isoformat()}
        json.dump(d, open(self._arq_pend(), 'w', encoding='utf-8'))

    def _ja_entrou(self, p, vend):
        reg = self._pendentes().get(self._assinatura(p, vend))
        if not reg:
            return None
        nro = self.numero_oficial(reg['id'], vend)   # erro de rede aqui -> sobe (não arrisca duplicar)
        self._pendente(p, vend, None)
        if nro:
            self._gravar_id(vend, reg['id'])
            return {'id': reg['id'], 'nropedido': nro, 'vendedor': vend, 'ja_tinha_entrado': True}
        return None

    def _log(self, vend, id_local, linhas, resp):
        try:
            os.makedirs(PASTA_LOG, exist_ok=True)
            nome = f"{datetime.now():%Y%m%d_%H%M%S}_{vend}-{id_local}.json"
            json.dump({'pacote': linhas, 'resposta': resp}, open(os.path.join(PASTA_LOG, nome), 'w', encoding='utf-8'),
                      ensure_ascii=False, indent=1)
        except Exception:
            pass
