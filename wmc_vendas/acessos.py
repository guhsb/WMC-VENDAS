# -*- coding: utf-8 -*-
"""Logins do WMC Vendas — guardados CRIPTOGRAFADOS no GitHub privado (nuvem.py), só o app abre.

Cada usuário: nome, tipo ('todos' = administrador | 'proprio' | 'supervisor'), vendedores (códigos),
senha (hash PBKDF2 + sal — ninguém lê), inicial (True = senha dada por admin, pede para trocar).
- tipo 'supervisor' -> os códigos dados + toda a equipe dele no WMC (VENDEDORES.CODSUPERVISOR).

PERMISSÕES (por pessoa, decididas pelo dono na tela Acessos — 10/12/2026):
- gestao 'nenhuma'    : não altera ninguém (só a própria senha).
- gestao 'vendedores' : altera quem é vendedor (sem poder de gestão).
- gestao 'todos'      : altera todos, inclusive administradores — menos o dono.
- cria (sim/não)      : pode criar usuário novo (sempre como vendedor, sem permissões).
- dono (login 'gustavo'): tudo; é o único que dá/tira permissões e nível administrador.

Primeira vez: migra da planilha acessos/Acessos.xlsx (+ senhas já trocadas em acessos/senhas.json).
Sem internet: login com a última cópia (cifrada em %APPDATA%); alterações exigem internet.
"""
import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime

from . import locais

DONO = 'gustavo'
FACEIS = ('123456', '1234567', '12345678', '123456789', '1234567890', 'senha123', 'freedom')


def equipe_de(supervisores):
    """Códigos dos vendedores cujo supervisor (no WMC) está em 'supervisores'."""
    try:
        with open(os.path.join(locais.DADOS, 'vendedores.json'), encoding='utf-8') as f:
            dados = json.load(f)
    except Exception:
        return []
    lista = dados.values() if isinstance(dados, dict) else dados
    sup = {int(x) for x in supervisores}
    return sorted(int(v['CODVENDEDOR']) for v in lista
                  if v.get('CODSUPERVISOR') is not None and int(v['CODSUPERVISOR']) in sup)


def gestao(reg):
    if reg.get('dono'):
        return 'todos'
    return reg.get('gestao') or ('vendedores' if reg.get('tipo') == 'todos' else 'nenhuma')


def cria(reg):
    return bool(reg.get('dono')) or bool(reg.get('cria', reg.get('tipo') == 'todos'))


def nivel(reg):
    if reg.get('dono'):
        return 'dono'
    return 'admin' if reg.get('tipo') == 'todos' or gestao(reg) != 'nenhuma' else 'vendedor'


class Perfil:
    def __init__(self, usuario, nome, tipo, vendedores, dono=False, gestao='nenhuma', cria=False):
        self.usuario = usuario
        self.gestao = 'todos' if dono else gestao
        self.cria = dono or cria
        self.nome = nome
        self.tipo = tipo  # 'todos' | 'supervisor' | 'proprio'
        self.dono = dono
        self.vendedores = list(vendedores)  # lista de int
        if tipo == 'supervisor':
            self.vendedores += [c for c in equipe_de(vendedores) if c not in self.vendedores]

    @property
    def todos(self):
        return self.tipo == 'todos' or self.dono

    @property
    def nivel(self):
        return 'dono' if self.dono else ('admin' if self.tipo == 'todos' or self.gestao != 'nenhuma' else 'vendedor')

    def pode_vendedor(self, cod):
        return self.todos or int(cod) in self.vendedores


# ------------------------------------------------------------------ onde fica a lista
class LojaNuvem:
    """GitHub privado (cifrado). Guarda cópia cifrada local para entrar sem internet."""
    CACHE = os.path.join(locais.APP, 'acessos.cache')

    def ler(self):
        from . import nuvem
        conteudo, sha = nuvem.ler(nuvem.ARQ_ACESSOS)
        if conteudo is not None:
            os.makedirs(locais.APP, exist_ok=True)
            with open(self.CACHE, 'wb') as f:
                f.write(nuvem.cifrar(conteudo))
        return conteudo, sha

    def ler_cache(self):
        """Cópia para entrar sem internet: só vale por 3 dias (quem foi removido não entra para sempre)."""
        import time
        from . import nuvem
        if time.time() - os.path.getmtime(self.CACHE) > 3 * 86400:
            raise ErroAcesso('Sem internet há mais de 3 dias: conecte para entrar.')
        with open(self.CACHE, 'rb') as f:
            return nuvem.decifrar(f.read())

    def gravar(self, conteudo, sha, mensagem):
        from . import nuvem
        novo = nuvem.gravar(nuvem.ARQ_ACESSOS, conteudo, sha, mensagem)
        with open(self.CACHE, 'wb') as f:
            f.write(nuvem.cifrar(conteudo))
        return novo


class ErroAcesso(Exception):
    pass


class Acessos:
    def __init__(self, loja=None, planilha=None):
        self.loja = loja or LojaNuvem()
        self.planilha = planilha or os.path.join(locais.BASE, 'acessos', 'Acessos.xlsx')
        self.offline = False
        self.erro = ''
        self._sha = None
        self.dados = {'usuarios': {}}
        self._carregar()

    # -------------------------------------------------------------- carga / gravação
    def _carregar(self):
        try:
            conteudo, self._sha = self.loja.ler()
            if conteudo is None:  # primeira vez: migra da planilha
                self.dados = self._migrar()
                if self.dados['usuarios']:
                    self._sha = self.loja.gravar(self._json(), None, 'migração da planilha de acessos')
            else:
                self.dados = json.loads(conteudo)
        except Exception as e:
            self.offline = True
            self.erro = str(e)
            try:
                self.dados = json.loads(self.loja.ler_cache())
            except Exception:
                self.dados = {'usuarios': {}}

    def _json(self):
        return json.dumps(self.dados, ensure_ascii=False, indent=1).encode('utf-8')

    def _mudar(self, fn, mensagem):
        """Relê a versão mais nova, aplica fn(usuarios) e grava; repete se outra pessoa salvou junto."""
        if self.offline:
            raise ErroAcesso('Sem conexão com a internet: não dá para alterar agora.')
        from .nuvem import Conflito
        for _ in range(4):
            conteudo, self._sha = self.loja.ler()
            self.dados = json.loads(conteudo) if conteudo else {'usuarios': {}}
            fn(self.dados['usuarios'])
            hist = self.dados.setdefault('historico', [])
            hist.append({'quando': _agora(), 'acao': mensagem})
            del hist[:-1000]   # guarda as 1000 últimas
            try:
                self._sha = self.loja.gravar(self._json(), self._sha, mensagem)
                return
            except Conflito:
                continue
        raise ErroAcesso('Muitas pessoas salvando ao mesmo tempo. Tente de novo.')

    def _migrar(self):
        usuarios = {}
        if not os.path.exists(self.planilha):
            return {'usuarios': usuarios}
        from openpyxl import load_workbook
        ws = load_workbook(self.planilha, read_only=True, data_only=True).active
        cab = False
        for r in ws.iter_rows(values_only=True):
            if not cab:
                cab = str(r[0] or '').strip().lower() == 'usuário'
                continue
            if not r or not r[0]:
                continue
            u = str(r[0]).strip().lower()
            codigos = [int(x) for x in str(r[4] or '').replace(';', ',').split(',') if x.strip().isdigit()]
            sal = secrets.token_hex(16)
            usuarios[u] = {'nome': str(r[2] or u).strip(), 'tipo': str(r[3] or 'proprio').strip().lower(),
                           'vendedores': codigos, 'sal': sal, 'hash': _hash(str(r[1] or '').strip(), sal),
                           'inicial': True, 'dono': u == DONO, 'alterado': _agora(), 'por': 'migração'}
        trocadas = os.path.join(os.path.dirname(self.planilha), 'senhas.json')
        if os.path.exists(trocadas):
            with open(trocadas, encoding='utf-8') as f:
                for u, s in json.load(f).items():
                    if u in usuarios:
                        usuarios[u].update(sal=s['sal'], hash=s['hash'], inicial=False)
        return {'usuarios': usuarios}

    # -------------------------------------------------------------- consulta
    def existe(self):
        return bool(self.dados['usuarios'])

    def _reg(self, usuario):
        return self.dados['usuarios'].get((usuario or '').strip().lower())

    def login(self, usuario, senha):
        reg = self._reg(usuario)
        if reg and hmac.compare_digest(_hash((senha or '').strip(), reg['sal']), reg['hash']):
            return Perfil((usuario or '').strip().lower(), reg['nome'], reg['tipo'], reg['vendedores'],
                          dono=bool(reg.get('dono')), gestao=gestao(reg), cria=cria(reg))
        return None

    def senha_padrao(self, usuario, senha=None):
        """True se a senha foi dada por um administrador (ou é a da planilha): convite para trocar."""
        reg = self._reg(usuario)
        return bool(reg and reg.get('inicial'))

    def historico(self):
        """[(quando, ação)] mais recente primeiro."""
        return [(h['quando'], h['acao']) for h in reversed(self.dados.get('historico', []))]

    def usuarios(self):
        """[(usuario, registro)] ordenado: dono, administradores, vendedores."""
        ordem = {'dono': 0, 'admin': 1, 'vendedor': 2}
        return sorted(self.dados['usuarios'].items(), key=lambda kv: (ordem[nivel(kv[1])], kv[0]))

    # -------------------------------------------------------------- permissões
    def pode_alterar(self, ator, alvo):
        """ator (Perfil) pode mexer no cadastro/senha de 'alvo' (usuário)?"""
        reg = self._reg(alvo)
        if reg is None or ator is None:
            return False
        if ator.dono or ator.usuario == (alvo or '').lower():
            return True
        if reg.get('dono'):
            return False
        if ator.gestao == 'todos':
            return True
        return ator.gestao == 'vendedores' and nivel(reg) == 'vendedor'

    def pode_gerenciar(self, ator):
        """Vê a tela Acessos?"""
        return ator is not None and (ator.dono or ator.gestao != 'nenhuma' or ator.cria)

    # -------------------------------------------------------------- alterações
    def trocar_senha(self, usuario, atual, nova):
        """A própria pessoa troca. Devolve '' se deu certo, senão o motivo."""
        u = (usuario or '').strip().lower()
        if not self.login(u, atual):
            return 'A senha atual está errada.'
        motivo = _senha_ruim(u, nova)
        if motivo:
            return motivo
        if nova.strip() == (atual or '').strip():
            return 'A senha nova é igual à atual.'
        try:
            self._mudar(lambda us: _por_senha(us[u], nova, inicial=False, por=u), f'{u} trocou a senha')
        except Exception as e:
            return str(e)
        return ''

    def definir_senha(self, ator, alvo, nova):
        """Administrador/dono define a senha de outra pessoa (ela troca no próximo acesso)."""
        alvo = (alvo or '').strip().lower()
        if not self.pode_alterar(ator, alvo):
            return 'Você não tem permissão para alterar esse usuário.'
        motivo = _senha_ruim(alvo, nova)
        if motivo:
            return motivo
        try:
            self._mudar(lambda us: _por_senha(us[alvo], nova, inicial=True, por=ator.usuario),
                        f'{ator.usuario} redefiniu a senha de {alvo}')
        except Exception as e:
            return str(e)
        return ''

    def salvar_usuario(self, ator, usuario, nome, tipo, vendedores, senha=None, gestao_nova=None, cria_nova=None):
        """Cria ou altera um usuário. Permissões (tipo 'todos', gestão, criar) só o dono muda.
        Devolve '' ou o motivo."""
        u = (usuario or '').strip().lower()
        if not u or ' ' in u:
            return 'O usuário não pode ficar vazio nem ter espaço.'
        atual = self._reg(u)
        novo = atual is None
        if novo and not ator.cria:
            return 'Você não tem permissão para criar usuários.'
        if not novo and not self.pode_alterar(ator, u):
            return 'Você não tem permissão para alterar esse usuário.'
        if novo:
            motivo = _senha_ruim(u, senha or '')
            if motivo:
                return 'Senha inicial: ' + motivo
        if not ator.dono:  # permissões ficam como estavam (novo = vendedor sem permissões)
            antes = atual or {}
            if (tipo == 'todos') != (antes.get('tipo') == 'todos'):
                return 'Só o dono muda alguém para administrador (todos os vendedores) ou tira.'
            gestao_nova, cria_nova = antes.get('gestao', gestao(antes) if antes else 'nenhuma'), \
                antes.get('cria', cria(antes) if antes else False)
            if u == ator.usuario and ator.gestao != 'todos':
                tipo, vendedores = antes['tipo'], antes['vendedores']  # não aumenta o próprio acesso
        if atual and atual.get('dono'):
            tipo, gestao_nova, cria_nova = 'todos', 'todos', True

        def fn(us):
            reg = us.get(u) or {'dono': False}
            reg.update(nome=(nome or u).strip(), tipo=tipo, vendedores=sorted({int(v) for v in vendedores}),
                       gestao=gestao_nova or 'nenhuma', cria=bool(cria_nova), alterado=_agora(), por=ator.usuario)
            if novo:
                _por_senha(reg, senha, inicial=True, por=ator.usuario)
            us[u] = reg
        try:
            self._mudar(fn, f"{ator.usuario} {'criou' if novo else 'alterou'} {u}")
        except Exception as e:
            return str(e)
        return ''

    def remover(self, ator, usuario):
        u = (usuario or '').strip().lower()
        if u == ator.usuario:
            return 'Você não pode remover a si mesmo.'
        reg = self._reg(u)
        if reg and reg.get('dono'):
            return 'O dono não pode ser removido.'
        if ator.gestao == 'nenhuma' or not self.pode_alterar(ator, u):
            return 'Você não tem permissão para remover esse usuário.'
        try:
            self._mudar(lambda us: us.pop(u, None), f'{ator.usuario} removeu {u}')
        except Exception as e:
            return str(e)
        return ''


# ------------------------------------------------------------------ apoio
def _agora():
    return datetime.now().strftime('%Y-%m-%d %H:%M')


def _hash(senha, sal):
    return hashlib.pbkdf2_hmac('sha256', senha.encode('utf-8'), bytes.fromhex(sal), 200_000).hex()


def _por_senha(reg, senha, inicial, por):
    sal = secrets.token_hex(16)
    reg.update(sal=sal, hash=_hash(senha.strip(), sal), inicial=inicial, alterado=_agora(), por=por)


def _senha_ruim(usuario, nova):
    nova = (nova or '').strip()
    if len(nova) < 6:
        return 'A senha precisa ter pelo menos 6 caracteres.'
    if nova.lower() == usuario or nova.lower() in FACEIS:
        return 'Essa senha é fácil demais. Escolha outra.'
    return ''
