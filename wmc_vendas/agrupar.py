# -*- coding: utf-8 -*-
"""Pedidos do mesmo cliente que devem seguir juntos ("Agrupar com" na observação).

De onde vêm os pedidos de HOJE de um cliente:
- pedidos_dia.bin (GitHub privado, cifrado): tudo que QUALQUER PC enviou hoje pelo programa, na hora;
- pedidos_dia.json em APP: cópia deste PC (vale mesmo sem internet);
- catálogo (dados/pedidos_dia.json, gerado pelo robô): pega também os do celular e do WMC.
ZERA TODO DIA ÀS 6 DA MANHÃ (pedido das 23h ainda agrupa de madrugada). O do dia anterior é ignorado
e apagado (na nuvem, some no 1º envio seguinte).
Nada aqui pode impedir um envio: sem internet, usa só o que tiver.
"""
import json
import os
import threading
from datetime import datetime

from . import locais
from .colunas import EMPRESAS, TIPOS

ARQ_NUVEM = 'pedidos_dia.bin'
ARQ_LOCAL = os.path.join(locais.APP, 'pedidos_dia.json')
PORTADOR_DO_TIPO = {'V': 2, 'B': 6, 'P': 6, 'C': 9}   # TIPOSPEDIDOS.CODPORTADOR do WMC
_trava = threading.Lock()


def nome_tipo(tipo):
    return TIPOS.get(str(tipo or 'V'), str(tipo))


HORA_ZERA = 6   # às 6h saem os pedidos do dia ANTERIOR; os de hoje (mesmo os de 00:01) continuam


def _agora():
    return datetime.now()


def _vale(p):
    """Pedido de hoje; antes das 6h, o de ontem também."""
    try:
        q = datetime.fromisoformat(str(p['quando'])[:19])
    except (KeyError, ValueError):
        return False
    agora = _agora()
    dias = (agora.date() - q.date()).days
    return dias == 0 or (dias == 1 and agora.hour < HORA_ZERA)


def _do_dia(conteudo):
    """Pedidos que ainda valem dentro do JSON (bytes/texto); quebrado = vazia."""
    try:
        return [p for p in json.loads(conteudo)['pedidos'] if _vale(p)]
    except Exception:
        return []


def _juntar(*listas):
    vistos = {}
    for lista in listas:
        for p in lista:
            vistos.setdefault(str(p.get('nro')), p)
    return list(vistos.values())


def _json(pedidos):
    return json.dumps({'pedidos': pedidos}, ensure_ascii=False)


def _ler_local():
    try:
        with open(ARQ_LOCAL, encoding='utf-8') as f:
            lista = _do_dia(f.read())
        if not lista:
            os.remove(ARQ_LOCAL)                # só vale no dia: o de ontem é apagado
        return lista
    except OSError:
        return []


def _para_nuvem(novos, tentativas=5):
    import random
    import time
    from . import nuvem
    for _ in range(tentativas):
        try:
            conteudo, sha = nuvem.ler(ARQ_NUVEM, timeout=20)
            nuvem.gravar(ARQ_NUVEM, _json(_juntar(_do_dia(conteudo) if conteudo else [], novos)).encode(),
                         sha, 'pedidos do dia')
            return True
        except Exception:                       # outro PC gravou junto, internet caiu...
            time.sleep(random.uniform(0.5, 2))
    return False


def registrar(pedidos):
    """Anota os pedidos enviados: na hora neste PC e, em segundo plano, para os outros PCs."""
    if not pedidos:
        return None
    pedidos = [{'quando': _agora().isoformat(timespec='seconds'), **p} for p in pedidos]
    try:
        with _trava:
            os.makedirs(locais.APP, exist_ok=True)
            novo = _json(_juntar(_ler_local(), pedidos))      # lê ANTES de abrir para gravar
            with open(ARQ_LOCAL + '.tmp', 'w', encoding='utf-8') as f:
                f.write(novo)
            os.replace(ARQ_LOCAL + '.tmp', ARQ_LOCAL)
    except OSError:
        pass
    t = threading.Thread(target=_para_nuvem, args=(pedidos,))   # não-daemon: termina mesmo se fechar o programa
    t.start()
    return t


def de_hoje(clientes, catalogo=None, existe=None):
    """{cliente: [pedidos de hoje]} para os clientes dados. existe(id, vend) -> False tira os apagados."""
    alvo = {str(c) for c in clientes}
    try:
        from . import nuvem
        conteudo, _ = nuvem.ler(ARQ_NUVEM, timeout=8)
        da_nuvem = _do_dia(conteudo) if conteudo else []
    except Exception:
        da_nuvem = []
    do_robo = [p for p in (getattr(catalogo, 'pedidos_dia', None) or {}).get('pedidos', []) if _vale(p)]
    saida = {}
    for p in sorted(_juntar(_ler_local(), da_nuvem, do_robo), key=lambda p: str(p.get('nro'))):
        if str(p.get('cli')) not in alvo:
            continue
        if existe and p.get('id') and p.get('vend'):
            try:
                if not existe(int(p['id']), int(p['vend'])):
                    continue
            except Exception:
                pass                            # sem resposta: melhor avisar do que esconder
        saida.setdefault(str(p['cli']), []).append(p)
    return saida


def descrever(p):
    """Linha para a pergunta: 125810 — Bonificação · FREEDOM TECH RS · 10:32 · Fernanda"""
    partes = [nome_tipo(p.get('tipo')), EMPRESAS.get(p.get('emp'), ''), p.get('hora') or '', p.get('quem') or '']
    return f"{p['nro']} — " + ' · '.join(x for x in partes if x)


def texto(p, lote, previa=False):
    """Texto da observação do pedido p. lote = todos os pedidos montados deste envio.
    Já enviados entram com o número; os que ainda vão sair, pelo tipo (o número não existe ainda)."""
    antes = True
    citados = [f"{x['nro']} ({nome_tipo(x.get('tipo'))})" for x in p.get('agrupar_com') or []]
    seguinte = []
    for o in lote:
        if o is p:
            antes = False
        if o is p or o.get('erros') or str(o.get('cliente')) != str(p.get('cliente')):
            continue
        if o.get('enviado'):
            citados.append(f"{o['enviado']} ({nome_tipo(o.get('tipo'))})")
        elif previa and antes:      # vai na frente: o número só existe depois do envio
            citados.append(f"{nome_tipo(o.get('tipo'))} (o número entra no envio)")
        else:
            seguinte.append(nome_tipo(o.get('tipo')))
    if seguinte:
        citados.append(' e '.join(seguinte) + ' em seguida')
    return ('Agrupar com: ' + ', '.join(dict.fromkeys(citados))) if citados else ''
