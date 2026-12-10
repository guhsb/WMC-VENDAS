# -*- coding: utf-8 -*-
"""Interruptor remoto do WMC Vendas, igual ao do App Freedom.

Comandado pelo arquivo controle.json na raiz do repositório no GitHub (só quem faz Push muda):
    {
      "bloqueado": false,          true = desliga o programa em TODOS os PCs
      "mensagem": "",              texto mostrado na tela de bloqueio (opcional)
      "bloquear": [],              logins bloqueados, ex. ["mateus", "pedroluiz"]
      "versaoMinima": ""           ex. "0.2.0" = versões mais velhas não abrem
    }
Sem internet, GitHub fora do ar ou arquivo sumido: mantém o último estado conhecido
(guardado em %APPDATA%\\WMC Vendas\\controle.json).
"""
import json
import os
import time

import requests

from .versao import REPO, VERSAO

URL = f'https://raw.githubusercontent.com/{REPO}/main/controle.json'
PASTA = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'WMC Vendas')
CACHE = os.path.join(PASTA, 'controle.json')
INTERVALO = 10 * 60  # segundos


def _ler_cache():
    try:
        with open(CACHE, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def conferir(forcar=False):
    """Baixa o controle.json (no máximo a cada 10 min, ou na hora com forcar). Nunca levanta erro."""
    c = _ler_cache()
    if not forcar and time.time() - c.get('_hora', 0) < INTERVALO:
        return
    try:
        r = requests.get(URL, params={'t': int(time.time() // 60)}, timeout=10,
                         headers={'Cache-Control': 'no-cache', 'User-Agent': 'WMC-Vendas'})
        if r.status_code != 200:
            return
        d = r.json()
        if not isinstance(d, dict):
            return
        d['_hora'] = time.time()
        os.makedirs(PASTA, exist_ok=True)
        with open(CACHE, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False)
    except Exception:
        pass


def _num(v):
    """'0.3.1' -> (0, 3, 1) para comparar versões."""
    try:
        return tuple(int(x) for x in str(v).strip().split('.') if x != '')
    except ValueError:
        return ()


def estado(usuario=None):
    """None = liberado; senão texto do motivo do bloqueio."""
    c = _ler_cache()
    if not c:
        return None
    msg = str(c.get('mensagem') or '').strip()
    if c.get('bloqueado') is True:
        return msg or 'O WMC Vendas foi desativado pela empresa.'
    u = (usuario or '').strip().lower()
    if u and u in [str(x).strip().lower() for x in (c.get('bloquear') or [])]:
        return msg or 'O acesso deste login ao WMC Vendas foi desativado.'
    minima = _num(c.get('versaoMinima'))
    if minima and _num(VERSAO) < minima:
        return (f'Esta versão do WMC Vendas ({VERSAO}) não pode mais ser usada. '
                f'Atualize para a versão {c.get("versaoMinima")} ou mais nova.')
    return None
