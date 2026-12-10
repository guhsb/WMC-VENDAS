# -*- coding: utf-8 -*-
"""Atualização automática do .exe (igual à do WMC Conferência), mas pelo repositório PRIVADO:
o .exe tem a chave dos dados, então não fica público na internet. As versões são Releases
'v0.2.0', 'v0.2.1'... em guhsb/WMC-VENDAS-DADOS, publicadas pelo GitHub Actions do repositório
do código (.github/workflows/gerar-exe.yml) quando a VERSAO de versao.py sobe.

Ao abrir: se já tem versão nova baixada, troca o .exe e reabre. Em 2º plano (ao abrir e a cada 6 h):
procura versão maior e baixa ao lado ("WMC Vendas.exe.novo"); troca na próxima abertura.
Só funciona no .exe; rodando pelo Python não faz nada.
"""
import hashlib
import os
import subprocess
import sys

from . import locais
from .versao import VERSAO


def no_exe():
    return bool(getattr(sys, 'frozen', False))


def _exe():
    return os.path.abspath(sys.executable)


def _log(msg):
    try:
        from datetime import datetime
        os.makedirs(locais.APP, exist_ok=True)
        with open(os.path.join(locais.APP, 'atualizacao.log'), 'a', encoding='utf-8') as f:
            f.write(f'{datetime.now():%d/%m/%Y %H:%M} {msg}\n')
    except OSError:
        pass


def tupla(txt):
    out = []
    for p in str(txt).strip().lstrip('vV').split('.'):
        n = ''.join(c for c in p if c.isdigit())
        out.append(int(n) if n else 0)
    return tuple(out)


def aplicar_pendente():
    """Chamar ANTES de abrir a janela. True = a versão nova foi aberta e este processo deve sair."""
    if not no_exe():
        return False
    exe, novo, velho = _exe(), _exe() + '.novo', _exe() + '.old'
    try:
        if os.path.exists(velho):
            os.remove(velho)
    except OSError:
        pass
    if not os.path.exists(novo):
        return False
    try:
        os.replace(exe, velho)
        try:
            os.replace(novo, exe)
        except OSError:
            os.replace(velho, exe)
            raise
        env = dict(os.environ); env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
        subprocess.Popen([exe] + sys.argv[1:], env=env, close_fds=True,
                         creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0))
        _log(f'atualizado a partir da {VERSAO}; reabrindo')
        return True
    except OSError as e:
        _log(f'não consegui trocar o .exe ({e}); continua na {VERSAO}')
        return False


def verificar_e_baixar():
    """2º plano. Devolve a versão baixada ou ''."""
    if not no_exe():
        return ''
    from . import nuvem
    r = nuvem._req('GET', f'{nuvem.API}/repos/{nuvem._repo()}/releases?per_page=30', headers=nuvem._h())
    if r.status_code != 200:
        return ''
    versoes = [x for x in r.json() if str(x.get('tag_name', '')).startswith('v') and not x.get('draft')]
    if not versoes:
        return ''
    ult = max(versoes, key=lambda x: tupla(x['tag_name']))
    if tupla(ult['tag_name']) <= tupla(VERSAO):
        return ''
    ativo = next((a for a in ult.get('assets', []) if a['name'].lower().endswith('.exe')), None)
    if not ativo:
        return ''
    novo = _exe() + '.novo'
    if os.path.exists(novo) and os.path.getsize(novo) == ativo['size']:
        return ult['tag_name']
    d = nuvem._req('GET', f"{nuvem.API}/repos/{nuvem._repo()}/releases/assets/{ativo['id']}", timeout=600,
                   headers=nuvem._h({'Accept': 'application/octet-stream'}), stream=True)
    if d.status_code != 200:
        return ''
    parcial, soma = novo + '.parte', hashlib.sha256()
    with open(parcial, 'wb') as f:
        for bloco in d.iter_content(256 * 1024):
            f.write(bloco); soma.update(bloco)
    ok = os.path.getsize(parcial) == ativo['size']
    with open(parcial, 'rb') as f:
        ok = ok and f.read(2) == b'MZ'
    dig = str(ativo.get('digest') or '')
    if ok and dig.startswith('sha256:'):
        ok = dig.split(':', 1)[1].lower() == soma.hexdigest()
    if not ok:
        os.remove(parcial); _log(f"download da {ult['tag_name']} veio errado; descartado")
        return ''
    os.replace(parcial, novo)
    _log(f"versão {ult['tag_name']} baixada; troca ao abrir de novo")
    return ult['tag_name']
