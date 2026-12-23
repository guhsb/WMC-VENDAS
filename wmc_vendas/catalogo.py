# -*- coding: utf-8 -*-
"""Catálogo de produtos e clientes para o lançador.

Hoje lê da réplica (só leitura) e guarda um cache em dados/*.json, para o teste
rodar rápido sem depender do banco. No programa final, o catálogo virá da
sincronização por vendedor (importar2 do WMC); a interface de consulta é a mesma.
"""
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from .locais import DADOS, REGRAS  # noqa: E402  (pastas: projeto ou %APPDATA% no .exe)

# sufixos de nome que indicam a empresa (para agrupar "a mesma pessoa")
_SUFIXO = re.compile(
    r'\b(FILIAL|FREEDOM|CABLE\s*BOX|CB\s*FREEDOM|MATRIZ|CELULARES?|TECH|LTDA|DISTRIBUICAO|'
    r'SP|RS|SC|RJ|CE|PR|MT|MG|BA|PE)\b', re.I)
# códigos de venda especial que ficam SEPARADOS da pessoa (ex. LUCAS DISTRIBUICAO FREEDOM, LUCAS ATACADO)
_A_PARTE = re.compile(r'\b(DISTRIBUI\w*|ATACADO)\b', re.I)


# redes em que TODO cliente exige OC, mesmo sem a marca no cadastro (11 = REDE TRAPEZIO)
REDES_EXIGEM_OC = {11}


def exige_oc(cli):
    """True se o cliente precisa do número da OC: marca 'exige OC' no cadastro ou rede da lista."""
    if not cli:
        return False
    if str(cli.get('EXIGIR_OC') or '').upper() == 'T':
        return True
    try:
        return int(cli.get('CODREDE')) in REDES_EXIGEM_OC
    except (TypeError, ValueError):
        return False


def nome_base(nome):
    """Nome da pessoa sem o sufixo da empresa (ex. 'MATEUS FILIAL SC' -> 'MATEUS')."""
    return re.sub(r'\s+', ' ', _SUFIXO.sub('', nome or '')).strip().upper()


def _consultar(sql):
    """Conexão só-leitura com charset NONE: evita erro de transliteração em cadastros
    com caractere fora do padrão; bytes de texto viram str (cp1252, tolerante)."""
    import firebirdsql
    if os.environ.get('FB_PASSWORD'):      # robô do GitHub (segredos) ou outro servidor
        env = os.environ
    else:                                  # PC da usuária: credenciais fora do OneDrive
        sys.path.insert(0, os.path.join(os.path.dirname(BASE), 'auditoria-fiscal'))
        from config import carregar_env
        env = carregar_env()
    import time
    for tentativa in range(1, 4):          # conexão longa pelo túnel pode cair: tenta de novo
        try:
            con = firebirdsql.connect(
                host=env['FB_HOST'], port=int(env['FB_PORT']), database=env['FB_DATABASE'],
                user=env['FB_USER'], password=env['FB_PASSWORD'], charset='ISO8859_1',
                isolation_level=firebirdsql.ISOLATION_LEVEL_READ_COMMITED_RO)
            try:
                cur = con.cursor()
                cur.execute(sql)
                cols = [d[0].strip() for d in cur.description]
                linhas = []
                while True:
                    bloco = cur.fetchmany(2000)
                    if not bloco:
                        break
                    linhas.extend(bloco)
            finally:
                try:
                    con.close()
                except Exception:
                    pass
            break
        except (firebirdsql.OperationalError, OSError) as e:
            if tentativa == 3:
                raise
            print(f'banco: conexão caiu ({e}); tentando de novo ({tentativa + 1}/3)')
            time.sleep(10 * tentativa)
    out = []
    for row in linhas:
        d = {}
        for k, v in zip(cols, row):
            if isinstance(v, (bytes, bytearray)):
                v = v.decode('cp1252', errors='replace')
            if isinstance(v, str):
                # veio como latin-1; o conteúdo real é cp1252 -> reinterpreta
                v = v.encode('latin-1', errors='replace').decode('cp1252', errors='replace').strip()
            d[k] = v
        out.append(d)
    return out


def gerar_cache():
    """Baixa produtos e clientes da réplica para dados/*.json."""
    os.makedirs(DADOS, exist_ok=True)
    produtos = _consultar("""
        select p.CODPRODUTO, p.PRODUTO, cf.COD_NCM, p.CODCLASSFISCAL, p.CODGRUPO, p.CODFAMILIA, p.UN,
               p.CODSUBGRUPO, p.CODMARCA,
               p.PRECOVENDA, p.PRECOMINIMO, p.PRECOMAXIMO, p.ESTOQUEATUAL, p.SITUACAO
        from PRODUTOS p left join CLASSFISCAL cf on cf.CODCLASSFISCAL=p.CODCLASSFISCAL
        where p.SITUACAO='A'""")
    for r in produtos:
        r['COD_NCM'] = (r.get('COD_NCM') or '').replace('.', '').strip()
    _salvar('produtos.json', produtos, 'CODPRODUTO')

    clientes = _consultar("""
        select c.CODCLIENTE, c.NOME, c.SITUACAO, c.STATUS_FINAN, c.CODCPAGTO, c.CODPORTADOR,
               c.CODVENDEDOR, c.CODEMPRESA, c.BLOQUEIOSEFAZ, c.EXIGIR_OC, c.CODREDE, c.CODSEGMENTO, c.CONTRIBUINTE,
               ci.UF, c.ID, c.CNPJ, c.FANTASIA, rd.DESCRICAO as REDE, c.CODCIDADE,
               c.ENDERECO, c.NUMERO, c.CEP, ci.CIDADE, c.FONE1
        from CLIENTES c left join CIDADES ci on ci.CODCIDADE=c.CODCIDADE
        left join REDES rd on rd.CODREDE=c.CODREDE""")
    _salvar('clientes.json', clientes, 'CODCLIENTE')

    vendedores = _consultar("""
        select CODVENDEDOR, NOME, CODEMPRESA, SITUACAO, SERIAL, CODSUPERVISOR, CODGRUPOVEND
        from VENDEDORES where SITUACAO='A' order by NOME""")
    _salvar('vendedores.json', vendedores, 'CODVENDEDOR')

    # regras de bloqueio de produtos do ERP (a mesma que o WMC mostra: "bloqueado conforme regra de
    # bloqueio de código N"). config = QUAIS produtos; para = PARA QUEM (cada linha: todos os campos
    # preenchidos precisam bater; basta uma linha)
    def _linhas_bloq(sql):
        out = []
        for r in _consultar(sql):
            out.append({k: (v.strip() if isinstance(v, str) else v) for k, v in r.items()
                        if v not in (None, '') and k != 'NRO'})
        return out
    _dump('bloqueios.json', {
        'regras': {str(r['CODBLOQUEIO']): (r.get('DESCRICAO') or '').strip()
                   for r in _consultar('select CODBLOQUEIO, DESCRICAO from BLOQPRODS')},
        'config': _linhas_bloq('select * from BLOQPRODS_CONFIG'),
        'para': _linhas_bloq('select * from BLOQPRODS_PARA'),
    })

    # listas de preço: nome de cada lista
    listas = _consultar("select CODLISTA, DESCRICAO from LISTAPRECOS where SITUACAO='A'")
    mapa_listas = {str(l['CODLISTA']): (l.get('DESCRICAO') or '').strip() for l in listas}
    _dump('listas.json', mapa_listas)

    # preço de cada produto em cada lista -> {codlista: {codproduto: preco}}
    precos = _consultar("""select CODLISTA, CODPRODUTO, PRECO from PROD_LISTAPRECOS
                           where PRECO is not null and CODLISTA is not null""")
    por_lista = {}
    for p in precos:
        por_lista.setdefault(str(p['CODLISTA']), {})[str(p['CODPRODUTO']).strip()] = float(p['PRECO'])
    _dump('precos_lista.json', por_lista)

    # lista de cada cliente: 1º o histórico (o que ele usou de fato); senão a lista da REDE dele
    peds = _consultar("""select CODCLIENTE, CODLISTA, NROPEDIDO from PEDIDOS
                         where CODLISTA is not null and CODCLIENTE is not null""")
    ult = {}
    for r in peds:
        c = str(r['CODCLIENTE']); nro = r['NROPEDIDO'] or 0
        if c not in ult or nro > ult[c][1]:
            ult[c] = (int(r['CODLISTA']), nro)

    def _norm(s):
        return ' '.join((s or '').replace('\xa0', ' ').strip().upper().split())
    listas_por_nome = {_norm(nome): int(cod) for cod, nome in mapa_listas.items()}
    redes = {str(r['CODREDE']): _norm(r.get('DESCRICAO'))
             for r in _consultar("select CODREDE, DESCRICAO from REDES")}
    cli_lista = {}
    for cli in clientes:
        cc = str(cli['CODCLIENTE'])
        if cc in ult:
            cli_lista[cc] = ult[cc][0]
        else:
            rede_nome = redes.get(str(cli.get('CODREDE')))
            if rede_nome and rede_nome in listas_por_nome:
                cli_lista[cc] = listas_por_nome[rede_nome]
    _dump('cliente_lista.json', cli_lista)

    # --- promoções vigentes hoje (preço especial com período e regras de quem tem direito) ---
    proms = _consultar("""select NROPROMOCAO, DESCRICAO, DATAINICIAL, DATAFINAL
                          from PROMOCOES where DATAINICIAL<=current_date and DATAFINAL>=current_date""")
    vig = {str(p['NROPROMOCAO']): (p.get('DESCRICAO') or '').strip() for p in proms}
    pprods = _consultar("""select pp.NROPROMOCAO, pp.CODPRODUTO, pp.VALORPROMOCAO
        from PROMOCOES_PRODS pp join PROMOCOES p on p.NROPROMOCAO=pp.NROPROMOCAO
        where p.DATAINICIAL<=current_date and p.DATAFINAL>=current_date and pp.VALORPROMOCAO is not null""")
    promo_prods = {}
    for r in pprods:
        promo_prods.setdefault(str(r['NROPROMOCAO']), {})[str(r['CODPRODUTO']).strip()] = float(r['VALORPROMOCAO'])
    # elegibilidade: quem tem direito a cada promoção
    cli_rules = _consultar("""select pc.NROPROMOCAO, pc.CODCLIENTE, pc.CODREDE, pc.CODVENDEDOR, pc.CODSEGMENTO, pc.UF
        from PROMOCOES_CLI pc join PROMOCOES p on p.NROPROMOCAO=pc.NROPROMOCAO
        where p.DATAINICIAL<=current_date and p.DATAFINAL>=current_date""")
    vend_rules = _consultar("""select pv.NROPROMOCAO, pv.CODVENDEDOR
        from PROMOCOES_VEND pv join PROMOCOES p on p.NROPROMOCAO=pv.NROPROMOCAO
        where p.DATAINICIAL<=current_date and p.DATAFINAL>=current_date""")
    eleg = {}
    for np in vig:
        eleg[np] = {'clientes': [], 'redes': [], 'vendedores': [], 'segmentos': [], 'ufs': []}
    for r in cli_rules:
        e = eleg.setdefault(str(r['NROPROMOCAO']), {'clientes': [], 'redes': [], 'vendedores': [], 'segmentos': [], 'ufs': []})
        if r.get('CODCLIENTE'): e['clientes'].append(int(r['CODCLIENTE']))
        if r.get('CODREDE'): e['redes'].append(int(r['CODREDE']))
        if r.get('CODVENDEDOR'): e['vendedores'].append(int(r['CODVENDEDOR']))
        if r.get('CODSEGMENTO'): e['segmentos'].append(int(r['CODSEGMENTO']))
        if r.get('UF'): e['ufs'].append(str(r['UF']).strip().upper())
    for r in vend_rules:
        e = eleg.setdefault(str(r['NROPROMOCAO']), {'clientes': [], 'redes': [], 'vendedores': [], 'segmentos': [], 'ufs': []})
        if r.get('CODVENDEDOR'): e['vendedores'].append(int(r['CODVENDEDOR']))
    _dump('promocoes.json', {'nomes': vig, 'prods': promo_prods, 'eleg': eleg})

    # condições de pagamento (para escolher no pedido) — tabela CPAGTO (Z_CPAGTO é só o histórico)
    cpag_rows = _consultar("select CODCPAGTO, DESCRICAO from CPAGTO where DESCRICAO is not null")
    cpagtos = {}
    for r in cpag_rows:
        cpagtos[str(r['CODCPAGTO'])] = (r.get('DESCRICAO') or '').strip()
    _dump('cpagtos.json', cpagtos)

    # portadores (forma de cobrança)
    port_rows = _consultar("select CODPORTADOR, DESCRICAO from PORTADORES")
    portadores = {str(r['CODPORTADOR']): (r.get('DESCRICAO') or '').strip() for r in port_rows}
    _dump('portadores.json', portadores)

    # vendedor de cada pessoa em cada empresa — automático pelo cadastro do ERP (antes era planilha)
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            'gerar_vendedores', os.path.join(BASE, 'regras', 'gerar_vendedores.py'))
        gv = importlib.util.module_from_spec(spec); spec.loader.exec_module(gv)
        _dump('vendedores_empresa.json', [[l[0], l[1], l[4]] for l in gv.linhas()])
    except Exception as e:
        print('vendedores por empresa (automático) falhou:', e)

    # vendedores de cada cliente (CLI_VENDEDORES — é aqui que o ERP/WMC guarda o vendedor do cliente;
    # CLIENTES.CODVENDEDOR quase sempre é vendedor antigo/inativo). Só vendedores ativos.
    try:
        cli_vend = {}
        for r in _consultar("""select cv.CODCLIENTE, cv.CODVENDEDOR from CLI_VENDEDORES cv
                join VENDEDORES v on v.CODVENDEDOR=cv.CODVENDEDOR and v.SITUACAO='A'"""):
            cli_vend.setdefault(str(r['CODCLIENTE']), []).append(int(r['CODVENDEDOR']))
        _dump('cli_vendedores.json', cli_vend)
    except Exception as e:
        print('vendedores por cliente falhou:', e)

    # última visita de cada vendedor em cada cliente (app do celular, VISITAS_ANDROID), 180 dias.
    # Qualquer visita vale (concluída ou não, positiva ou não): o que importa é ter ido ao cliente.
    try:
        vis = {}
        for r in _consultar("""select CODCLIENTE, CODVENDEDOR, max(DATA) D from VISITAS_ANDROID
                where DATA >= current_date-180 and CODCLIENTE is not null and CODVENDEDOR is not null
                group by CODCLIENTE, CODVENDEDOR"""):
            vis.setdefault(str(r['CODCLIENTE']), {})[str(r['CODVENDEDOR'])] = str(r['D'])[:10]
        _dump('visitas.json', vis)
    except Exception as e:
        print('visitas falhou:', e)

    # pedidos de hoje ainda não faturados (inclui os do celular): pergunta "deseja agrupar?"
    try:
        dia = {'pedidos': []}
        for r in _consultar("""select NROPEDIDO, CODCLIENTE, CODVENDEDOR, CODEMPRESA, TIPO, DATAHORA, CHAVEANDROID, DATA
                from PEDIDOS where DATA=current_date and SITUACAO in (1, 2)"""):
            chave = str(r.get('CHAVEANDROID') or '').split('-')
            dia['pedidos'].append({
                'quando': str(r.get('DATAHORA') or r['DATA'])[:19],
                'nro': r['NROPEDIDO'], 'cli': r['CODCLIENTE'], 'vend': r['CODVENDEDOR'], 'emp': r['CODEMPRESA'],
                'tipo': (r.get('TIPO') or 'V').strip(), 'hora': str(r.get('DATAHORA') or '')[11:16],
                'id': int(chave[1]) if len(chave) == 2 and chave[1].isdigit() and chave[0] == str(r['CODVENDEDOR']) else None})
        _dump('pedidos_dia.json', dia)
    except Exception as e:
        print('pedidos do dia falhou:', e)

    # regras fiscais do ERP (ICMS-ST / FCP-ST estimado no pedido)
    from .fiscal import gerar as gerar_fiscal
    _dump('fiscal.json', gerar_fiscal(_consultar))

    print(f'cache: {len(produtos)} produtos, {len(clientes)} clientes, {len(vendedores)} vendedores, '
          f'{len(mapa_listas)} listas, {len(precos)} preços de lista, {len(vig)} promoções vigentes, '
          f'{len(cpagtos)} condições de pagamento em {DADOS}')


def _dump(nome, obj):
    with open(os.path.join(DADOS, nome), 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False)


def _salvar(nome, linhas, chave):
    # converte não-serializáveis (datas) para texto
    def limpa(v):
        return v if isinstance(v, (str, int, float, type(None))) else str(v)
    mapa = {str(l[chave]).strip(): {k: limpa(v) for k, v in l.items()} for l in linhas}
    with open(os.path.join(DADOS, nome), 'w', encoding='utf-8') as f:
        json.dump(mapa, f, ensure_ascii=False)


class Catalogo:
    def __init__(self):
        self.produtos = self._ler('produtos.json')
        self.clientes = self._ler('clientes.json')
        self.vendedores = self._ler('vendedores.json', obrigatorio=False)
        self.listas = self._ler('listas.json', obrigatorio=False)          # {codlista: nome}
        self.cpagtos = self._ler('cpagtos.json', obrigatorio=False)        # {cod: descrição}
        self.portadores = self._ler('portadores.json', obrigatorio=False)  # {cod: descrição}
        self.precos_lista = self._ler('precos_lista.json', obrigatorio=False)  # {codlista: {prod: preco}}
        self.cliente_lista = self._ler('cliente_lista.json', obrigatorio=False)  # {cliente: codlista}
        self.promocoes = self._ler('promocoes.json', obrigatorio=False) or {'nomes': {}, 'prods': {}, 'eleg': {}}
        self.cli_vendedores = self._ler('cli_vendedores.json', obrigatorio=False) or {}   # {cliente: [vends]}
        self.visitas = self._ler('visitas.json', obrigatorio=False) or {}   # {cliente: {vend: 'aaaa-mm-dd'}}
        self.pedidos_dia = self._ler('pedidos_dia.json', obrigatorio=False) or {}   # {'pedidos': [...]}
        from .fiscal import Fiscal
        self.fiscal = Fiscal(self._ler('fiscal.json', obrigatorio=False))
        self._indexar_vendedores()
        self._indexar_bloqueios(self._ler('bloqueios.json', obrigatorio=False) or {})

    # ------------------------------------------------------------ regras de bloqueio (BLOQPRODS)
    _CAMPO_PROD = {'CODPRODUTO': 'CODPRODUTO', 'CODFAMILIA': 'CODFAMILIA', 'CODGRUPO': 'CODGRUPO',
                   'CODSUBGRUPO': 'CODSUBGRUPO', 'CODMARCA': 'CODMARCA'}

    def _indexar_bloqueios(self, b):
        self.bloq_nomes = b.get('regras', {})
        self.bloq_config, self.bloq_para = {}, {}
        for r in b.get('config', []):
            self.bloq_config.setdefault(str(r['CODBLOQUEIO']), []).append(
                {k: str(v).strip() for k, v in r.items() if k != 'CODBLOQUEIO'})
        for r in b.get('para', []):
            self.bloq_para.setdefault(str(r['CODBLOQUEIO']), []).append(
                {k: str(v).strip() for k, v in r.items() if k != 'CODBLOQUEIO'})

    def bloqueio(self, codproduto, codcliente, codvendedor, tipo='V'):
        """Regra de bloqueio do ERP que impede este produto neste pedido -> (código, descrição) ou None."""
        if not self.bloq_config:
            return None
        prod = self.produto(codproduto) or {}
        cli = self.cliente(codcliente) or {} if codcliente not in (None, '') else {}
        vend = self.vendedor(codvendedor) or {} if codvendedor not in (None, '') else {}
        valor_prod = {k: str(prod.get(k) if k != 'CODPRODUTO' else codproduto or '').strip()
                      for k in self._CAMPO_PROD}
        quem = {'CODVENDEDOR': str(codvendedor or '').strip(),
                'CODGRUPOVEND': str(vend.get('CODGRUPOVEND') or '').strip(),
                'TIPOPED': str(tipo or 'V').strip().upper(),
                'CODCLIENTE': str(codcliente or '').strip(),
                'CODREDE': str(cli.get('CODREDE') or '').strip(),
                'CODSEGMENTO': str(cli.get('CODSEGMENTO') or '').strip(),
                'CODCIDADE': str(cli.get('CODCIDADE') or '').strip(),
                'UF': str(cli.get('UF') or '').strip().upper()}

        def bate(linha, valores):
            return all(valores.get(k, '') == v for k, v in linha.items() if k in valores) and \
                all(k in valores for k in linha)
        for cod in sorted(self.bloq_config, key=lambda c: int(c)):
            if not any(bate(l, valor_prod) for l in self.bloq_config[cod]):
                continue
            if any(bate(l, quem) for l in self.bloq_para.get(cod, [])):
                return int(cod), self.bloq_nomes.get(cod, '')
        return None

    @staticmethod
    def _ler(nome, obrigatorio=True):
        caminho = os.path.join(DADOS, nome)
        if not os.path.exists(caminho):
            if not obrigatorio:
                return {}
            raise FileNotFoundError(
                f'Falta o cache {nome}. Rode: python -c "from wmc_vendas.catalogo import gerar_cache; gerar_cache()"')
        with open(caminho, encoding='utf-8') as f:
            return json.load(f)

    def _indexar_vendedores(self):
        """Agrupa 'a mesma pessoa' entre empresas, pelo nome base.
        self.pessoa_de[cod] = nome base ; self.pessoas[base] = {empresa: cod}."""
        self.pessoa_de = {}
        self.pessoas = {}
        fixa = self._mesma_pessoa()
        for cod, v in self.vendedores.items():
            base = fixa.get(str(cod))
            if not base and _A_PARTE.search(v.get('NOME') or ''):
                # DISTRIBUIÇÃO / ATACADO = venda especial (valores diferentes): código fica sozinho,
                # nunca troca de empresa nem se junta aos outros códigos da pessoa
                base = f'CODIGO {cod}'
            base = base or nome_base(v.get('NOME'))
            emp = v.get('CODEMPRESA')
            self.pessoa_de[str(cod)] = base
            self.pessoas.setdefault(base, {})
            # se a pessoa já tem código nessa empresa, mantém o primeiro (ambiguidade p/ o usuário ajustar)
            self.pessoas[base].setdefault(emp, int(cod))

    @staticmethod
    def _mesma_pessoa():
        """{código: pessoa} da planilha 'Mesma Pessoa.xlsx' (nome no WMC não diz de quem é o código,
        ex. 100 LUCAS FREEDOM FILIAL RS = LUCAS SUPERVISOR). Sem planilha = {}."""
        cam = os.path.join(REGRAS, 'Mesma Pessoa.xlsx')
        if not os.path.exists(cam):
            return {}
        fixa = {}
        try:
            from openpyxl import load_workbook
            ws = load_workbook(cam, read_only=True, data_only=True).active
            for r in ws.iter_rows(min_row=5, values_only=True):
                if not r or r[0] in (None, '') or len(r) < 2 or not str(r[1] or '').strip():
                    continue
                try:
                    fixa[str(int(float(r[0])))] = nome_base(str(r[1]))
                except (TypeError, ValueError):
                    continue
        except Exception as e:
            print('tabela Mesma Pessoa com problema:', e)
        return fixa

    def empresa_fixa_do_vendedor(self, cod):
        """Código de DISTRIBUIÇÃO da Cable Box (1) ou CB Freedom (4), ex. 211/214 -> 4, 213/216 -> 1:
        escolher esse vendedor = o pedido inteiro vai por essa empresa. Demais = None."""
        v = self.vendedor(cod) if cod not in (None, '') else None
        if v and _A_PARTE.search(v.get('NOME') or '') and v.get('CODEMPRESA') in (1, 4):
            return v['CODEMPRESA']
        return None

    def produto(self, cod):
        return self.produtos.get(str(cod).strip())

    def cliente(self, cod):
        return self.clientes.get(str(cod).strip())

    def cliente_por_cnpj(self, texto):
        """Código do cliente ATIVO pelo CNPJ/CPF digitado (com ou sem pontuação); None se não achar."""
        num = ''.join(ch for ch in str(texto or '') if ch.isdigit())
        if len(num) not in (11, 14):
            return None
        if not hasattr(self, '_por_cnpj'):
            self._por_cnpj = {}
            for c, v in self.clientes.items():
                d = ''.join(ch for ch in str(v.get('CNPJ') or '') if ch.isdigit())
                if d and (d not in self._por_cnpj or str(v.get('SITUACAO') or 'A') != 'I'):
                    self._por_cnpj[d] = c
        return self._por_cnpj.get(num)

    def vendedor(self, cod):
        return self.vendedores.get(str(cod).strip())

    # códigos "coringa" que aparecem junto do vendedor de verdade em muitos clientes
    VEND_CORINGA = {284, 217}   # VENDEDOR RESGATE, TRANSFERÊNCIA
    # ASSISTENTES que lançam pedidos para os vendedores (não aparecem como vendedor do pedido)
    ASSISTENTES = {291, 292, 293}   # FERNANDA, CAROL BOHUN, LUANY

    def ultima_visita(self, cod_cliente, cod_vendedor):
        """Data (date) da última visita da PESSOA do vendedor ao cliente (qualquer empresa:
        LUCAS SC conta para LUCAS); None se não visitou nos últimos 180 dias."""
        from datetime import date
        if cod_vendedor in (None, ''):
            return None
        base = self.pessoa_de.get(str(cod_vendedor))
        datas = [d for v, d in self.visitas.get(str(cod_cliente).strip(), {}).items()
                 if str(v) == str(cod_vendedor) or (base and self.pessoa_de.get(str(v)) == base)]
        return date.fromisoformat(max(datas)) if datas else None

    def dias_sem_visita(self, cod_cliente, cod_vendedor):
        """Dias desde a última visita (0 = hoje); None se não visitou nos últimos 180 dias."""
        from datetime import date
        d = self.ultima_visita(cod_cliente, cod_vendedor)
        return None if d is None else (date.today() - d).days

    def vendedor_do_cliente(self, cod):
        """Vendedor do cliente pela CLI_VENDEDORES (igual ao WMC). Se for uma pessoa só (mesmo que
        com código em várias empresas, ex. EDUARDO e EDUARDO FILIAL SC) devolve o código dela na
        Freedom (empresa 2) — a filial é trocada sozinha na montagem. Pessoas diferentes = None
        (o lançador escolhe). Sem CLI_VENDEDORES: CLIENTES.CODVENDEDOR se ativo."""
        cods = [int(v) for v in self.cli_vendedores.get(str(cod).strip(), [])
                if self.vendedor(v) and int(v) not in self.ASSISTENTES]
        if not cods:
            v = (self.cliente(cod) or {}).get('CODVENDEDOR')
            return int(v) if v not in (None, '') and self.vendedor(v) else None
        reais = [v for v in cods if v not in self.VEND_CORINGA] or cods
        pessoas = {self.pessoa_de.get(str(v)) for v in reais}
        if len(pessoas) != 1:
            return None
        matriz = [v for v in reais if (self.vendedor(v) or {}).get('CODEMPRESA') == 2]
        return min(matriz or reais)

    def lista_do_cliente(self, cod):
        """Código da lista de preço que o cliente costuma usar (do histórico), ou None."""
        return self.cliente_lista.get(str(cod).strip())

    def nome_lista(self, codlista):
        return self.listas.get(str(codlista).strip(), f'Lista {codlista}')

    def preco_na_lista(self, codproduto, codlista):
        """Preço do produto na lista dada, ou None se o produto não está na lista."""
        if codlista is None:
            return None
        return self.precos_lista.get(str(codlista).strip(), {}).get(str(codproduto).strip())

    def promocao_do_item(self, codproduto, cliente=None, codvendedor=None):
        """Promoção vigente aplicável ao item, respeitando quem tem direito.
        Devolve (nome, valor) ou None. 'cliente' é o dict do cliente (p/ rede/segmento/UF)."""
        cod = str(codproduto).strip()
        cli = cliente or {}
        for np, prods in self.promocoes.get('prods', {}).items():
            if cod not in prods:
                continue
            e = self.promocoes.get('eleg', {}).get(np, {})
            tem_regra = any(e.get(k) for k in ('clientes', 'redes', 'vendedores', 'segmentos', 'ufs'))
            if tem_regra:
                ok = (
                    (cli.get('CODCLIENTE') and int(cli['CODCLIENTE']) in e.get('clientes', [])) or
                    (cli.get('CODREDE') and int(cli['CODREDE']) in e.get('redes', [])) or
                    (codvendedor and int(codvendedor) in e.get('vendedores', [])) or
                    (cli.get('CODSEGMENTO') and int(cli['CODSEGMENTO']) in e.get('segmentos', [])) or
                    (cli.get('UF') and str(cli['UF']).upper() in e.get('ufs', [])))
                if not ok:
                    continue
            return self.promocoes.get('nomes', {}).get(np, f'Promoção {np}'), prods[cod]
        return None

    def _tabela_vendedores(self):
        """{(pessoa, empresa, UF ou ''): código}. Base AUTOMÁTICA (dados/vendedores_empresa.json, refeita a
        cada atualização pelo cadastro do ERP). A planilha 'Vendedores por Empresa.xlsx' só vale para
        EXCEÇÕES por estado do cliente (linhas com a coluna Estado preenchida)."""
        if hasattr(self, '_tab_vend'):
            return self._tab_vend
        self._tab_vend = {}
        auto = self._ler('vendedores_empresa.json', obrigatorio=False) or []
        for pessoa, emp, cod in auto:
            self._tab_vend[(nome_base(str(pessoa)), int(emp), '')] = int(cod)
        cam = os.path.join(REGRAS, 'Vendedores por Empresa.xlsx')
        if os.path.exists(cam):
            try:
                from openpyxl import load_workbook
                ws = load_workbook(cam, read_only=True, data_only=True).active
                for r in ws.iter_rows(min_row=5, values_only=True):
                    if not r or not r[0] or r[1] in (None, '') or r[4] in (None, ''):
                        continue
                    chave = (nome_base(str(r[0])), int(r[1]), str(r[3] or '').strip().upper())
                    if auto and not chave[2]:
                        continue   # sem estado = já vem automático do ERP
                    self._tab_vend[chave] = int(r[4])
            except Exception as e:
                print('tabela de vendedores com problema:', e)
        return self._tab_vend

    def vendedor_na_empresa(self, cod, empresa, uf=None):
        """Código do mesmo vendedor na empresa dada (ex. 258 na empresa 8 -> 259).
        1º a tabela 'Vendedores por Empresa.xlsx' (estado do cliente, depois 'todos');
        senão o próprio cod se já for dessa empresa, ou o cadastro da pessoa lá; None se não tem."""
        base = self.pessoa_de.get(str(cod))
        tab = self._tabela_vendedores()
        if base is not None and empresa is not None:
            for chave in ((base, int(empresa), (uf or '').strip().upper()), (base, int(empresa), '')):
                if chave in tab:
                    return tab[chave]
        v = self.vendedor(cod)
        if v and v.get('CODEMPRESA') == empresa:
            return int(cod)
        # cadastro SEM empresa (ex. 284 RESGATE, 217 TRANSFERÊNCIA): código único, vale em todas as empresas
        if v and v.get('CODEMPRESA') is None and len(self.pessoas.get(base, {})) <= 1:
            return int(cod)
        if base is None:
            return None
        return self.pessoas.get(base, {}).get(empresa)


if __name__ == '__main__':
    gerar_cache()
