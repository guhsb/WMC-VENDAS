# -*- coding: utf-8 -*-
"""Guarda comum do WMC Vendas: repositório PRIVADO no GitHub, tudo criptografado.

- dados.bin  (asset da release "dados"): clientes, produtos, preços, vendedores e as tabelas de
  regras. Publicado por este PC (atualizar_dados.py); os outros PCs só baixam.
- acessos.bin (arquivo do repositório): logins, níveis e senhas (hash). Lido e gravado pelo app.
Chave de criptografia e token NUNCA vão para o repositório público: vêm de _segredos.py (gerado
na montagem do .exe pelos segredos do GitHub Actions) ou de ~/.wmc-vendas/segredos.json (este PC).
"""
import base64
import gzip
import hashlib
import io
import json
import os
import subprocess
import sys
import zipfile

import requests
from cryptography.fernet import Fernet, InvalidToken

from . import locais

API = 'https://api.github.com'
TAG_DADOS = 'dados'
ASSET_DADOS = 'dados.bin'
ARQ_ACESSOS = 'acessos.bin'


class ErroNuvem(Exception):
    pass


class Conflito(ErroNuvem):
    """Outra pessoa salvou antes: recarregue e tente de novo."""


# ------------------------------------------------------------------ segredos
def segredos():
    s = {}
    try:
        from . import _segredos  # gerado só na montagem do .exe (embaralhado)
        bruto = base64.b64decode(_segredos.D)
        mascara = hashlib.sha256(b'wmc-vendas-freedom').digest()
        s.update(json.loads(bytes(b ^ mascara[i % 32] for i, b in enumerate(bruto)).decode()))
    except ImportError:
        pass
    for k, v in (('chave', 'WMC_CHAVE'), ('token', 'WMC_TOKEN'), ('repo_dados', 'WMC_REPO_DADOS')):
        if os.environ.get(v):              # robô do GitHub
            s.setdefault(k, os.environ[v])
    arq = os.path.join(os.path.expanduser('~'), '.wmc-vendas', 'segredos.json')
    if os.path.exists(arq):
        with open(arq, encoding='utf-8') as f:
            for k, v in json.load(f).items():
                s.setdefault(k, v)
    if not s.get('token') and not getattr(sys, 'frozen', False):
        try:  # PC de desenvolvimento: usa o login do gh
            gh = r'C:\Program Files\GitHub CLI\gh.exe'
            s['token'] = subprocess.run([gh, 'auth', 'token'], capture_output=True, text=True,
                                        timeout=15).stdout.strip()
        except Exception:
            pass
    if not s.get('chave') or not s.get('repo_dados'):
        raise ErroNuvem('Programa sem a chave dos dados. Instale a versão oficial (.exe).')
    return s


def _cifra():
    return Fernet(segredos()['chave'].encode())


def cifrar(dados: bytes) -> bytes:
    return _cifra().encrypt(gzip.compress(dados))


def decifrar(dados: bytes) -> bytes:
    try:
        return gzip.decompress(_cifra().decrypt(dados))
    except InvalidToken:
        raise ErroNuvem('Não consegui abrir os dados (chave diferente). Atualize o programa.')


# ------------------------------------------------------------------ GitHub
def _h(extra=None):
    h = {'Authorization': f"Bearer {segredos().get('token', '')}",
         'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28',
         'User-Agent': 'WMC-Vendas'}
    h.update(extra or {})
    return h


def _repo():
    return segredos()['repo_dados']


def _req(metodo, url, **kw):
    try:
        r = requests.request(metodo, url, timeout=kw.pop('timeout', 60), **kw)
    except requests.RequestException as e:
        raise ErroNuvem(f'sem conexão com o GitHub ({e.__class__.__name__})')
    if r.status_code in (401, 403):
        raise ErroNuvem('acesso negado ao GitHub (token vencido ou sem permissão)')
    return r


def ler(caminho, timeout=60):
    """(bytes decifrados, sha) do arquivo do repositório; (None, None) se não existe."""
    r = _req('GET', f'{API}/repos/{_repo()}/contents/{caminho}', headers=_h(), timeout=timeout)
    if r.status_code == 404:
        return None, None
    if r.status_code != 200:
        raise ErroNuvem(f'erro ao ler {caminho} (HTTP {r.status_code})')
    j = r.json()
    return decifrar(base64.b64decode(j['content'])), j['sha']


def gravar(caminho, conteudo: bytes, sha, mensagem):
    """Grava (cifrado). sha = versão lida; se outra pessoa gravou antes, levanta Conflito."""
    corpo = {'message': mensagem, 'content': base64.b64encode(cifrar(conteudo)).decode()}
    if sha:
        corpo['sha'] = sha
    r = _req('PUT', f'{API}/repos/{_repo()}/contents/{caminho}', headers=_h(), json=corpo)
    if r.status_code in (409, 422) and sha:
        raise Conflito('Outra pessoa salvou ao mesmo tempo.')
    if r.status_code not in (200, 201):
        raise ErroNuvem(f'erro ao gravar {caminho} (HTTP {r.status_code}): {r.text[:150]}')
    return r.json()['content']['sha']


# ------------------------------------------------------------------ dados (release asset)
def _release():
    r = _req('GET', f'{API}/repos/{_repo()}/releases/tags/{TAG_DADOS}', headers=_h())
    if r.status_code == 200:
        return r.json()
    if r.status_code != 404:
        raise ErroNuvem(f'erro ao ler a release de dados (HTTP {r.status_code})')
    r = _req('POST', f'{API}/repos/{_repo()}/releases', headers=_h(),
             json={'tag_name': TAG_DADOS, 'name': 'dados', 'body': 'Dados criptografados do WMC Vendas.'})
    if r.status_code != 201:
        raise ErroNuvem(f'não consegui criar a release de dados (HTTP {r.status_code}): {r.text[:150]}')
    return r.json()


def empacotar_dados():
    """zip com os caches (dados/*.json + ultima_atualizacao.txt) e as tabelas (regras/*.xlsx)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for nome in sorted(os.listdir(locais.DADOS)):
            if nome.endswith('.json') or nome == 'ultima_atualizacao.txt':
                z.write(os.path.join(locais.DADOS, nome), f'dados/{nome}')
        for nome in sorted(os.listdir(locais.REGRAS)):
            if nome.endswith('.xlsx') and not nome.startswith('~$'):
                z.write(os.path.join(locais.REGRAS, nome), f'regras/{nome}')
    return buf.getvalue()


def publicar_dados():
    """Este PC: cifra e sobe dados.bin (substitui o anterior). Devolve o tamanho em bytes."""
    assinatura = _assinatura_tabelas()
    blob = cifrar(empacotar_dados())
    rel = _release()
    for a in rel.get('assets', []):
        if a['name'] == ASSET_DADOS:
            _req('DELETE', f"{API}/repos/{_repo()}/releases/assets/{a['id']}", headers=_h())
    up = rel['upload_url'].split('{')[0]
    r = _req('POST', up, params={'name': ASSET_DADOS}, data=blob, timeout=300,
             headers=_h({'Content-Type': 'application/octet-stream'}))
    if r.status_code != 201:
        raise ErroNuvem(f'erro ao enviar os dados (HTTP {r.status_code}): {r.text[:150]}')
    with open(os.path.join(locais.DADOS, 'tabelas_publicadas.txt'), 'w') as f:
        f.write(assinatura)
    return len(blob)


def _assinatura_tabelas():
    h = hashlib.sha256()
    for nome in sorted(os.listdir(locais.REGRAS)):
        if nome.endswith('.xlsx') and not nome.startswith('~$'):
            with open(os.path.join(locais.REGRAS, nome), 'rb') as f:
                h.update(nome.encode() + f.read())
    return h.hexdigest()


def publicar_se_tabelas_mudaram():
    """Este PC, a cada 15 min: publica de novo se alguma tabela (regras/*.xlsx) foi salva. Devolve True se publicou."""
    marca = os.path.join(locais.DADOS, 'tabelas_publicadas.txt')
    atual = _assinatura_tabelas()
    if os.path.exists(marca) and open(marca).read().strip() == atual:
        return False
    publicar_dados()
    return True


WORKFLOW_DADOS = 'atualizar-dados.yml'   # robô no repo privado (gera os dados a partir do banco)


def versao_dados():
    """Marca da última publicação dos dados (muda quando o robô publica)."""
    a = next((a for a in _release().get('assets', []) if a['name'] == ASSET_DADOS), None)
    return f"{a['id']}|{a['updated_at']}" if a else ''


def tem_dados_novos():
    """True se o robô publicou dados mais novos que os que este PC tem (só consulta, não baixa)."""
    v = versao_dados()
    if not v:
        return False
    marca = os.path.join(locais.APP, 'dados_versao.txt')
    try:
        return open(marca).read().strip() != v
    except OSError:
        return True


def disparar_robo():
    """Pede ao GitHub uma rodada do robô de dados AGORA (o agendado atrasa/pula).
    Precisa do token com 'Actions: Read and write' no repo de dados."""
    r = _req('POST', f'{API}/repos/{_repo()}/actions/workflows/{WORKFLOW_DADOS}/dispatches',
             headers=_h(), json={'ref': 'main'})
    if r.status_code != 204:
        raise ErroNuvem(f'o robô não aceitou o pedido (HTTP {r.status_code})')


def esperar_dados_novos(antes, limite=420, passo=15):
    """Espera o robô publicar (marca diferente de 'antes'). True = chegou; False = passou do limite."""
    import time
    fim = time.time() + limite
    while time.time() < fim:
        time.sleep(passo)
        try:
            v = versao_dados()          # vazio = robô no meio da troca do arquivo: espera mais
            if v and v != antes:
                time.sleep(3)
                return True
        except ErroNuvem:
            pass
    return False


def baixar_dados(forcar=False):
    """Outros PCs: baixa dados.bin se mudou e abre em %APPDATA%. Devolve 'novo', 'igual'."""
    rel = _release()
    asset = next((a for a in rel.get('assets', []) if a['name'] == ASSET_DADOS), None)
    if asset is None:
        raise ErroNuvem('os dados ainda não foram publicados')
    marca = os.path.join(locais.APP, 'dados_versao.txt')
    versao = f"{asset['id']}|{asset['updated_at']}"
    if not forcar and os.path.exists(marca) and open(marca).read().strip() == versao \
            and os.path.exists(os.path.join(locais.DADOS, 'produtos.json')):
        return 'igual'
    r = _req('GET', f"{API}/repos/{_repo()}/releases/assets/{asset['id']}", timeout=300,
             headers=_h({'Accept': 'application/octet-stream'}))
    if r.status_code != 200:
        raise ErroNuvem(f'erro ao baixar os dados (HTTP {r.status_code})')
    pacote = decifrar(r.content)
    for pasta in (locais.DADOS, locais.REGRAS):
        os.makedirs(pasta, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(pacote)) as z:
        for nome in z.namelist():
            if nome.startswith(('dados/', 'regras/')) and '..' not in nome:
                destino = os.path.join(locais.APP, *nome.split('/'))
                tmp = destino + '.tmp'
                with open(tmp, 'wb') as f:
                    f.write(z.read(nome))
                os.replace(tmp, destino)
    with open(marca, 'w') as f:
        f.write(versao)
    return 'novo'
