# -*- coding: utf-8 -*-
"""Tela inicial nova (mesmo visual da tela_nova): menu fixo na lateral e, no meio, busca, números,
últimas visitas, orçamentos em aberto e pedidos de hoje. Só a aparência muda: as ações, os avisos
de atualização e o interruptor remoto são os do TelaMenu."""
import os
import threading
import time
from datetime import date

from PySide6 import QtCore, QtGui, QtSvg, QtWidgets as W

from . import agrupar as agrupar_mod
from . import app as A
from . import orcamentos as orc_mod
from . import tela_nova as T
from .colunas import EMPRESAS
from .tela_nova import FRACO, LARA, ROSA_E, VERDE, VERM, Grade, botao, limpar, quadro, rot
from .versao import VERSAO

Qt = QtCore.Qt
QSS = T.QSS + f"""
QTableWidget::item:selected {{ background:#fbe3ec; color:{A.MARINHO}; }}
QFrame#lateral {{ background:{A.MARINHO}; border:0; }}
QFrame#lateral QLabel {{ background:transparent; }}
QFrame#logo {{ background:#fff; border:0; border-radius:14px; }}
QFrame#risco {{ background:#2b3a66; border:0; max-height:1px; min-height:1px; }}
QPushButton#nav {{ background:transparent; color:#dbe2f2; border:0; border-radius:11px; min-height:44px; padding:0 12px;
  text-align:left; font-weight:600; }}
QPushButton#nav:hover {{ background:#1d2b55; color:#fff; }}
QPushButton#nav:focus {{ border:2px solid #8fa5f5; padding:0 10px; }}
QPushButton#nav:checked {{ background:#263665; color:#fff; font-weight:700; }}
QFrame#destaque {{ background:#fff; border:1px solid #d5dde9; border-radius:18px; }}
QFrame#destaque QLabel {{ background:transparent; }}
QPushButton#num4 {{ background:#fff; border:1px solid #d5dde9; border-radius:16px; padding:0; min-height:88px; }}
QPushButton#num4:hover {{ border:1px solid {A.ROSA}; background:#fffafc; }}
QPushButton#num4:focus {{ border:2px solid #3b5bfd; }}
QPushButton#num4 QLabel {{ background:transparent; }}
QPushButton#leve {{ min-height:34px; padding:0 13px; font-size:13px; }}
QPushButton#texto {{ background:transparent; border:0; color:{ROSA_E}; min-height:34px; padding:0 6px; font-size:13px; font-weight:700; }}
QPushButton#texto:hover {{ text-decoration:underline; }}
QPushButton#novidade {{ background:{A.ROSA}; color:#fff; border:0; }}
"""
DIAS = ('segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado', 'domingo')
MESES = ('janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro',
         'novembro', 'dezembro')
# desenhos de linha (24 x 24), pintados na cor pedida
DESENHOS = {
    'casa': 'M3 11 12 4l9 7M5.5 9.5V20h13V9.5M10 20v-6h4v6',
    'mais': 'M12 5v14M5 12h14',
    'gente': 'M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7M2.5 20c0-3.6 2.9-6 6.5-6s6.500 2.400 6.500 6M16 4.400a3.500 3.500 0 0 1 0 6.300M18 14.500c2.100.8 3.500 2.700 3.500 5.500',
    'pessoa': 'M12 11.500a4 4 0 1 0 0-8 4 4 0 0 0 0 8M4.500 20.500c0-4 3.300-6.500 7.500-6.500s7.500 2.500 7.500 6.500',
    'caixa': 'M12 3 4 7v10l8 4 8-4V7zM4 7l8 4 8-4M12 11v10M8 5l8 4',
    'folha': 'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6',
    'enviado': 'M21 3 10 14M21 3l-7 18-4-7-7-4z',
    'cadeado': 'M6 11h12v9H6zM8.500 11V8a3.500 3.500 0 0 1 7 0v3',
    'chave': 'M8 19a4 4 0 1 0 0-8 4 4 0 0 0 0 8M11 12l8-8M16 7l3 3',
    'mapa': 'M12 21s7-6.200 7-11.500a7 7 0 0 0-14 0C5 14.800 12 21 12 21M12 12a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5',
}


def desenho(nome, cor, tam=20):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{DESENHOS[nome]}" fill="none" stroke="{cor}" '
           'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    px = QtGui.QPixmap(tam * 3, tam * 3); px.fill(Qt.transparent)       # 3x: nítido em tela com zoom
    p = QtGui.QPainter(px); QtSvg.QSvgRenderer(svg.encode()).render(p); p.end()
    px.setDevicePixelRatio(3)
    return px


def selo(nome, cor, fundo, tam=42):
    """Ícone dentro de um quadradinho colorido."""
    l = W.QLabel(); l.setPixmap(desenho(nome, cor, tam // 2)); l.setAlignment(Qt.AlignCenter); l.setFixedSize(tam, tam)
    l.setStyleSheet(f'background:{fundo};border-radius:12px')
    return l


class Numeros(Grade):
    """4 lado a lado ou 2 e 2 (nunca 3 e 1)."""
    def _arrumar(self):
        self.colunas = 4 if self.width() >= 4 * 205 + 42 else 2
        super()._arrumar()
        for i in range(self.colunas, 4):
            self.g.setColumnStretch(i, 0)


class MenuNovo(A.TelaMenu):
    def __init__(self, perfil=None, acessos=None):
        self._pronta, self._hoje, self._t_nuvem, self._lendo = False, [], 0, False
        super().__init__(perfil, acessos)
        self._montar(); self._pronta = True; self._novos_dados()
        self.busca.setFocus()

    # ------------------------------------------------------------ montagem
    def _montar(self):
        tela = QtGui.QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(1280, tela.width() - 40), min(800, tela.height() - 60))
        self.setMinimumSize(min(980, tela.width() - 40), min(560, tela.height() - 60)); self.setStyleSheet(QSS)
        cw = W.QWidget(); cw.setObjectName('fundo'); ext = W.QHBoxLayout(cw); ext.setContentsMargins(0, 0, 0, 0); ext.setSpacing(0)
        ext.addWidget(self._lateral())
        dir_ = W.QVBoxLayout(); dir_.setSpacing(0); ext.addLayout(dir_, 1)
        if T.TESTE:
            f = rot('VERSÃO DE TESTE: pode clicar em tudo, nada é enviado ao WMC.', 13, 700, '#854a00'); f.setAlignment(Qt.AlignCenter)
            f.setStyleSheet(f.styleSheet() + ';background:#fdeccf;padding:6px'); dir_.addWidget(f)
        rol = W.QScrollArea(); rol.setWidgetResizable(True); rol.setFrameShape(W.QFrame.NoFrame); self.rol = rol
        rol.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); rol.setStyleSheet('QScrollArea{background:#eef2f7;border:0}'); dir_.addWidget(rol, 1)
        m = W.QWidget(); m.setObjectName('fundo'); hm = W.QHBoxLayout(m); hm.setContentsMargins(24, 22, 24, 22)
        c = W.QWidget(); c.setMaximumWidth(1240); v = W.QVBoxLayout(c); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(16)
        hm.addStretch(1); hm.addWidget(c, 1000); hm.addStretch(1); rol.setWidget(m)

        h = W.QHBoxLayout(); h.setSpacing(12); v.addLayout(h)
        nome = str(self.perfil.nome).split(' ')[0].title() if self.perfil else ''; d = date.today()
        col = W.QVBoxLayout(); col.setSpacing(0); h.addLayout(col, 1)
        col.addWidget(rot(f'Olá, {nome}!' if nome else 'Olá!', 26, 700, quebra=False))
        col.addWidget(rot(f'{DIAS[d.weekday()].capitalize()}, {d.day} de {MESES[d.month - 1]}', 14, 400, FRACO, False))
        if self.perfil:
            self.b_atualizar.setObjectName('novidade'); self.b_atualizar.setStyleSheet(''); h.addWidget(self.b_atualizar, 0, Qt.AlignBottom)
        self.cb_vendedor.setItemText(0, 'Escolher no pedido'); self.cb_vendedor.setMinimumWidth(190); self.cb_vendedor.setMaximumWidth(260)
        self.cb_vendedor.currentIndexChanged.connect(lambda *_: self._visitas())
        h.addWidget(T.campo('Vendedor padrão', self.cb_vendedor), 0, Qt.AlignBottom)

        f, q = quadro('destaque', (22, 18, 22, 20), 10); v.addWidget(f)
        q.addWidget(rot('Para quem é o pedido?', 18, 700)); h = W.QHBoxLayout(); h.setSpacing(12); q.addLayout(h)
        self.busca = W.QLineEdit(); self.busca.setObjectName('busca'); self.busca.setClearButtonEnabled(True)
        self.busca.setPlaceholderText('Digite cliente, CNPJ, rede ou produto'); h.addWidget(self.busca, 1)
        b = botao('Lançar pedido', self._abrir_pedidos, 'principal'); b.setIcon(QtGui.QIcon(desenho('mais', '#fff'))); h.addWidget(b)
        self._t_busca = QtCore.QTimer(self); self._t_busca.setSingleShot(True); self._t_busca.setInterval(200)
        self._t_busca.timeout.connect(self._procurar); self.busca.textChanged.connect(lambda *_: self._t_busca.start())
        self.lbl_nada = rot('Nada encontrado. Confira o nome ou o código.', 14, 600, FRACO); q.addWidget(self.lbl_nada); self.lbl_nada.hide()
        self.lbl_rc = rot('', 18, 700); v.addWidget(self.lbl_rc); self.g_cli = Grade(290); v.addWidget(self.g_cli)
        self.lbl_rp = rot('', 18, 700); v.addWidget(self.lbl_rp); self.g_prod = Grade(290); v.addWidget(self.g_prod)

        self.inicio = W.QWidget(); i = W.QVBoxLayout(self.inicio); i.setContentsMargins(0, 0, 0, 0); i.setSpacing(16); v.addWidget(self.inicio)
        self.txt = {}; g = Numeros(205, 4); i.addWidget(g)
        g.por([self._numero('hoje', 'enviado', ROSA_E, '#fce8f0', 'Pedidos de hoje', lambda: self.rol.ensureWidgetVisible(self.q_hoje)),
               self._numero('orc', 'folha', LARA, '#fdf0de', 'Orçamentos', self._abrir_orcamento),
               self._numero('cli', 'pessoa', '#2a44c9', '#e9eeff', 'Clientes', self._abrir_clientes),
               self._numero('prod', 'caixa', VERDE, '#e2f5ee', 'Produtos e estoque', self._abrir_produtos)])
        cols = Grade(390, 2); i.addWidget(cols)
        f1, self.l_vis = self._lista('Últimas visitas', 'Clientes visitados que ainda não têm pedido hoje')
        dupla = W.QWidget(); vd = W.QVBoxLayout(dupla); vd.setContentsMargins(0, 0, 0, 0); vd.setSpacing(16)
        f2, self.l_orc = self._lista('Orçamentos em aberto', '', (('+ Novo', self._abrir_orcamento_novo), ('Ver todos', self._abrir_orcamento)))
        self.q_hoje, self.l_hoje = self._lista('Pedidos de hoje', 'Lançados pelo programa, pelo celular ou no WMC')
        vd.addWidget(f2); vd.addWidget(self.q_hoje); cols.por([f1, dupla])
        v.addStretch()
        self.setCentralWidget(cw)

    def _lateral(self):
        f = W.QFrame(); f.setObjectName('lateral'); f.setFixedWidth(226)
        v = W.QVBoxLayout(f); v.setContentsMargins(14, 16, 14, 14); v.setSpacing(4)
        if os.path.exists(A.LOGO):
            cx = W.QFrame(); cx.setObjectName('logo'); hc = W.QHBoxLayout(cx); hc.setContentsMargins(12, 9, 12, 9)
            lg = W.QLabel(); px = QtGui.QPixmap(A.LOGO).scaledToHeight(84, Qt.SmoothTransformation); px.setDevicePixelRatio(2)
            lg.setPixmap(px); lg.setAlignment(Qt.AlignCenter); hc.addWidget(lg); v.addWidget(cx)
        v.addSpacing(12)

        def item(icone, txt, cb, marcado=False):
            b = botao('  ' + txt, cb, 'nav'); b.setAccessibleName(txt); b.setIcon(QtGui.QIcon(desenho(icone, '#fff' if marcado else '#b9c5e3')))
            b.setIconSize(QtCore.QSize(20, 20)); v.addWidget(b)
            if marcado:                         # estamos sempre no Início: clicar limpa a busca
                b.setCheckable(True); b.setChecked(True); b.clicked.connect(lambda *_: b.setChecked(True))

        def risco():
            r = W.QFrame(); r.setObjectName('risco'); v.addSpacing(8); v.addWidget(r); v.addSpacing(8)
        item('casa', 'Início', lambda: (self.busca.clear(), self.rol.verticalScrollBar().setValue(0)), True)
        item('mais', 'Novo pedido', self._abrir_pedidos); item('gente', 'Vários clientes', self._abrir_varios)
        item('folha', 'Orçamentos', self._abrir_orcamento); risco()
        item('pessoa', 'Clientes', self._abrir_clientes); item('caixa', 'Produtos e estoque', self._abrir_produtos)
        if self.perfil and self.acessos:
            risco()
            if self.acessos.pode_gerenciar(self.perfil):
                item('cadeado', 'Acessos', self._abrir_acessos)
            item('chave', 'Trocar minha senha', self._trocar_senha)
        v.addStretch(); v.addWidget(self.lbl_dados); self.lbl_dados.setWordWrap(True)
        v.addWidget(rot(f'Versão {VERSAO}', 12, 400, '#aab6d6'))
        return f

    def _numero(self, k, icone, cor, fundo, titulo, cb):
        b = botao('', cb, 'num4'); b.setAccessibleName(titulo)
        h = W.QHBoxLayout(b); h.setContentsMargins(16, 12, 12, 12); h.setSpacing(13); s = selo(icone, cor, fundo); h.addWidget(s)
        c = W.QVBoxLayout(); c.setSpacing(0); h.addLayout(c, 1); c.addStretch()
        self.txt[k] = (rot('', 23, 700, quebra=False), rot('', 12, 400, FRACO, False)); t = rot(titulo, 12, 600, FRACO, False)
        for l in (t, *self.txt[k]):
            c.addWidget(l)
        c.addStretch()
        for l in (s, t, *self.txt[k]):
            l.setAttribute(Qt.WA_TransparentForMouseEvents)
        return b

    def _lista(self, titulo, sub, acoes=()):
        f, q = quadro(margem=(20, 16, 20, 14), esp=6); h = W.QHBoxLayout(); h.setSpacing(6); q.addLayout(h)
        h.addWidget(rot(titulo, 17, 700), 1)
        for t, cb in acoes:
            b = botao(t, cb, 'texto'); b.setAccessibleName(f'{titulo}: {t}'); h.addWidget(b)
        if sub:
            q.addWidget(rot(sub, 12, 400, FRACO))
        l = W.QVBoxLayout(); l.setSpacing(0); q.addLayout(l)
        return f, l

    def _linha(self, lay, titulo, sub, valor='', acao=None):
        """Uma linha das listas: título, legenda, valor e botão."""
        f = W.QFrame(); f.setObjectName('linha'); f.setStyleSheet('QFrame#linha{border:0;border-top:1px solid #e8edf5;border-radius:0}')
        h = W.QHBoxLayout(f); h.setContentsMargins(0, 9, 0, 9); h.setSpacing(10); c = W.QVBoxLayout(); c.setSpacing(1); h.addLayout(c, 1)
        c.addWidget(rot(titulo, 14, 600)); c.addWidget(rot(sub, 12, 400, FRACO))
        if valor:
            h.addWidget(rot(valor, 14, 700, A.MARINHO, False))
        if acao:
            b = botao(acao[0], acao[1], 'leve'); b.setAccessibleName(f'{acao[0]}: {titulo}'); h.addWidget(b)
        lay.addWidget(f)

    # ------------------------------------------------------------ números
    def _mostrar_data_dados(self):
        """Chamado ao abrir e depois de baixar dados novos."""
        super()._mostrar_data_dados()
        t = self._data_dados(); self.lbl_dados.setText(t[:1].upper() + t[1:])
        self.lbl_dados.setStyleSheet(f"font-size:12px;font-weight:600;color:{'#ffc46b' if 'desatualizados' in t else '#aab6d6'}")
        if self._pronta:
            self._novos_dados()

    def _novos_dados(self):
        cat = self.cat
        self._com_pedido = set()
        self._cli = {c: T._sem(f"{c} {x.get('NOME')} {x.get('FANTASIA') or ''} {x.get('REDE') or ''} {A.cnpj_cli(x)} {A._norm(A.cnpj_cli(x))}")
                     for c, x in sorted(cat.clientes.items(), key=lambda kv: kv[1].get('NOME') or '') if str(x.get('SITUACAO') or 'A') != 'I'}
        self._prod = {c: T._sem(f"{c} {x.get('PRODUTO')}") for c, x in sorted(cat.produtos.items(), key=lambda kv: kv[1].get('PRODUTO') or '')}
        mil = lambda n: f'{n:,}'.replace(',', '.')
        com = sum(1 for x in cat.produtos.values() if (A._f(x.get('ESTOQUEATUAL')) or 0) > 0)
        self._por('cli', mil(len(self._cli)), 'ativos')
        self._por('prod', mil(com), f'com estoque · {mil(len(self._prod) - com)} sem')
        self._orcamentos(); self._pedidos_hoje(); self._procurar()

    def _por(self, k, a, b):
        self.txt[k][0].setText(a); self.txt[k][1].setText(b)

    def _nome(self, c):
        return (self.cat.cliente(c) or {}).get('NOME') or f'Cliente {c}'

    def _orcamentos(self):
        limpar(self.l_orc); l = [o for o in orc_mod.listar(self.perfil) if o.get('status') != 'virou_pedido']
        self._por('orc', str(len(l)), 'em aberto · ' + A.real(sum(o.get('total') or 0 for o in l)))
        if not l:
            self.l_orc.addWidget(rot('Nenhum orçamento em aberto.', 14, 400, FRACO))
        for o in l[:4]:
            d = o.get('criado') or ''
            self._linha(self.l_orc, o.get('cliente_nome') or str(o.get('cliente')), f"{d[8:10]}/{d[5:7]} às {d[11:16]} · {o['numero']}",
                        A.real(o.get('total') or 0), ('Virar pedido', lambda n=o['numero']: self._virar(n)))
        if len(l) > 4:
            self.l_orc.addWidget(rot(f'e mais {len(l) - 4} em "Ver todos"', 12, 400, FRACO))

    # pedidos de hoje: o deste PC aparece na hora; os dos outros vêm da nuvem em 2º plano (no máximo a cada 2 min)
    def _pedidos_hoje(self):
        locais_ = [p for p in agrupar_mod._ler_local() + ((self.cat.pedidos_dia or {}).get('pedidos') or []) if agrupar_mod._vale(p)]
        self._mostrar_hoje(agrupar_mod._juntar(locais_, [p for p in self._hoje if agrupar_mod._vale(p)]))
        if self._lendo or time.monotonic() - self._t_nuvem < 120 and self._t_nuvem:
            return
        self._lendo, self._t_nuvem, res = True, time.monotonic(), {}

        def ler():
            try:
                from . import nuvem
                txt, _ = nuvem.ler(agrupar_mod.ARQ_NUVEM, timeout=8); res['l'] = agrupar_mod._do_dia(txt) if txt else []
            except Exception:
                res['l'] = None                 # sem internet: fica com o que tem
        t = threading.Thread(target=ler, daemon=True); t.start(); espera = QtCore.QTimer(self); espera.setInterval(300)

        def conferir():
            if t.is_alive():
                return
            espera.stop(); espera.deleteLater(); self._lendo = False
            if res.get('l'):
                self._hoje = res['l']; self._mostrar_hoje(agrupar_mod._juntar(locais_, self._hoje))
        espera.timeout.connect(conferir); espera.start()

    def _posso_ver(self, vend):
        """Cada um só vê o que é dos vendedores que pode usar."""
        if self.perfil is None or self.perfil.todos:
            return True
        try:
            return bool(self.perfil.pode_vendedor(int(vend)))
        except (TypeError, ValueError):
            return False

    def _mostrar_hoje(self, l):
        l = sorted((p for p in l if self._posso_ver(p.get('vend'))), key=lambda p: str(p.get('quando') or ''), reverse=True)
        self._com_pedido = {str(p.get('cli')) for p in l}; n = len(self._com_pedido)
        self._por('hoje', str(len(l)), f"em {n} cliente{'s' if n > 1 else ''}" if l else 'nenhum até agora'); limpar(self.l_hoje)
        if not l:
            self.l_hoje.addWidget(rot('Nenhum pedido lançado hoje.', 14, 400, FRACO))
        for p in l[:5]:
            quem = ' · '.join(x for x in (p.get('hora') or str(p.get('quando') or '')[11:16], agrupar_mod.nome_tipo(p.get('tipo')),
                                          EMPRESAS.get(p.get('emp'), ''), p.get('quem') or '') if x)
            self._linha(self.l_hoje, self._nome(p.get('cli')), quem, str(p.get('nro') or ''))
        if len(l) > 5:
            self.l_hoje.addWidget(rot(f'e mais {len(l) - 5}', 12, 400, FRACO))
        self._visitas()

    def _visitas(self):
        """As visitas mais novas (do vendedor padrão, se escolhido) de clientes sem pedido hoje."""
        if not self._pronta:
            return
        limpar(self.l_vis); v = self._vend(); pessoa = self.cat.pessoa_de; vis = []
        alvo = pessoa.get(str(v), str(v)) if v is not None else None
        for c, por in self.cat.visitas.items():
            if c not in self._cli or c in self._com_pedido:
                continue
            m = max(((d, x) for x, d in por.items() if self._posso_ver(x) and int(x) not in self.cat.VEND_CORINGA
                     and (alvo is None or pessoa.get(str(x), str(x)) == alvo)), default=None)
            if m:
                vis.append((*m, c))
        vis.sort(key=lambda t: t[0], reverse=True)
        if not vis:
            self.l_vis.addWidget(rot('Nenhuma visita registrada' + (' para esse vendedor.' if v is not None else '.'), 14, 400, FRACO))
        for d, x, c in vis[:8]:
            n = (date.today() - date.fromisoformat(d[:10])).days; q = 'hoje' if n <= 0 else 'ontem' if n == 1 else f'há {n} dias'
            self._linha(self.l_vis, self._nome(c), f"Visitado {q} ({d[8:10]}/{d[5:7]}) · {self._nome_vend(x)} · código {c}",
                        '', ('Novo pedido', lambda c=c: self._abrir_janela('pedido', cliente=c)))

    def _nome_vend(self, x):
        from .catalogo import nome_base
        return nome_base((self.cat.vendedor(x) or {}).get('NOME') or f'vendedor {x}').title()

    def _virar(self, numero):
        o = orc_mod.ler(numero)
        if o:
            self._abrir_janela('pedido', o['bruto'], numero)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QtCore.QEvent.ActivationChange and self.isActiveWindow() and self._pronta:
            QtCore.QTimer.singleShot(0, lambda: (self._orcamentos(), self._pedidos_hoje()))   # voltou para o menu: mostra o que mudou

    # ------------------------------------------------------------ busca
    def _procurar(self):
        t = self.busca.text(); achar = T.JanelaNova._achar; cc, pp = achar(self._cli, t), achar(self._prod, t)
        self.inicio.setVisible(not t.strip()); self.lbl_nada.setVisible(bool(t.strip()) and not cc and not pp)
        for lbl, l, nome in ((self.lbl_rc, cc, 'Clientes'), (self.lbl_rp, pp, 'Produtos')):
            lbl.setVisible(bool(l)); lbl.setText(f'{nome} ({len(l)})' + (', mostrando os 6 primeiros' if len(l) > 6 else ''))
        self.g_cli.por([self._res_cli(c) for c in cc[:6]]); self.g_prod.por([self._res_prod(c) for c in pp[:6]])

    def _acoes(self, v, ver, novo, nome):
        h = W.QHBoxLayout(); h.setSpacing(8); v.addSpacing(4); v.addLayout(h)
        a, b = botao('Ver ficha', ver), botao('Novo pedido', novo, 'por')
        a.setAccessibleName(f'Ver ficha de {nome}'); b.setAccessibleName(f'Novo pedido com {nome}'); h.addWidget(a, 1); h.addWidget(b, 1)

    def _res_cli(self, c):
        x = self.cat.cliente(c); f, v = quadro(esp=5); v.addWidget(rot(x.get('NOME') or c, 15, 700))
        rede = (x.get('REDE') or '').strip(); rede = '' if rede.upper() in ('', 'SEM REDE') else f' · {rede}'
        v.addWidget(rot(f"Código {c} · {x.get('UF') or '?'}{rede}", 12, 400, FRACO)); v.addWidget(rot(f'CNPJ {A.cnpj_cli(x) or "não informado"}', 12, 400, FRACO))
        blq = str(x.get('STATUS_FINAN') or '').upper() == 'B'
        v.addWidget(rot('✕ financeiro bloqueado' if blq else '✓ financeiro liberado', 12, 600, VERM if blq else VERDE))
        self._acoes(v, lambda: self._ficha_cliente(c), lambda: self._abrir_janela('pedido', cliente=c), x.get('NOME'))
        return f

    def _res_prod(self, c):
        x = self.cat.produto(c); f, v = quadro(esp=5); v.addWidget(rot(str(x.get('PRODUTO') or c), 15, 700)); v.addWidget(rot(str(c), 12, 400, FRACO))
        e = A._f(x.get('ESTOQUEATUAL')) or 0; h = W.QHBoxLayout(); v.addLayout(h)
        h.addWidget(rot(A.real(A._f(x.get('PRECOVENDA')) or 0), 17, 700), 1)
        h.addWidget(rot(f'✓ estoque {e:.0f}' if e > 0 else '✕ sem estoque', 13, 700, VERDE if e > 0 else VERM, False))
        self._acoes(v, lambda: self._ficha_produto(c), lambda: self._abrir_janela('pedido', produto=c), x.get('PRODUTO'))
        return f

    # ------------------------------------------------------------ consultas com o mesmo visual
    def _abrir_clientes(self):
        super()._abrir_clientes(); self._vestir('Buscar por nome, código, CNPJ ou UF', 6, 'bloqueado')

    def _abrir_produtos(self):
        super()._abrir_produtos(); self._vestir('Buscar por nome, código ou categoria', 4, '0')

    def _vestir(self, dica, col, ruim):
        w = self._janelas[-1]; w.setStyleSheet(QSS); w.busca.setObjectName('busca'); w.busca.setPlaceholderText(dica)
        w.resize(min(1120, self.width()), 720); w.tab.setAlternatingRowColors(False); w.tab.setShowGrid(False)
        w.tab.verticalHeader().setDefaultSectionSize(40); w.tab.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for c in range(2, w.tab.columnCount()):
            w.tab.setColumnWidth(c, {'UF': 60, 'CNPJ/CPF': 175, 'Categoria': 180}.get(w.tab.horizontalHeaderItem(c).text(), 130))
        antes = w._preencher

        def preencher(linhas):                  # sem estoque / bloqueado em vermelho
            antes(linhas)
            for r in range(w.tab.rowCount()):
                if w.tab.item(r, 1).text() == 'None':
                    w.tab.item(r, 1).setText('(sem nome no cadastro)')
                it = w.tab.item(r, col)
                if it.text() == ruim:
                    it.setForeground(QtGui.QColor(VERM)); ft = it.font(); ft.setBold(True); it.setFont(ft)
        w._preencher = preencher; preencher(w._linhas); w.style().unpolish(w.busca); w.style().polish(w.busca)
