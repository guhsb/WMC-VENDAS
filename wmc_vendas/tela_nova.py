# -*- coding: utf-8 -*-
"""Tela nova de pedidos (PC), em 3 passos: Clientes -> Produtos -> Revisar e enviar.

Só a APARÊNCIA é nova. Empresa, vendedor da filial, bloqueio, ICMS-ST/FCP-ST vêm do Montador e o
envio é o mesmo da tela antiga (DialogConferencia._enviar). Modelo em docs/modelo-tela-nova.

Um lançamento tem vários clientes e vários pedidos (venda, bonificação, comodato...); cada pedido
diz para quais clientes vai. Agrupar é sempre dentro do MESMO cliente.
"""
import json
import os
import threading
import webbrowser

from PySide6 import QtCore, QtGui, QtWidgets

from . import agrupar as agrupar_mod
from . import app as A
from . import espelho as espelho_mod
from . import orcamentos as orc_mod
from .agrupar import PORTADOR_DO_TIPO, nome_tipo
from .app import (LOGO, MARINHO, PADRAO_FRETE, PADRAO_PORTADOR, ROSA, DialogConferencia, DialogQuemRecebe,
                  DialogVariosPedidos, _f, _norm, _qtde, cnpj_cli, dias_visita, fmt_qtde, popular_vendedores,
                  real, salvar_dias_visita)
from .catalogo import exige_oc, nome_base
from .colunas import EMPRESAS, EMPRESAS_AUTO, FRETE, TIPOS
from .montar import Montador
from .planilha import ler as ler_excel

Qt, W = QtCore.Qt, QtWidgets
TESTE = os.environ.get('WMC_TELA_TESTE') == '1'     # versão de teste: NÃO envia nada ao WMC
REC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'recursos').replace('\\', '/')
# portador de cada tipo no WMC (TIPOSPEDIDOS.CODPORTADOR); sem portador lá = BOLETO
PORTADOR = {**PORTADOR_DO_TIPO, '5': 8, 'A': 12, 'Q': 12, 'D': 12}
FRACO, VERDE, VERM, LARA, ROSA_E = '#55617d', '#067a54', '#b91c1c', '#9a5a06', '#b4235c'
MAX_CARTOES = 12

QSS = f"""
* {{ font-family:'Segoe UI','Roboto',sans-serif; font-size:14px; color:{MARINHO}; }}
QWidget#fundo, QDialog {{ background:#eef2f7; }}
QToolTip {{ background:#fff; color:{MARINHO}; border:1px solid #cdd6e4; padding:4px; }}
QFrame#topo {{ background:#fff; border:0; border-bottom:1px solid #e1e7ef; }}
QFrame#rodape {{ background:{MARINHO}; border:0; }}
QFrame#rodape QLabel {{ color:#fff; }}
QFrame#cartao {{ background:#fff; border:1px solid #d5dde9; border-radius:16px; }}
QFrame#rosa {{ background:#fdf1f6; border:1px solid #f3c6d8; border-radius:16px; }}
QFrame#vazio {{ background:transparent; border:2px dashed #cdd6e4; border-radius:16px; }}
QFrame#azul {{ background:#edf2ff; border:1px solid #b9cbf5; border-radius:10px; }}
QFrame#cartao QLabel, QFrame#rosa QLabel, QFrame#vazio QLabel, QFrame#azul QLabel {{ background:transparent; border:0; }}
QLineEdit, QComboBox, QDateEdit, QSpinBox {{ background:#fff; border:1px solid #cdd6e4; border-radius:11px;
  padding:0 12px; min-height:40px; font-size:14px; selection-background-color:{ROSA}; selection-color:#fff; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus {{ border:2px solid #3b5bfd; padding:0 11px; }}
QAbstractSpinBox QLineEdit {{ border:0; padding:0; min-height:0; background:transparent; }}
QLineEdit#busca {{ min-height:50px; font-size:16px; background:#f6f8fc; }}
QLineEdit#falta, QComboBox#falta {{ border:2px solid {VERM}; padding:0 11px; }}
QLineEdit#num {{ font-weight:700; padding:0 4px; }}
QLineEdit#preco {{ font-weight:700; font-size:16px; padding:0 8px; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border:0; width:28px; }}
QComboBox::down-arrow, QDateEdit::down-arrow {{ image:url("{REC}/seta.png"); width:12px; height:12px; }}
QComboBox QAbstractItemView {{ background:#fff; border:1px solid #cdd6e4; selection-background-color:#fbe3ec;
  selection-color:{MARINHO}; outline:0; }}
QComboBox QAbstractItemView::item {{ min-height:30px; }}
QPushButton {{ background:#fff; color:{MARINHO}; border:1px solid #cdd6e4; border-radius:11px; padding:0 16px;
  min-height:40px; font-weight:600; }}
QPushButton:hover {{ background:#f3f6fb; border-color:#9fb0cb; }}
QPushButton:focus {{ border:2px solid #3b5bfd; }}
QPushButton:disabled {{ color:#8b97ad; }}
QPushButton#principal {{ background:{ROSA}; color:#fff; border:0; border-radius:14px; min-height:52px; padding:0 26px;
  font-size:17px; font-weight:700; }}
QPushButton#principal:hover {{ background:#c93c71; }}
QPushButton#principal:disabled {{ background:#7a3355; color:#c9a3b5; }}
QPushButton#por {{ background:{ROSA_E}; color:#fff; border:0; font-size:15px; font-weight:700; min-height:42px; }}
QPushButton#por:hover {{ background:#96194a; }}
QPushButton#mais {{ background:#fff; color:{ROSA_E}; border:2px dashed {ROSA}; border-radius:14px; min-height:48px;
  font-weight:700; }}
QPushButton#mais:hover {{ background:#fdf1f6; }}
QPushButton#escuro {{ background:transparent; color:#fff; border:1px solid #7d8cb3; border-radius:14px; min-height:50px; }}
QPushButton#escuro:hover {{ background:#22315c; }}
QPushButton#aba {{ border-radius:14px; min-height:48px; padding:0 18px; text-align:left; }}
QPushButton#aba:checked, QPushButton#passo:checked {{ background:{MARINHO}; color:#fff; border-color:{MARINHO}; }}
QPushButton#passo {{ min-height:44px; font-weight:700; }}
QPushButton#passo:disabled {{ background:#fff; color:#8b97ad; }}
QPushButton#qt {{ padding:0; min-width:40px; max-width:40px; font-size:18px; background:#fff; }}
QPushButton#x {{ background:transparent; border:0; color:{VERM}; font-size:17px; font-weight:700; padding:0;
  min-width:34px; max-width:34px; min-height:34px; max-height:34px; }}
QPushButton#x:hover {{ background:#fbdada; }}
QPushButton#perigo {{ color:{VERM}; }}
QCheckBox {{ font-weight:600; spacing:9px; background:transparent; }}
QCheckBox::indicator, QListWidget::indicator {{ width:19px; height:19px; border:2px solid #9fb0cb; border-radius:5px; background:#fff; }}
QCheckBox::indicator:checked, QListWidget::indicator:checked {{ background:#2a44c9; border-color:#2a44c9; image:url("{REC}/certo.png"); }}
QListWidget {{ background:#fff; border:1px solid #cdd6e4; border-radius:11px; outline:0; }}
QListWidget::item {{ padding:9px 10px; border-bottom:1px solid #eef2f7; color:{MARINHO}; }}
QListWidget::item:selected, QListWidget::item:hover {{ background:#fdf1f6; color:{MARINHO}; }}
QTableWidget {{ background:#fff; border:0; gridline-color:#fff; outline:0; }}
QTableWidget::item {{ padding:6px 10px; border-bottom:1px solid #e1e7ef; }}
QHeaderView::section {{ background:#fff; color:{FRACO}; padding:8px 10px; border:0; border-bottom:1px solid #cdd6e4;
  font-weight:700; font-size:12px; }}
QScrollBar:vertical {{ background:#e1e7ef; width:12px; margin:0; border-radius:6px; }}
QScrollBar::handle:vertical {{ background:#8a97ad; border-radius:6px; min-height:40px; }}
QScrollBar:horizontal {{ height:0; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height:0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background:transparent; }}
"""


# ------------------------------------------------------------------ pecinhas
def rot(txt='', tam=14, peso=400, cor=MARINHO, quebra=True):
    l = W.QLabel(txt); l.setWordWrap(quebra)
    l.setStyleSheet(f'font-size:{tam}px;font-weight:{peso};color:{cor}')
    return l


def botao(txt, ao_clicar=None, nome=None, dica=''):
    b = W.QPushButton(txt); b.setCursor(Qt.PointingHandCursor)
    if nome:
        b.setObjectName(nome)
    if dica:
        b.setToolTip(dica); b.setAccessibleName(dica)
    if ao_clicar:
        b.clicked.connect(lambda *_: ao_clicar())
    return b


def quadro(nome='cartao', margem=(18, 16, 18, 16), esp=10):
    f = W.QFrame(); f.setObjectName(nome)
    v = W.QVBoxLayout(f); v.setContentsMargins(*margem); v.setSpacing(esp)
    return f, v


def campo(rotulo, w):
    c = W.QWidget(); v = W.QVBoxLayout(c); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(3)
    v.addWidget(rot(rotulo, 12, 600, FRACO)); v.addWidget(w)
    return c


def limpar(lay):
    while lay.count():
        it = lay.takeAt(0)
        w = it.widget()
        if w:
            w.hide(); w.setParent(None); w.deleteLater()
        elif it.layout():
            limpar(it.layout())


def num_br(txt):
    """'1.234,56' -> 1234.56 ; '25.5' -> 25.5 ; vazio/ruim -> None"""
    t = str(txt or '').replace('R$', '').strip()
    if ',' in t:
        t = t.replace('.', '').replace(',', '.')
    try:
        return float(t)
    except ValueError:
        return None


def txt_preco(v):
    return real(v)[3:]


class Grade(W.QWidget):
    """Cartões lado a lado; o número de colunas acompanha a largura da janela."""
    def __init__(self, minimo=310, colunas=3):
        super().__init__()
        self.minimo, self.colunas, self._n, self.cartoes = minimo, colunas, 0, []
        self.g = W.QGridLayout(self); self.g.setContentsMargins(0, 0, 0, 0); self.g.setSpacing(14)

    def por(self, cartoes):
        limpar(self.g); self.cartoes = cartoes; self._n = 0
        self._arrumar(); self.setVisible(bool(cartoes))

    def _arrumar(self):
        n = max(1, min(self.colunas, (self.width() + 14) // (self.minimo + 14)))
        if n == self._n:
            return
        self._n = n
        while self.g.count():
            self.g.takeAt(0)
        for i, c in enumerate(self.cartoes):
            self.g.addWidget(c, i // n, i % n, Qt.AlignTop); c.show()
        for i in range(self.colunas):
            self.g.setColumnStretch(i, 1 if i < n else 0)

    def resizeEvent(self, e):
        super().resizeEvent(e); self._arrumar()


class Qtde(W.QWidget):
    """−  [ 12 ]  +"""
    mudou = QtCore.Signal(float)

    def __init__(self, valor=1, nome=''):
        super().__init__()
        h = W.QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(4)
        self.v = float(valor)
        self.ed = W.QLineEdit(fmt_qtde(valor)); self.ed.setObjectName('num'); self.ed.setFixedWidth(62)
        self.ed.setAlignment(Qt.AlignCenter); self.ed.setAccessibleName(f'Quantidade de {nome}')
        self.ed.setValidator(QtGui.QRegularExpressionValidator(QtCore.QRegularExpression(r'^\d{0,7}([.,]\d{0,3})?$')))
        self.ed.textEdited.connect(self._digitou); self.ed.editingFinished.connect(self._saiu)
        h.addWidget(botao('−', lambda: self._soma(-1), 'qt', f'Diminuir {nome}'))
        h.addWidget(self.ed); h.addWidget(botao('+', lambda: self._soma(1), 'qt', f'Aumentar {nome}'))

    def valor(self):
        return _qtde(self.ed.text())

    def _digitou(self, t):
        q = _qtde(t)
        if q:
            self.v = q; self.mudou.emit(q)

    def _saiu(self):
        if not self.valor():          # apagou e saiu: volta o que estava
            self.ed.setText(fmt_qtde(self.v))

    def _soma(self, d):
        self.v = max(1.0, self.v + d); self.ed.setText(fmt_qtde(self.v)); self.mudou.emit(self.v)


class Dias(W.QLineEdit):
    """Campo de 1 a 180 dias."""
    def __init__(self, n):
        super().__init__(str(n)); self.setObjectName('num'); self.setFixedWidth(62); self.setAlignment(Qt.AlignCenter)
        self.setValidator(QtGui.QRegularExpressionValidator(QtCore.QRegularExpression(r'^\d{0,3}$')))
        self.setAccessibleName('Quantos dias a visita conta'); self.setValue(n)
        self.editingFinished.connect(lambda: self.setValue(self.value()))

    def value(self):
        return max(1, min(180, int(self.text() or self._n)))

    def setValue(self, n):
        self._n = n; self.setText(str(n))


class DialogTipo(W.QDialog):
    def __init__(self, pai):
        super().__init__(pai)
        self.setWindowTitle('Adicionar pedido'); self.setStyleSheet(QSS); self.tipo = None
        v = W.QVBoxLayout(self); v.setContentsMargins(24, 22, 24, 22); v.setSpacing(14)
        v.addWidget(rot('O que mais vai para o cliente?', 20, 700)); v.addWidget(rot('Escolha o tipo do novo pedido', 14, 400, FRACO))
        g = W.QGridLayout(); g.setSpacing(10); v.addLayout(g)
        ordem = ['V', 'B', 'C', 'P'] + [t for t in TIPOS if t not in 'VBCP']
        for i, t in enumerate(ordem):
            b = botao(TIPOS[t], lambda tt=t: self._foi(tt)); b.setMinimumSize(210, 56)
            g.addWidget(b, i // 2, i % 2)
        v.addWidget(botao('Cancelar', self.reject), 0, Qt.AlignLeft)

    def _foi(self, t):
        self.tipo = t; self.accept()


class DialogTrocar(W.QDialog):
    def __init__(self, pai, nome):
        super().__init__(pai)
        self.tela, self.novo = pai, None
        self.setWindowTitle('Trocar cliente'); self.setStyleSheet(QSS); self.resize(640, 520)
        v = W.QVBoxLayout(self); v.setContentsMargins(24, 22, 24, 22); v.setSpacing(12)
        v.addWidget(rot(f'Trocar {nome} por quem?', 20, 700))
        v.addWidget(rot('Os produtos já lançados continuam no pedido.', 14, 400, FRACO))
        self.ed = W.QLineEdit(); self.ed.setObjectName('busca'); self.ed.setPlaceholderText('Nome, código, rede ou CNPJ')
        self.ed.textChanged.connect(self._buscar); v.addWidget(self.ed)
        self.lista = W.QListWidget(); v.addWidget(self.lista, 1)
        self.lista.itemActivated.connect(self._foi); self.lista.itemClicked.connect(self._foi)
        v.addWidget(botao('Cancelar', self.reject), 0, Qt.AlignLeft)
        self.ed.setFocus()

    def _buscar(self, t):
        self.lista.clear()
        for c in self.tela._achar_clientes(t)[:40]:
            cli = self.tela.cat.cliente(c)
            it = W.QListWidgetItem(f"{c} — {cli.get('NOME')}  ·  {cli.get('UF') or '?'}  ·  {cnpj_cli(cli)}")
            it.setData(Qt.UserRole, c); self.lista.addItem(it)

    def _foi(self, it):
        self.novo = it.data(Qt.UserRole); self.accept()


# ------------------------------------------------------------------ a tela
class JanelaNova(W.QMainWindow):
    _achou_dia = QtCore.Signal(object, object)

    def __init__(self, catalogo, regras, vendedor_padrao=None, perfil=None, menu=None):
        super().__init__()
        self.cat, self.regras, self.perfil, self.menu = catalogo, regras, perfil, menu
        self.vend_padrao = vendedor_padrao
        self.montador = Montador(self.cat, self.regras)
        self.clientes = {}          # {cód: {'vend', 'oc', 'agrupar'}} na ordem em que entraram
        self.peds = []; self._prox = 1; self.ativo = None
        self.hoje = {}              # {cód: [pedidos de hoje]}
        self._visto = set()         # clientes já consultados em 'pedidos de hoje'
        self.foram = {}             # {(id do pedido, cliente, empresa): pedido enviado}: nunca manda 2x
        self.orcs = {}              # {(id do pedido, cliente): nº do orçamento}
        self.montados = []; self._salvo = None; self._fim = False
        self._novo_ped('V', [])
        self._indice()
        self.setWindowTitle('WMC Vendas — Pedidos (Freedom)' + ('  ·  TESTE, não envia' if TESTE else ''))
        tela = QtGui.QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(1280, tela.width() - 40), min(860, tela.height() - 60))
        self.setMinimumSize(min(1020, tela.width() - 40), min(560, tela.height() - 60)); self.setStyleSheet(QSS)
        self._t = QtCore.QTimer(self); self._t.setSingleShot(True); self._t.setInterval(120)
        self._t.timeout.connect(self._recalcular)
        self._achou_dia.connect(self._chegou_dia)
        self._montar_tela(); self._atalhos()
        self._salvo = self._assinatura()
        self.ir(1)

    # -------------------------------------------------------------- dados de busca
    def _indice(self):
        self._txt_cli = {}
        for c, v in sorted(self.cat.clientes.items(), key=lambda kv: kv[1].get('NOME') or ''):
            if str(v.get('SITUACAO') or 'A') != 'I':
                self._txt_cli[c] = _sem(f"{c} {v.get('NOME')} {v.get('FANTASIA') or ''} {v.get('REDE') or ''} "
                                        f"{v.get('UF') or ''} {cnpj_cli(v)} {_norm(cnpj_cli(v))}")
        self._txt_prod = {c: _sem(f"{c} {v.get('PRODUTO')}") for c, v in
                          sorted(self.cat.produtos.items(), key=lambda kv: kv[1].get('PRODUTO') or '')}
        self.modelo_vend = QtGui.QStandardItemModel(self)     # um só para todos os clientes (fica leve)
        cb = W.QComboBox(); popular_vendedores(cb, self.cat, self.perfil, 'Escolha o vendedor')
        for i in range(cb.count()):
            it = QtGui.QStandardItem(cb.itemText(i)); it.setData(cb.itemData(i), Qt.UserRole); self.modelo_vend.appendRow(it)
        self.vends = [cb.itemData(i) for i in range(1, cb.count())]

    @staticmethod
    def _achar(indice, texto):
        pal = _sem(texto).split()
        if not pal:
            return []
        achou = [c for c, t in indice.items() if all(p in t for p in pal)]
        exato = [c for c in achou if c.lower() == texto.strip().lower()]     # código exato vem primeiro
        return exato + [c for c in achou if c not in exato]

    def _achar_clientes(self, t):
        return [c for c in self._achar(self._txt_cli, t) if c not in self.clientes]

    # -------------------------------------------------------------- moldura
    def _montar_tela(self):
        cw = W.QWidget(); cw.setObjectName('fundo'); self.setCentralWidget(cw)
        ext = W.QVBoxLayout(cw); ext.setContentsMargins(0, 0, 0, 0); ext.setSpacing(0)
        topo = W.QFrame(); topo.setObjectName('topo'); h = W.QHBoxLayout(topo)
        h.setContentsMargins(22, 10, 22, 10); h.setSpacing(8)
        if os.path.exists(LOGO):
            lg = W.QLabel(); lg.setPixmap(QtGui.QPixmap(LOGO).scaledToHeight(38, Qt.SmoothTransformation))
            h.addWidget(lg); h.addSpacing(16)
        self.b_passos = []
        for n, t in enumerate(('1. Clientes', '2. Produtos', '3. Revisar e enviar'), 1):
            b = botao(t, lambda k=n: self.ir(k), 'passo'); b.setCheckable(True); h.addWidget(b); self.b_passos.append(b)
        h.addStretch()
        h.addWidget(botao('Modelo de Excel', self._modelo_excel)); h.addWidget(botao('Importar Excel', self._importar_excel))
        h.addWidget(botao('Orçamentos', lambda: self.menu and self.menu._abrir_orcamento()))
        ext.addWidget(topo)
        if TESTE:
            f = rot('VERSÃO DE TESTE: pode clicar em tudo, nada é enviado ao WMC.', 13, 700, '#854a00')
            f.setAlignment(Qt.AlignCenter); f.setStyleSheet(f.styleSheet() + ';background:#fdeccf;padding:6px'); ext.addWidget(f)
        self.pilha = W.QStackedWidget(); ext.addWidget(self.pilha, 1)
        self._passo1(); self._passo2(); self._passo3()
        ext.addWidget(self._rodape())

    def _pagina(self):
        """Página que rola, com o conteúdo centralizado (máx. 1120 px)."""
        r = W.QScrollArea(); r.setWidgetResizable(True); r.setFrameShape(W.QFrame.NoFrame)
        r.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); r.setStyleSheet('QScrollArea{background:#eef2f7;border:0}')
        m = W.QWidget(); m.setObjectName('fundo'); h = W.QHBoxLayout(m); h.setContentsMargins(22, 20, 22, 22)
        c = W.QWidget(); c.setMaximumWidth(1120); v = W.QVBoxLayout(c); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(14)
        h.addStretch(1); h.addWidget(c, 1000); h.addStretch(1)
        r.setWidget(m); self.pilha.addWidget(r)
        return v

    def _rodape(self):
        f = W.QFrame(); f.setObjectName('rodape'); h = W.QHBoxLayout(f)
        h.setContentsMargins(22, 12, 22, 12); h.setSpacing(22); self.tot = {}
        for k, t, tam in (('it', 'Itens · quantidade', 15), ('prod', 'Produtos', 15), ('st', 'ICMS-ST', 15),
                          ('fcp', 'FCP-ST', 15), ('total', 'Total com impostos', 23)):
            c = W.QVBoxLayout(); c.setSpacing(0); c.addStretch()
            a = rot(t, 12, 400, '#c5cee3', False); b = rot('', tam, 700, '#ffffff', False)
            c.addWidget(a); c.addWidget(b); h.addLayout(c); self.tot[k] = b
        self.tot['total'].setToolTip('ICMS-ST e FCP-ST estimados pelas regras do ERP')
        h.addStretch()
        self.b_orc = botao('Salvar orçamento', self._salvar_orcamento, 'escuro')
        self.b_volta = botao('Voltar', lambda: self.ir(self.passo - 1), 'escuro')
        self.b_vai = botao('Continuar', self._avancar, 'principal')
        for b in (self.b_orc, self.b_volta, self.b_vai):
            h.addWidget(b)
        h.setSpacing(12)
        return f

    def _atalhos(self):
        def foco(p, ed):
            self.ir(p)
            if self.passo == p:
                ed.setFocus(); ed.selectAll()
        QtGui.QShortcut(QtGui.QKeySequence('F3'), self, activated=lambda: foco(1, self.ed_cli))
        QtGui.QShortcut(QtGui.QKeySequence('F2'), self, activated=lambda: foco(2, self.ed_prod))
        for k in ('Ctrl+Return', 'Ctrl+Enter'):
            QtGui.QShortcut(QtGui.QKeySequence(k), self, activated=self._avancar)

    # -------------------------------------------------------------- navegação
    def _falta1(self):
        """O que impede de sair do passo 1 ('' = pode)."""
        if not self.clientes:
            return 'Adicione pelo menos um cliente.'
        nome = lambda c: (self.cat.cliente(c) or {}).get('NOME') or c
        sv = [nome(c) for c, d in self.clientes.items() if d['vend'] is None]
        so = [nome(c) for c, d in self.clientes.items() if exige_oc(self.cat.cliente(c) or {}) and not d['oc'].strip()]
        def lista(l):
            return ', '.join(l[:4]) + (f' e mais {len(l) - 4}' if len(l) > 4 else '')
        return '   '.join(x for x in ('Escolha o vendedor de: ' + lista(sv) if sv else '',
                                      'Preencha a OC (obrigatória) de: ' + lista(so) if so else '') if x)

    def ir(self, p):
        p = max(1, min(3, p))
        if p > 1 and self._falta1():
            p = 1
        self.passo = p; self.pilha.setCurrentIndex(p - 1)
        if p == 1:
            self._mostrar_clientes()
        elif p == 2:
            self._mostrar_ped()
        else:
            self._consultar_dia(True); self.montados = self._montar_tudo(); self._mostrar_revisao()
        self.pilha.currentWidget().verticalScrollBar().setValue(0)
        self.b_volta.setVisible(p > 1)
        self._recalcular()
        (self.ed_cli if p == 1 else self.ed_prod if p == 2 else self.b_vai).setFocus()

    def _avancar(self):
        if self.b_vai.isEnabled():
            self._enviar() if self.passo == 3 else self.ir(self.passo + 1)

    def _botoes(self):
        falta = self._falta1()
        for i, b in enumerate(self.b_passos, 1):
            b.setChecked(i == self.passo); b.setEnabled(i == 1 or not falta)
        self.lbl_falta.setText(falta); self.box_falta.setVisible(bool(falta) and bool(self.clientes))
        n = len(self._a_enviar())
        if self.passo == 3:
            self.b_vai.setText(('Enviar 1 pedido' if n == 1 else f'Enviar {n} pedidos')); self.b_vai.setEnabled(n > 0)
        else:
            self.b_vai.setText('Continuar'); self.b_vai.setEnabled(not falta)
        self.b_orc.setEnabled(any(p['itens'] and p['clis'] for p in self.peds)); self.b_esp.setEnabled(self.b_orc.isEnabled())

    # ============================================================== passo 1: clientes
    def _passo1(self):
        v = self._pagina()
        v.addWidget(rot('Para quem é o pedido?', 25, 700))
        f, q = quadro(); v.addWidget(f)
        h = W.QHBoxLayout(); q.addLayout(h); h.addWidget(rot('Adicionar cliente', 18, 700)); h.addStretch()
        h.addWidget(rot('Visita conta', 13, 400, FRACO, False))
        self.sp_dias = Dias(dias_visita())
        self.sp_dias.editingFinished.connect(self._mudou_dias); h.addWidget(self.sp_dias)
        h.addWidget(rot('dias', 13, 400, FRACO, False))
        h = W.QHBoxLayout(); q.addLayout(h); h.setSpacing(10)
        self.ed_cli = W.QLineEdit(); self.ed_cli.setObjectName('busca'); self.ed_cli.setClearButtonEnabled(True)
        self.ed_cli.setPlaceholderText('Digite o nome, código, rede ou CNPJ do cliente (F3)')
        self._t_cli = QtCore.QTimer(self); self._t_cli.setSingleShot(True); self._t_cli.setInterval(180)
        self._t_cli.timeout.connect(self._buscar_cli)
        self.ed_cli.textChanged.connect(lambda *_: self._t_cli.start()); self.ed_cli.returnPressed.connect(self._enter_cli)
        h.addWidget(self.ed_cli, 1)
        b = botao('Escolher vários de uma vez', self._varios, None, 'Lista com filtro por rede, marcar todos e um vendedor para todos')
        b.setMinimumHeight(52); h.addWidget(b)
        self.lbl_cli = rot('', 14, 600, FRACO); q.addWidget(self.lbl_cli); self.lbl_cli.hide()
        self.g_ach_cli = Grade(); v.addWidget(self.g_ach_cli)
        self.lbl_ncli = rot('', 18, 700); v.addWidget(self.lbl_ncli)
        self.box_falta, q = quadro(margem=(14, 10, 14, 10)); self.lbl_falta = rot('', 14, 700, '#854a00'); q.addWidget(self.lbl_falta)
        self.box_falta.setStyleSheet('QFrame#cartao{background:#fdf0df;border:1px solid #f0c38a}'); v.addWidget(self.box_falta)
        self.vazio_cli, q = quadro('vazio'); q.addWidget(rot('Nenhum cliente ainda. Busque ali em cima e clique em Adicionar.', 14, 400, FRACO))
        v.addWidget(self.vazio_cli)
        self.g_cli = Grade(); v.addWidget(self.g_cli); v.addStretch()

    def _info_cli(self, c):
        cli = self.cat.cliente(c) or {}
        rede = (cli.get('REDE') or '').strip(); rede = '' if rede.upper() in ('', 'SEM REDE') else rede
        lst = self.cat.lista_do_cliente(c)
        return cli, [x for x in (f"Código {c} · {cli.get('UF') or '?'}" + (f' · {rede}' if rede else ''),
                                 f'CNPJ {cnpj_cli(cli)}' if cnpj_cli(cli) else '')], \
            (self.cat.nome_lista(lst) if lst is not None else 'Sem lista: preço de venda do sistema')

    def _visita(self, c, vend):
        """(texto, cor, visitou?) com a data. vend None = fala do vendedor do cadastro, que perdeu a venda."""
        sug = self.cat.vendedor_do_cliente(c)
        quem = ''
        if vend is None:
            if sug is None:
                return 'Cliente sem vendedor certo no cadastro: escolha', VERM, False
            vend = sug; quem = (nome_base((self.cat.vendedor(sug) or {}).get('NOME')) or str(sug)).split(' ')[0].title() + ': '
        if int(vend) in self.cat.VEND_CORINGA:
            return 'Este código não faz visita', FRACO, True
        dias = self.sp_dias.value() if hasattr(self, 'sp_dias') else dias_visita()
        d, ult = self.cat.dias_sem_visita(c, vend), self.cat.ultima_visita(c, vend)
        if d is not None and d <= dias:
            return f'✓ {quem}visitou em {ult:%d/%m} ' + ('(hoje)' if d == 0 else f'(há {d} dia{"s" if d > 1 else ""})'), VERDE, True
        return (f'✕ {quem}não visitou em {dias} dias' + (f' (última {ult:%d/%m})' if ult else '')
                + '. Perde a venda: escolha o RESGATE ou o gestor'), VERM, False

    def _vend_auto(self, c):
        """Vendedor do cadastro, se liberado e se visitou no período; senão em branco (a pessoa escolhe)."""
        v = self.cat.vendedor_do_cliente(c)
        if v is None or v not in self.vends:
            v = self.vend_padrao if self.vend_padrao in self.vends else None
        return v if v is not None and self._visita(c, v)[2] else None

    def _buscar_cli(self):
        t = self.ed_cli.text(); achou = self._achar_clientes(t)
        ja = [c for c in self._achar(self._txt_cli, t) if c in self.clientes]
        self.lbl_cli.setText('' if not t.strip() else
                             ('Este cliente já está no pedido.' if ja and not achou else 'Nenhum cliente encontrado. Confira o nome ou o código.')
                             if not achou else (f'Mostrando {MAX_CARTOES} de {len(achou)}. Digite mais para achar o certo.'
                                                if len(achou) > MAX_CARTOES else ''))
        self.lbl_cli.setVisible(bool(self.lbl_cli.text()))
        cards = []
        for c in achou[:MAX_CARTOES]:
            f, v = quadro(esp=6); cli, linhas, _l = self._info_cli(c)
            v.addWidget(rot(cli.get('NOME') or c, 15, 700))
            for x in linhas:
                v.addWidget(rot(x, 12, 400, FRACO))
            sug = self.cat.vendedor_do_cliente(c)
            v.addWidget(rot((self.cat.vendedor(sug) or {}).get('NOME') or 'Sem vendedor certo no cadastro', 12, 600))
            if sug is not None:
                tx, cor, _ = self._visita(c, sug); v.addWidget(rot(tx.split('. Perde')[0], 12, 600, cor))
            if str(cli.get('STATUS_FINAN') or '').upper() == 'B':
                v.addWidget(rot('✕ financeiro bloqueado', 12, 700, VERM))
            v.addSpacing(4); v.addWidget(botao('+ Adicionar', lambda cc=c: self.por_cliente(cc), 'por', f"Adicionar {cli.get('NOME')}"))
            cards.append(f)
        self.g_ach_cli.por(cards)

    def _enter_cli(self):
        t = self.ed_cli.text().strip(); achou = self._achar_clientes(t)
        if achou and (len(achou) == 1 or achou[0].lower() == t.lower()):
            self.por_cliente(achou[0])
        else:
            self._buscar_cli()

    def por_cliente(self, c, vend=None, oc=''):
        c = str(c)
        if c in self.clientes or not self.cat.cliente(c):
            return
        self.clientes[c] = {'vend': vend if vend is not None else self._vend_auto(c), 'oc': oc or '', 'agrupar': True}
        self.peds[0]['clis'].append(c)
        self.ed_cli.clear(); self._t_cli.stop(); self._buscar_cli()
        self._mostrar_clientes(); self._consultar_dia(); self._mexeu(); self.ed_cli.setFocus()

    def tirar_cliente(self, c):
        self.clientes.pop(c, None)
        for p in self.peds:
            p['clis'] = [x for x in p['clis'] if x != c]
        self._mostrar_clientes(); self._mexeu()

    def trocar_cliente(self, c, novo=None):
        if novo is None:
            d = DialogTrocar(self, (self.cat.cliente(c) or {}).get('NOME'))
            if d.exec() != W.QDialog.Accepted:
                return
            novo = d.novo
        if not self.cat.cliente(novo) or novo in self.clientes:
            return
        self.clientes = {(novo if k == c else k): ({'vend': self._vend_auto(novo), 'oc': '', 'agrupar': True} if k == c else d)
                         for k, d in self.clientes.items()}
        for p in self.peds:
            p['clis'] = [novo if x == c else x for x in p['clis']]
        self._mostrar_clientes(); self._consultar_dia(); self._mexeu()

    def _varios(self):
        d = DialogVariosPedidos(self.cat, self.perfil, {c: (x['vend'], x['oc']) for c, x in self.clientes.items()}, self)
        d.setWindowTitle('Escolher vários clientes')
        if d.exec() != W.QDialog.Accepted:
            return
        self.sp_dias.setValue(dias_visita()); self._receber_varios(d.dados())

    def _receber_varios(self, novos):
        for c in [c for c in self.clientes if c not in novos]:
            self.clientes.pop(c)
            for p in self.peds:
                p['clis'] = [x for x in p['clis'] if x != c]
        for c, (vend, oc) in novos.items():
            if c not in self.clientes:
                self.peds[0]['clis'].append(c)
            self.clientes[c] = {'agrupar': True, **self.clientes.get(c, {}), 'vend': vend, 'oc': oc}
        self._mostrar_clientes(); self._consultar_dia(); self._mexeu()

    def _mudou_dias(self):
        n = self.sp_dias.value()
        if n != dias_visita():
            salvar_dias_visita(n)
            for c, d in self.clientes.items():
                if d['vend'] is None:
                    d['vend'] = self._vend_auto(c)
            self._buscar_cli(); self._mostrar_clientes(); self._mexeu()

    def _mostrar_clientes(self):
        n = len(self.clientes)
        self.lbl_ncli.setText(f'Já no pedido ({n})'); self.vazio_cli.setVisible(not n)
        self.g_cli.por([self._cartao_cli(c) for c in self.clientes])

    def _cartao_cli(self, c):
        d = self.clientes[c]; cli, linhas, lista = self._info_cli(c)
        f, v = quadro('rosa', esp=6)
        h = W.QHBoxLayout(); v.addLayout(h); h.addWidget(rot(cli.get('NOME') or c, 15, 700), 1)
        h.addWidget(botao('✕', lambda: self.tirar_cliente(c), 'x', f"Tirar {cli.get('NOME')}"), 0, Qt.AlignTop)
        for x in linhas:
            v.addWidget(rot(x, 12, 400, FRACO))
        v.addWidget(rot('💲 ' + lista, 12, 400, FRACO))
        bloq = str(cli.get('STATUS_FINAN') or '').upper() == 'B'
        v.addWidget(rot('✕ financeiro bloqueado' if bloq else '✓ financeiro liberado', 12, 600, VERM if bloq else VERDE))
        cb = W.QComboBox(); cb.setModel(self.modelo_vend); cb.setMinimumWidth(10)
        cb.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon); cb.setAccessibleName(f"Vendedor de {cli.get('NOME')}")
        cb.setCurrentIndex(max(0, cb.findData(d['vend'])) if d['vend'] is not None else 0)
        vis = rot('', 12, 600)

        def pinta():
            tx, cor, _ = self._visita(c, d['vend'])
            vis.setText(tx); vis.setStyleSheet(f'font-size:12px;font-weight:600;color:{cor}')
            _nome(cb, 'falta' if d['vend'] is None else '')

        def mudou(_i):
            d['vend'] = cb.currentData(); pinta(); self._mexeu()
        cb.currentIndexChanged.connect(mudou); pinta()
        v.addWidget(campo('Vendedor', cb)); v.addWidget(vis)
        exige = exige_oc(cli)
        oc = W.QLineEdit(d['oc']); oc.setPlaceholderText('Nº da OC (obrigatória)' if exige else 'Nº da OC, se tiver')
        oc.setAccessibleName(f"OC de {cli.get('NOME')}")

        def mudou_oc(t):
            d['oc'] = t; _nome(oc, 'falta' if exige and not t.strip() else ''); self._mexeu()
        oc.textChanged.connect(mudou_oc); _nome(oc, 'falta' if exige and not d['oc'].strip() else ''); v.addWidget(oc)
        if self.hoje.get(c):
            v.addWidget(self._caixa_agrupar(c))
        v.addSpacing(2); v.addWidget(botao('Trocar cliente', lambda: self.trocar_cliente(c)))
        return f

    def _caixa_agrupar(self, c):
        a, q = quadro('azul', (12, 8, 12, 8), 2)
        ck = W.QCheckBox('Já teve pedido hoje: agrupar'); ck.setChecked(self.clientes[c]['agrupar']); q.addWidget(ck)
        for x in self.hoje[c][:4]:
            q.addWidget(rot(agrupar_mod.descrever(x), 12, 400, '#1d3f77'))

        def mudou(on):
            self.clientes[c]['agrupar'] = on; self._mexeu()
        ck.toggled.connect(mudou)
        return a

    # ---- pedidos de hoje (2º plano ao adicionar; na hora ao revisar)
    def _consultar_dia(self, na_hora=False):
        alvo = [c for c in self.clientes if na_hora or c not in self._visto]
        if not alvo:
            return
        self._visto.update(alvo)

        def rodar():
            try:
                from .envio import Enviador
                env = Enviador(self.cat, timeout=8)
                return agrupar_mod.de_hoje(alvo, self.cat, existe=lambda i, v: env.numero_oficial(i, v) is not None)
            except Exception:
                return None                 # sem internet: segue com o que já sabe
        if na_hora:
            W.QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                r = rodar()
            finally:
                W.QApplication.restoreOverrideCursor()
            if r is not None:
                self._guardar_dia(alvo, r)
        else:
            def fundo():
                r = rodar()
                try:
                    self._achou_dia.emit(alvo, r)
                except RuntimeError:
                    pass                    # a janela já foi fechada
            threading.Thread(target=fundo, daemon=True).start()

    def _guardar_dia(self, alvo, r):
        meus = {str(p['enviado']) for p in self.foram.values()}      # os deste lançamento já se citam sozinhos
        for c in alvo:
            self.hoje[c] = [x for x in r.get(str(c), []) if str(x.get('nro')) not in meus]

    def _chegou_dia(self, alvo, r):
        if r is None:
            return
        self._guardar_dia(alvo, r)
        # não redesenha enquanto a pessoa digita num cartão de cliente
        if self.passo == 1 and any(self.hoje.get(c) for c in alvo) and not self.g_cli.isAncestorOf(W.QApplication.focusWidget() or self):
            self._mostrar_clientes()

    # ============================================================== passo 2: produtos
    def _novo_ped(self, tipo, clis):
        p = {'id': self._prox, 'tipo': tipo, 'clis': list(clis), 'itens': [], 'empresa_topo': None, 'cpagto': None,
             'portador': str(PORTADOR.get(tipo, PADRAO_PORTADOR)), 'frete': PADRAO_FRETE,
             'entrega': QtCore.QDate.currentDate().toString('yyyy-MM-dd'), 'desconto': 0.0, 'rendimento': 1, 'obs': ''}
        self._prox += 1; self.peds.append(p); self.ativo = p
        return p

    def _passo2(self):
        v = self._pagina()
        v.addWidget(rot('O que vai em cada pedido?', 25, 700))
        self.abas = W.QHBoxLayout(); self.abas.setSpacing(10); v.addLayout(self.abas)
        h = W.QHBoxLayout(); h.setSpacing(10); v.addLayout(h)
        h.addWidget(rot('Tipo', 14, 400, MARINHO, False))
        self.cb_tipo = W.QComboBox(); self.cb_tipo.setMinimumWidth(210)
        for k, t in TIPOS.items():
            self.cb_tipo.addItem(t, k)
        self.cb_tipo.activated.connect(self._mudou_tipo); h.addWidget(self.cb_tipo)
        self.lbl_quem = rot('', 14); h.addWidget(self.lbl_quem, 1)
        self.b_quem = botao('Escolher clientes', self._mudar_quem); h.addWidget(self.b_quem)
        self.b_tira_ped = botao('Remover este pedido', self._tirar_ped, 'perigo'); h.addWidget(self.b_tira_ped)
        f, q = quadro(); v.addWidget(f); q.addWidget(rot('Adicionar produto', 18, 700))
        h = W.QHBoxLayout(); h.setSpacing(10); q.addLayout(h)
        self.ed_prod = W.QLineEdit(); self.ed_prod.setObjectName('busca'); self.ed_prod.setClearButtonEnabled(True)
        self.ed_prod.setPlaceholderText('Digite o código ou o nome do produto (F2)')
        self._t_prod = QtCore.QTimer(self); self._t_prod.setSingleShot(True); self._t_prod.setInterval(180)
        self._t_prod.timeout.connect(self._buscar_prod); self.max_prod = MAX_CARTOES; self.ver_todos = False
        self.ed_prod.textChanged.connect(self._digitou_prod); self.ed_prod.returnPressed.connect(self._enter_prod)
        h.addWidget(self.ed_prod, 1)
        self.b_todos = botao('Ver todos os produtos', self._todos); self.b_todos.setMinimumHeight(52); h.addWidget(self.b_todos)
        self.lbl_prod = rot('', 14, 700, VERDE); q.addWidget(self.lbl_prod); self.lbl_prod.hide()
        self.lbl_esc = rot('Escolha e adicione', 18, 700); v.addWidget(self.lbl_esc)
        self.g_ach = Grade(); v.addWidget(self.g_ach)
        self.b_mais = botao('Mostrar mais produtos', self._mais_prod); v.addWidget(self.b_mais, 0, Qt.AlignLeft)
        self.lbl_nit = rot('', 18, 700); v.addWidget(self.lbl_nit)
        self.vazio, q = quadro('vazio'); q.addWidget(rot('Nenhum produto ainda. Busque ali em cima e clique em Adicionar.', 14, 400, FRACO)); v.addWidget(self.vazio)
        self.g_it = Grade(); v.addWidget(self.g_it); v.addStretch()

    def _quem(self, p):
        n = len(p['clis'])
        if n > 1 and n == len(self.clientes):
            return f'todos os {n} clientes'
        nomes = [(self.cat.cliente(c) or {}).get('NOME') or c for c in p['clis']]
        return (', '.join(nomes[:3]) + (f' e mais {n - 3}' if n > 3 else '')) or 'nenhum cliente'

    def _mostrar_ped(self):
        p = self.ativo; limpar(self.abas)
        for x in self.peds:
            n, c = len(x['itens']), len(x['clis'])
            b = botao(f"{nome_tipo(x['tipo'])}\n{n} {'item' if n == 1 else 'itens'} · {c} cliente{'' if c == 1 else 's'}",
                      lambda y=x: self._ativar(y), 'aba')
            b.setCheckable(True); b.setChecked(x is p); self.abas.addWidget(b)
        self.abas.addWidget(botao('+ Adicionar pedido', self.adicionar_pedido, 'mais')); self.abas.addStretch()
        self.cb_tipo.setCurrentIndex(self.cb_tipo.findData(p['tipo']))
        self.lbl_quem.setText('Vai para: ' + self._quem(p))
        self.b_quem.setVisible(len(self.clientes) > 1); self.b_tira_ped.setVisible(len(self.peds) > 1)
        self._buscar_prod(); self._mostrar_itens()

    def _ativar(self, p):
        self.ativo = p; self._dizer(''); self.ed_prod.clear(); self._mostrar_ped(); self._mexeu(); self.ed_prod.setFocus()

    def adicionar_pedido(self, tipo=None, clis=None):
        if tipo is None:
            d = DialogTipo(self)
            if d.exec() != W.QDialog.Accepted:
                return
            tipo = d.tipo
        if clis is None:
            clis = list(self.clientes)
            if len(clis) > 1:
                clis = self._perguntar_quem(tipo, clis)
                if clis is None:
                    return
        self._novo_ped(tipo, clis); self._dizer(''); self.ed_prod.clear(); self.ir(2)

    def _perguntar_quem(self, tipo, marcados):
        d = DialogQuemRecebe(self.cat, {c: None for c in self.clientes}, nome_tipo(tipo), self)
        for it in d._itens():
            it.setCheckState(Qt.Checked if it.data(Qt.UserRole) in marcados else Qt.Unchecked)
        d._contar()
        return [c for c in d.dados()] if d.exec() == W.QDialog.Accepted else None

    def _mudar_quem(self):
        r = self._perguntar_quem(self.ativo['tipo'], self.ativo['clis'])
        if r is not None:
            self.ativo['clis'] = r; self._mostrar_ped(); self._mexeu()

    def _mudou_tipo(self, _i):
        p = self.ativo; p['tipo'] = self.cb_tipo.currentData()
        p['portador'] = str(PORTADOR.get(p['tipo'], PADRAO_PORTADOR)); self._mostrar_ped(); self._mexeu()

    def _tirar_ped(self):
        p = self.ativo
        if p['itens'] and W.QMessageBox.question(self, 'Remover pedido', f"Remover o pedido de {nome_tipo(p['tipo'])} com "
                                                 f"{len(p['itens'])} produto(s)?") != W.QMessageBox.Yes:
            return
        self.peds.remove(p); self.ativo = self.peds[0]; self._mostrar_ped(); self._mexeu()

    # ---- preço e empresa de cada produto, por cliente
    def _contrib(self, c):
        return str((self.cat.cliente(c) or {}).get('CONTRIBUINTE') or 'T').upper() != 'F'

    def _empresa_do(self, p, c, prod):
        """(empresa, motivo). Mesma ordem do Montador: Cable Box/CB escolhida > vendedor de distribuição > regra."""
        if p['empresa_topo'] in (1, 4):
            return p['empresa_topo'], ''
        fixa = self.cat.empresa_fixa_do_vendedor(self.clientes[c]['vend'])
        if fixa:
            return fixa, ''
        d = self.regras.empresa((self.cat.cliente(c) or {}).get('UF') or '', ncm=prod.get('COD_NCM'), codgrupo=prod.get('CODGRUPO'),
                                codfamilia=prod.get('CODFAMILIA'), codclasse=prod.get('CODCLASSFISCAL'), contribuinte=self._contrib(c))
        return d['empresa'], d.get('motivo') or ''

    def _sai_por(self, p, prod):
        nomes, mot = [], ''
        for c in p['clis']:
            e, m = self._empresa_do(p, c, prod)
            if e is None:
                mot = m
            elif EMPRESAS.get(e, str(e)) not in nomes:
                nomes.append(EMPRESAS.get(e, str(e)))
        return ('Sai por ' + ' e '.join(nomes), VERDE) if nomes and not mot else (f'⛔ {mot or "sem cliente"}', VERM)

    def _preco_ref(self, c, cod, prod):
        """(preço automático, de onde veio) para o cliente: promoção > lista > sistema."""
        cli = self.cat.cliente(c)
        pr = self.cat.promocao_do_item(cod, cli, self.clientes[c]['vend'])
        lst = self.cat.lista_do_cliente(c)
        pl = self.cat.preco_na_lista(cod, lst)
        if pr:
            return pr[1], f'Promoção {pr[0]}' + (' (mais cara que a lista)' if pl is not None and pr[1] > pl else '')
        if pl is not None:
            return pl, self.cat.nome_lista(lst)
        v = self.montador._referencia(cod, prod, cli, self.clientes[c]['vend'])[0]
        return v, 'preço de venda do sistema' if v else 'sem preço: digite'

    def _precos(self, p, cod):
        """(menor, maior, origem) entre os clientes do pedido."""
        prod = self.cat.produto(cod) or {}
        l = [self._preco_ref(c, cod, prod) for c in p['clis']] or [(_f(prod.get('PRECOVENDA')) or 0, '')]
        return min(x[0] for x in l), max(x[0] for x in l), l[0][1] if len({x[1] for x in l}) == 1 else 'preço de cada cliente'

    @staticmethod
    def _faixa(a, b):
        return real(a) if abs(a - b) < .005 else f'{real(a)} a {txt_preco(b)}'

    def _cabeca(self, p, cod, prod, x=None, extra=''):
        cat = self.regras.categoria_do_produto(ncm=prod.get('COD_NCM'), codgrupo=prod.get('CODGRUPO'), codfamilia=prod.get('CODFAMILIA'))
        cat = cat[0] if isinstance(cat, tuple) else cat
        c = W.QWidget(); v = W.QVBoxLayout(c); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(3)
        h = W.QHBoxLayout(); v.addLayout(h); h.addWidget(rot(str(prod.get('PRODUTO') or cod), 15, 700), 1)
        if x:
            h.addWidget(botao('✕', x, 'x', f"Remover {prod.get('PRODUTO')}"), 0, Qt.AlignTop)
        v.addWidget(rot(f"{cod}" + (f' · {cat}' if cat else '') + f" · estoque {_f(prod.get('ESTOQUEATUAL')) or 0:.0f}", 12, 400, FRACO))
        if extra:
            v.addWidget(rot(extra, 12, 700, ROSA_E))
        t, cor = self._sai_por(p, prod); v.addWidget(rot(t, 12, 600, cor))
        return c

    # ---- busca
    def _digitou_prod(self, *_):
        self.max_prod = MAX_CARTOES; self._dizer(''); self._t_prod.start()

    def _todos(self):
        self.ver_todos = not self.ver_todos; self.max_prod = MAX_CARTOES; self._buscar_prod()

    def _mais_prod(self):
        self.max_prod += 24; self._buscar_prod()

    def _dizer(self, t, cor=VERDE):
        self.lbl_prod.setText(t); self.lbl_prod.setStyleSheet(f'font-size:14px;font-weight:700;color:{cor}'); self.lbl_prod.setVisible(bool(t))

    def _buscar_prod(self):
        t = self.ed_prod.text().strip(); p = self.ativo
        achou = self._achar(self._txt_prod, t) if t else (list(self._txt_prod) if self.ver_todos else [])
        self.b_todos.setText('Fechar lista' if self.ver_todos else 'Ver todos os produtos')
        if t and not achou:
            self._dizer('Nenhum produto encontrado. Confira o código ou o nome.', FRACO)
        cards = []
        for cod in achou[:self.max_prod]:
            prod = self.cat.produto(cod); ja = next((i for i in p['itens'] if i['cod'] == cod), None)
            f, v = quadro(); nome = str(prod.get('PRODUTO') or cod)
            v.addWidget(self._cabeca(p, cod, prod, extra=f"Já tem {fmt_qtde(ja['qtde'])} no pedido" if ja else ''))
            a, b, org = self._precos(p, cod); q = Qtde(1, nome)
            h = W.QHBoxLayout(); v.addLayout(h)
            pr = rot(self._faixa(a, b) if b else 'sem preço', 17 if abs(a - b) < .005 else 14, 700, MARINHO if b else VERM); pr.setToolTip(org)
            h.addWidget(pr, 1); h.addWidget(q)
            por = lambda cc=cod, qq=q: self.por_item(cc, qq.valor() or 0)
            q.ed.returnPressed.connect(por)
            v.addWidget(botao('+ Somar' if ja else '+ Adicionar', por, 'por', f'Adicionar {nome}')); cards.append(f)
        self.g_ach.por(cards); self.lbl_esc.setVisible(bool(cards))
        self.lbl_esc.setText('Escolha e adicione' + (f' (mostrando {len(cards)} de {len(achou)})' if len(achou) > len(cards) else ''))
        self.b_mais.setVisible(len(achou) > len(cards))

    def _enter_prod(self):
        t = self.ed_prod.text().strip(); achou = self._achar(self._txt_prod, t)
        if achou and (achou[0].lower() == t.lower() or len(achou) == 1):
            self.por_item(achou[0], 1)
        else:
            self._t_prod.stop(); self._buscar_prod()

    def _bloqueados(self, p, cod, prod):
        """[(cliente, regra)] em que o WMC recusa este produto (com o vendedor FINAL, igual ao envio)."""
        out = []
        for c in p['clis']:
            vend = self.clientes[c]['vend']; emp = self._empresa_do(p, c, prod)[0]
            if vend is not None and emp is not None:
                vend = self.cat.vendedor_na_empresa(vend, emp, (self.cat.cliente(c) or {}).get('UF') or '') or vend
            b = self.cat.bloqueio(cod, c, vend, p['tipo'])
            if b:
                out.append((c, b))
        return out

    def por_item(self, cod, qtde):
        p = self.ativo; prod = self.cat.produto(cod)
        if not prod or not qtde:
            return
        ruins = self._bloqueados(p, cod, prod)
        if ruins:
            regra = ruins[0][1]; txt = f"regra {regra[0]}{' — ' + regra[1] if regra[1] else ''}"
            if len(ruins) == len(p['clis']):
                W.QMessageBox.warning(self, 'Produto bloqueado', f'O produto {cod} está bloqueado no WMC ({txt}).\n\n'
                                      'O WMC não aceita este produto para este cliente/vendedor.')
                return
            nomes = '\n'.join('• ' + str((self.cat.cliente(c) or {}).get('NOME')) for c, _ in ruins[:10])
            if W.QMessageBox.question(self, 'Produto bloqueado para alguns', f'O produto {cod} está bloqueado ({txt}) para:\n\n{nomes}\n\n'
                                      'Se adicionar, o pedido desses clientes NÃO será enviado. Adicionar mesmo assim?',
                                      W.QMessageBox.Yes | W.QMessageBox.No, W.QMessageBox.No) != W.QMessageBox.Yes:
                return
        ja = next((i for i in p['itens'] if i['cod'] == cod), None)
        if ja:
            ja['qtde'] += qtde
        else:
            p['itens'].append({'cod': cod, 'qtde': float(qtde), 'preco': None})     # None = preço automático de cada cliente
        self.ed_prod.clear(); self._t_prod.stop()
        self._dizer(f"✓ {fmt_qtde(qtde)} × {prod.get('PRODUTO')} no pedido")
        self._mostrar_ped(); self._mexeu(); self.ed_prod.setFocus()

    def tirar_item(self, it):
        self.ativo['itens'].remove(it); self._dizer(''); self._mostrar_ped(); self._mexeu()

    def _mostrar_itens(self):
        p = self.ativo; n = len(p['itens'])
        self.lbl_nit.setText(f"Já no pedido de {nome_tipo(p['tipo'])} ({n})"); self.vazio.setVisible(not n)
        self.g_it.por([self._cartao_item(p, it) for it in p['itens']])

    def _cartao_item(self, p, it):
        cod = it['cod']; prod = self.cat.produto(cod) or {}; nome = str(prod.get('PRODUTO') or cod)
        f, v = quadro('rosa'); v.addWidget(self._cabeca(p, cod, prod, lambda: self.tirar_item(it)))
        h = W.QHBoxLayout(); v.addLayout(h)
        ed = W.QLineEdit(); ed.setObjectName('preco'); ed.setFixedWidth(104); ed.setAccessibleName(f'Preço de {nome}')
        ed.setToolTip('Digite para mudar o preço. Apague para voltar ao preço automático.')
        q = Qtde(it['qtde'], nome); h.addWidget(campo('Preço R$', ed)); h.addStretch(); h.addWidget(q, 0, Qt.AlignBottom)
        h = W.QHBoxLayout(); v.addLayout(h); org = rot('', 12, 400, FRACO); tot = rot('', 16, 700, MARINHO, False)
        h.addWidget(org, 1); h.addWidget(tot, 0, Qt.AlignBottom); av = rot('', 12, 700, LARA); v.addWidget(av)

        def pinta(preco=True):
            a, b, o = self._precos(p, cod)
            if it['preco'] is not None:
                a = b = it['preco']; o = it.get('txt') or 'preço que você digitou'
            if preco:
                ed.setText(txt_preco(a) if abs(a - b) < .005 and b else ''); ed.setPlaceholderText('varia' if b else 'digite')
            org.setText(o); tot.setText(self._faixa(a * it['qtde'], b * it['qtde']))
            est, pmin = _f(prod.get('ESTOQUEATUAL')), _f(prod.get('PRECOMINIMO'))
            l = [x for x in ('acima do estoque' if est is not None and it['qtde'] > est else '',
                             'preço abaixo do mínimo' if pmin and a < pmin - .005 else '') if x]
            av.setText('⚠ ' + ' · '.join(l) if l else ''); av.setVisible(bool(l))

        def mudou_preco():
            t = ed.text().strip(); x = num_br(t); a, b, _ = self._precos(p, cod)
            if not t or not x or x < 0:
                novo = None
            elif it['preco'] is None and abs(a - b) < .005 and abs(x - a) < .005:
                novo = None                   # não mexeu: continua automático
            else:
                novo = round(x, 2)
            if novo != it['preco']:
                it['preco'] = novo; it.pop('txt', None); self._mexeu()
            pinta()

        def mudou_qtde(x):
            it['qtde'] = x; pinta(False); self._mexeu()
        ed.editingFinished.connect(mudou_preco); q.mudou.connect(mudou_qtde); pinta()
        return f

    # ============================================================== passo 3: revisar
    def _passo3(self):
        v = self._pagina()
        h = W.QHBoxLayout(); h.setSpacing(10); v.addLayout(h); h.addWidget(rot('Está tudo certo?', 25, 700), 1)
        self.b_det = botao('Ver detalhes', self._detalhes, None, 'Cada item com o ST calculado; dá para abrir no navegador')
        self.b_esp = botao('Espelho para o cliente', self._espelho); h.addWidget(self.b_det); h.addWidget(self.b_esp)
        v.addWidget(rot('Pagamento, portador, frete e entrega já vêm preenchidos. Troque o que precisar em cada pedido.', 14, 400, FRACO))
        self.l_peds = W.QVBoxLayout(); self.l_peds.setSpacing(14); v.addLayout(self.l_peds)
        v.addWidget(botao('+ Adicionar pedido', self.adicionar_pedido, 'mais'), 0, Qt.AlignLeft)
        self.box_av, self.l_av = quadro(esp=6); v.addWidget(self.box_av)
        f, q = quadro(margem=(6, 16, 6, 8)); v.addWidget(f)
        c = W.QVBoxLayout(); c.setContentsMargins(12, 0, 12, 0); c.setSpacing(6); q.addLayout(c)
        c.addWidget(rot('Valores e impostos de cada pedido', 18, 700))
        c.addWidget(rot('ICMS-ST e FCP-ST estimados pelas regras do ERP. Frete destacado na nota pode mudar um pouco.', 12, 400, FRACO))
        self.lbl_emp = rot('', 13, 700, VERDE); c.addWidget(self.lbl_emp)
        self.tab = W.QTableWidget(0, 7); self.tab.setHorizontalHeaderLabels(['Cliente', 'Tipo', 'Sai por', 'Produtos', 'ICMS-ST', 'FCP-ST', 'Total'])
        hh = self.tab.horizontalHeader(); hh.setSectionResizeMode(0, W.QHeaderView.Stretch); hh.setHighlightSections(False)
        for i, w in enumerate((120, 280, 108, 98, 88, 116), 1):
            self.tab.setColumnWidth(i, w)
        for i in range(3):
            self.tab.horizontalHeaderItem(i).setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for i in range(3, 7):
            self.tab.horizontalHeaderItem(i).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.tab.verticalHeader().hide(); self.tab.verticalHeader().setDefaultSectionSize(42); self.tab.setShowGrid(False)
        self.tab.setEditTriggers(W.QAbstractItemView.NoEditTriggers); self.tab.setSelectionMode(W.QAbstractItemView.NoSelection)
        self.tab.setFocusPolicy(Qt.NoFocus); q.addWidget(self.tab)
        f, self.l_agr = quadro(); v.addWidget(f); v.addStretch()

    def _combo(self, itens, atual, ao_mudar):
        cb = W.QComboBox(); cb.setMinimumWidth(10); cb.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        for cod, t in itens:
            cb.addItem(t, cod)
        cb.setCurrentIndex(next((i for i in range(cb.count()) if str(cb.itemData(i)) == str(atual)), 0))
        cb.currentIndexChanged.connect(lambda _i: ao_mudar(cb.currentData()))
        return cb

    def _mostrar_revisao(self):
        limpar(self.l_peds)
        for p in self.peds:
            self.l_peds.addWidget(self._cartao_ped(p))

    def _cartao_ped(self, p):
        f, v = quadro(margem=(20, 18, 20, 18), esp=12)
        h = W.QHBoxLayout(); v.addLayout(h); c = W.QVBoxLayout(); c.setSpacing(1); h.addLayout(c, 1)
        c.addWidget(rot(nome_tipo(p['tipo']), 18, 700)); c.addWidget(rot('Para ' + self._quem(p), 14, 400, FRACO))
        fx = lambda i: (i['preco'], i['preco']) if i['preco'] is not None else self._precos(p, i['cod'])[:2]
        lim = [(i['qtde'] * fx(i)[0], i['qtde'] * fx(i)[1]) for i in p['itens']]
        d = W.QVBoxLayout(); d.setSpacing(0); h.addLayout(d)
        t = rot(self._faixa(sum(x[0] for x in lim), sum(x[1] for x in lim)), 19, 700, MARINHO, False); t.setAlignment(Qt.AlignRight); d.addWidget(t)
        if len(p['clis']) > 1:
            t = rot('por cliente', 12, 400, FRACO, False); t.setAlignment(Qt.AlignRight); d.addWidget(t)

        def editar():
            self.ativo = p; self._dizer(''); self.ir(2)
        h.addSpacing(10); h.addWidget(botao('Mudar produtos', editar))
        if not p['itens']:
            v.addWidget(rot('Nenhum produto neste pedido ainda. Ele não será enviado.', 14, 600, LARA))
        for i, (a, b) in zip(p['itens'], lim):
            h = W.QHBoxLayout(); v.addLayout(h); prod = self.cat.produto(i['cod']) or {}
            h.addWidget(rot(f"{fmt_qtde(i['qtde'])} × {prod.get('PRODUTO') or i['cod']}  ({i['cod']})", 14, 400, '#4b5875'), 1)
            h.addWidget(rot(self._faixa(a, b), 14, 400, '#4b5875', False))

        def guarda(k):
            return lambda x: (p.__setitem__(k, x), self._mexeu())
        cp = sorted(((c, t) for c, t in self.cat.cpagtos.items()), key=lambda x: x[1])
        if len(p['clis']) == 1:
            do = str((self.cat.cliente(p['clis'][0]) or {}).get('CODCPAGTO') or ''); do = self.cat.cpagtos.get(do)
            auto = f'{do} (do cadastro)' if do else 'escolha a condição'
        else:
            auto = 'Do cadastro de cada cliente'
        ent = W.QDateEdit(QtCore.QDate.fromString(p['entrega'], 'yyyy-MM-dd')); ent.setCalendarPopup(True); ent.setDisplayFormat('dd/MM/yyyy')
        ent.dateChanged.connect(lambda x: guarda('entrega')(x.toString('yyyy-MM-dd')))
        desc = W.QLineEdit(f"{p['desconto']:g}".replace('.', ',')); desc.setPlaceholderText('0')

        def mudou_desc():
            x = max(0.0, min(100.0, num_br(desc.text()) or 0)); desc.setText(f'{x:g}'.replace('.', ',')); guarda('desconto')(x)
        desc.editingFinished.connect(mudou_desc)
        obs = W.QLineEdit(p['obs']); obs.setPlaceholderText('Observação do pedido'); obs.textChanged.connect(guarda('obs'))
        g = W.QGridLayout(); g.setHorizontalSpacing(12); g.setVerticalSpacing(10); v.addLayout(g)
        for i, (r, w) in enumerate((
                ('Empresa', self._combo([(None, 'Automática')] + list(EMPRESAS.items()), p['empresa_topo'], guarda('empresa_topo'))),
                ('Pagamento', self._combo([(None, auto)] + cp, p['cpagto'], guarda('cpagto'))),
                ('Portador', self._combo(sorted((self.cat.portadores or {}).items(), key=lambda x: x[1]), p['portador'], guarda('portador'))),
                ('Frete', self._combo(list(FRETE.items()), p['frete'], guarda('frete'))), ('Entrega', ent), ('Desconto %', desc),
                ('Pontuação', self._combo([(1, '100% (normal)'), (0, '0% (vira NFC-e)')], p['rendimento'], guarda('rendimento'))))):
            w.setAccessibleName(f"{r} de {nome_tipo(p['tipo'])}"); g.addWidget(campo(r, w), i // 4, i % 4)
        for i in range(4):
            g.setColumnStretch(i, 1)
        v.addWidget(campo('Observação', obs))
        return f

    def _mostrar_agrupar(self):
        limpar(self.l_agr); l = self.l_agr
        l.addWidget(rot('Como vai agrupar', 18, 700))
        l.addWidget(rot('Só junta pedidos do mesmo cliente. Clientes diferentes nunca são agrupados.', 14, 400, FRACO))
        for c in list(self.clientes)[:60]:
            ps = [p for p in self._todos_ped() if str(p['cliente']) == c and not p['erros']]
            if not ps:
                continue
            tx = [nome_tipo(p['tipo']) + (f" ({p['empresa_nome']})" if p['dividido'] else '') for p in ps]
            hoje = self.hoje.get(c) if self.clientes[c]['agrupar'] else None
            tx += [f"{x['nro']} de hoje ({nome_tipo(x.get('tipo'))})" for x in hoje or []]
            h = W.QHBoxLayout(); l.addLayout(h); a = rot((self.cat.cliente(c) or {}).get('NOME'), 14, 700); a.setFixedWidth(300)
            h.addWidget(a, 0, Qt.AlignTop); h.addWidget(rot('Agrupar: ' + ' + '.join(tx) if len(tx) > 1 else f'{tx[0]} (só um pedido, nada para agrupar)'), 1)
            if self.hoje.get(c):
                l.addWidget(self._caixa_agrupar(c))
        if len(self.clientes) > 60:
            l.addWidget(rot(f'… e mais {len(self.clientes) - 60} clientes, do mesmo jeito.', 13, 400, FRACO))

    # ============================================================== contas (sempre pelo Montador)
    def _bruto(self, p, c):
        cli = self.cat.cliente(c) or {}; d = self.clientes[c]
        return {'origem': f"Pedido {p['id']} · {c}", 'vendedor': d['vend'], 'cliente': c, 'tipo': p['tipo'],
                'empresa': p['empresa_topo'] if p['empresa_topo'] in (1, 4) else '', 'empresa_topo': p['empresa_topo'],
                'cpagto': p['cpagto'] or cli.get('CODCPAGTO'), 'portador': p['portador'], 'frete': p['frete'], 'entrega': p['entrega'],
                'oc': d['oc'].strip(), 'obs': p['obs'].strip(), 'desconto': p['desconto'], 'modo': 'pedido', 'rendimento': p['rendimento'],
                'itens': [{'produto': i['cod'], 'qtde': i['qtde'], 'preco': i['preco'] if i['preco'] is not None
                           else self._preco_ref(c, i['cod'], self.cat.produto(i['cod']) or {})[0]} for i in p['itens']]}

    def _montar_tudo(self):
        """Um cliente de cada vez, com tudo dele em sequência (o seguinte já cita o número do anterior)."""
        out = []
        for c in self.clientes:
            for p in self.peds:
                if c in p['clis'] and p['itens']:
                    for m in self.montador.montar([self._bruto(p, c)]):
                        m['_chave'] = (p['id'], c, m['empresa'])
                        if m['_chave'] not in self.foram:
                            out.append(m)
        return out

    def _todos_ped(self):
        return list(self.foram.values()) + self.montados

    def _a_enviar(self):
        return [m for m in self.montados if not m['erros']]

    def _mexeu(self):
        self._botoes(); self._t.start()

    def _recalcular(self):
        self._t.stop(); self.montados = self._montar_tudo(); ok = self._a_enviar()
        s = lambda k: sum(float(m.get(k) or 0) for m in ok)
        self.tot['it'].setText(f"{sum(len(m['itens']) for m in ok)} · {fmt_qtde(sum(i['qtde'] for m in ok for i in m['itens']))}")
        self.tot['prod'].setText(real(s('liquido'))); self.tot['st'].setText(real(s('st'))); self.tot['fcp'].setText(real(s('fcp')))
        self.tot['total'].setText(real(s('total_nota')))
        if self.passo == 3:
            self._tabela(); self._mostrar_agrupar()
        self._botoes()

    def _tabela(self):
        todos = self._todos_ped(); self.tab.setRowCount(len(todos)); emp = {}
        for r, m in enumerate(todos):
            foi = m.get('enviado')
            vals = [('✕ ' if m['erros'] else '✓ ') + str(m['cliente_nome']), nome_tipo(m.get('tipo')) + (f' (enviado {foi})' if foi else ''),
                    m['empresa_nome'], real(m.get('liquido', 0)), real(m.get('st') or 0), real(m.get('fcp') or 0), real(m.get('total_nota') or 0)]
            for k, x in enumerate(vals):
                it = W.QTableWidgetItem(x); it.setToolTip('\n'.join(m['erros']) or x)
                if k > 2:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if k in (0, 6):
                    ft = it.font(); ft.setBold(True); it.setFont(ft)
                if m['erros']:
                    it.setForeground(QtGui.QColor(VERM))
                self.tab.setItem(r, k, it)
            if not m['erros'] and not foi:
                e = emp.setdefault(m['empresa_nome'], [0, 0]); e[0] += 1; e[1] += m['liquido']
        self.tab.setFixedHeight(42 * min(12, max(1, len(todos))) + 52)
        self.lbl_emp.setText('     '.join(f"{n}: {x[0]} pedido{'s' if x[0] > 1 else ''}, {real(x[1])}" for n, x in sorted(emp.items())))
        limpar(self.l_av); av = {}
        topo = {p['id']: p['empresa_topo'] for p in self.peds}
        for m in self.montados:
            quem = f"{m['cliente_nome']} · {nome_tipo(m.get('tipo'))}"
            for e in m['erros']:
                av.setdefault((0, e), []).append(quem)
            t = topo.get(m['_chave'][0])
            extra = [f"Você escolheu {EMPRESAS.get(t)}, mas pela regra sai por {m['empresa_nome']}"] \
                if t in EMPRESAS_AUTO and m['empresa'] not in (None, t) else []
            for a in m['avisos'] + extra:
                av.setdefault((1, a), []).append(quem)
            for i in m['itens']:
                if not i['preco']:
                    av.setdefault((1, f"{i['produto_cod']}: preço zerado"), []).append(quem)
                if i.get('aviso'):
                    av.setdefault((1, f"{i['produto_cod']}: {i['aviso']}"), []).append(quem)
        for (g, t), quem in sorted(av.items())[:30]:
            onde = ', '.join(dict.fromkeys(quem[:3])) + (f' e mais {len(quem) - 3}' if len(quem) > 3 else '')
            self.l_av.addWidget(rot(f"{'✕ Não será enviado' if g == 0 else '⚠'}  {onde}: {t}", 13, 600, VERM if g == 0 else LARA))
        self.box_av.setVisible(bool(av))

    # ============================================================== enviar
    def _pedidos_do_envio(self):
        self._recalcular()
        for m in self.montados:
            c = str(m['cliente'])
            if self.hoje.get(c) and self.clientes[c]['agrupar']:
                m['agrupar_com'] = self.hoje[c]
        return self._todos_ped()

    def _detalhes(self):
        DialogConferencia(self._pedidos_do_envio(), self, catalogo=self.cat, pode_enviar=False).exec()

    def _enviar(self):
        lote = self._pedidos_do_envio(); ok = self._a_enviar()
        if not ok:
            return
        if TESTE:
            tx = '\n'.join(f"• {m['cliente_nome']} · {nome_tipo(m['tipo'])} · {m['empresa_nome']} · {real(m['total_nota'])}"
                           + (f"\n    {agrupar_mod.texto(m, lote, previa=True)}" if agrupar_mod.texto(m, lote, previa=True) else '') for m in ok[:15])
            W.QMessageBox.information(self, 'Teste: nada foi enviado', f'Na versão de verdade iriam {len(ok)} pedido(s):\n\n{tx}'
                                      + (f'\n… e mais {len(ok) - 15}' if len(ok) > 15 else ''))
            return
        d = DialogConferencia(lote, self, catalogo=self.cat, pode_enviar=True)     # mesmo envio da tela antiga
        d.setGeometry(self.geometry()); d._enviar(); d.deleteLater()
        self._depois(ok)

    def _depois(self, ok):
        """Guarda o que entrou (nunca vai de novo) e decide se fecha, duplica ou fica para reenviar."""
        novos = [m for m in ok if m.get('enviado')]
        for m in novos:
            self.foram[m['_chave']] = m
        for (pid, c), num in list(self.orcs.items()):
            ps = [m for m in ok if m['_chave'][:2] == (pid, c)]
            if ps and all(m.get('enviado') for m in ps):
                orc_mod.marcar_virou_pedido(num, [m['enviado'] for m in ps]); self.orcs.pop((pid, c))
        self._recalcular()
        if novos and not self.montados:
            nums = [str(m['enviado']) for m in self.foram.values()]
            if len(self.clientes) == 1 and A.Janela._perguntar_duplicar(self, nums):
                return self._duplicar(nums)
            self._fim = True; self.close()

    def _duplicar(self, nums):
        """Mesmos produtos, sem cliente; preço automático é refeito pela lista do novo cliente."""
        self.foram.clear(); self.orcs.clear(); self.clientes.clear(); self.hoje.clear(); self._visto.clear()
        for p in self.peds:
            p['clis'] = []; p['id'] = self._prox; self._prox += 1
        self._pos_dup = True
        self.setWindowTitle(f"WMC Vendas — Pedidos (Freedom)  ·  cópia do pedido {', '.join(nums)}")
        self.ir(1)

    # ============================================================== orçamento, espelho, Excel
    def carregar(self, bruto, orc_numero=None):
        """Põe na tela um orçamento salvo (um cliente, um pedido)."""
        c = str(bruto.get('cliente') or ''); v = bruto.get('vendedor')
        self.clientes.clear(); self.peds.clear(); p = self._novo_ped(str(bruto.get('tipo') or 'V'), [])
        self.por_cliente(c, int(v) if v not in (None, '') and int(v) in self.vends else None, bruto.get('oc') or '')
        et = bruto.get('empresa_topo', bruto.get('empresa'))
        p.update(empresa_topo=int(et) if et not in (None, '') else None, cpagto=str(bruto['cpagto']) if bruto.get('cpagto') not in (None, '') else None,
                 portador=str(bruto.get('portador') or PADRAO_PORTADOR), desconto=float(bruto.get('desconto') or 0),
                 frete=int(bruto['frete']) if bruto.get('frete') not in (None, '', -1) else PADRAO_FRETE,
                 rendimento=bruto.get('rendimento', 1), obs=bruto.get('obs') or '')
        e, hj = QtCore.QDate.fromString(str(bruto.get('entrega') or ''), 'yyyy-MM-dd'), QtCore.QDate.currentDate()
        p['entrega'] = (e if e.isValid() and e >= hj else hj).toString('yyyy-MM-dd')
        p['itens'] = [{'cod': str(i['produto']), 'qtde': float(i['qtde']), 'preco': float(i['preco']), 'txt': 'preço do orçamento'}
                      for i in bruto.get('itens', [])]
        if orc_numero:
            self.orcs[(p['id'], c)] = orc_numero; self.setWindowTitle(self.windowTitle() + f' — {orc_numero}')
        self.ir(3); self._salvo = self._assinatura()

    def _salvar_orcamento(self, avisar=True):
        """Um orçamento por pedido e por cliente (cada um vira pedido separado depois)."""
        alvo = [(p, c) for p in self.peds if p['itens'] for c in p['clis'] if (p['id'], c, None) not in self.foram]
        if not alvo:
            W.QMessageBox.information(self, 'Orçamento', 'Adicione o cliente e pelo menos um produto.'); return None
        if len(alvo) > 1 and avisar and W.QMessageBox.question(
                self, 'Salvar orçamento', f'São {len(alvo)} orçamentos: um para cada cliente e cada tipo de pedido.\n\nSalvar todos?') != W.QMessageBox.Yes:
            return None
        nums = []
        for p, c in alvo:
            b = self._bruto(p, c)
            tot = sum(i['qtde'] * i['preco'] for i in b['itens']) * (1 - p['desconto'] / 100)
            n = orc_mod.salvar(b, (self.cat.cliente(c) or {}).get('NOME'), tot, numero=self.orcs.get((p['id'], c)))
            self.orcs[(p['id'], c)] = n; nums.append(n)
        self._salvo = self._assinatura()
        if avisar:
            W.QMessageBox.information(self, 'Orçamento salvo', f"Salvo: {', '.join(nums[:8])}{' …' if len(nums) > 8 else ''}\n\n"
                                      'Fica em "Orçamentos". Para continuar depois, use "Virar pedido". Nada foi enviado ao WMC.')
        return nums

    def _espelho(self):
        nums = self._salvar_orcamento(avisar=False) or []
        for n in nums[:10]:
            cam = espelho_mod.gerar(orc_mod.ler(n), self.cat, regras=self.regras)
            webbrowser.open('file:///' + os.path.abspath(cam).replace(os.sep, '/'))
        if len(nums) > 10:
            W.QMessageBox.information(self, 'Espelho', f'Abri os 10 primeiros de {len(nums)}. Os outros estão em "Orçamentos".')

    def _modelo_excel(self):
        A.Janela._abrir_modelo(self)

    def _importar_excel(self):
        if not TESTE:                       # mesmo caminho da tela antiga (confere, agrupa e envia)
            j = A.Janela(self.cat, self.regras, perfil=self.perfil); j.modo_varios = True
            j._importar_excel(); j._enviado = True; j.deleteLater(); return
        arq, _ = W.QFileDialog.getOpenFileName(self, 'Escolha o Excel de pedidos', os.path.join(A.BASE, 'modelo'), 'Planilha Excel (*.xlsx)')
        if arq:
            brutos, erros = ler_excel(arq)
            if not brutos:
                W.QMessageBox.warning(self, 'Excel', 'Não encontrei pedidos no arquivo.\n' + '\n'.join(erros)); return
            DialogConferencia(self.montador.montar(brutos), self, catalogo=self.cat, pode_enviar=False).exec()

    # ============================================================== fechar
    def _assinatura(self):
        return json.dumps([self.clientes, self.peds], sort_keys=True, default=str)

    def closeEvent(self, ev):
        if A.FECHANDO_TUDO or self._fim or not any(p['itens'] for p in self.peds) or self._assinatura() == self._salvo:
            return super().closeEvent(ev)
        n = sum(len(p['itens']) for p in self.peds)
        cx = W.QMessageBox(self); cx.setIcon(W.QMessageBox.Question); cx.setWindowTitle('Sair sem salvar?')
        cx.setText(f'Há {n} produto(s) que ainda não foram enviados nem salvos.\n\nQuer guardar como orçamento para terminar depois?')
        sim = cx.addButton('Guardar e sair', W.QMessageBox.AcceptRole)
        nao = cx.addButton('Sair sem guardar', W.QMessageBox.DestructiveRole)
        volta = cx.addButton('Voltar', W.QMessageBox.RejectRole); cx.setDefaultButton(sim); cx.setEscapeButton(volta); cx.exec()
        cl = cx.clickedButton()
        if cl is nao or (cl is sim and self._salvar_orcamento(avisar=False)):
            return super().closeEvent(ev)
        ev.ignore()


def _sem(t):
    """minúsculas e sem acento, para a busca"""
    import unicodedata
    return ''.join(ch for ch in unicodedata.normalize('NFD', str(t or '').lower()) if not unicodedata.combining(ch))


def _nome(w, nome):
    """troca o objectName e reaplica o estilo (borda vermelha de campo que falta)"""
    if w.objectName() != nome:
        w.setObjectName(nome); w.style().unpolish(w); w.style().polish(w)
