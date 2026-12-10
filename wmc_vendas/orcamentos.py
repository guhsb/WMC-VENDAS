# -*- coding: utf-8 -*-
"""Orçamentos salvos aqui no PC (rascunho local).

O banco do WMC é só leitura para nós, então o orçamento fica guardado em
dados/orcamentos/*.json até a pessoa "passar pra frente" (virar pedido).
"""
import json
import os
from datetime import datetime

from .catalogo import DADOS

PASTA = os.path.join(DADOS, 'orcamentos')


def _garantir():
    os.makedirs(PASTA, exist_ok=True)


def _novo_numero():
    """ORC-AAAAMMDD-xxxx (sequencial do dia)."""
    _garantir()
    hoje = datetime.now().strftime('%Y%m%d')
    n = 1 + sum(1 for f in os.listdir(PASTA) if f.startswith(f'ORC-{hoje}-'))
    return f'ORC-{hoje}-{n:04d}'


def salvar(bruto, cliente_nome, total, numero=None):
    """Grava (ou regrava) um orçamento. Devolve o número."""
    _garantir()
    numero = numero or _novo_numero()
    orc = {
        'numero': numero,
        'criado': datetime.now().strftime('%Y-%m-%d %H:%M'),
        'vendedor': bruto.get('vendedor'),
        'cliente': bruto.get('cliente'),
        'cliente_nome': cliente_nome,
        'total': total,
        'status': 'aberto',          # aberto | virou_pedido
        'bruto': bruto,
    }
    with open(os.path.join(PASTA, f'{numero}.json'), 'w', encoding='utf-8') as f:
        json.dump(orc, f, ensure_ascii=False, indent=1)
    return numero


def ler(numero):
    cam = os.path.join(PASTA, f'{numero}.json')
    if not os.path.exists(cam):
        return None
    with open(cam, encoding='utf-8') as f:
        return json.load(f)


def listar(perfil=None):
    """Lista os orçamentos (mais novos primeiro). Filtra pelo perfil quando dado."""
    _garantir()
    orcs = []
    for f in os.listdir(PASTA):
        if not f.endswith('.json'):
            continue
        try:
            with open(os.path.join(PASTA, f), encoding='utf-8') as fp:
                orc = json.load(fp)
        except (OSError, ValueError):
            continue
        if perfil is not None and not perfil.todos:
            v = orc.get('vendedor')
            if v is None or not perfil.pode_vendedor(v):
                continue
        orcs.append(orc)
    orcs.sort(key=lambda o: o.get('criado', ''), reverse=True)
    return orcs


def marcar_virou_pedido(numero, pedidos=None):
    """Marca o orçamento como convertido; guarda os números dos pedidos do WMC."""
    orc = ler(numero)
    if orc is None:
        return
    orc['status'] = 'virou_pedido'
    orc['pedidos'] = [str(p) for p in (pedidos or [])]
    orc['convertido'] = datetime.now().strftime('%Y-%m-%d %H:%M')
    with open(os.path.join(PASTA, f'{numero}.json'), 'w', encoding='utf-8') as f:
        json.dump(orc, f, ensure_ascii=False, indent=1)


def excluir(numero):
    cam = os.path.join(PASTA, f'{numero}.json')
    if os.path.exists(cam):
        os.remove(cam)
