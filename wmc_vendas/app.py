# -*- coding: utf-8 -*-
"""Janela de lançamento de pedidos — visual Freedom, clara e dinâmica.

Escolhe Empresa, Cliente, Tipo e Vendedor e vai adicionando itens. Ao digitar o código
(ou nome) do produto, mostra na hora a prévia: nome, preço de tabela, estoque, categoria
e por qual empresa aquele produto deveria sair (pela UF do cliente + tabela de regras).
Se a empresa certa for diferente da escolhida — e a escolhida for Freedom matriz ou filial —
o item fica amarelo e aparece o aviso com a empresa e o vendedor certo da filial.
Cable Box e CB Freedom não geram aviso. Nada é enviado ao WMC aqui (só conferência).
"""
import os
import sys
import tempfile
import webbrowser

from PySide6 import QtCore, QtGui, QtWidgets

from .acessos import Acessos
from .catalogo import Catalogo, exige_oc, nome_base
from . import agrupar as agrupar_mod
from .agrupar import PORTADOR_DO_TIPO, nome_tipo
from .colunas import EMPRESAS, EMPRESAS_AUTO, FRETE, MATRIZ, TIPOS
from .montar import Montador
from . import controle
from . import locais
from . import nuvem
from . import espelho as espelho_mod
from . import orcamentos as orc_mod
from .planilha import ler as ler_excel
from .regras import Regras
from .versao import VERSAO
from .relatorio import gerar as gerar_conferencia

TELA_NOVA = os.environ.get('WMC_TELA_NOVA') != '0'   # tela nova (menu_novo.py + tela_nova.py); WMC_TELA_NOVA=0 abre a antiga
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MARINHO, ROSA, VERDE, LARANJA = '#0F1B3D', '#E0457F', '#0E9F6E', '#D97706'
AMARELO, AMARELO_BORDA = '#FFF6E0', '#E3B341'
LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'recursos', 'logo.png')
ICONE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'recursos', 'icone.ico')

QSS = f"""
* {{ font-family:'Segoe UI','Roboto',sans-serif; font-size:13px; color:{MARINHO}; }}
QWidget#fundo {{ background:#eef2f7; }}
QDialog {{ background:#eef2f7; }}
QListWidget {{ background:#fff; border:1px solid #cdd6e4; border-radius:10px; color:{MARINHO}; font-size:14px; outline:0; }}
QListWidget::item {{ padding:9px 10px; border-bottom:1px solid #eef2f7; color:{MARINHO}; }}
QListWidget::item:alternate {{ background:#f6f8fc; }}
QListWidget::item:selected {{ background:rgba(224,69,127,.14); color:{MARINHO}; }}
QListWidget::item:hover {{ background:#f0f3f9; }}
QListWidget::indicator {{ width:19px; height:19px; }}
QListWidget::indicator:unchecked {{ border:2px solid #cdd6e4; border-radius:5px; background:#fff; }}
QListWidget::indicator:checked {{ border:2px solid {ROSA}; border-radius:5px; background:{ROSA}; }}
QScrollBar:vertical {{ background:#e1e7ef; width:14px; margin:0; border-radius:7px; }}
QScrollBar::handle:vertical {{ background:#8a97ad; border-radius:7px; min-height:40px; }}
QScrollBar::handle:vertical:hover {{ background:#5d6b85; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height:0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background:transparent; }}
QFrame.card {{ background:#fff; border:1px solid #e1e7ef; border-radius:14px; }}
QLabel.rot {{ color:#7b879e; font-weight:700; font-size:11px; }}
QLabel.sec {{ color:{MARINHO}; font-weight:800; font-size:14px; }}
QLineEdit, QComboBox, QDoubleSpinBox {{ background:#fff; border:1px solid #cdd6e4; border-radius:9px; padding:8px 10px; font-size:14px; }}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus {{ border:2px solid {ROSA}; padding:7px 9px; }}
QComboBox::drop-down {{ border:0; width:22px; }}
QComboBox QAbstractItemView {{ background:#fff; selection-background-color:{ROSA}; selection-color:#fff; }}
QPushButton {{ background:{ROSA}; color:#fff; border:0; border-radius:10px; padding:10px 16px; font-weight:800; font-size:14px; }}
QPushButton:hover {{ background:#c93c71; }}
QPushButton#sec {{ background:#fff; color:{MARINHO}; border:1px solid #cdd6e4; }}
QPushButton#sec:hover {{ background:#f6f8fc; }}
QHeaderView::section {{ background:{MARINHO}; color:#fff; padding:8px; border:0; font-weight:700; }}
QTableWidget {{ background:#fff; border:0; gridline-color:#eef2f7; }}
QTableWidget::item {{ padding:4px; }}
#faixa {{ background:#fff; border:1px solid #e1e7ef; border-radius:14px; }}
#totbar {{ background:{MARINHO}; border-radius:14px; }}
#totbar QLabel {{ color:#fff; }}
#previa {{ background:#f6f8fc; border:1px dashed #cdd6e4; border-radius:10px; }}
#avisobox {{ background:{AMARELO}; border:1px solid {AMARELO_BORDA}; border-radius:12px; }}
#avisobox QLabel {{ color:#8a6400; }}
/* janelas abertas por cima da tela nova herdam o estilo dela: sem isto os campos incham e a janela passa da tela */
QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QPushButton {{ min-height:20px; }}
"""


def real(v):
    return 'R$ ' + f'{v:,.2f}'.replace(',', '§').replace('.', ',').replace('§', '.')


PADRAO_PORTADOR = '2'   # BOLETO
PADRAO_FRETE = 0        # 0 - Emitente (CIF)


def _qtde(txt):
    """'10' -> 10 ; '2,5' -> 2.5 ; vazio/0 -> None."""
    try:
        v = float((txt or '').strip().replace(',', '.'))
    except ValueError:
        return None
    return v if v > 0 else None


def fmt_qtde(v):
    """Inteiro sem casas (10); com decimais só se tiver (2,5)."""
    v = float(v or 0)
    return f'{v:.0f}' if v.is_integer() else f'{v:.3f}'.rstrip('0').replace('.', ',')


def _norm(t):
    return ''.join(ch for ch in str(t or '').upper() if ch.isalnum())


def cnpj_cli(cli):
    """CNPJ/CPF do cadastro (já vem formatado do ERP) ou ''."""
    return str((cli or {}).get('CNPJ') or '').strip()


def extra_cli(cli):
    """' · CNPJ · fantasia' para mostrar junto do nome (fantasia só se for diferente do nome)."""
    partes = []
    if cnpj_cli(cli):
        partes.append(cnpj_cli(cli))
    fan = str((cli or {}).get('FANTASIA') or '').strip()
    if fan and _norm(fan) != _norm((cli or {}).get('NOME')):
        partes.append(fan)
    return ''.join('  ·  ' + x for x in partes)


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def chip(texto, cor_fundo, cor_texto):
    l = QtWidgets.QLabel(texto)
    l.setStyleSheet(f'background:{cor_fundo};color:{cor_texto};border-radius:999px;'
                    f'padding:6px 12px;font-weight:700;font-size:12.5px')
    return l


def dias_visita():
    """Quantos dias contam como 'visitou' (escolhido na tela; padrão 60). Guardado no PC.
    Chave nova (_60): quem tinha 30 guardado também passa para 60."""
    try:
        return max(1, min(180, int(QtCore.QSettings('WMC Vendas', 'WMC Vendas').value('dias_visita_60', 60))))
    except (TypeError, ValueError):
        return 60


def salvar_dias_visita(n):
    QtCore.QSettings('WMC Vendas', 'WMC Vendas').setValue('dias_visita_60', int(n))


def situacao_visita(cat, cliente, vend, dias):
    """(texto, cor, visitou?) da visita do vendedor ao cliente no período. Coringas (RESGATE,
    TRANSFERÊNCIA) não visitam: aparece só um traço."""
    if vend is None:
        return '', '#7b879e', False
    if int(vend) in cat.VEND_CORINGA:
        return '— (não visita)', '#7b879e', True
    d = cat.dias_sem_visita(cliente, vend)
    if d is not None and d <= dias:
        return ('✔ visitou hoje' if d == 0 else f'✔ visitou há {d} dia(s)'), '#067a54', True
    ult = cat.ultima_visita(cliente, vend)
    return (f'✖ sem visita em {dias} d (últ. {ult:%d/%m})' if ult else f'✖ sem visita em {dias} d'), '#b91c1c', False


def botao_lixo(dica='Remover'):
    """Botão de lixeira (mesmo visual em todas as tabelas)."""
    bt = QtWidgets.QPushButton('🗑'); bt.setFixedSize(30, 28); bt.setToolTip(dica)
    bt.setCursor(QtCore.Qt.PointingHandCursor)
    bt.setStyleSheet('QPushButton{background:#fff;color:#b91c1c;border:1px solid #e1e7ef;border-radius:8px;'
                     'padding:0;min-width:0;min-height:0;font-size:15px}'
                     'QPushButton:hover{background:#fdecec;border-color:#b91c1c}')
    return bt


def popular_vendedores(combo, cat, perfil, texto_vazio='— escolher vendedor —'):
    """Enche o combo de vendedores respeitando o perfil (todos ou só os permitidos)."""
    combo.clear()
    combo.addItem(texto_vazio, None)
    for cod, vd in sorted(cat.vendedores.items(), key=lambda kv: (kv[1].get('NOME') or '')):
        if int(cod) in cat.ASSISTENTES:
            continue   # assistentes lançam para os vendedores; não são vendedor do pedido
        if perfil is None or perfil.pode_vendedor(cod):
            combo.addItem(f"{vd.get('NOME')} ({cod})", int(cod))


FECHANDO_TUDO = False   # interruptor do GitHub mandou fechar: telas não perguntam nada


def fechar_tudo():
    global FECHANDO_TUDO
    FECHANDO_TUDO = True
    QtWidgets.QApplication.closeAllWindows(); QtWidgets.QApplication.quit()


class Janela(QtWidgets.QMainWindow):
    def __init__(self, catalogo=None, regras=None, vendedor_padrao=None, modo='pedido', perfil=None, pai=None,
                 varios=False):
        super().__init__(pai)
        self.cat = catalogo or Catalogo()
        self.regras = regras or Regras()
        self.perfil = perfil
        self.montador = Montador(self.cat, self.regras)   # liga o fiscal nas regras
        self.modo = modo  # 'pedido' ou 'orcamento'
        self.itens = []
        self.modo_varios = bool(varios) and modo == 'pedido'
        self.varios = {}   # vários pedidos: {cliente: (vendedor, oc)}
        self.junto = []    # pedidos/bonificações/comodatos já montados que vão JUNTO com o da tela
        self._resp_agrupar = {}   # respostas de 'deseja agrupar?' (não perguntar de novo)
        titulo = 'Orçamento' if modo == 'orcamento' else ('Vários pedidos' if self.modo_varios else 'Pedidos')
        self.setWindowTitle(f'WMC Vendas — {titulo} (Freedom)')
        tela = QtGui.QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(1040, tela.width() - 40), min(760, tela.height() - 60))
        self.setStyleSheet(QSS)
        self._montar()
        self._atalhos()
        if vendedor_padrao is not None:
            idx = self.cb_vendedor.findData(int(vendedor_padrao))
            if idx >= 0:
                self.cb_vendedor.setCurrentIndex(idx)
        self._reavaliar()

    # --------------------------------------------------------------- widgets
    def _montar(self):
        central = QtWidgets.QWidget(); central.setObjectName('fundo')
        self.setCentralWidget(central)
        externo = QtWidgets.QVBoxLayout(central); externo.setContentsMargins(0, 0, 0, 0); externo.setSpacing(0)
        # tudo (menos a barra do total) fica numa área que ROLA quando a janela é pequena
        rolagem = QtWidgets.QScrollArea(); rolagem.setWidgetResizable(True)
        rolagem.setFrameShape(QtWidgets.QFrame.NoFrame)
        rolagem.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        rolagem.setStyleSheet('QScrollArea{background:#eef2f7;border:0}')
        miolo = QtWidgets.QWidget(); miolo.setObjectName('fundo')
        raiz = QtWidgets.QVBoxLayout(miolo); raiz.setContentsMargins(16, 16, 16, 8); raiz.setSpacing(12)
        raiz.addWidget(self._faixa())
        raiz.addWidget(self._faixa_varios())
        raiz.addWidget(self._faixa_junto())
        raiz.addWidget(self._cabecalho())
        raiz.addWidget(self._mais_opcoes())
        raiz.addWidget(self._bloco_itens(), 1)
        self.box_aviso = self._aviso(); raiz.addWidget(self.box_aviso)
        raiz.addWidget(self._acoes())
        rolagem.setWidget(miolo)
        externo.addWidget(rolagem, 1)
        baixo = QtWidgets.QWidget(); baixo.setObjectName('fundo')
        lb = QtWidgets.QVBoxLayout(baixo); lb.setContentsMargins(16, 4, 16, 12)
        lb.addWidget(self._totais())
        externo.addWidget(baixo)

    # --------------------------------------------------------- pedidos que vão juntos
    def _faixa_junto(self):
        """Faixa azul: o que já está guardado para ir junto com o pedido da tela."""
        w = QtWidgets.QFrame(); w.setStyleSheet('QFrame{background:#eaf2ff;border:1px solid #8db4f0;border-radius:8px}')
        h = QtWidgets.QHBoxLayout(w); h.setContentsMargins(12, 8, 12, 8)
        self.lbl_junto = QtWidgets.QLabel(''); self.lbl_junto.setWordWrap(True)
        self.lbl_junto.setStyleSheet('border:0;font-weight:600;color:#1d3f77')
        b = QtWidgets.QPushButton('↩ Voltar ao anterior'); b.setObjectName('sec')
        b.setToolTip('Traz de volta para a tela o último pedido guardado')
        b.clicked.connect(self._voltar_junto)
        h.addWidget(self.lbl_junto, 1); h.addWidget(b)
        self.box_junto = w; w.setVisible(False)
        return w

    def _mostrar_junto(self):
        linhas = [f"• {nome_tipo(b['tipo'])}: {len(b['itens'])} produto(s), "
                  f"{real(sum(i['qtde'] * i['preco'] for i in b['itens']))}"
                  + (f" · para {len(b['_varios'])} cliente(s)" if b.get('_varios') else '') for b in self.junto]
        self.lbl_junto.setText('🔗 Já guardado para ir junto (ainda NÃO enviado):<br>' + '<br>'.join(linhas)
                               + f'<br>Agora na tela: <b>{self.cb_tipo.currentText()}</b>')
        self.box_junto.setVisible(bool(self.junto))
        self.ed_cliente.setEnabled(not self.junto)   # tudo que vai junto é do mesmo cliente

    def _perguntar_junto(self):
        """Antes de enviar -> 'V'/'B'/'C' (montar mais um), '' (pode conferir e enviar) ou None (voltar)."""
        caixa = QtWidgets.QMessageBox(self)
        caixa.setIcon(QtWidgets.QMessageBox.Question)
        caixa.setWindowTitle('Vai mais alguma coisa junto?')
        quem = f'estes {len(self.varios)} clientes' if self.modo_varios else 'este cliente'
        caixa.setText(f'Quer lançar mais um pedido, bonificação ou comodato para {quem}?\n\n'
                      'O que você já montou fica guardado, e no final vai tudo junto para o WMC, já agrupado.')
        b_nao = caixa.addButton('Não, conferir e enviar', QtWidgets.QMessageBox.AcceptRole)
        opcoes = {caixa.addButton(f'+ {txt}', QtWidgets.QMessageBox.ActionRole): t
                  for t, txt in (('V', 'Pedido'), ('B', 'Bonificação'), ('C', 'Comodato'))}
        b_volta = caixa.addButton('Voltar', QtWidgets.QMessageBox.RejectRole)
        caixa.setDefaultButton(b_nao); caixa.setEscapeButton(b_volta)
        caixa.exec()
        clic = caixa.clickedButton()
        if clic is b_nao:
            return ''
        return next((t for b, t in opcoes.items() if b is clic), None)

    def _guardar_junto(self, cod, tipo):
        """Guarda o pedido da tela e deixa a tela pronta para o próximo do mesmo cliente."""
        bruto = self._pedido_bruto(cod, '')
        bruto['_itens_tela'] = self.itens
        if self.modo_varios:
            bruto['_varios'] = dict(self.varios)
        self.junto.append(bruto)
        self.itens = []
        self._por_dado(self.cb_tipo, tipo)
        self._por_dado(self.cb_portador, PORTADOR_DO_TIPO.get(tipo, PADRAO_PORTADOR))
        self.ed_obs.clear(); self.sp_desc.setValue(0)
        self._reavaliar(); self._mostrar_junto()
        self.ed_prod.setFocus()

    def _voltar_junto(self):
        if not self.junto:
            return
        if self.itens and QtWidgets.QMessageBox.question(
                self, 'Voltar ao anterior', f'Os {len(self.itens)} produto(s) que estão na tela agora serão descartados.\n'
                'Quer voltar ao anterior mesmo assim?') != QtWidgets.QMessageBox.Yes:
            return
        bruto = self.junto.pop()
        self.carregar(bruto)
        self.itens = bruto['_itens_tela']
        if bruto.get('_varios'):
            self.varios = bruto['_varios']; self._rotulo_varios()
        self._reavaliar(); self._mostrar_junto()

    def _agrupar_do_dia(self, pedidos):
        """Cliente que já teve pedido HOJE (qualquer PC ou celular): avisa e pergunta se agrupa."""
        ok = [p for p in pedidos if not p['erros']]
        if not ok:
            return
        from .envio import Enviador
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            env = Enviador(self.cat, timeout=8)
            achados = agrupar_mod.de_hoje({p['cliente'] for p in ok}, self.cat,
                                          existe=lambda i, v: env.numero_oficial(i, v) is not None)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        novos = {}
        for c, lista in achados.items():
            chave = (c, tuple(str(x['nro']) for x in lista))
            if chave not in self._resp_agrupar:
                novos[chave] = lista
        if novos:
            nomes = {str(p['cliente']): p['cliente_nome'] for p in ok}
            linhas = []
            for (c, _), lista in list(novos.items())[:12]:
                linhas.append(f'{c} — {nomes.get(c, "")}')
                linhas += [f'     • {agrupar_mod.descrever(x)}' for x in lista[:6]]
            if len(novos) > 12:
                linhas.append(f'… e mais {len(novos) - 12} cliente(s)')
            caixa = QtWidgets.QMessageBox(self)
            caixa.setIcon(QtWidgets.QMessageBox.Question)
            caixa.setWindowTitle('Já teve pedido hoje')
            caixa.setText(('Este cliente já teve pedido hoje:' if len(novos) == 1 else 'Estes clientes já tiveram pedido hoje:')
                          + '\n\n' + '\n'.join(linhas) + '\n\nDeseja agrupar?')
            b_sim = caixa.addButton('🔗 Sim, agrupar', QtWidgets.QMessageBox.AcceptRole)
            b_nao = caixa.addButton('Não agrupar', QtWidgets.QMessageBox.RejectRole)
            caixa.setDefaultButton(b_sim); caixa.setEscapeButton(b_nao)
            caixa.exec()
            for chave in novos:
                self._resp_agrupar[chave] = caixa.clickedButton() is b_sim
        for p in ok:
            lista = achados.get(str(p['cliente'])) or []
            if lista and self._resp_agrupar.get((str(p['cliente']), tuple(str(x['nro']) for x in lista))):
                p['agrupar_com'] = lista

    def _faixa_varios(self):
        """Faixa do modo 'vários pedidos': quantos clientes e botão para trocar."""
        w = QtWidgets.QFrame(); w.setStyleSheet('QFrame{background:#fff7e6;border:1px solid #f5c26b;border-radius:8px}')
        h = QtWidgets.QHBoxLayout(w); h.setContentsMargins(12, 8, 12, 8)
        self.lbl_varios = QtWidgets.QLabel(''); self.lbl_varios.setWordWrap(True)
        self.lbl_varios.setStyleSheet('border:0;font-weight:600')
        b = QtWidgets.QPushButton('👥 Clientes, vendedor e OC'); b.setObjectName('sec'); b.clicked.connect(self._escolher_varios)
        h.addWidget(self.lbl_varios, 1); h.addWidget(b)
        w.setVisible(self.modo_varios); self.box_varios = w
        return w

    def _escolher_varios(self):
        """Abre a janela de clientes (vendedor + OC de cada). True se confirmou."""
        dlg = DialogVariosPedidos(self.cat, self.perfil, self.varios, self)
        if dlg.exec() != QtWidgets.QDialog.Accepted:
            return False
        self.varios = dlg.dados()
        self.modo_varios = True; self.box_varios.setVisible(True)
        self._rotulo_varios()
        return True

    def _rotulo_varios(self):
        """Faixa amarela e botão com o nº de clientes; o cliente da tela é sempre um dos marcados."""
        if not self.varios:
            self.lbl_varios.setText('👥 Vários pedidos: nenhum cliente marcado para o que está na tela.')
            return
        n = len(self.varios)
        com_oc = sum(1 for _v, oc in self.varios.values() if oc)
        self.lbl_varios.setText(
            f'👥 Vários pedidos: {n} cliente(s) · {com_oc} com OC. Os itens abaixo vão para todos; '
            f'o cliente do campo "Cliente" é só a referência de preço/imposto na tela.')
        if hasattr(self, 'b_conf'):
            self.b_conf.setText(f'✓ Conferir {n} pedidos')
        ref = self._codigo(self.ed_cliente.text())
        if not ref or ref not in self.varios:
            c = next(iter(self.varios)); cli = self.cat.cliente(c) or {}
            self.ed_cliente.setText(f"{c} — {cli.get('NOME')}")

    def _conferir_varios(self):
        if not self.itens and not self.junto:
            QtWidgets.QMessageBox.warning(self, 'Vários pedidos', 'Adicione pelo menos um item.'); return
        if self.itens and not self.varios and not self._escolher_varios():
            return
        atual = {}
        if self.itens:
            nome = 'Agora na tela' if self.junto else 'Vários pedidos'
            for c, (vend, oc) in self.varios.items():
                atual[c] = {**self._pedido_bruto(c, f'{nome} · {c}'), 'vendedor': vend, 'oc': oc}
        # vai mais um pedido/bonificação/comodato para os mesmos clientes? (só se algum já está certo)
        if any(not p['erros'] for p in self.montador.montar(list(atual.values()))):
            mais = self._perguntar_junto()
            if mais is None:
                return
            if mais:
                todos = {}
                for d in [b['_varios'] for b in self.junto] + [self.varios]:
                    todos.update(d)
                dlg = DialogQuemRecebe(self.cat, todos, nome_tipo(mais), self)
                if dlg.exec() != QtWidgets.QDialog.Accepted:
                    return
                self._guardar_junto(self._codigo(self.ed_cliente.text()), mais)
                self.varios = dlg.dados()
                self._rotulo_varios(); self._mostrar_junto()
                return
        # um cliente de cada vez, com tudo dele em sequência (o seguinte já cita o número do anterior)
        rodadas = [{c: {**b, 'origem': f'Guardado {n} · {c}', 'cliente': c, 'vendedor': vend, 'oc': oc}
                    for c, (vend, oc) in b['_varios'].items()} for n, b in enumerate(self.junto, 1)] + [atual]
        clientes = dict.fromkeys(c for r in rodadas for c in r)
        self._conferir(self.montador.montar([r[c] for c in clientes for r in rodadas if c in r]))

    def _acoes(self):
        w = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(10)
        b_modelo = QtWidgets.QPushButton('📄 Modelo de Excel'); b_modelo.setObjectName('sec')
        b_modelo.clicked.connect(self._abrir_modelo)
        b_excel = QtWidgets.QPushButton('📂 Importar de Excel'); b_excel.setObjectName('sec')
        b_excel.clicked.connect(self._importar_excel)
        b_varios = QtWidgets.QPushButton('👥 Vários clientes'); b_varios.setObjectName('sec')
        b_varios.setToolTip('Mandar estes mesmos itens para vários clientes (vendedor e OC de cada um)')
        b_varios.clicked.connect(self._varios_clientes)
        h.addWidget(b_modelo); h.addWidget(b_excel); h.addWidget(b_varios); h.addStretch()
        if self.modo == 'orcamento':
            b_salvar = QtWidgets.QPushButton('💾 Salvar orçamento'); b_salvar.setObjectName('sec')
            b_salvar.clicked.connect(self._salvar_orcamento)
            b_esp = QtWidgets.QPushButton('📄 Espelho p/ cliente')
            b_esp.clicked.connect(self._espelho_cliente)
            h.addWidget(b_salvar); h.addWidget(b_esp)
        else:
            if not self.modo_varios:
                b_guardar = QtWidgets.QPushButton('💾 Salvar como orçamento'); b_guardar.setObjectName('sec')
                b_guardar.setToolTip('Guarda este pedido em "Meus orçamentos" para terminar depois '
                                     '(Orçamentos → Virar pedido)')
                b_guardar.clicked.connect(self._guardar_pedido)
                h.addWidget(b_guardar)
            self.b_conf = QtWidgets.QPushButton('✓ Conferir pedido')
            self.b_conf.clicked.connect(self._conferir_atual)
            h.addWidget(self.b_conf)
        return w

    def _atalhos(self):
        """F2 produto · F3 cliente · Ctrl+Enter conferir (pedido) ou salvar (orçamento) · Esc nada."""
        def foco(ed):
            ed.setFocus(); ed.selectAll()
        QtGui.QShortcut(QtGui.QKeySequence('F2'), self, activated=lambda: foco(self.ed_prod))
        QtGui.QShortcut(QtGui.QKeySequence('F3'), self, activated=lambda: foco(self.ed_cliente))
        acao = self._salvar_orcamento if self.modo == 'orcamento' else self._conferir_atual
        for k in ('Ctrl+Return', 'Ctrl+Enter'):
            QtGui.QShortcut(QtGui.QKeySequence(k), self, activated=acao)
        dica = QtWidgets.QLabel('Atalhos: F3 cliente · F2 produto · Enter adiciona o item · Ctrl+Enter '
                                + ('salva o orçamento' if self.modo == 'orcamento' else 'confere o pedido'))
        dica.setStyleSheet('color:#a3adbf;font-size:11px;padding:2px 8px')
        self.statusBar().addPermanentWidget(dica)
        self.statusBar().setStyleSheet('background:transparent')

    # --------------------------------------------------------------- orçamento
    def _total_atual(self):
        bruto = sum(it['qtde'] * it['preco'] for it in self.itens)
        desc = self.sp_desc.value() if hasattr(self, 'sp_desc') else 0
        return bruto * (1 - desc / 100.0)

    def _salvar_orcamento(self, avisar=True):
        cod = self._codigo(self.ed_cliente.text())
        cli = self.cat.cliente(cod) if cod else None
        if not cli:
            QtWidgets.QMessageBox.warning(self, 'Orçamento', 'Escolha o cliente primeiro.')
            return None
        if not self.itens:
            QtWidgets.QMessageBox.warning(self, 'Orçamento', 'Adicione pelo menos um item.')
            return None
        bruto = self._pedido_bruto(cod, 'orcamento')
        self._orc_numero = orc_mod.salvar(bruto, cli.get('NOME'), self._total_atual(),
                                          numero=getattr(self, '_orc_numero', None))
        self._assinatura_salva = self._assinatura()
        if avisar:
            QtWidgets.QMessageBox.information(self, 'Orçamento salvo',
                                             f'Orçamento {self._orc_numero} salvo.\n'
                                             'Você acha ele em "Meus orçamentos".')
        return self._orc_numero

    def _assinatura(self):
        """Retrato do que está na tela (p/ saber se mudou depois de salvar)."""
        import json
        cod = self._codigo(self.ed_cliente.text())
        try:
            return json.dumps(self._pedido_bruto(cod, 'orcamento'), sort_keys=True, default=str)
        except Exception:
            return None

    def _guardar_pedido(self, avisar=True):
        """Pedido grande que não dá para terminar agora: guarda como orçamento."""
        num = self._salvar_orcamento(avisar=False)
        if not num:
            return None
        if avisar:
            QtWidgets.QMessageBox.information(
                self, 'Pedido guardado',
                f'Pedido guardado como orçamento {num}.\n\n'
                'Para continuar depois: menu Orçamentos → escolha o orçamento → "Virar pedido".\n'
                'Nada foi enviado ao WMC.')
        return num

    def closeEvent(self, ev):
        """Fechando com itens que não foram enviados nem guardados: oferece guardar como orçamento."""
        if self.junto and not FECHANDO_TUDO and not getattr(self, '_enviado', False):
            if QtWidgets.QMessageBox.question(
                    self, 'Sair sem enviar?', f'Há {len(self.junto)} pedido(s) guardado(s) para ir junto que ainda NÃO '
                    'foram enviados e serão perdidos.\n\nQuer sair mesmo assim?',
                    QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                    QtWidgets.QMessageBox.No) != QtWidgets.QMessageBox.Yes:
                return ev.ignore()
        if (FECHANDO_TUDO or getattr(self, '_enviado', False) or not self.itens
                or self.modo_varios
                or getattr(self, '_assinatura_salva', None) == self._assinatura()):
            return super().closeEvent(ev)
        quem = 'orçamento' if self.modo == 'orcamento' else 'pedido'
        caixa = QtWidgets.QMessageBox(self)
        caixa.setIcon(QtWidgets.QMessageBox.Question)
        caixa.setWindowTitle('Sair sem salvar?')
        caixa.setText(f'Este {quem} tem {len(self.itens)} item(ns) que ainda não foram salvos.\n\n'
                      'Quer guardar como orçamento para terminar depois?')
        b_sim = caixa.addButton('💾 Guardar e sair', QtWidgets.QMessageBox.AcceptRole)
        caixa.addButton('Sair sem guardar', QtWidgets.QMessageBox.DestructiveRole)
        b_volta = caixa.addButton('Voltar', QtWidgets.QMessageBox.RejectRole)
        caixa.setDefaultButton(b_sim)
        caixa.exec()
        clic = caixa.clickedButton()
        if clic is b_volta or clic is None:
            return ev.ignore()
        if clic is b_sim and not self._guardar_pedido(avisar=False):
            return ev.ignore()   # faltou cliente etc.: fica na tela
        return super().closeEvent(ev)

    def _espelho_cliente(self):
        num = self._salvar_orcamento(avisar=False)
        if not num:
            return
        orc = orc_mod.ler(num)
        cam = espelho_mod.gerar(orc, self.cat, regras=self.regras)
        webbrowser.open('file:///' + os.path.abspath(cam).replace(os.sep, '/'))

    def _faixa(self):
        f = QtWidgets.QFrame(); f.setObjectName('faixa')
        h = QtWidgets.QHBoxLayout(f); h.setContentsMargins(16, 12, 16, 12)
        if os.path.exists(LOGO):
            lg = QtWidgets.QLabel(); pm = QtGui.QPixmap(LOGO).scaledToHeight(34, QtCore.Qt.SmoothTransformation)
            lg.setPixmap(pm); h.addWidget(lg); h.addSpacing(12)
        col = QtWidgets.QVBoxLayout(); col.setSpacing(0)
        t = QtWidgets.QLabel('Cadastro de Pedidos'); t.setStyleSheet('font-size:18px;font-weight:800')
        s = QtWidgets.QLabel('Monte o pedido · o programa mostra a empresa certa de cada produto')
        s.setStyleSheet('color:#7b879e;font-size:12px')
        col.addWidget(t); col.addWidget(s); h.addLayout(col); h.addStretch()
        self.lbl_and = QtWidgets.QLabel('Orçamento · fica salvo no PC, não vai ao WMC' if self.modo == 'orcamento'
                                        else 'Confira e envie ao WMC')
        self.lbl_and.setStyleSheet(f'color:{VERDE};font-weight:700'); h.addWidget(self.lbl_and)
        return f

    def _mais_opcoes(self):
        card = QtWidgets.QFrame(); card.setProperty('class', 'card')
        g = QtWidgets.QGridLayout(card); g.setContentsMargins(16, 12, 16, 14)
        g.setHorizontalSpacing(12); g.setVerticalSpacing(10)

        # mesmos campos do cabeçalho do pedido no app de celular
        self.cb_cpagto = QtWidgets.QComboBox(); self.cb_cpagto.setMinimumWidth(200)
        self.cb_cpagto.addItem('— escolha a condição —', None)   # o cliente escolhido preenche sozinho
        for cod, desc in sorted(self.cat.cpagtos.items(), key=lambda kv: kv[1]):
            self.cb_cpagto.addItem(desc, cod)

        self.cb_portador = QtWidgets.QComboBox(); self.cb_portador.setMinimumWidth(170)
        for cod, desc in sorted((self.cat.portadores or {}).items(), key=lambda kv: kv[1]):
            self.cb_portador.addItem(desc, cod)

        self.cb_frete = QtWidgets.QComboBox()
        for cod, desc in FRETE.items():
            self.cb_frete.addItem(desc, cod)
        self._por_dado(self.cb_frete, PADRAO_FRETE)          # padrão: 0 - Emitente (quem quiser troca)
        self._por_dado(self.cb_portador, PADRAO_PORTADOR)    # padrão: BOLETO (quem quiser troca)

        # Pontuação do app: 100% = normal; 0% = vira NFC-e
        self.cb_pontuacao = QtWidgets.QComboBox()
        self.cb_pontuacao.addItem('100% (normal)', 1)
        self.cb_pontuacao.addItem('0% (vira NFC-e)', 0)

        self.dt_entrega = QtWidgets.QDateEdit(); self.dt_entrega.setCalendarPopup(True)
        self.dt_entrega.setDisplayFormat('dd/MM/yyyy'); self.dt_entrega.setDate(QtCore.QDate.currentDate())

        self.sp_desc = QtWidgets.QDoubleSpinBox(); self.sp_desc.setRange(0, 100)
        self.sp_desc.setDecimals(2); self.sp_desc.setSuffix(' %')
        self.sp_desc.valueChanged.connect(self._reavaliar)

        self.ed_oc = QtWidgets.QLineEdit(); self.ed_oc.setPlaceholderText('Nº da ordem de compra do cliente')
        self.ed_oc.setToolTip('Obrigatório para clientes marcados "exige OC" no cadastro e para toda a REDE TRAPEZIO.')
        self.ed_obs = QtWidgets.QLineEdit(); self.ed_obs.setPlaceholderText('Observação (sai no espelho do orçamento)')

        g.addWidget(self._campo('Condição de pagamento', self.cb_cpagto), 0, 0, 1, 2)
        g.addWidget(self._campo('Portador', self.cb_portador), 0, 2)
        g.addWidget(self._campo('Tipo do frete', self.cb_frete), 0, 3)
        g.addWidget(self._campo('Entrega', self.dt_entrega), 0, 4)
        g.addWidget(self._campo('Desconto', self.sp_desc), 0, 5)
        g.addWidget(self._campo('Observação', self.ed_obs), 1, 0, 1, 3)
        g.addWidget(self._campo('Pontuação', self.cb_pontuacao), 1, 3)
        g.addWidget(self._campo('Nº OC', self.ed_oc), 1, 4, 1, 2)
        g.setColumnStretch(0, 1); g.setColumnStretch(1, 1)
        return card

    def _campo(self, rotulo, widget):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(3)
        r = QtWidgets.QLabel(rotulo.upper()); r.setProperty('class', 'rot'); r.setStyleSheet('color:#7b879e;font-weight:700;font-size:11px')
        v.addWidget(r); v.addWidget(widget)
        return w

    def _cabecalho(self):
        card = QtWidgets.QFrame(); card.setProperty('class', 'card')
        g = QtWidgets.QGridLayout(card); g.setContentsMargins(16, 14, 16, 16); g.setHorizontalSpacing(12); g.setVerticalSpacing(10)

        self.cb_empresa = QtWidgets.QComboBox()
        self.cb_empresa.addItem('— deixar o programa decidir —', None)
        for cod, nome in EMPRESAS.items():
            self.cb_empresa.addItem(f'{cod} — {nome}', cod)
        self.cb_empresa.currentIndexChanged.connect(self._reavaliar)

        self.ed_cliente = QtWidgets.QLineEdit(); self.ed_cliente.setPlaceholderText('Código ou nome do cliente')
        self._completer(self.ed_cliente, self._lista_clientes())
        self.ed_cliente.textChanged.connect(self._cliente_mudou)
        self.lbl_cliente = QtWidgets.QLabel('—'); self.lbl_cliente.setStyleSheet('color:#4b5875')
        self.lbl_visita = QtWidgets.QLabel(''); self.lbl_visita.setStyleSheet('color:#7b879e')

        self.cb_tipo = QtWidgets.QComboBox()
        for k, v in TIPOS.items():
            self.cb_tipo.addItem(v, k)

        self.cb_vendedor = QtWidgets.QComboBox(); self.cb_vendedor.setMinimumWidth(240)
        popular_vendedores(self.cb_vendedor, self.cat, self.perfil)
        self._empresa_pelo_vendedor = None   # empresa posta sozinha por vendedor de distribuição
        self.cb_vendedor.currentIndexChanged.connect(self._vendedor_empresa_fixa)
        self.cb_vendedor.currentIndexChanged.connect(self._reavaliar)
        self.cb_vendedor.currentIndexChanged.connect(lambda _=0: self._mostrar_visita())

        # a lista de preço é definida pelo CLIENTE (automático), não se escolhe
        self._lista_cliente = None  # código da lista do cliente atual

        g.addWidget(self._campo('Empresa', self.cb_empresa), 0, 0, 1, 2)
        g.addWidget(self._campo('Tipo', self.cb_tipo), 0, 2)
        g.addWidget(self._campo('Vendedor', self.cb_vendedor), 0, 3)
        g.addWidget(self._campo('Cliente', self.ed_cliente), 1, 0, 1, 2)
        wc = QtWidgets.QWidget(); vc = QtWidgets.QVBoxLayout(wc); vc.setContentsMargins(0, 0, 0, 0); vc.setSpacing(3)
        vc.addWidget(QtWidgets.QLabel(''))  # alinhamento
        vc.addWidget(self.lbl_cliente)
        vc.addWidget(self.lbl_visita)
        g.addWidget(wc, 1, 2, 1, 2)
        self.lbl_lista = QtWidgets.QLabel('💲 O preço vem automático (promoção → lista do cliente → sistema)')
        self.lbl_lista.setStyleSheet('color:#7b879e')
        g.addWidget(self.lbl_lista, 2, 0, 1, 4)
        g.setColumnStretch(1, 1); g.setColumnStretch(3, 1)
        return card

    def _bloco_itens(self):
        card = QtWidgets.QFrame(); card.setProperty('class', 'card')
        v = QtWidgets.QVBoxLayout(card); v.setContentsMargins(16, 14, 16, 16); v.setSpacing(10)
        v.addWidget(self._rotulo_sec('Itens do pedido'))

        linha = QtWidgets.QHBoxLayout(); linha.setSpacing(10)
        self.ed_prod = QtWidgets.QLineEdit(); self.ed_prod.setPlaceholderText('Código ou nome do produto')
        self._completer(self.ed_prod, self._lista_produtos())
        self.ed_prod.textChanged.connect(self._previa_produto)
        self.ed_prod.returnPressed.connect(self._add_item)
        self.ed_qtde = QtWidgets.QLineEdit(); self.ed_qtde.setPlaceholderText('Qtde'); self.ed_qtde.setMaximumWidth(110)
        self.ed_qtde.setValidator(QtGui.QRegularExpressionValidator(QtCore.QRegularExpression(r'^\d{0,7}([.,]\d{0,3})?$')))
        self.ed_qtde.returnPressed.connect(self._add_item)
        self.sp_preco = QtWidgets.QDoubleSpinBox(); self.sp_preco.setRange(0, 9999999); self.sp_preco.setDecimals(2)
        self.sp_preco.setPrefix('R$ '); self.sp_preco.setMaximumWidth(150)
        bt = QtWidgets.QPushButton('＋ Adicionar'); bt.clicked.connect(self._add_item)
        linha.addWidget(self._campo('Produto', self.ed_prod), 1)
        linha.addWidget(self._campo('Quantidade', self.ed_qtde))
        linha.addWidget(self._campo('Preço (0 = tabela)', self.sp_preco))
        wbt = QtWidgets.QWidget(); vbt = QtWidgets.QVBoxLayout(wbt); vbt.setContentsMargins(0, 0, 0, 0); vbt.setSpacing(3)
        vbt.addWidget(QtWidgets.QLabel('')); vbt.addWidget(bt)
        linha.addWidget(wbt)
        v.addLayout(linha)

        self.previa = QtWidgets.QLabel(''); self.previa.setObjectName('previa')
        self.previa.setWordWrap(True); self.previa.setContentsMargins(10, 8, 10, 8); self.previa.setVisible(False)
        v.addWidget(self.previa)

        self.tab = QtWidgets.QTableWidget(0, 9)
        self.tab.setHorizontalHeaderLabels(['Código', 'Produto', 'Categoria', 'Qtde', 'Preço',
                                            'Lista de preço', 'Total', 'Empresa / aviso', ''])
        hh = self.tab.horizontalHeader()
        hh.setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        hh.setSectionResizeMode(7, QtWidgets.QHeaderView.Stretch)
        self.tab.setColumnWidth(8, 40)
        self.tab.verticalHeader().setVisible(False)
        # só a coluna Qtde é editável na própria tabela (clicar e digitar; Enter confirma)
        T = QtWidgets.QAbstractItemView
        self.tab.setEditTriggers(T.DoubleClicked | T.EditKeyPressed | T.AnyKeyPressed | T.SelectedClicked)
        self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.tab.cellDoubleClicked.connect(self._editar_preco)  # duplo-clique muda o preço
        self.tab.itemChanged.connect(self._qtde_editada)
        self.tab.setMinimumHeight(260)   # sempre mostra umas 6 linhas; janela pequena = rola a tela
        v.addWidget(self.tab, 1)
        dica = QtWidgets.QLabel('Dica: clique na quantidade e digite para mudar · duplo-clique no item muda o preço à mão.')
        dica.setStyleSheet('color:#7b879e;font-size:11.5px'); v.addWidget(dica)

        # resumo por empresa (chips)
        self.lbl_resumo_rot = self._rotulo_sec('Como este pedido vai sair')
        v.addWidget(self.lbl_resumo_rot)
        self.wrap_chips = QtWidgets.QWidget(); self.lay_chips = QtWidgets.QHBoxLayout(self.wrap_chips)
        self.lay_chips.setContentsMargins(0, 0, 0, 0); self.lay_chips.setSpacing(8); self.lay_chips.addStretch()
        v.addWidget(self.wrap_chips)
        return card

    def _aviso(self):
        box = QtWidgets.QFrame(); box.setObjectName('avisobox')
        h = QtWidgets.QHBoxLayout(box); h.setContentsMargins(14, 12, 14, 12)
        self.lbl_aviso = QtWidgets.QLabel(''); self.lbl_aviso.setWordWrap(True)
        self.lbl_aviso.setStyleSheet('font-size:13px'); h.addWidget(self.lbl_aviso)
        box.setVisible(False)
        return box

    def _totais(self):
        tb = QtWidgets.QFrame(); tb.setObjectName('totbar')
        h = QtWidgets.QHBoxLayout(tb); h.setContentsMargins(18, 14, 18, 14)
        self.lbl_itens = QtWidgets.QLabel('0 itens'); self.lbl_itens.setStyleSheet('font-size:14px;font-weight:700')
        self.lbl_qtde = QtWidgets.QLabel('Qtde 0'); self.lbl_qtde.setStyleSheet('font-size:14px')
        self.lbl_total = QtWidgets.QLabel('R$ 0,00'); self.lbl_total.setStyleSheet('font-size:22px;font-weight:800')
        # produtos + ICMS-ST/FCP-ST (só aparece quando o pedido tem ST)
        self.lbl_st = QtWidgets.QLabel(''); self.lbl_st.setStyleSheet('font-size:13px;color:#d5dbe7')
        self.lbl_st.setVisible(False)
        h.addWidget(self.lbl_itens); h.addSpacing(18); h.addWidget(self.lbl_qtde); h.addStretch()
        h.addWidget(self.lbl_st); h.addSpacing(18)
        rt = QtWidgets.QLabel('TOTAL'); rt.setStyleSheet('color:#a3abbd;font-weight:700;font-size:11px')
        h.addWidget(rt); h.addSpacing(8); h.addWidget(self.lbl_total)
        return tb

    def _rotulo_sec(self, txt):
        l = QtWidgets.QLabel(txt); l.setStyleSheet(f'color:{MARINHO};font-weight:800;font-size:14px')
        return l

    def _completer(self, edit, itens):
        comp = QtWidgets.QCompleter(itens, edit)
        comp.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
        comp.setFilterMode(QtCore.Qt.MatchContains)
        comp.setCompletionMode(QtWidgets.QCompleter.PopupCompletion)
        edit.setCompleter(comp)

    # --------------------------------------------------------------- dados aux
    def _lista_clientes(self):
        return [f"{c} — {v.get('NOME')} [{v.get('UF') or '?'}]{extra_cli(v)}"
                for c, v in self.cat.clientes.items() if str(v.get('SITUACAO') or 'A') != 'I']

    def _lista_produtos(self):
        return [f"{c} — {v.get('PRODUTO')}" for c, v in self.cat.produtos.items()]

    @staticmethod
    def _codigo(texto):
        """Extrai o código de uma string 'cod — nome' ou de um código puro."""
        t = (texto or '').strip()
        return t.split(' — ', 1)[0].strip() if ' — ' in t else t

    @property
    def uf_cliente(self):
        cli = self.cat.cliente(self._codigo(self.ed_cliente.text()))
        return (cli or {}).get('UF') or ''

    def _contribuinte(self):
        cli = self.cat.cliente(self._codigo(self.ed_cliente.text())) or {}
        return str(cli.get('CONTRIBUINTE') or 'T').upper() != 'F'

    # --------------------------------------------------------------- eventos
    def _cliente_mudou(self):
        cod = self._codigo(self.ed_cliente.text())
        cli = self.cat.cliente(cod) if cod else None
        if not cod:
            self.lbl_cliente.setText('—')
        elif cli is None:
            achado = self.cat.cliente_por_cnpj(self.ed_cliente.text())   # colou/digitou o CNPJ
            if achado:
                v = self.cat.cliente(achado)
                self.ed_cliente.setText(f"{achado} — {v.get('NOME')} [{v.get('UF') or '?'}]{extra_cli(v)}")
                return
            self.lbl_cliente.setText('⚠ cliente não encontrado')
        else:
            uf = cli.get('UF') or '?'
            bloq = '  ·  ⛔ financeiro bloqueado' if str(cli.get('STATUS_FINAN') or '').upper() == 'B' else ''
            doc = f"  ·  CNPJ {cnpj_cli(cli)}" if cnpj_cli(cli) else ''
            rede = (cli.get('REDE') or '').strip()
            rede = '' if rede.upper() in ('', 'SEM REDE') else f"  ·  {rede}"
            self.lbl_cliente.setText(f"✔ {cli.get('NOME')}  ·  {uf}{doc}{rede}{bloq}")
            self.lbl_cliente.setStyleSheet('color:#067a54' if not bloq else 'color:#b91c1c')
            self._sugerir_lista(cod)
            self._sugerir_cpagto(cli)
            self._sugerir_vendedor(cod)
            self._reprecificar()
        self._mostrar_visita()
        self._previa_produto()
        self._reavaliar()

    def _mostrar_visita(self):
        """Embaixo do cliente: o vendedor escolhido visitou este cliente no período?"""
        if not hasattr(self, 'lbl_visita'):
            return
        cod = self._codigo(self.ed_cliente.text())
        vend = self.cb_vendedor.currentData()
        if not cod or not self.cat.cliente(cod) or vend is None:
            self.lbl_visita.setText(''); return
        dias = dias_visita()
        t, cor, visitou = situacao_visita(self.cat, cod, vend, dias)
        extra = '' if visitou else '  ·  perde a venda: lance p/ o RESGATE ou o gestor'
        self.lbl_visita.setText(f'🚶 Visita: {t}{extra}')
        self.lbl_visita.setStyleSheet(f'color:{cor}')

    def _sugerir_vendedor(self, cod_cliente):
        """Puxa o vendedor do cadastro do cliente (se ativo e liberado no perfil); senão deixa o atual."""
        v = self.cat.vendedor_do_cliente(cod_cliente)
        i = self.cb_vendedor.findData(v) if v is not None else -1
        if i >= 0:
            self.cb_vendedor.setCurrentIndex(i)

    def _reprecificar(self):
        """Trocou o cliente (ex.: pedido duplicado): itens com preço automático pegam o preço
        DESTE cliente (promoção > lista > venda). Preço digitado à mão fica como está."""
        for it in self.itens:
            if not it.get('auto'):
                continue
            prod = self.cat.produto(it['cod']) or {}
            it['preco'], it['lista_txt'], it['promo_maior'] = self._preco_auto(it['cod'], prod)

    def _sugerir_cpagto(self, cli):
        """Pré-seleciona condição de pagamento e portador do cadastro do cliente (pode trocar)."""
        cp = str((cli or {}).get('CODCPAGTO') or '')
        i = self.cb_cpagto.findData(cp) if cp else -1
        self.cb_cpagto.setCurrentIndex(i if i >= 0 else 0)
        # portador NÃO vem do cadastro: fica BOLETO (ou o que a pessoa escolheu)

    def _sugerir_lista(self, cod_cliente):
        """Descobre (automático) a lista do cliente e mostra qual é — sem escolher."""
        self._lista_cliente = self.cat.lista_do_cliente(cod_cliente)
        if self._lista_cliente is not None:
            self.lbl_lista.setText(f'💲 Lista do cliente: {self.cat.nome_lista(self._lista_cliente)}  '
                                   f'·  preço automático')
        else:
            self.lbl_lista.setText('💲 Cliente sem lista — usa o preço de venda do sistema (ou promoção)')

    def _preco_lista(self, cod):
        """(preço, texto da lista) do produto na lista DO CLIENTE. Preço None = não está na lista."""
        lista = self._lista_cliente
        if not lista:
            return None, 'sem lista'
        p = self.cat.preco_na_lista(cod, lista)
        if p is None:
            return None, f'fora da {self.cat.nome_lista(lista)}'
        return p, self.cat.nome_lista(lista)

    def _promo_item(self, cod):
        """(nome, valor) da promoção aplicável ao cliente/vendedor atuais, ou None."""
        cli = self.cat.cliente(self._codigo(self.ed_cliente.text()))
        return self.cat.promocao_do_item(cod, cli, self.cb_vendedor.currentData())

    def _preco_auto(self, cod, prod):
        """Preço automático e de onde veio. Ordem: promoção > lista > preço de venda do sistema.
        Devolve (preço, origem, promo_mais_cara)."""
        promo = self._promo_item(cod)
        preco_l, txt_l = self._preco_lista(cod)
        if promo:
            return promo[1], f'Promoção {promo[0]}', (preco_l is not None and promo[1] > preco_l)
        if preco_l is not None:
            return preco_l, txt_l, False
        pv = _f(prod.get('PRECOVENDA')) or 0
        return pv, ('preço de venda do sistema' if pv else 'digite o preço'), False

    def _previa_produto(self):
        cod = self._codigo(self.ed_prod.text())
        prod = self.cat.produto(cod) if cod else None
        if not prod:
            self.previa.setVisible(False)
            return
        dec = self.regras.empresa(self.uf_cliente, ncm=prod.get('COD_NCM'), codgrupo=prod.get('CODGRUPO'),
                                  codfamilia=prod.get('CODFAMILIA'), codclasse=prod.get('CODCLASSFISCAL'),
                                  contribuinte=self._contribuinte())
        est = _f(prod.get('ESTOQUEATUAL')) or 0
        preco, origem, _ = self._preco_auto(cod, prod)
        preco_str = (f"<b>{real(preco)}</b> <span style='color:#7b879e'>({origem})</span>" if preco
                     else f"<b style='color:#b4235c'>{origem}</b>")
        self.previa.setText(
            f"<b>{prod.get('PRODUTO')}</b> &nbsp; · &nbsp; {dec['categoria']}<br>"
            f"Preço: {preco_str} &nbsp;·&nbsp; estoque {est:.0f} &nbsp;·&nbsp; "
            + (f"<b>empresa certa: {EMPRESAS.get(dec['empresa'], dec['empresa'])}</b>" if dec['empresa'] is not None
               else f"<b style='color:#b91c1c'>⛔ {dec.get('motivo')}</b>"))
        self.previa.setVisible(True)

    def _vendedor_final(self, prod):
        """Código do vendedor com que o item vai sair: o da mesma pessoa na empresa do item
        (ex. 151 matriz -> 154 filial RS). Mesma conta do Montador."""
        vend = self.cb_vendedor.currentData()
        if not vend:
            return vend
        emp = self.cb_empresa.currentData()
        if emp not in (1, 4):   # Cable Box / CB Freedom forçam a empresa; no resto a regra decide por item
            emp = self.regras.empresa(self.uf_cliente, ncm=prod.get('COD_NCM'), codgrupo=prod.get('CODGRUPO'),
                                      codfamilia=prod.get('CODFAMILIA'), codclasse=prod.get('CODCLASSFISCAL'),
                                      contribuinte=self._contribuinte())['empresa']
        if emp is None:
            return vend
        return self.cat.vendedor_na_empresa(vend, emp, self.uf_cliente) or vend

    def _add_item(self):
        cod = self._codigo(self.ed_prod.text())
        if not cod:
            return
        prod = self.cat.produto(cod)
        if prod is None:
            QtWidgets.QMessageBox.warning(self, 'Produto', f'Produto "{cod}" não encontrado.')
            return
        qtde = _qtde(self.ed_qtde.text())
        if not qtde:
            QtWidgets.QMessageBox.warning(self, 'Quantidade', 'Digite a quantidade.')
            self.ed_qtde.setFocus(); return
        # regra de bloqueio do ERP (igual ao WMC): não deixa nem entrar no pedido
        # com o vendedor FINAL do item (o da empresa por onde ele sai), igual ao envio
        b = self.cat.bloqueio(cod, self._codigo(self.ed_cliente.text()), self._vendedor_final(prod),
                              self.cb_tipo.currentData() or 'V')
        if b:
            QtWidgets.QMessageBox.warning(
                self, 'Produto bloqueado',
                f"O produto {cod} está bloqueado conforme regra de bloqueio de código {b[0]}"
                f"{' — ' + b[1] if b[1] else ''}.\n\nO WMC não aceita este produto para este cliente/vendedor.")
            self.ed_prod.selectAll(); self.ed_prod.setFocus(); return
        # o mesmo produto só entra UMA vez no pedido; se já tem, pergunta se soma a quantidade
        ja = next((i for i, x in enumerate(self.itens) if str(x['cod']) == str(cod)), None)
        if ja is not None:
            it = self.itens[ja]
            nova = it['qtde'] + qtde
            resp = QtWidgets.QMessageBox.question(
                self, 'Produto já adicionado',
                f"O produto {cod} — {it['desc']} já foi adicionado neste pedido "
                f"(linha {ja + 1}, quantidade {fmt_qtde(it['qtde'])}).\n\n"
                f"Quer somar mais {fmt_qtde(qtde)} na mesma linha?\n"
                f"A quantidade passa para {fmt_qtde(nova)} (preço continua {real(it['preco'])}).")
            if resp == QtWidgets.QMessageBox.Yes:
                it['qtde'] = nova
                self.ed_prod.clear(); self.ed_qtde.clear(); self.sp_preco.setValue(0)
                self.previa.setVisible(False); self.ed_prod.setFocus()
                self._reavaliar()
                self.tab.selectRow(ja)
            return
        preco_digitado = self.sp_preco.value()
        # automático: se você digitou vale; senão promoção > lista > preço de venda do sistema
        if preco_digitado:
            preco, txt_l, promo_maior = preco_digitado, 'preço que você digitou', False
        else:
            preco, txt_l, promo_maior = self._preco_auto(cod, prod)
        self.itens.append({'cod': cod, 'desc': prod.get('PRODUTO'), 'ncm': prod.get('COD_NCM'),
                           'grupo': prod.get('CODGRUPO'), 'familia': prod.get('CODFAMILIA'),
                           'qtde': qtde, 'preco': preco, 'lista_txt': txt_l,
                           'promo_maior': promo_maior, 'auto': not preco_digitado,
                           'pmin': _f(prod.get('PRECOMINIMO')), 'estoque': _f(prod.get('ESTOQUEATUAL'))})
        self.ed_prod.clear(); self.ed_qtde.clear(); self.sp_preco.setValue(0)
        self.previa.setVisible(False); self.ed_prod.setFocus()
        self._reavaliar()

    def _remover(self, i):
        if 0 <= i < len(self.itens):
            del self.itens[i]; self._reavaliar()

    def _qtde_editada(self, cel):
        """Quantidade digitada direto na tabela (coluna Qtde)."""
        if cel.column() != 3 or not (0 <= cel.row() < len(self.itens)):
            return
        it = self.itens[cel.row()]
        q = _qtde(cel.text())
        if q and q != it['qtde']:
            it['qtde'] = q
        elif not q:
            QtWidgets.QMessageBox.warning(self, 'Quantidade',
                                          'Quantidade inválida. Para tirar o item use a lixeira.')
        # redesenha depois que o editor terminar (não mexe na tabela dentro do próprio sinal)
        QtCore.QTimer.singleShot(0, self._reavaliar)

    def _editar_preco(self, row, col):
        if not (0 <= row < len(self.itens)) or col == 3:   # coluna Qtde edita na própria célula
            return
        it = self.itens[row]
        novo, ok = QtWidgets.QInputDialog.getDouble(
            self, 'Mudar preço', f"{it['desc']}\n\nNovo preço (R$):", it['preco'], 0, 9999999, 2)
        if ok:
            it['preco'] = novo; it['lista_txt'] = 'preço que você digitou'; it['promo_maior'] = False
            it['auto'] = False
            self._reavaliar()

    # --------------------------------------------------------- Excel / massa
    def _pedido_bruto(self, cliente_cod, origem):
        """Monta um pedido bruto a partir do estado atual da tela, para um cliente."""
        empresa_topo = self.cb_empresa.currentData()
        # vazio ou matriz/filial: programa decide por item; Cable Box/CB Freedom: força a empresa
        empresa = empresa_topo if empresa_topo in (1, 4) else ''
        return {
            'origem': origem, 'vendedor': self.cb_vendedor.currentData(),
            'cliente': cliente_cod, 'empresa': empresa, 'tipo': self.cb_tipo.currentData(),
            'cpagto': self.cb_cpagto.currentData(), 'portador': self.cb_portador.currentData(),
            'frete': self.cb_frete.currentData(), 'entrega': self.dt_entrega.date().toString('yyyy-MM-dd'),
            'oc': self.ed_oc.text().strip(), 'obs': self.ed_obs.text().strip(),
            'desconto': self.sp_desc.value(), 'modo': self.modo,
            'rendimento': self.cb_pontuacao.currentData(),
            'empresa_topo': self.cb_empresa.currentData(),
            'itens': [{'produto': it['cod'], 'qtde': it['qtde'], 'preco': it['preco']}
                      for it in self.itens]}

    # --------------------------------------------------------- carregar orçamento
    def _vendedor_empresa_fixa(self, *_):
        """Vendedor de distribuição Cable Box/CB Freedom (211, 213, 214, 216) -> empresa do topo vai
        sozinha para a empresa dele. Ao trocar para outro vendedor, volta a 'o programa decide'
        (só se fomos nós que pusemos)."""
        fixa = self.cat.empresa_fixa_do_vendedor(self.cb_vendedor.currentData())
        atual = self.cb_empresa.currentData()
        self.cb_empresa.blockSignals(True)
        if fixa:
            self._por_dado(self.cb_empresa, fixa)
            self._empresa_pelo_vendedor = fixa
        elif self._empresa_pelo_vendedor is not None and atual == self._empresa_pelo_vendedor:
            self.cb_empresa.setCurrentIndex(0)
            self._empresa_pelo_vendedor = None
        self.cb_empresa.blockSignals(False)

    @staticmethod
    def _por_dado(combo, valor):
        """Seleciona no combo o item cujo dado = valor (compara como texto)."""
        if valor in (None, ''):
            combo.setCurrentIndex(0); return
        for i in range(combo.count()):
            if str(combo.itemData(i)) == str(valor):
                combo.setCurrentIndex(i); return

    def carregar(self, bruto, orc_numero=None):
        """Põe na tela um pedido/orçamento salvo (bruto). orc_numero liga a tela ao orçamento."""
        self._por_dado(self.cb_empresa, bruto.get('empresa_topo', bruto.get('empresa')))
        self._por_dado(self.cb_vendedor, bruto.get('vendedor'))
        self._por_dado(self.cb_tipo, bruto.get('tipo') or 'V')
        cod = str(bruto.get('cliente') or '')
        cli = self.cat.cliente(cod) if cod else None
        self.ed_cliente.setText(f"{cod} — {cli.get('NOME')}" if cli else cod)  # dispara _cliente_mudou
        # depois do cliente (que sugere cpagto/portador), aplica o que estava salvo
        if bruto.get('cpagto') not in (None, ''):
            self._por_dado(self.cb_cpagto, bruto.get('cpagto'))
        if bruto.get('vendedor') not in (None, ''):   # o cliente sugere vendedor; vale o salvo
            self._por_dado(self.cb_vendedor, bruto.get('vendedor'))
        self._por_dado(self.cb_portador, bruto.get('portador') if bruto.get('portador') not in (None, '') else PADRAO_PORTADOR)
        self._por_dado(self.cb_frete, bruto.get('frete') if bruto.get('frete') not in (None, '', -1) else PADRAO_FRETE)
        self._por_dado(self.cb_pontuacao, bruto.get('rendimento', 1))
        d = QtCore.QDate.fromString(str(bruto.get('entrega') or ''), 'yyyy-MM-dd')
        hoje = QtCore.QDate.currentDate()
        self.dt_entrega.setDate(d if d.isValid() and d >= hoje else hoje)
        self.ed_oc.setText(bruto.get('oc') or ''); self.ed_obs.setText(bruto.get('obs') or '')
        self.sp_desc.setValue(float(bruto.get('desconto') or 0))
        self.itens = []
        for it in bruto.get('itens', []):
            prod = self.cat.produto(it['produto']) or {}
            self.itens.append({'cod': it['produto'], 'desc': prod.get('PRODUTO') or it['produto'],
                               'ncm': prod.get('COD_NCM'), 'grupo': prod.get('CODGRUPO'),
                               'familia': prod.get('CODFAMILIA'), 'qtde': float(it['qtde']),
                               'preco': float(it['preco']), 'lista_txt': 'preço do orçamento',
                               'promo_maior': False, 'pmin': _f(prod.get('PRECOMINIMO')),
                               'estoque': _f(prod.get('ESTOQUEATUAL'))})
        if orc_numero:
            self._orc_numero = orc_numero
            self.setWindowTitle(self.windowTitle() + f' — {orc_numero}')
        self._reavaliar()
        if orc_numero:
            self._assinatura_salva = self._assinatura()   # abriu salvo: fechar sem mexer não pergunta

    def _conferir(self, pedidos_montados):
        if not pedidos_montados:
            QtWidgets.QMessageBox.information(self, 'Conferir', 'Não há nada para conferir.')
            return
        if self.modo == 'pedido':
            self._agrupar_do_dia(pedidos_montados)
        dlg = DialogConferencia(pedidos_montados, self, catalogo=self.cat,
                                pode_enviar=(self.modo == 'pedido'))
        dlg.exec()
        # pedido que veio de um orçamento: enviado tudo -> marca o orçamento como "virou pedido"
        num = getattr(self, '_orc_numero', None)
        if self.modo == 'pedido' and num:
            ok = [p for p in pedidos_montados if not p['erros']]
            if ok and all(p.get('enviado') for p in ok):
                orc_mod.marcar_virou_pedido(num, [p['enviado'] for p in ok])
                self._orc_numero = None
        # enviou tudo: oferece DUPLICAR (igual ao WMC); senão fecha para não mandar de novo sem querer
        if self.modo == 'pedido' and dlg.tudo_enviado:
            numeros = [str(p['enviado']) for p in pedidos_montados if p.get('enviado')]
            if not self.modo_varios and not self.junto and self._perguntar_duplicar(numeros):
                self._duplicar(numeros)
                return
            self._enviado = True
            self.close()
        elif self.junto or self.modo_varios:
            self._tirar_enviados(pedidos_montados)

    def _tirar_enviados(self, montados):
        """Envio pela metade: o que já entrou no WMC sai da tela/guardados, para nunca ir duas vezes."""
        def entrou(origem):
            ps = [p for p in montados if p['origem'] == origem]
            return bool(ps) and all(p.get('enviado') for p in ps)
        if not any(p.get('enviado') for p in montados):
            return
        if self.modo_varios:
            nome = 'Agora na tela' if self.junto else 'Vários pedidos'
            self.varios = {c: x for c, x in self.varios.items() if not entrou(f'{nome} · {c}')}
            for n, b in enumerate(self.junto, 1):
                b['_varios'] = {c: x for c, x in b['_varios'].items() if not entrou(f'Guardado {n} · {c}')}
            self.junto = [b for b in self.junto if b['_varios']]
            if not self.varios:
                self.itens = []
            self._rotulo_varios(); self._reavaliar(); self._mostrar_junto()
            return
        tela_foi = entrou('Agora na tela')
        self.junto = [b for n, b in enumerate(self.junto, 1) if not entrou(f'Guardado {n}')]
        if tela_foi:
            self.itens = []
        self._reavaliar(); self._mostrar_junto()

    def _perguntar_duplicar(self, numeros):
        caixa = QtWidgets.QMessageBox(self)
        caixa.setIcon(QtWidgets.QMessageBox.Question)
        caixa.setWindowTitle('Pedido enviado')
        caixa.setText(f"Pedido {', '.join(numeros)} enviado ao WMC.\n\n"
                      'Quer DUPLICAR este pedido para outro cliente?\n'
                      'Os mesmos produtos voltam para a tela; você escolhe o cliente, '
                      'ajusta as quantidades e confere de novo.')
        b_dup = caixa.addButton('📋 Duplicar para outro cliente', QtWidgets.QMessageBox.AcceptRole)
        b_fim = caixa.addButton('Fechar o pedido', QtWidgets.QMessageBox.RejectRole)
        caixa.setDefaultButton(b_fim)
        caixa.exec()
        return caixa.clickedButton() is b_dup

    def _duplicar(self, numeros):
        """Mesma tela, mesmos produtos e quantidades; cliente, vendedor e OC em branco.
        O pedido enviado já está no WMC: nada é reenviado até conferir e enviar de novo."""
        self._enviado = False
        self._orc_numero = None
        self.ed_oc.clear()
        # vendedor volta a vir do cadastro do novo cliente (se a pessoa só tem 1 vendedor, fica ele)
        if self.cb_vendedor.count() > 2:
            self.cb_vendedor.setCurrentIndex(0)
        self.ed_cliente.clear()
        self._assinatura_salva = None
        base = self.windowTitle().split(' — cópia', 1)[0]
        self.setWindowTitle(f"{base} — cópia do pedido {', '.join(numeros)}")
        self._reavaliar()
        self.statusBar().showMessage(
            f"📋 Duplicado do pedido {', '.join(numeros)}: escolha o cliente (F3) e ajuste as quantidades "
            '(clique na quantidade e digite). O preço é refeito pela lista do novo cliente.', 0)
        self.ed_cliente.setFocus()

    def _conferir_atual(self):
        if self.modo_varios:
            return self._conferir_varios()
        cod = self._codigo(self.ed_cliente.text())
        if not cod:
            QtWidgets.QMessageBox.warning(self, 'Conferir', 'Escolha o cliente primeiro.')
            return
        if self.cb_vendedor.currentData() is None:
            QtWidgets.QMessageBox.warning(self, 'Conferir', 'Escolha o vendedor primeiro.')
            return
        if not self.itens and not self.junto:
            QtWidgets.QMessageBox.warning(self, 'Conferir', 'Adicione pelo menos um item.')
            return
        atual = [self._pedido_bruto(cod, 'Agora na tela' if self.junto else f'Pedido de {cod}')] if self.itens else []
        # antes de enviar: vai mais um pedido/bonificação/comodato junto? (com erro, mostra o erro primeiro)
        if atual and self.modo == 'pedido' and not any(p['erros'] for p in self.montador.montar(atual)):
            mais = self._perguntar_junto()
            if mais is None:
                return
            if mais:
                return self._guardar_junto(cod, mais)
        guardados = [{**b, 'origem': f'Guardado {n}'} for n, b in enumerate(self.junto, 1)]
        self._conferir(self.montador.montar(guardados + atual))

    def _tem_guardado(self):
        """Com pedido guardado para ir junto, não muda de modo (ele se perderia)."""
        if self.junto:
            QtWidgets.QMessageBox.information(
                self, 'Há pedido guardado', 'Já há pedido guardado para ir junto. Envie, ou clique em "Voltar ao anterior", '
                'antes de usar esta opção.')
        return bool(self.junto)

    def _importar_excel(self):
        if self._tem_guardado():
            return
        arq, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, 'Escolha o Excel de pedidos', os.path.join(BASE, 'modelo'),
            'Planilha Excel (*.xlsx);;Todos (*.*)')
        if not arq:
            return
        brutos, erros = ler_excel(arq)
        if not brutos:
            QtWidgets.QMessageBox.warning(self, 'Excel', 'Não encontrei pedidos no arquivo.\n' + '\n'.join(erros))
            return
        self._conferir(self.montador.montar(brutos))

    def _abrir_modelo(self):
        modelo = os.path.join(BASE, 'modelo', 'Modelo de Pedidos.xlsx')
        if os.path.exists(modelo):
            os.startfile(modelo)
        else:
            QtWidgets.QMessageBox.information(self, 'Modelo', 'Modelo não encontrado em modelo\\Modelo de Pedidos.xlsx')

    def _varios_clientes(self):
        if not self.modo_varios and self._tem_guardado():
            return
        if not self.itens:
            QtWidgets.QMessageBox.warning(self, 'Vários clientes',
                                          'Monte o pedido com os itens primeiro; depois escolha os clientes.')
            return
        if self._escolher_varios():
            self._conferir_varios()

    # --------------------------------------------------------------- render
    def _reavaliar(self):
        empresa_topo = self.cb_empresa.currentData()
        vend_topo = self.cb_vendedor.currentData()
        uf = self.uf_cliente
        self.tab.blockSignals(True)   # redesenhar não conta como "quantidade editada"
        try:
            self._reavaliar_tabela(empresa_topo, vend_topo, uf)
        finally:
            self.tab.blockSignals(False)

    def _reavaliar_tabela(self, empresa_topo, vend_topo, uf):
        self.tab.setRowCount(len(self.itens))
        avisos = []
        por_empresa = {}
        for i, it in enumerate(self.itens):
            dec = self.regras.empresa(uf, ncm=it['ncm'], codgrupo=it['grupo'], codfamilia=it['familia'],
                                      codclasse=(self.cat.produto(it['cod']) or {}).get('CODCLASSFISCAL'),
                                      contribuinte=self._contribuinte())
            sug = dec['empresa']; it['categoria'] = dec['categoria']
            if sug is None:
                destino = None; divergente = True
                texto = f"⛔ {dec.get('motivo')}"
            elif empresa_topo is None:
                # empresa vazia: programa decide; mostra a empresa certa de cada item (sem alerta)
                destino = sug; divergente = False
                texto = f"➜ {EMPRESAS.get(sug, sug)}"
            elif empresa_topo in EMPRESAS_AUTO and sug != empresa_topo:
                destino = sug; divergente = True
                vend_sug = self.cat.vendedor_na_empresa(vend_topo, sug) if vend_topo else None
                if vend_sug:
                    vnome = (self.cat.vendedor(vend_sug) or {}).get('NOME', '')
                    texto = f"➜ {EMPRESAS.get(sug, sug)} · vend. {vnome} ({vend_sug})"
                else:
                    texto = f"➜ {EMPRESAS.get(sug, sug)} · (vendedor sem cadastro aqui)"
                avisos.append(f"<b>{it['cod']}</b> {it['desc'][:34]} &nbsp; {texto}")
            else:
                destino = empresa_topo; divergente = False
                texto = EMPRESAS.get(empresa_topo, empresa_topo)
            por_empresa.setdefault(destino, {'n': 0, 'total': 0})
            por_empresa[destino]['n'] += 1
            por_empresa[destino]['total'] += it['qtde'] * it['preco']
            self._linha(i, it, texto, divergente)
        self._chips(por_empresa, empresa_topo)
        self._totais_upd()
        if avisos:
            self.lbl_aviso.setText('⚠ <b>Estes produtos deveriam sair por outra empresa:</b><br>• '
                                   + '<br>• '.join(avisos))
            self.box_aviso.setVisible(True)
        else:
            self.box_aviso.setVisible(False)

    def _linha(self, i, it, texto_emp, divergente):
        total = it['qtde'] * it['preco']
        extra = []
        if it['pmin'] and it['preco'] < it['pmin']:
            extra.append('preço baixo')
        if it['estoque'] is not None and it['qtde'] > it['estoque']:
            extra.append(f"estoque {it['estoque']:.0f}")
        if it.get('promo_maior'):
            extra.append('promoção + cara que a lista')
        emp_txt = texto_emp + (('  ·  ⚠ ' + ' · '.join(extra)) if extra else '')
        preco_txt = real(it['preco']) if it['preco'] else '— digite —'
        vals = [it['cod'], str(it['desc'] or '')[:46], it['categoria'],
                fmt_qtde(it['qtde']), preco_txt, it.get('lista_txt', ''), real(total), emp_txt]
        for c, val in enumerate(vals):
            cel = QtWidgets.QTableWidgetItem(val)
            if c != 3:
                cel.setFlags(cel.flags() & ~QtCore.Qt.ItemIsEditable)
            else:
                cel.setToolTip('Clique e digite a nova quantidade')
            if divergente:
                cel.setBackground(QtGui.QColor(AMARELO))
            if c in (3, 4, 6):
                cel.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            if c == 4 and not it['preco']:
                cel.setForeground(QtGui.QColor('#b4235c'))
            self.tab.setItem(i, c, cel)
        bt = botao_lixo('Remover este item')
        bt.clicked.connect(lambda _, idx=i: self._remover(idx))
        self.tab.setCellWidget(i, 8, bt)

    def _chips(self, por_empresa, empresa_topo):
        while self.lay_chips.count() > 1:
            w = self.lay_chips.takeAt(0).widget()
            if w:
                w.deleteLater()
        if not por_empresa:
            c = chip('Nenhum item ainda', '#e8edf5', '#4b5875')
            self.lay_chips.insertWidget(0, c); return
        for emp, d in sorted(por_empresa.items()):
            divergente = emp != empresa_topo and empresa_topo in EMPRESAS_AUTO
            cor_f, cor_t = (('#FFF6E0', '#8a6400') if divergente else ('rgba(14,159,110,.12)', '#067a54'))
            texto = f"{EMPRESAS.get(emp, emp)} · {d['n']} item(ns) · {real(d['total'])}"
            self.lay_chips.insertWidget(self.lay_chips.count() - 1, chip(texto, cor_f, cor_t))

    def _totais_upd(self):
        n = len(self.itens)
        q = sum(it['qtde'] for it in self.itens)
        bruto = sum(it['qtde'] * it['preco'] for it in self.itens)
        desc = self.sp_desc.value() if hasattr(self, 'sp_desc') else 0
        t = bruto * (1 - desc / 100.0)
        self.lbl_itens.setText(f'{n} ' + ('item' if n == 1 else 'itens'))
        self.lbl_qtde.setText(f'Qtde {fmt_qtde(q)}')
        st, fcp = self._st_estimada()
        if st or fcp:
            self.lbl_st.setText(f'Produtos {real(t)}'
                                + (f'  (−{desc:g}%)' if desc else '')
                                + f'  ·  ICMS-ST {real(st)}' + (f'  ·  FCP-ST {real(fcp)}' if fcp else ''))
            self.lbl_st.setVisible(True)
            self.lbl_total.setText(real(t + st + fcp))
            self.lbl_total.setToolTip('Total com ICMS-ST e FCP-ST (estimado pelas regras do ERP)')
            return
        self.lbl_st.setVisible(False); self.lbl_total.setToolTip('')
        if desc:
            self.lbl_total.setText(f'{real(t)}  (−{desc:g}%)')
        else:
            self.lbl_total.setText(real(t))

    def _st_estimada(self):
        """ICMS-ST e FCP-ST do pedido da tela, pelo mesmo cálculo da conferência (Montador)."""
        if not self.itens or not hasattr(self, 'ed_cliente'):
            return 0.0, 0.0
        cod = self._codigo(self.ed_cliente.text())
        if not cod:
            return 0.0, 0.0
        try:
            prontos = self.montador.montar([self._pedido_bruto(cod, 'tela')])
        except Exception:
            return 0.0, 0.0
        return (sum(float(p.get('st') or 0) for p in prontos),
                sum(float(p.get('fcp') or 0) for p in prontos))


class DialogConferencia(QtWidgets.QDialog):
    """Mostra os pedidos montados dentro do próprio programa (sem navegador)."""
    def __init__(self, pedidos, pai=None, catalogo=None, pode_enviar=False):
        super().__init__(pai)
        self.pedidos = pedidos
        self.cat = catalogo
        self.perfil = getattr(pai, 'perfil', None)
        self.agrupa = pode_enviar      # orçamento não agrupa
        self.tudo_enviado = False
        self.setWindowTitle('Conferência dos pedidos')
        self.resize(820, 720)
        self.setStyleSheet(QSS)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(16, 16, 16, 16); v.setSpacing(10)

        ok = [p for p in pedidos if not p['erros']]
        com_erro = [p for p in pedidos if p['erros']]
        total = sum(p['total'] for p in ok)
        st_geral = sum((p.get('st') or 0) + (p.get('fcp') or 0) for p in ok)
        por_emp = {}
        for p in ok:
            d = por_emp.setdefault(p['empresa_nome'], {'n': 0, 't': 0})
            d['n'] += 1; d['t'] += p['total']

        topo = QtWidgets.QFrame(); topo.setProperty('class', 'card')
        tl = QtWidgets.QVBoxLayout(topo); tl.setContentsMargins(16, 12, 16, 14)
        cab = QtWidgets.QLabel(f"<b style='font-size:17px'>{len(pedidos)} pedido(s)</b> &nbsp; "
                               f"· &nbsp; {len(ok)} ok &nbsp; · &nbsp; {len(com_erro)} com erro "
                               f"&nbsp; · &nbsp; produtos <b>{real(total)}</b>"
                               + (f" &nbsp; · &nbsp; ICMS-ST + FCP ≈ <b>{real(st_geral)}</b>" if st_geral else ''))
        if st_geral:
            nota = QtWidgets.QLabel('ICMS-ST e FCP-ST estimados pelas regras do ERP. Frete destacado na nota pode mudar um pouco.')
            nota.setStyleSheet('color:#7b879e;font-size:11px')
        tl.addWidget(cab)
        if st_geral:
            tl.addWidget(nota)
        chips = QtWidgets.QHBoxLayout(); chips.setSpacing(8)
        for nome, d in sorted(por_emp.items()):
            chips.addWidget(chip(f"{nome} · {d['n']} · {real(d['t'])}", 'rgba(14,159,110,.12)', '#067a54'))
        chips.addStretch(); tl.addLayout(chips)
        v.addWidget(topo)

        scroll = QtWidgets.QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet('QScrollArea{background:#eef2f7;border:0}')
        scroll.viewport().setStyleSheet('background:#eef2f7')   # Windows no modo escuro deixava preto
        inner = QtWidgets.QWidget(); inner.setObjectName('fundo')
        il = QtWidgets.QVBoxLayout(inner); il.setContentsMargins(0, 0, 4, 0); il.setSpacing(10)
        for i, p in enumerate(pedidos, 1):
            il.addWidget(self._card(i, p))
        il.addStretch(); scroll.setWidget(inner); v.addWidget(scroll, 1)

        rod = QtWidgets.QHBoxLayout()
        b_nav = QtWidgets.QPushButton('Abrir no navegador'); b_nav.setObjectName('sec'); b_nav.clicked.connect(self._navegador)
        fechar = QtWidgets.QPushButton('Fechar'); fechar.setObjectName('sec'); fechar.clicked.connect(self.accept)
        rod.addWidget(b_nav); rod.addStretch(); rod.addWidget(fechar)
        self.b_enviar = None
        if pode_enviar and ok and self.cat is not None:
            self.b_enviar = QtWidgets.QPushButton(f'📤 Enviar ao WMC ({len(ok)})')
            self.b_enviar.clicked.connect(self._enviar)
            rod.addWidget(self.b_enviar)
        v.addLayout(rod)

    def _enviar(self):
        from .envio import Enviador, ErroEnvio
        pend = [p for p in self.pedidos if not p['erros'] and not p.get('enviado')]
        if not pend:
            QtWidgets.QMessageBox.information(self, 'Enviar', 'Todos os pedidos sem erro já foram enviados.')
            return
        total = sum(p['total'] for p in pend)
        resp = QtWidgets.QMessageBox.question(
            self, 'Enviar ao WMC',
            f'Enviar {len(pend)} pedido(s), total {real(total)}, ao WMC?\n\n'
            'Eles entram de verdade no sistema, em nome dos vendedores mostrados.\n'
            'Pedidos com erro não são enviados.')
        if resp != QtWidgets.QMessageBox.Yes:
            return
        # Cable Box / CB Freedom só quando a pessoa escolheu de propósito: confirma de novo (padrão = Não)
        manuais = [p for p in pend if p.get('empresa') in (1, 4)]
        if manuais:
            nomes = ', '.join(sorted({p['empresa_nome'] for p in manuais}))
            caixa = QtWidgets.QMessageBox(self)
            caixa.setIcon(QtWidgets.QMessageBox.Warning)
            caixa.setWindowTitle('Confirme a empresa')
            caixa.setText(f'{len(manuais)} pedido(s) vão sair pela {nomes}.\n\n'
                          'Você escolheu essa empresa no topo de propósito?\n'
                          'Se não, clique em Não, volte e deixe "— deixar o programa decidir —".')
            caixa.setStandardButtons(QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No)
            caixa.setDefaultButton(QtWidgets.QMessageBox.No)
            if caixa.exec() != QtWidgets.QMessageBox.Yes:
                return
        # vendedor lançando os próprios pedidos não precisa do 'Lançado por' na observação
        env = Enviador(self.cat, lancado_por=self.perfil.nome if self.perfil else '',
                       na_obs=bool(self.perfil and self.perfil.tipo != 'proprio'))
        do_dia = []
        prog = QtWidgets.QProgressDialog('Enviando pedidos…', None, 0, len(pend), self)
        prog.setWindowTitle('Enviando'); prog.setMinimumDuration(0); prog.setValue(0)
        res_ok, res_erro = [], []
        for n, p in enumerate(pend, 1):
            prog.setLabelText(f"Enviando {n} de {len(pend)} — cliente {p['cliente']} ({p['empresa_nome']})")
            QtWidgets.QApplication.processEvents()
            try:
                p['agrupar_txt'] = agrupar_mod.texto(p, self.pedidos)
                r = env.enviar(p)
                p['enviado'] = r['nropedido'] or f"{r['vendedor']}-{r['id']}"
                if r['nropedido']:
                    do_dia.append({'nro': r['nropedido'], 'cli': p['cliente'], 'vend': r['vendedor'], 'id': r['id'],
                                   'emp': p['empresa'], 'tipo': p.get('tipo') or 'V',
                                   'hora': QtCore.QTime.currentTime().toString('HH:mm'),
                                   'quem': self.perfil.nome if self.perfil else ''})
                res_ok.append(f"✓ Cliente {p['cliente']} · {p['empresa_nome']} · {real(p['total'])} → pedido {p['enviado']}"
                              + (' (já tinha entrado na tentativa anterior — não foi enviado de novo)'
                                 if r.get('ja_tinha_entrado') else ''))
            except ErroEnvio as e:
                res_erro.append(f"✗ Cliente {p['cliente']} · {p['empresa_nome']}: {e}")
            except Exception as e:  # rede, servidor fora etc.
                res_erro.append(f"✗ Cliente {p['cliente']} · {p['empresa_nome']}: falha de comunicação ({e})")
            prog.setValue(n)
        prog.close()
        agrupar_mod.registrar(do_dia)   # os outros PCs passam a ver que este cliente já teve pedido hoje
        if self.b_enviar is not None:
            faltam = [p for p in self.pedidos if not p['erros'] and not p.get('enviado')]
            self.b_enviar.setText(f'📤 Reenviar os que falharam ({len(faltam)})' if faltam else '✓ Enviados')
            self.b_enviar.setEnabled(bool(faltam))
        texto = '\n'.join(res_ok + res_erro)
        faltam = [p for p in self.pedidos if not p['erros'] and not p.get('enviado')]
        if not faltam:
            self.tudo_enviado = True
            QtWidgets.QMessageBox.information(
                self, 'Resultado do envio',
                f'{len(res_ok)} pedido(s) enviado(s) ao WMC.\n\n{texto}')
            self.accept()
            return
        QtWidgets.QMessageBox.warning(self, 'Resultado do envio',
                                      f'{len(res_ok)} enviado(s), {len(res_erro)} com falha.\n\n{texto}\n\n'
                                      'Use "Reenviar os que falharam" para tentar de novo só esses.')

    def _card(self, i, p):
        card = QtWidgets.QFrame(); card.setProperty('class', 'card')
        if p['erros']:
            card.setStyleSheet('QFrame{background:#fff;border:1px solid rgba(220,38,38,.4);border-radius:14px}')
        c = QtWidgets.QVBoxLayout(card); c.setContentsMargins(14, 12, 14, 12); c.setSpacing(6)
        selo = ('<span style="color:#b91c1c">✗ erro</span>' if p['erros']
                else ('<span style="color:#b4235c">⎇ dividido</span>' if p['dividido']
                      else '<span style="color:#067a54">✓ ok</span>'))
        c.addWidget(QtWidgets.QLabel(f"<b style='color:{ROSA}'>#{i}</b> &nbsp;<span style='color:#7b879e'>"
                                     f"{p['origem']}</span> &nbsp; <b>{nome_tipo(p.get('tipo'))}</b> &nbsp; {selo}"))
        c.addWidget(QtWidgets.QLabel(
            f"Cliente <b>{p['cliente']}</b> {p['cliente_nome']} "
            f"{('· CNPJ ' + p['cliente_cnpj'] + ' ') if p.get('cliente_cnpj') else ''}"
            f"<span style='background:#e8edf5;border-radius:5px;padding:1px 6px'>{p['uf'] or '?'}</span> "
            f"· Vendedor <b>{p['vendedor']}</b>"))
        imp = ''
        if p.get('st') or p.get('fcp'):
            imp = (f" &nbsp;·&nbsp; ICMS-ST <b>{real(p['st'])}</b> &nbsp;·&nbsp; FCP-ST <b>{real(p['fcp'])}</b>"
                   f" &nbsp;·&nbsp; <span style='color:{ROSA}'>total da nota ≈ <b>{real(p['total_nota'])}</b></span>")
        des = f" &nbsp;·&nbsp; com desconto {real(p['liquido'])}" if p.get('desconto') else ''
        emp = QtWidgets.QLabel(f"➜ <b>{p['empresa_nome']}</b> &nbsp;·&nbsp; produtos <b>{real(p['total'])}</b>{des}{imp}")
        emp.setWordWrap(True)
        emp.setStyleSheet('background:#f6f8fc;border:1px solid #e1e7ef;border-radius:8px;padding:6px 10px')
        c.addWidget(emp)
        # um rótulo por item (um rótulo grande com quebra de linha calculava a altura errada
        # e o texto passava por cima do cartão de baixo)
        for it in p['itens']:
            txt = (f"• <b>{it['produto_cod']}</b> &nbsp;{str(it.get('descricao',''))[:45]} &nbsp;—&nbsp; "
                   f"{fmt_qtde(it['qtde'])} × {real(it['preco'])} = <b>{real(it['qtde']*it['preco'])}</b>"
                   f" &nbsp;<span style='color:#7b879e'>[{it.get('categoria','')}]</span>"
                   + (f" &nbsp;<span style='color:#9a3412'>ST {real(it['st'])}"
                      + (f" + FCP {real(it['fcp'])}" if it.get('fcp') else '')
                      + f" <span style='color:#a3adbf'>(MVA {it['mva']:g}% · {it['aliq_st']:g}%)</span></span>"
                      if it.get('st') or it.get('fcp') else ''))
            lb = QtWidgets.QLabel(txt); lb.setStyleSheet('font-size:12.5px')
            c.addWidget(lb)
            if it.get('aviso'):
                av = QtWidgets.QLabel(f"⚠ {it['aviso']}"); av.setWordWrap(True)
                av.setStyleSheet('color:#9a5a06;font-size:12px;padding-left:14px')
                av.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Minimum)
                c.addWidget(av)
        junta = agrupar_mod.texto(p, self.pedidos, previa=True) if self.agrupa else ''
        if junta:
            jl = QtWidgets.QLabel(f'🔗 {junta}'); jl.setWordWrap(True)
            jl.setStyleSheet('background:#eaf2ff;border:1px solid #8db4f0;border-radius:8px;padding:5px 9px;color:#1d3f77;font-size:12px')
            c.addWidget(jl)
        for a in p['avisos']:
            al = QtWidgets.QLabel(f'⚠ {a}'); al.setWordWrap(True)
            al.setStyleSheet('background:#FFF6E0;border:1px solid #E3B341;border-radius:8px;padding:5px 9px;color:#8a6400;font-size:12px')
            c.addWidget(al)
        for e in p['erros']:
            el = QtWidgets.QLabel(f'✗ {e}'); el.setWordWrap(True)
            el.setStyleSheet('background:rgba(220,38,38,.1);border:1px solid rgba(220,38,38,.3);border-radius:8px;padding:5px 9px;color:#b91c1c;font-size:12px')
            c.addWidget(el)
        return card

    def _navegador(self):
        import tempfile
        import webbrowser
        saida = os.path.join(tempfile.gettempdir(), 'conferencia_pedidos.html')
        gerar_conferencia(self.pedidos, saida, nome_arquivo='montado na janela')
        webbrowser.open('file:///' + saida.replace('\\', '/'))


class DialogQuemRecebe(QtWidgets.QDialog):
    """Vários pedidos: quais dos clientes já marcados recebem também o próximo (ex. a bonificação)."""
    def __init__(self, catalogo, clientes, tipo, pai=None):
        super().__init__(pai)
        self._clientes = clientes; self._tipo = tipo
        self.setWindowTitle(f'Quem recebe: {tipo}'); self.resize(620, 520); self.setStyleSheet(QSS)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(16, 16, 16, 16); v.setSpacing(10)
        t = QtWidgets.QLabel(f'<b>{tipo}</b> — desmarque os clientes que <b>não</b> vão receber. '
                             'Vendedor e OC continuam os mesmos de cada cliente.')
        t.setWordWrap(True); v.addWidget(t)
        self.lista = QtWidgets.QListWidget(); self.lista.setAlternatingRowColors(True)
        for c in clientes:
            cli = catalogo.cliente(c) or {}
            it = QtWidgets.QListWidgetItem(f"{c} — {cli.get('NOME') or ''}  ·  {cli.get('UF') or '?'}")
            it.setFlags(QtCore.Qt.ItemIsEnabled)      # quem marca/desmarca é o clique na linha
            it.setCheckState(QtCore.Qt.Checked); it.setData(QtCore.Qt.UserRole, c)
            self.lista.addItem(it)
        self.lista.itemClicked.connect(self._alternar); v.addWidget(self.lista, 1)
        h = QtWidgets.QHBoxLayout()
        for txt, est in (('Marcar todos', QtCore.Qt.Checked), ('Desmarcar todos', QtCore.Qt.Unchecked)):
            b = QtWidgets.QPushButton(txt); b.setObjectName('sec')
            b.clicked.connect(lambda _=False, e=est: self._todos(e)); h.addWidget(b)
        h.addStretch()
        b_c = QtWidgets.QPushButton('Cancelar'); b_c.setObjectName('sec'); b_c.clicked.connect(self.reject)
        self.b_ok = QtWidgets.QPushButton(''); self.b_ok.clicked.connect(self.accept); self.b_ok.setDefault(True)
        h.addWidget(b_c); h.addWidget(self.b_ok); v.addLayout(h)
        self._contar()

    def _itens(self):
        return [self.lista.item(i) for i in range(self.lista.count())]

    def _alternar(self, it):
        it.setCheckState(QtCore.Qt.Unchecked if it.checkState() == QtCore.Qt.Checked else QtCore.Qt.Checked)
        self._contar()

    def _todos(self, estado):
        for it in self._itens():
            it.setCheckState(estado)
        self._contar()

    def _contar(self):
        n = len(self.dados())
        self.b_ok.setText(f'Continuar com {n} cliente(s)'); self.b_ok.setEnabled(n > 0)

    def dados(self):
        """{cliente: (vendedor, oc)} dos que continuam marcados."""
        return {it.data(QtCore.Qt.UserRole): self._clientes[it.data(QtCore.Qt.UserRole)]
                for it in self._itens() if it.checkState() == QtCore.Qt.Checked}


class DialogVariosPedidos(QtWidgets.QDialog):
    """Vários pedidos: marca os clientes (esquerda) e define vendedor e OC de cada um (direita).
    Vendedor vem do cadastro do cliente (se ativo); sem cadastro fica em branco p/ escolher.
    OC aparece "obrigatória" p/ quem exige (marca no cadastro ou REDE TRAPEZIO)."""
    LIMITE = 300

    def __init__(self, catalogo, perfil, inicial=None, pai=None):
        super().__init__(pai)
        self.cat = catalogo; self.perfil = perfil
        self.setWindowTitle('Vários pedidos — clientes, vendedor e OC')
        tela = QtGui.QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(1400, tela.width() - 40), min(760, tela.height() - 60))
        self.setStyleSheet(QSS)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(16, 16, 16, 16); v.setSpacing(10)
        ajuda = QtWidgets.QLabel(
            'Marque os clientes à esquerda. À direita confira o <b>vendedor</b> (vem do cadastro do cliente; '
            'em branco = escolha) e a <b>OC</b> — <b style="color:#b91c1c">vermelho</b> = OC obrigatória. '
            'Itens para filial vão automático para o mesmo vendedor na filial (ex. LUCAS → LUCAS SC). '
            '<b>Visita:</b> se o vendedor do cliente não esteve no cliente no período, ele fica em branco '
            '(escolha o RESGATE ou o gestor).')
        ajuda.setWordWrap(True); v.addWidget(ajuda)     # sem quebrar linha a janela ficava maior que a tela
        corpo = QtWidgets.QHBoxLayout(); corpo.setSpacing(12)

        # ---- esquerda: buscar e marcar
        esq = QtWidgets.QVBoxLayout()
        self.busca = QtWidgets.QLineEdit(); self.busca.setPlaceholderText('Buscar por nome, código, UF, rede ou CNPJ')
        self.busca.textChanged.connect(self._filtrar); esq.addWidget(self.busca)
        self.lista = QtWidgets.QListWidget(); self.lista.setAlternatingRowColors(True)
        self.lista.itemClicked.connect(self._alternar)
        self._todos = {}
        for c, cli in sorted(self.cat.clientes.items(), key=lambda kv: (not kv[1].get('NOME'), kv[1].get('NOME') or '')):
            if str(cli.get('SITUACAO') or 'A') == 'I':
                continue
            rede = (cli.get('REDE') or '').strip()
            rede = '' if rede.upper() in ('', 'SEM REDE') else f'  ·  {rede}'
            it = QtWidgets.QListWidgetItem(f"{c} — {cli.get('NOME') or '(sem nome no cadastro)'}  ·  {cli.get('UF') or '?'}{rede}{extra_cli(cli)}")
            it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable)
            it.setCheckState(QtCore.Qt.Unchecked)
            it.setData(QtCore.Qt.UserRole, c)
            self.lista.addItem(it); self._todos[c] = it
        esq.addWidget(self.lista, 1)
        be = QtWidgets.QHBoxLayout()
        b_todos = QtWidgets.QPushButton('Marcar os filtrados'); b_todos.setObjectName('sec')
        b_todos.clicked.connect(self._marcar_filtrados)
        b_limpar = QtWidgets.QPushButton('Limpar'); b_limpar.setObjectName('sec')
        b_limpar.clicked.connect(self._limpar)
        be.addWidget(b_todos); be.addWidget(b_limpar); be.addStretch(); esq.addLayout(be)
        we = QtWidgets.QWidget(); we.setLayout(esq); corpo.addWidget(we, 4)

        # ---- direita: escolhidos com vendedor e OC
        dir_ = QtWidgets.QVBoxLayout()
        topo = QtWidgets.QHBoxLayout()
        self.lbl_sel = QtWidgets.QLabel('0 clientes'); self.lbl_sel.setStyleSheet('font-weight:700')
        topo.addWidget(self.lbl_sel); topo.addSpacing(14)
        topo.addWidget(QtWidgets.QLabel('Visita nos últimos'))
        from .tela_nova import Dias
        self.sp_dias = Dias(dias_visita())
        self.sp_dias.setToolTip('Vendedor que não visitou o cliente nesse período perde a venda (fica em branco)')
        self.sp_dias.editingFinished.connect(lambda: self._mudou_dias(self.sp_dias.value()))
        topo.addWidget(self.sp_dias); topo.addWidget(QtWidgets.QLabel('dias')); topo.addStretch()
        topo.addWidget(QtWidgets.QLabel('Vendedor p/ os em branco:'))
        self.cb_vazios = QtWidgets.QComboBox(); popular_vendedores(self.cb_vazios, self.cat, perfil)
        self.cb_vazios.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cb_vazios.setMinimumContentsLength(12)
        topo.addWidget(self.cb_vazios, 1)
        b_ap = QtWidgets.QPushButton('Aplicar'); b_ap.setObjectName('sec'); b_ap.clicked.connect(self._aplicar_vazios)
        topo.addWidget(b_ap); dir_.addLayout(topo)
        self.tab = QtWidgets.QTableWidget(0, 5)
        self.tab.setHorizontalHeaderLabels(['Cliente', 'Vendedor', 'Visita', 'Nº OC', ''])
        hh = self.tab.horizontalHeader()
        hh.setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        self.tab.setColumnWidth(1, 200); self.tab.setColumnWidth(2, 215); self.tab.setColumnWidth(3, 110)
        self.tab.setWordWrap(False)
        self.tab.setColumnWidth(4, 44)
        self.tab.verticalHeader().setVisible(False)
        self.tab.verticalHeader().setDefaultSectionSize(40)
        # campos dentro da tabela: mais baixos que os do resto da tela (senão ficam cortados)
        self.tab.setStyleSheet('QTableWidget QComboBox, QTableWidget QLineEdit{padding:3px 8px;'
                               'border-radius:6px;font-size:13px;margin:3px}'
                               'QTableWidget QLineEdit:focus, QTableWidget QComboBox:focus{padding:2px 7px}')
        dir_.addWidget(self.tab, 1)
        wd = QtWidgets.QWidget(); wd.setLayout(dir_); corpo.addWidget(wd, 6)
        v.addLayout(corpo, 1)

        bb = QtWidgets.QHBoxLayout()
        cancel = QtWidgets.QPushButton('Cancelar'); cancel.setObjectName('sec'); cancel.clicked.connect(self.reject)
        ok = QtWidgets.QPushButton('Confirmar clientes'); ok.clicked.connect(self._ok)
        bb.addStretch(); bb.addWidget(cancel); bb.addWidget(ok); v.addLayout(bb)

        self._linhas = {}   # cliente -> (combo vendedor, campo OC, exige)
        self._vis = {}      # cliente -> célula da visita
        self._sug = {}      # cliente -> vendedor do cadastro (sugerido)
        self._auto = set()  # clientes cujo vendedor a pessoa ainda não mexeu (segue a regra da visita)
        self.lista.itemChanged.connect(self._mudou_marca)
        for c, (vend, oc) in (inicial or {}).items():
            if c in self._todos:
                self._todos[c].setCheckState(QtCore.Qt.Checked)   # cria a linha
                cb, ed, _ = self._linhas[c]
                i = cb.findData(vend) if vend is not None else -1
                if i >= 0:
                    cb.setCurrentIndex(i)
                self._auto.discard(c)       # já escolhido antes: respeita
                ed.setText(oc or '')

    # ---- esquerda
    def _filtrar(self, texto):
        t = (texto or '').lower()
        for it in self._todos.values():
            it.setHidden(t not in it.text().lower())

    def _alternar(self, it):
        it.setCheckState(QtCore.Qt.Unchecked if it.checkState() == QtCore.Qt.Checked else QtCore.Qt.Checked)

    def _marcar_filtrados(self):
        vis = [it for it in self._todos.values() if not it.isHidden() and it.checkState() != QtCore.Qt.Checked]
        if len(vis) + len(self._linhas) > self.LIMITE:
            QtWidgets.QMessageBox.warning(self, 'Muitos clientes',
                                          f'São {len(vis)} clientes no filtro. Filtre mais (máximo {self.LIMITE} por vez).')
            return
        for it in vis:
            it.setCheckState(QtCore.Qt.Checked)

    def _limpar(self):
        for c in list(self._linhas):
            self._todos[c].setCheckState(QtCore.Qt.Unchecked)

    def _mudou_marca(self, it):
        c = it.data(QtCore.Qt.UserRole)
        if it.checkState() == QtCore.Qt.Checked and c not in self._linhas:
            self._add_linha(c)
        elif it.checkState() != QtCore.Qt.Checked and c in self._linhas:
            self._tirar_linha(c)
        self.lbl_sel.setText(f'{len(self._linhas)} clientes')

    # ---- direita
    def _add_linha(self, c):
        cli = self.cat.cliente(c) or {}
        exige = exige_oc(cli)
        r = self.tab.rowCount(); self.tab.insertRow(r)
        it = QtWidgets.QTableWidgetItem(f"{c} — {cli.get('NOME') or ''}  ·  {cli.get('UF') or '?'}")
        it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable)
        it.setData(QtCore.Qt.UserRole, c)
        if exige:
            it.setForeground(QtGui.QColor('#b91c1c')); it.setToolTip('Este cliente exige OC')
        self.tab.setItem(r, 0, it)
        cb = QtWidgets.QComboBox(); popular_vendedores(cb, self.cat, self.perfil)
        self.tab.setCellWidget(r, 1, cb)
        vi = QtWidgets.QTableWidgetItem(''); vi.setFlags(vi.flags() & ~QtCore.Qt.ItemIsEditable)
        self.tab.setItem(r, 2, vi); self._vis[c] = vi
        self._sug[c] = self.cat.vendedor_do_cliente(c)
        self._auto.add(c)
        ed = QtWidgets.QLineEdit(); ed.setPlaceholderText('OBRIGATÓRIA' if exige else 'opcional')
        if exige:
            ed.setStyleSheet('QLineEdit{border:1px solid #b91c1c}')
            pal = ed.palette(); pal.setColor(QtGui.QPalette.PlaceholderText, QtGui.QColor('#d46a6a')); ed.setPalette(pal)
        self.tab.setCellWidget(r, 3, ed)
        bx = botao_lixo('Tirar este cliente')
        bx.clicked.connect(lambda _=False, cc=c: self._todos[cc].setCheckState(QtCore.Qt.Unchecked))
        self.tab.setCellWidget(r, 4, bx)
        self._linhas[c] = (cb, ed, exige)
        self._aplicar_regra(c)
        cb.currentIndexChanged.connect(lambda _=0, cc=c: self._mostrar_visita(cc))
        cb.activated.connect(lambda _=0, cc=c: self._auto.discard(cc))   # a pessoa escolheu: respeita

    def _tirar_linha(self, c):
        for r in range(self.tab.rowCount()):
            if self.tab.item(r, 0).data(QtCore.Qt.UserRole) == c:
                self.tab.removeRow(r); break
        self._linhas.pop(c, None); self._vis.pop(c, None); self._sug.pop(c, None); self._auto.discard(c)

    def _aplicar_regra(self, c):
        """Vendedor do cadastro só fica se visitou o cliente no período; senão em branco."""
        cb = self._linhas[c][0]
        sug = self._sug.get(c)
        _t, _cor, visitou = situacao_visita(self.cat, c, sug, self.sp_dias.value())
        i = cb.findData(sug) if (sug is not None and visitou) else -1
        cb.blockSignals(True); cb.setCurrentIndex(max(i, 0)); cb.blockSignals(False)
        self._mostrar_visita(c)

    def _mostrar_visita(self, c):
        cb = self._linhas[c][0]; vi = self._vis[c]
        vend = cb.currentData(); dias = self.sp_dias.value()
        if vend is None and self._sug.get(c) is not None:
            sug = self._sug[c]
            t, _cor, _v = situacao_visita(self.cat, c, sug, dias)
            nome = nome_base((self.cat.vendedor(sug) or {}).get('NOME')) or str(sug)
            vi.setText(f"{nome.split(' ')[0]}: {t}"); vi.setForeground(QtGui.QColor('#b91c1c'))
            vi.setToolTip(f'O vendedor do cliente ({nome}) não visitou nos últimos {dias} dias: '
                          'perde a venda. Escolha o RESGATE ou o gestor.')
            return
        t, cor, _v = situacao_visita(self.cat, c, vend, dias)
        vi.setText(t); vi.setForeground(QtGui.QColor(cor)); vi.setToolTip(t)

    def _mudou_dias(self, n):
        salvar_dias_visita(n)
        for c in list(self._linhas):
            if c in self._auto:
                self._aplicar_regra(c)
            else:
                self._mostrar_visita(c)

    def _aplicar_vazios(self):
        cod = self.cb_vazios.currentData()
        if cod is None:
            return
        for c, (cb, _ed, _e) in self._linhas.items():
            if cb.currentData() is None:
                cb.setCurrentIndex(cb.findData(cod)); self._auto.discard(c)

    def _ok(self):
        if not self._linhas:
            QtWidgets.QMessageBox.warning(self, 'Vários pedidos', 'Marque pelo menos um cliente.'); return
        sem_vend = [c for c, (cb, _ed, _e) in self._linhas.items() if cb.currentData() is None]
        sem_oc = [c for c, (_cb, ed, e) in self._linhas.items() if e and not ed.text().strip()]
        msg = []
        if sem_vend:
            msg.append('Escolha o vendedor de: ' + ', '.join(sem_vend))
        if sem_oc:
            msg.append('Estes clientes exigem OC — preencha: ' + ', '.join(sem_oc))
        if msg:
            QtWidgets.QMessageBox.warning(self, 'Falta preencher', '\n\n'.join(msg)); return
        self.accept()

    def dados(self):
        """{cliente: (vendedor, oc)} na ordem da tabela."""
        out = {}
        for r in range(self.tab.rowCount()):
            c = self.tab.item(r, 0).data(QtCore.Qt.UserRole)
            cb, ed, _e = self._linhas[c]
            out[c] = (cb.currentData(), ed.text().strip())
        return out


class TelaOrcamentos(QtWidgets.QMainWindow):
    """Meus orçamentos: lista os salvos no PC e deixa abrir, ver espelho, virar pedido ou excluir."""
    COLS = ['Número', 'Data', 'Cliente', 'Vendedor', 'Total', 'Situação']

    def __init__(self, menu):
        super().__init__(menu)
        self.menu = menu; self.cat = menu.cat
        self.setWindowTitle('WMC Vendas — Meus orçamentos')
        self.resize(980, 620); self.setStyleSheet(QSS)
        central = QtWidgets.QWidget(); central.setObjectName('fundo'); self.setCentralWidget(central)
        v = QtWidgets.QVBoxLayout(central); v.setContentsMargins(16, 16, 16, 16); v.setSpacing(10)
        topo = QtWidgets.QHBoxLayout()
        t = QtWidgets.QLabel('Meus orçamentos'); t.setStyleSheet(f'color:{MARINHO};font-size:18px;font-weight:800')
        topo.addWidget(t); topo.addStretch()
        self.ck_conv = QtWidgets.QCheckBox('Mostrar os que já viraram pedido'); self.ck_conv.toggled.connect(self.recarregar)
        topo.addWidget(self.ck_conv)
        b_novo = QtWidgets.QPushButton('＋ Novo orçamento'); b_novo.clicked.connect(lambda: menu._abrir_orcamento_novo())
        topo.addWidget(b_novo); v.addLayout(topo)
        self.busca = QtWidgets.QLineEdit(); self.busca.setPlaceholderText('Buscar por número, cliente ou vendedor...')
        self.busca.textChanged.connect(self.recarregar); v.addWidget(self.busca)
        self.tab = QtWidgets.QTableWidget(0, len(self.COLS)); self.tab.setHorizontalHeaderLabels(self.COLS)
        self.tab.horizontalHeader().setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        self.tab.verticalHeader().setVisible(False); self.tab.setAlternatingRowColors(True)
        self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.tab.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.tab.cellDoubleClicked.connect(lambda *_: self._abrir())
        v.addWidget(self.tab, 1)
        rod = QtWidgets.QHBoxLayout()
        for txt, cb, sec in (('🗑 Excluir', self._excluir, True), ('📄 Espelho p/ cliente', self._espelho, True),
                             ('✏ Abrir / editar', self._abrir, True), ('🧾 Virar pedido', self._virar, False)):
            b = QtWidgets.QPushButton(txt); b.clicked.connect(cb)
            if sec:
                b.setObjectName('sec')
            rod.addWidget(b)
            if txt.startswith('🗑'):
                rod.addStretch()
        v.addLayout(rod)
        self.recarregar()

    def showEvent(self, e):
        self.recarregar(); super().showEvent(e)

    def recarregar(self, *_):
        t = self.busca.text().strip().lower()
        self._orcs = []
        for o in orc_mod.listar(self.menu.perfil):
            if o.get('status') == 'virou_pedido' and not self.ck_conv.isChecked():
                continue
            vend = self.cat.vendedor(o.get('vendedor')) or {}
            o['_vend_nome'] = vend.get('NOME') or str(o.get('vendedor') or '—')
            texto = f"{o['numero']} {o.get('cliente')} {o.get('cliente_nome')} {o['_vend_nome']}".lower()
            if t and t not in texto:
                continue
            self._orcs.append(o)
        self.tab.setRowCount(len(self._orcs))
        for i, o in enumerate(self._orcs):
            sit = ('✓ virou pedido ' + ', '.join(o.get('pedidos') or [])) if o.get('status') == 'virou_pedido' else 'aberto'
            vals = [o['numero'], (o.get('criado') or '')[:16], f"{o.get('cliente')} — {o.get('cliente_nome') or ''}",
                    o['_vend_nome'], real(o.get('total') or 0), sit]
            for c, val in enumerate(vals):
                self.tab.setItem(i, c, QtWidgets.QTableWidgetItem(str(val)))

    def _sel(self):
        r = self.tab.currentRow()
        if not (0 <= r < len(self._orcs)):
            QtWidgets.QMessageBox.information(self, 'Orçamentos', 'Clique num orçamento da lista primeiro.')
            return None
        return orc_mod.ler(self._orcs[r]['numero'])

    def _abrir(self):
        o = self._sel()
        if o:
            self.menu._abrir_janela('orcamento', o['bruto'], o['numero'])

    def _virar(self):
        o = self._sel()
        if not o:
            return
        if o.get('status') == 'virou_pedido':
            r = QtWidgets.QMessageBox.question(self, 'Virar pedido',
                f"Este orçamento já virou o(s) pedido(s) {', '.join(o.get('pedidos') or [])}.\nLançar de novo mesmo assim?")
            if r != QtWidgets.QMessageBox.Yes:
                return
        self.menu._abrir_janela('pedido', o['bruto'], o['numero'])

    def _espelho(self):
        o = self._sel()
        if o:
            cam = espelho_mod.gerar(o, self.cat, regras=getattr(self.menu, 'regras', None))
            webbrowser.open('file:///' + os.path.abspath(cam).replace(os.sep, '/'))

    def _excluir(self):
        o = self._sel()
        if not o:
            return
        r = QtWidgets.QMessageBox.question(self, 'Excluir', f"Excluir o orçamento {o['numero']} ({o.get('cliente_nome')})?")
        if r == QtWidgets.QMessageBox.Yes:
            orc_mod.excluir(o['numero']); self.recarregar()


class DialogDetalhe(QtWidgets.QDialog):
    """Ficha de um cliente ou produto (só leitura) com botões de ação."""
    def __init__(self, titulo, linhas, acoes, pai=None):
        super().__init__(pai)
        self.setWindowTitle(titulo); self.setStyleSheet(QSS); self.setMinimumWidth(520)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(10)
        t = QtWidgets.QLabel(titulo); t.setWordWrap(True)
        t.setStyleSheet(f'color:{MARINHO};font-size:16px;font-weight:800'); v.addWidget(t)
        card = QtWidgets.QFrame(); card.setProperty('class', 'card')
        g = QtWidgets.QGridLayout(card); g.setContentsMargins(14, 12, 14, 12); g.setVerticalSpacing(6)
        for i, (rot, val) in enumerate(linhas):
            r = QtWidgets.QLabel(rot); r.setStyleSheet('color:#7b879e;font-weight:700')
            x = QtWidgets.QLabel(str(val)); x.setWordWrap(True)
            x.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
            g.addWidget(r, i, 0, QtCore.Qt.AlignTop); g.addWidget(x, i, 1)
        g.setColumnStretch(1, 1); v.addWidget(card)
        rod = QtWidgets.QHBoxLayout(); rod.addStretch()
        f = QtWidgets.QPushButton('Fechar'); f.setObjectName('sec'); f.clicked.connect(self.reject); rod.addWidget(f)
        for txt, cb in acoes:
            b = QtWidgets.QPushButton(txt)
            b.clicked.connect(lambda _=False, cb=cb: (self.accept(), cb()))
            rod.addWidget(b)
        v.addLayout(rod)


class TelaConsulta(QtWidgets.QMainWindow):
    """Base de consulta: busca + tabela (só leitura), visual Freedom.
    ao_abrir(codigo): chamado no duplo-clique (código = 1ª coluna)."""
    def __init__(self, titulo, colunas, linhas, pai=None, ao_abrir=None):
        super().__init__(pai)
        self._ao_abrir = ao_abrir
        self.setWindowTitle(f'WMC Vendas — {titulo}')
        self.resize(900, 680); self.setStyleSheet(QSS)
        self._linhas = linhas  # lista de tuplas (já formatadas)
        central = QtWidgets.QWidget(); central.setObjectName('fundo'); self.setCentralWidget(central)
        v = QtWidgets.QVBoxLayout(central); v.setContentsMargins(16, 16, 16, 16); v.setSpacing(10)
        topo = QtWidgets.QLabel(titulo); topo.setStyleSheet(f'color:{MARINHO};font-size:18px;font-weight:800')
        v.addWidget(topo)
        self.busca = QtWidgets.QLineEdit(); self.busca.setPlaceholderText('Buscar...')
        self.busca.textChanged.connect(self._filtrar); v.addWidget(self.busca)
        self.tab = QtWidgets.QTableWidget(0, len(colunas))
        self.tab.setHorizontalHeaderLabels(colunas)
        self.tab.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        self.tab.verticalHeader().setVisible(False)
        self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.tab.setAlternatingRowColors(True)
        self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        if ao_abrir:
            self.tab.cellDoubleClicked.connect(lambda r, _c: self._ao_abrir(self.tab.item(r, 0).text()))
        v.addWidget(self.tab, 1)
        self.lbl = QtWidgets.QLabel(''); self.lbl.setStyleSheet('color:#7b879e'); v.addWidget(self.lbl)
        if ao_abrir:
            self.lbl_dica = QtWidgets.QLabel('Dê dois cliques numa linha para ver a ficha completa.')
            self.lbl_dica.setStyleSheet('color:#7b879e;font-size:12px'); v.addWidget(self.lbl_dica)
        self._preencher(self._linhas)

    def _preencher(self, linhas):
        linhas = linhas[:3000]  # tabela leve; a busca acha o resto
        self.tab.setUpdatesEnabled(False)
        self.tab.setRowCount(len(linhas))
        for i, lin in enumerate(linhas):
            for c, val in enumerate(lin):
                self.tab.setItem(i, c, QtWidgets.QTableWidgetItem(str(val)))
        self.tab.setUpdatesEnabled(True)
        self.lbl.setText(f'{len(linhas)} de {len(self._linhas)}')

    def _filtrar(self, texto):
        t = (texto or '').lower()
        if not t:
            self._preencher(self._linhas); return
        self._preencher([l for l in self._linhas if any(t in str(x).lower() for x in l)])


class DialogTrocarSenha(QtWidgets.QDialog):
    """A própria pessoa troca a senha (atual + nova 2x). convite=True: aberto após login com senha padrão."""
    def __init__(self, acessos, usuario, convite=False, pai=None):
        super().__init__(pai)
        self.acessos, self.usuario = acessos, usuario
        self.setWindowTitle('Trocar minha senha'); self.setStyleSheet(QSS); self.setMinimumWidth(380)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(22, 20, 22, 20); v.setSpacing(10)
        t = QtWidgets.QLabel('🔑 Trocar minha senha'); t.setStyleSheet(f'color:{MARINHO};font-size:16px;font-weight:800')
        v.addWidget(t)
        if convite:
            c = QtWidgets.QLabel('Você está com a senha que o administrador passou. Para ninguém entrar no seu nome, troque agora.')
            c.setWordWrap(True); c.setStyleSheet('color:#8a6400;background:#FFF6E0;border:1px solid #E3B341;'
                                                 'border-radius:8px;padding:6px 9px')
            v.addWidget(c)
        self.ed_atual, self.ed_nova, self.ed_conf = (QtWidgets.QLineEdit() for _ in range(3))
        for ed, ph in ((self.ed_atual, 'Senha atual'), (self.ed_nova, 'Senha nova (mínimo 6 caracteres)'),
                       (self.ed_conf, 'Repita a senha nova')):
            ed.setPlaceholderText(ph); ed.setEchoMode(QtWidgets.QLineEdit.Password); v.addWidget(ed)
        self.ed_conf.returnPressed.connect(self._salvar)
        self.erro = QtWidgets.QLabel(''); self.erro.setStyleSheet('color:#b91c1c;font-size:12px'); v.addWidget(self.erro)
        rod = QtWidgets.QHBoxLayout(); rod.addStretch()
        b0 = QtWidgets.QPushButton('Agora não' if convite else 'Cancelar'); b0.setObjectName('sec'); b0.clicked.connect(self.reject)
        b1 = QtWidgets.QPushButton('Salvar'); b1.clicked.connect(self._salvar)
        rod.addWidget(b0); rod.addWidget(b1); v.addLayout(rod)
        self.ed_atual.setFocus()

    def _salvar(self):
        if self.ed_nova.text() != self.ed_conf.text():
            self.erro.setText('A senha nova e a repetição não são iguais.'); return
        motivo = self.acessos.trocar_senha(self.usuario, self.ed_atual.text(), self.ed_nova.text())
        if motivo:
            self.erro.setText(motivo); return
        QtWidgets.QMessageBox.information(self, 'Senha trocada', 'Pronto! Da próxima vez, entre com a senha nova.')
        self.accept()


NIVEL_TXT = {'dono': '👑 Dono', 'admin': '🛡 Administrador', 'vendedor': 'Vendedor'}


class DialogSenhaNova(QtWidgets.QDialog):
    """Administrador/dono define a senha de outra pessoa (ela troca no próximo acesso)."""
    def __init__(self, titulo, explicacao, pai=None):
        super().__init__(pai)
        self.setWindowTitle(titulo); self.setStyleSheet(QSS); self.setMinimumWidth(380)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(22, 20, 22, 20); v.setSpacing(10)
        t = QtWidgets.QLabel(titulo); t.setStyleSheet(f'color:{MARINHO};font-size:16px;font-weight:800'); v.addWidget(t)
        e = QtWidgets.QLabel(explicacao); e.setWordWrap(True); e.setStyleSheet('color:#5b6880'); v.addWidget(e)
        self.ed1, self.ed2 = QtWidgets.QLineEdit(), QtWidgets.QLineEdit()
        for ed, ph in ((self.ed1, 'Senha (mínimo 6 caracteres)'), (self.ed2, 'Repita a senha')):
            ed.setPlaceholderText(ph); ed.setEchoMode(QtWidgets.QLineEdit.Password); v.addWidget(ed)
        self.erro = QtWidgets.QLabel(''); self.erro.setStyleSheet('color:#b91c1c;font-size:12px'); v.addWidget(self.erro)
        rod = QtWidgets.QHBoxLayout(); rod.addStretch()
        b0 = QtWidgets.QPushButton('Cancelar'); b0.setObjectName('sec'); b0.clicked.connect(self.reject)
        b1 = QtWidgets.QPushButton('Salvar'); b1.clicked.connect(self._ok)
        rod.addWidget(b0); rod.addWidget(b1); v.addLayout(rod)
        self.ed2.returnPressed.connect(self._ok)
        self.senha = None

    def _ok(self):
        if len(self.ed1.text().strip()) < 6:
            self.erro.setText('A senha precisa ter pelo menos 6 caracteres.'); return
        if self.ed1.text() != self.ed2.text():
            self.erro.setText('As duas senhas não são iguais.'); return
        self.senha = self.ed1.text().strip(); self.accept()


class DialogUsuario(QtWidgets.QDialog):
    """Criar/alterar um usuário: nome, nível e vendedores (lista com busca)."""
    def __init__(self, acessos, ator, cat, usuario=None, pai=None):
        super().__init__(pai)
        self.acessos, self.ator, self.cat = acessos, ator, cat
        reg = acessos._reg(usuario) if usuario else None
        self.novo = reg is None
        self.setWindowTitle('Novo usuário' if self.novo else f'Alterar {usuario}')
        self.setStyleSheet(QSS); self.resize(520, 640)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(20, 18, 20, 18); v.setSpacing(8)
        f = QtWidgets.QFormLayout(); f.setSpacing(8)
        self.ed_user = QtWidgets.QLineEdit(usuario or ''); self.ed_user.setPlaceholderText('ex.: joao (sem espaço)')
        self.ed_user.setEnabled(self.novo)
        self.ed_nome = QtWidgets.QLineEdit((reg or {}).get('nome', ''))
        self.cb_tipo = QtWidgets.QComboBox()
        self.cb_tipo.addItem('Só os vendedores marcados', 'proprio')
        if ator.dono or (reg and reg.get('tipo') == 'todos'):
            self.cb_tipo.addItem('Todos os vendedores', 'todos')
        if reg and reg.get('tipo') == 'supervisor':
            self.cb_tipo.addItem('Supervisor — os marcados + equipe no WMC', 'supervisor')
        i = self.cb_tipo.findData((reg or {}).get('tipo', 'proprio')); self.cb_tipo.setCurrentIndex(max(i, 0))
        if reg and reg.get('dono'):
            self.cb_tipo.setEnabled(False)
        from .acessos import gestao as _g, cria as _c
        self.cb_gestao = QtWidgets.QComboBox()
        for txt, val in (('Ninguém (só a própria senha)', 'nenhuma'), ('Só vendedores', 'vendedores'),
                         ('Todos, inclusive administradores', 'todos')):
            self.cb_gestao.addItem(txt, val)
        self.cb_gestao.setCurrentIndex(max(self.cb_gestao.findData(_g(reg) if reg else 'nenhuma'), 0))
        self.ck_cria = QtWidgets.QCheckBox('Pode criar usuário novo'); self.ck_cria.setChecked(bool(reg) and _c(reg))
        so_dono = ator.dono and not (reg and reg.get('dono'))
        for w in (self.cb_gestao, self.ck_cria):
            w.setEnabled(so_dono)
        f.addRow('Usuário:', self.ed_user); f.addRow('Nome:', self.ed_nome)
        f.addRow('Vê e lança para:', self.cb_tipo); f.addRow('Altera acessos de:', self.cb_gestao); f.addRow('', self.ck_cria)
        if not ator.dono:
            f.addRow('', QtWidgets.QLabel('<span style="color:#7b879e;font-size:11px">Permissões só o dono muda.</span>'))
        v.addLayout(f)
        self.lb_v = QtWidgets.QLabel('Vendedores que pode usar:'); self.lb_v.setStyleSheet('font-weight:700'); v.addWidget(self.lb_v)
        self.busca = QtWidgets.QLineEdit(); self.busca.setPlaceholderText('🔎 buscar vendedor por nome ou código')
        v.addWidget(self.busca)
        self.lista = QtWidgets.QListWidget()
        marcados = set((reg or {}).get('vendedores', []))
        for cod, vd in sorted(cat.vendedores.items(), key=lambda kv: (kv[1].get('NOME') or '')):
            if int(cod) in cat.ASSISTENTES:
                continue
            it = QtWidgets.QListWidgetItem(f"{vd.get('NOME')} ({cod})")
            it.setData(QtCore.Qt.UserRole, int(cod))
            it.setCheckState(QtCore.Qt.Checked if int(cod) in marcados else QtCore.Qt.Unchecked)
            self.lista.addItem(it)
        v.addWidget(self.lista, 1)
        self.busca.textChanged.connect(self._filtrar)
        self.cb_tipo.currentIndexChanged.connect(self._tipo_mudou); self._tipo_mudou()
        self.erro = QtWidgets.QLabel(''); self.erro.setWordWrap(True); self.erro.setStyleSheet('color:#b91c1c;font-size:12px')
        v.addWidget(self.erro)
        rod = QtWidgets.QHBoxLayout(); rod.addStretch()
        b0 = QtWidgets.QPushButton('Cancelar'); b0.setObjectName('sec'); b0.clicked.connect(self.reject)
        b1 = QtWidgets.QPushButton('Salvar'); b1.clicked.connect(self._salvar)
        rod.addWidget(b0); rod.addWidget(b1); v.addLayout(rod)

    def _filtrar(self, t):
        t = (t or '').lower()
        for i in range(self.lista.count()):
            it = self.lista.item(i); it.setHidden(bool(t) and t not in it.text().lower())

    def _tipo_mudou(self):
        adm = self.cb_tipo.currentData() == 'todos'
        for w in (self.lb_v, self.busca, self.lista):
            w.setEnabled(not adm)
        self.lb_v.setText('Vê e lança para todos os vendedores.' if adm else 'Vendedores que vê e lança:')

    def _salvar(self):
        tipo = self.cb_tipo.currentData()
        vends = [] if tipo == 'todos' else [self.lista.item(i).data(QtCore.Qt.UserRole)
                                            for i in range(self.lista.count())
                                            if self.lista.item(i).checkState() == QtCore.Qt.Checked]
        if tipo != 'todos' and not vends:
            self.erro.setText('Marque pelo menos um vendedor.'); return
        senha = None
        if self.novo:
            d = DialogSenhaNova('Senha inicial', 'A pessoa entra com essa senha e o programa pede para ela trocar.', self)
            if d.exec() != QtWidgets.QDialog.Accepted:
                return
            senha = d.senha
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            motivo = self.acessos.salvar_usuario(self.ator, self.ed_user.text(), self.ed_nome.text(), tipo, vends, senha,
                                                 self.cb_gestao.currentData(), self.ck_cria.isChecked())
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        if motivo:
            self.erro.setText(motivo); return
        self.accept()


class TelaAcessos(QtWidgets.QDialog):
    """Administradores: lista de usuários; redefinir senha, criar, alterar e remover (respeitando os níveis)."""
    def __init__(self, acessos, ator, cat, pai=None):
        super().__init__(pai)
        self.acessos, self.ator, self.cat = acessos, ator, cat
        self.setWindowTitle('WMC Vendas — Acessos'); self.setStyleSheet(QSS); self.resize(860, 600)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(10)
        t = QtWidgets.QLabel('👥 Acessos'); t.setStyleSheet(f'color:{MARINHO};font-size:18px;font-weight:800'); v.addWidget(t)
        regra = {'todos': 'Você altera todos (menos o dono).', 'vendedores': 'Você altera os vendedores.',
                 'nenhuma': 'Você não altera ninguém.'}[ator.gestao]
        if ator.dono:
            regra = 'Você é o dono: altera todos e decide as permissões.'
        elif ator.cria:
            regra += ' Pode criar usuários.'
        s = QtWidgets.QLabel(regra + '  Selecione a pessoa e escolha o que fazer.'); s.setStyleSheet('color:#5b6880')
        v.addWidget(s)
        self.busca = QtWidgets.QLineEdit(); self.busca.setPlaceholderText('🔎 buscar'); v.addWidget(self.busca)
        self.tab = QtWidgets.QTableWidget(0, 6)
        self.tab.setHorizontalHeaderLabels(['Usuário', 'Nome', 'Nível', 'Altera acessos de', 'Vendedores', 'Senha'])
        self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.tab.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.tab.verticalHeader().setVisible(False)
        self.tab.horizontalHeader().setSectionResizeMode(4, QtWidgets.QHeaderView.Stretch)
        v.addWidget(self.tab, 1)
        rod = QtWidgets.QHBoxLayout()
        self.b_senha = QtWidgets.QPushButton('🔑 Redefinir senha'); self.b_senha.clicked.connect(self._senha)
        self.b_edit = QtWidgets.QPushButton('✏ Alterar'); self.b_edit.setObjectName('sec'); self.b_edit.clicked.connect(self._editar)
        self.b_rem = QtWidgets.QPushButton('🗑 Remover'); self.b_rem.setObjectName('sec'); self.b_rem.clicked.connect(self._remover)
        b_novo = QtWidgets.QPushButton('＋ Novo usuário'); b_novo.setObjectName('sec'); b_novo.clicked.connect(self._novo)
        b_novo.setVisible(ator.cria)
        for b in (self.b_senha, self.b_edit, self.b_rem):
            rod.addWidget(b)
        b_hist = QtWidgets.QPushButton('🕘 Histórico'); b_hist.setObjectName('sec'); b_hist.clicked.connect(self._historico)
        rod.addStretch(); rod.addWidget(b_hist); rod.addWidget(b_novo); v.addLayout(rod)
        self.busca.textChanged.connect(self._preencher)
        self.tab.itemSelectionChanged.connect(self._sel)
        self.tab.doubleClicked.connect(lambda *_: self._senha())
        self._preencher()

    def _preencher(self, *_):
        from .acessos import nivel, gestao, cria
        GEST = {'nenhuma': '—', 'vendedores': 'vendedores', 'todos': 'todos'}
        t = (self.busca.text() or '').lower()
        linhas = [(u, r) for u, r in self.acessos.usuarios() if not t or t in u or t in r['nome'].lower()]
        self.tab.setRowCount(len(linhas))
        for i, (u, r) in enumerate(linhas):
            vend = 'todos' if r['tipo'] == 'todos' or r.get('dono') else ', '.join(
                f"{(self.cat.vendedor(c) or {}).get('NOME', '?')} ({c})" for c in r['vendedores'])
            vals = (u, r['nome'], NIVEL_TXT[nivel(r)], GEST[gestao(r)] + (' · cria' if cria(r) else ''), vend,
                    'inicial (falta trocar)' if r.get('inicial') else 'trocada pela pessoa')
            for j, x in enumerate(vals):
                it = QtWidgets.QTableWidgetItem(x)
                if not self.acessos.pode_alterar(self.ator, u):
                    it.setForeground(QtGui.QColor('#a3adbf'))
                self.tab.setItem(i, j, it)
        self.tab.resizeColumnsToContents(); self.tab.horizontalHeader().setSectionResizeMode(4, QtWidgets.QHeaderView.Stretch)
        self._sel()

    def _atual(self):
        r = self.tab.currentRow()
        return self.tab.item(r, 0).text() if r >= 0 and self.tab.item(r, 0) else None

    def _sel(self):
        u = self._atual(); pode = bool(u) and self.acessos.pode_alterar(self.ator, u)
        self.b_senha.setEnabled(pode); self.b_edit.setEnabled(pode)
        self.b_rem.setEnabled(pode and u != self.ator.usuario and self.ator.gestao != 'nenhuma')

    def _rodar(self, fn):
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            return fn()
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

    def _senha(self):
        u = self._atual()
        if not u or not self.acessos.pode_alterar(self.ator, u):
            return
        d = DialogSenhaNova(f'Redefinir senha de {u}',
                            'Digite a senha nova e passe para a pessoa. No próximo acesso o programa pede para ela trocar.', self)
        if d.exec() != QtWidgets.QDialog.Accepted:
            return
        motivo = self._rodar(lambda: self.acessos.definir_senha(self.ator, u, d.senha))
        if motivo:
            QtWidgets.QMessageBox.warning(self, 'Redefinir senha', motivo); return
        QtWidgets.QMessageBox.information(self, 'Redefinir senha', f'Pronto. Passe a senha nova para {u}.')
        self._preencher()

    def _editar(self):
        u = self._atual()
        if u and DialogUsuario(self.acessos, self.ator, self.cat, u, self).exec() == QtWidgets.QDialog.Accepted:
            self._preencher()

    def _novo(self):
        if DialogUsuario(self.acessos, self.ator, self.cat, None, self).exec() == QtWidgets.QDialog.Accepted:
            self._preencher()

    def _historico(self):
        h = self.acessos.historico()
        d = QtWidgets.QDialog(self); d.setWindowTitle('Histórico dos acessos'); d.setStyleSheet(QSS); d.resize(620, 520)
        v = QtWidgets.QVBoxLayout(d)
        busca = QtWidgets.QLineEdit(); busca.setPlaceholderText('🔎 buscar (nome, data...)'); v.addWidget(busca)
        tab = QtWidgets.QTableWidget(len(h), 2); tab.setHorizontalHeaderLabels(['Quando', 'O que aconteceu'])
        tab.verticalHeader().setVisible(False); tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        for i, (q, a) in enumerate(h):
            dt = f'{q[8:10]}/{q[5:7]}/{q[:4]} {q[11:16]}'
            tab.setItem(i, 0, QtWidgets.QTableWidgetItem(dt)); tab.setItem(i, 1, QtWidgets.QTableWidgetItem(a))
        tab.resizeColumnToContents(0); tab.horizontalHeader().setStretchLastSection(True); v.addWidget(tab)
        busca.textChanged.connect(lambda t: [tab.setRowHidden(i, bool(t) and t.lower() not in
                                             (tab.item(i, 0).text() + tab.item(i, 1).text()).lower())
                                             for i in range(tab.rowCount())])
        if not h:
            v.addWidget(QtWidgets.QLabel('Nada registrado ainda — as próximas mudanças aparecem aqui.'))
        d.exec()

    def _remover(self):
        u = self._atual()
        if not u or QtWidgets.QMessageBox.question(
                self, 'Remover', f'Tirar o acesso de {u}? Ele não consegue mais entrar no programa.') != QtWidgets.QMessageBox.Yes:
            return
        motivo = self._rodar(lambda: self.acessos.remover(self.ator, u))
        if motivo:
            QtWidgets.QMessageBox.warning(self, 'Remover', motivo); return
        self._preencher()


class DialogLogin(QtWidgets.QDialog):
    """Tela de login: usuário e senha. Devolve o perfil via self.perfil."""
    def __init__(self, acessos, pai=None):
        super().__init__(pai)
        self.acessos = acessos
        self.perfil = None
        self.setWindowTitle('WMC Vendas — Entrar')
        self.setStyleSheet(QSS); self.setMinimumWidth(360)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(22, 20, 22, 20); v.setSpacing(12)
        if os.path.exists(LOGO):
            lg = QtWidgets.QLabel(); lg.setAlignment(QtCore.Qt.AlignCenter)
            lg.setPixmap(QtGui.QPixmap(LOGO).scaledToHeight(40, QtCore.Qt.SmoothTransformation))
            v.addWidget(lg)
        t = QtWidgets.QLabel('Entrar no WMC Vendas'); t.setAlignment(QtCore.Qt.AlignCenter)
        t.setStyleSheet(f'color:{MARINHO};font-size:16px;font-weight:800'); v.addWidget(t)
        self.ed_user = QtWidgets.QLineEdit(); self.ed_user.setPlaceholderText('Usuário')
        self.ed_pass = QtWidgets.QLineEdit(); self.ed_pass.setPlaceholderText('Senha')
        self.ed_pass.setEchoMode(QtWidgets.QLineEdit.Password)
        self.ed_pass.returnPressed.connect(self._entrar)
        v.addWidget(self.ed_user); v.addWidget(self.ed_pass)
        self.erro = QtWidgets.QLabel(''); self.erro.setStyleSheet('color:#b91c1c;font-size:12px'); v.addWidget(self.erro)
        b = QtWidgets.QPushButton('Entrar'); b.clicked.connect(self._entrar); v.addWidget(b)
        if acessos.offline:
            off = QtWidgets.QLabel('Sem internet: entrando com a última cópia dos acessos.')
            off.setStyleSheet('color:#8a6400;font-size:11px'); v.addWidget(off)
        self.ed_user.setFocus()

    def _entrar(self):
        p = self.acessos.login(self.ed_user.text(), self.ed_pass.text())
        if p is None:
            self.erro.setText('Usuário ou senha inválidos.')
            return
        self.perfil = p
        self.senha_padrao = self.acessos.senha_padrao(self.ed_user.text(), self.ed_pass.text())
        self.accept()


class TelaMenu(QtWidgets.QMainWindow):
    """Tela inicial com os módulos, igual ao menu do app do celular."""
    def __init__(self, perfil=None, acessos=None):
        super().__init__()
        self.acessos = acessos
        self.cat = Catalogo()
        self.regras = Regras(); self.regras.fiscal = self.cat.fiscal
        self.perfil = perfil
        self._janelas = []  # mantém referência das janelas abertas
        self.setWindowTitle('WMC Vendas (Freedom)')
        self.resize(720, 560); self.setStyleSheet(QSS)
        central = QtWidgets.QWidget(); central.setObjectName('fundo'); self.setCentralWidget(central)
        v = QtWidgets.QVBoxLayout(central); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(14)

        faixa = QtWidgets.QFrame(); faixa.setObjectName('faixa')
        h = QtWidgets.QHBoxLayout(faixa); h.setContentsMargins(18, 14, 18, 14)
        if os.path.exists(LOGO):
            lg = QtWidgets.QLabel(); lg.setPixmap(QtGui.QPixmap(LOGO).scaledToHeight(38, QtCore.Qt.SmoothTransformation))
            h.addWidget(lg); h.addSpacing(12)
        col = QtWidgets.QVBoxLayout(); col.setSpacing(0)
        t = QtWidgets.QLabel('WMC Vendas'); t.setStyleSheet('font-size:20px;font-weight:800')
        s = QtWidgets.QLabel(''); self.lbl_dados = s
        self._mostrar_data_dados()
        col.addWidget(t); col.addWidget(s); h.addLayout(col); h.addStretch()
        if self.perfil:
            quem = QtWidgets.QLabel(f"👤 {self.perfil.nome}"
                                    f"{'  ·  todos os vendedores' if self.perfil.todos else ''}")
            quem.setStyleSheet(f'color:{MARINHO};font-weight:700')
            cq = QtWidgets.QVBoxLayout(); cq.setSpacing(4); cq.addWidget(quem, 0, QtCore.Qt.AlignRight)
            lk = QtWidgets.QHBoxLayout(); lk.addStretch()
            # só aparece quando há novidade (dados novos ou versão nova já baixada): 1 clique aplica
            self.b_atualizar = QtWidgets.QPushButton('🔄 Atualizar')
            self.b_atualizar.setStyleSheet(f'padding:5px 12px;font-size:12px;font-weight:700;color:white;'
                                           f'background:{ROSA};border:none;border-radius:6px')
            self.b_atualizar.clicked.connect(self._atualizar_agora)
            self.b_atualizar.hide()
            lk.addWidget(self.b_atualizar)
            if self.acessos and self.acessos.pode_gerenciar(self.perfil):
                br = QtWidgets.QPushButton('👥 Acessos'); br.setObjectName('sec')
                br.setStyleSheet('padding:5px 10px;font-size:12px'); br.clicked.connect(self._abrir_acessos)
                lk.addWidget(br)
            if self.acessos:
                bt = QtWidgets.QPushButton('🔑 Trocar minha senha'); bt.setObjectName('sec')
                bt.setStyleSheet('padding:5px 10px;font-size:12px'); bt.clicked.connect(self._trocar_senha)
                lk.addWidget(bt)
            cq.addLayout(lk)
            h.addLayout(cq)
        v.addWidget(faixa)

        # vendedor padrão
        card_v = QtWidgets.QFrame(); card_v.setProperty('class', 'card')
        hv = QtWidgets.QHBoxLayout(card_v); hv.setContentsMargins(16, 12, 16, 12)
        hv.addWidget(QtWidgets.QLabel('Vendedor padrão:'))
        self.cb_vendedor = QtWidgets.QComboBox(); self.cb_vendedor.setMinimumWidth(260)
        popular_vendedores(self.cb_vendedor, self.cat, self.perfil, texto_vazio='— escolher no pedido —')
        hv.addWidget(self.cb_vendedor); hv.addStretch()
        if self.perfil and self.perfil.tipo == 'proprio' and self.cb_vendedor.count() == 2:
            self.cb_vendedor.setCurrentIndex(1)  # só um vendedor permitido: já seleciona
        v.addWidget(card_v)

        # grade de módulos
        grade = QtWidgets.QGridLayout(); grade.setSpacing(12)
        grade.addWidget(self._modulo('🧾', 'Pedidos', 'Lançar pedidos', self._abrir_pedidos), 0, 0)
        grade.addWidget(self._modulo('👤', 'Clientes', 'Consultar clientes', self._abrir_clientes), 0, 1)
        grade.addWidget(self._modulo('📦', 'Produtos', 'Consultar produtos', self._abrir_produtos), 1, 0)
        grade.addWidget(self._modulo('📝', 'Orçamentos', 'Meus orçamentos · novo · virar pedido', self._abrir_orcamento), 1, 1)
        grade.addWidget(self._modulo('👥', 'Vários pedidos', 'Mesmos itens p/ vários clientes · vendedor e OC de cada um',
                                     self._abrir_varios), 2, 0)
        v.addLayout(grade); v.addStretch()
        rodape = QtWidgets.QLabel(f'versão {VERSAO}'); rodape.setStyleSheet('color:#a3adbf;font-size:11px')
        rodape.setAlignment(QtCore.Qt.AlignRight); v.addWidget(rodape)

        # interruptor remoto: confere a cada 10 min; bloqueado -> avisa e fecha tudo
        self._t_controle = QtCore.QTimer(self); self._t_controle.setInterval(10 * 60 * 1000)
        self._t_controle.timeout.connect(self._conferir_controle); self._t_controle.start()

        # a cada 5 min (e logo ao abrir) confere em 2º plano se há dados novos ou versão nova;
        # se houver, o botão rosa "Atualizar" aparece e 1 clique aplica (sem fechar e abrir)
        self._novidade = {'dados': False, 'versao': ''}
        self._t_novidade = QtCore.QTimer(self); self._t_novidade.setInterval(5 * 60 * 1000)
        self._t_novidade.timeout.connect(self._procurar_novidade); self._t_novidade.start()
        QtCore.QTimer.singleShot(5000, self._procurar_novidade)

    def _procurar_novidade(self):
        """2º plano: só consulta (a versão nova do .exe já vem baixada, para a troca ser rápida)."""
        import threading
        from . import atualizador
        if getattr(self, '_procurando', False) or not hasattr(self, 'b_atualizar'):
            return
        self._procurando = True
        res = {}

        def rodar():
            try:
                res['dados'] = locais.NUVEM and nuvem.tem_dados_novos()
            except Exception:
                res['dados'] = False      # sem internet: segue com o que tem
            try:
                res['versao'] = atualizador.verificar_e_baixar()
            except Exception:
                res['versao'] = ''
            res['fim'] = True
        threading.Thread(target=rodar, daemon=True).start()
        espera = QtCore.QTimer(self); espera.setInterval(500)

        def conferir():
            if not res.get('fim'):
                return
            espera.stop(); self._procurando = False
            self._novidade = {'dados': bool(res.get('dados')), 'versao': res.get('versao') or ''}
            self._mostrar_botao_atualizar()
        espera.timeout.connect(conferir); espera.start()

    def _mostrar_botao_atualizar(self):
        nv = self._novidade
        if nv['versao']:
            self.b_atualizar.setText(f"⬆ Versão {nv['versao'].lstrip('vV')} — atualizar")
            self.b_atualizar.setToolTip('Versão nova do programa já baixada: 1 clique troca e reabre')
        elif nv['dados']:
            self.b_atualizar.setText('🔄 Dados novos — atualizar')
            self.b_atualizar.setToolTip('Clientes, produtos e preços mais recentes: 1 clique atualiza')
        self.b_atualizar.setEnabled(True)
        self.b_atualizar.setVisible(bool(nv['versao'] or nv['dados']))

    def _atualizar_agora(self):
        """Botão (só aparece com novidade): versão nova = troca e reabre; dados novos = baixa e já usa."""
        import threading
        from . import atualizador
        if self._novidade.get('versao'):
            r = QtWidgets.QMessageBox.question(
                self, 'Atualizar', f"Atualizar para a versão {self._novidade['versao'].lstrip('vV')}?\n\n"
                'O programa fecha e abre de novo sozinho (alguns segundos).\n'
                'Pedidos abertos e ainda não enviados serão perdidos.')
            if r != QtWidgets.QMessageBox.Yes:
                return
            if atualizador.aplicar_pendente():
                fechar_tudo()
            else:
                QtWidgets.QMessageBox.warning(self, 'Atualizar', 'Não consegui trocar agora. Feche e abra o programa.')
            return

        res = {}

        def rodar():
            try:
                res['dados'] = nuvem.baixar_dados()
            except Exception as e:
                res['erro'] = str(e)
            res['fim'] = True
        self.b_atualizar.setEnabled(False); self.b_atualizar.setText('⏳ Atualizando…')
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.BusyCursor)
        threading.Thread(target=rodar, daemon=True).start()
        espera = QtCore.QTimer(self); espera.setInterval(300)

        def conferir():
            if not res.get('fim'):
                return
            espera.stop(); QtWidgets.QApplication.restoreOverrideCursor()
            if res.get('erro'):
                self.b_atualizar.setEnabled(True); self._mostrar_botao_atualizar()
                QtWidgets.QMessageBox.warning(self, 'Atualizar', f"Não consegui baixar os dados: {res['erro']}")
                return
            try:
                self.cat = Catalogo(); self.regras = Regras(); self.regras.fiscal = self.cat.fiscal
            except Exception as e:
                QtWidgets.QMessageBox.warning(self, 'Atualizar', f'Dados baixados, mas não consegui abrir: {e}')
            self._novidade['dados'] = False
            self._mostrar_botao_atualizar()
            self._mostrar_data_dados()
            QtWidgets.QToolTip.showText(self.lbl_dados.mapToGlobal(QtCore.QPoint(0, 20)),
                                        f'✔ Dados atualizados ({self._data_dados()})', self.lbl_dados, QtCore.QRect(), 4000)
        espera.timeout.connect(conferir); espera.start()

    def _mostrar_data_dados(self):
        txt = self._data_dados()
        self.lbl_dados.setText(f'Escolha um módulo  ·  {txt}')
        self.lbl_dados.setStyleSheet('color:#b91c1c;font-size:12px;font-weight:700' if 'desatualizados' in txt
                                     else 'color:#7b879e;font-size:12px')

    def _conferir_controle(self):
        controle.conferir()
        motivo = controle.estado(self.perfil.usuario if self.perfil else None)
        if motivo:
            self._t_controle.stop()
            aviso_bloqueio(motivo, self)
            fechar_tudo()

    def _trocar_senha(self, convite=False):
        DialogTrocarSenha(self.acessos, self.perfil.usuario, convite, self).exec()

    def _abrir_acessos(self):
        TelaAcessos(self.acessos, self.perfil, self.cat, self).exec()

    @staticmethod
    def _data_dados():
        """'dados de dd/mm/aaaa hh:mm' (atualização automática); avisa se tiver mais de 2 dias."""
        from .locais import DADOS
        cam = os.path.join(DADOS, 'ultima_atualizacao.txt')
        try:
            txt = open(cam, encoding='utf-8').read().strip()
            from datetime import datetime
            horas = (datetime.now() - datetime.strptime(txt, '%d/%m/%Y %H:%M')).total_seconds() / 3600
        except Exception:
            return 'data dos dados desconhecida'
        # o robô atualiza 7h e 12h: mais de 26 h sem atualizar = algo falhou
        return f'⚠ dados desatualizados ({txt})' if horas > 26 else f'dados de {txt}'

    def _modulo(self, emoji, titulo, desc, cb):
        b = QtWidgets.QPushButton()
        b.setCursor(QtCore.Qt.PointingHandCursor); b.setMinimumHeight(110)
        b.setStyleSheet(
            f"QPushButton{{background:#fff;border:1px solid #e1e7ef;border-radius:14px;text-align:left;padding:16px}}"
            f"QPushButton:hover{{border:2px solid {ROSA};background:#fff}}")
        lay = QtWidgets.QVBoxLayout(b); lay.setContentsMargins(6, 6, 6, 6); lay.setSpacing(3)
        e = QtWidgets.QLabel(emoji); e.setStyleSheet('font-size:30px')
        tt = QtWidgets.QLabel(titulo); tt.setStyleSheet(f'color:{MARINHO};font-size:17px;font-weight:800')
        dd = QtWidgets.QLabel(desc); dd.setStyleSheet('color:#7b879e;font-size:12px')
        lay.addWidget(e); lay.addWidget(tt); lay.addWidget(dd)
        b.clicked.connect(cb)
        return b

    def _vend(self):
        return self.cb_vendedor.currentData()

    def _abrir_janela(self, modo, bruto=None, orc_numero=None, cliente=None, produto=None, varios=False):
        """Abre a tela de pedido/orçamento; opcionalmente já carregada (orçamento, cliente ou produto)."""
        if TELA_NOVA and modo == 'pedido':
            from .tela_nova import JanelaNova
            j = JanelaNova(self.cat, self.regras, vendedor_padrao=self._vend(), perfil=self.perfil, menu=self)
            if bruto:
                j.carregar(bruto, orc_numero)
            if cliente:
                j.por_cliente(cliente)
            if produto:
                j.por_item(str(produto), 1)
            self._janelas.append(j); j.show(); j.raise_()
            return j
        j = Janela(self.cat, self.regras, vendedor_padrao=self._vend(), modo=modo, perfil=self.perfil, varios=varios)
        if bruto:
            j.carregar(bruto, orc_numero)
        if cliente:
            cli = self.cat.cliente(cliente)
            j.ed_cliente.setText(f"{cliente} — {cli.get('NOME')}" if cli else str(cliente))
        if produto:
            j.ed_prod.setText(str(produto)); j.ed_prod.setFocus()
        self._janelas.append(j); j.show(); j.raise_()
        return j

    def _abrir_pedidos(self):
        self._abrir_janela('pedido')

    def _abrir_varios(self):
        """Vários pedidos: primeiro os clientes (vendedor e OC de cada), depois os itens."""
        j = self._abrir_janela('pedido', varios=True)
        if TELA_NOVA:
            return j._varios()
        if not j._escolher_varios():
            j.close()

    def _abrir_orcamento(self):
        if not getattr(self, '_tela_orc', None):
            self._tela_orc = TelaOrcamentos(self)
        self._tela_orc.show(); self._tela_orc.raise_()

    def _abrir_orcamento_novo(self):
        self._abrir_janela('orcamento')

    def _ficha_cliente(self, cod):
        cli = self.cat.cliente(cod)
        if not cli:
            return
        lst = self.cat.lista_do_cliente(cod)
        vend = self.cat.vendedor(cli.get('CODVENDEDOR')) or {}
        cp = (self.cat.cpagtos or {}).get(str(cli.get('CODCPAGTO') or '')) or cli.get('CODCPAGTO') or '—'
        po = (self.cat.portadores or {}).get(str(cli.get('CODPORTADOR') or '')) or cli.get('CODPORTADOR') or '—'
        orcs = [o for o in orc_mod.listar(self.perfil) if str(o.get('cliente')) == str(cod) and o.get('status') != 'virou_pedido']
        linhas = [('Código', cli.get('CODCLIENTE')), ('CNPJ/CPF', cnpj_cli(cli) or '—'),
                  ('Nome fantasia', str(cli.get('FANTASIA') or '').strip() or '—'), ('UF', cli.get('UF') or '?'),
                  ('Situação', 'Ativo' if str(cli.get('SITUACAO') or 'A') == 'A' else 'Inativo'),
                  ('Financeiro', '⛔ bloqueado' if str(cli.get('STATUS_FINAN') or '').upper() == 'B' else 'liberado'),
                  ('Lista de preço', self.cat.nome_lista(lst) if lst else '— (usa preço de venda do sistema)'),
                  ('Condição de pagamento', cp), ('Portador', po),
                  ('Vendedor do cadastro', vend.get('NOME') or cli.get('CODVENDEDOR') or '—'),
                  ('Exige OC', 'sim' if exige_oc(cli) else 'não'),
                  ('Orçamentos em aberto', ', '.join(o['numero'] for o in orcs) or 'nenhum')]
        DialogDetalhe(f"👤 {cli.get('NOME')}", linhas,
                      [('📝 Novo orçamento', lambda: self._abrir_janela('orcamento', cliente=cod)),
                       ('🧾 Novo pedido', lambda: self._abrir_janela('pedido', cliente=cod))], self).exec()

    def _ficha_produto(self, cod):
        p = self.cat.produto(cod)
        if not p:
            return
        dec = self.regras.empresa('', ncm=p.get('COD_NCM'), codgrupo=p.get('CODGRUPO'), codfamilia=p.get('CODFAMILIA'))
        promo = self.cat.promocao_do_item(cod, None, None)  # só as que valem para todos
        promos = [f"{promo[0]}: {real(promo[1])}"] if promo else []
        por_uf = []
        for uf in ('PR', 'SP', 'SC', 'RS', 'RJ', 'CE'):
            d = self.regras.empresa(uf, ncm=p.get('COD_NCM'), codgrupo=p.get('CODGRUPO'), codfamilia=p.get('CODFAMILIA'),
                                    codclasse=p.get('CODCLASSFISCAL'))
            por_uf.append(f"{uf}→{d['empresa'] if d['empresa'] is not None else '⛔'}")
        linhas = [('Código', cod), ('Unidade', p.get('UN') or '—'), ('NCM', p.get('COD_NCM') or '—'),
                  ('Categoria', dec['categoria']),
                  ('Preço de venda', real(_f(p.get('PRECOVENDA')) or 0)),
                  ('Preço mínimo', real(_f(p.get('PRECOMINIMO')) or 0)),
                  ('Preço máximo', real(_f(p.get('PRECOMAXIMO')) or 0)),
                  ('Estoque', f"{_f(p.get('ESTOQUEATUAL')) or 0:.0f}"),
                  ('Empresa por UF', '  '.join(por_uf)),
                  ('Promoções vigentes', '; '.join(promos) or 'nenhuma')]
        DialogDetalhe(f"📦 {p.get('PRODUTO')}", linhas,
                      [('🧾 Novo pedido com este produto', lambda: self._abrir_janela('pedido', produto=cod))], self).exec()

    def _abrir_clientes(self):
        linhas = []
        for c, cli in sorted(self.cat.clientes.items(), key=lambda kv: (kv[1].get('NOME') or '')):
            if str(cli.get('SITUACAO') or 'A') == 'I':
                continue
            lst = self.cat.lista_do_cliente(c)
            linhas.append((c, cli.get('NOME'), cnpj_cli(cli), str(cli.get('FANTASIA') or '').strip(), cli.get('UF') or '?',
                           self.cat.nome_lista(lst) if lst else '—',
                           'bloqueado' if str(cli.get('STATUS_FINAN') or '').upper() == 'B' else 'ok'))
        w = TelaConsulta('Clientes', ['Código', 'Nome', 'CNPJ/CPF', 'Fantasia', 'UF', 'Lista de preço', 'Financeiro'], linhas, self,
                         ao_abrir=self._ficha_cliente)
        self._janelas.append(w); w.show()

    def _abrir_produtos(self):
        linhas = []
        for cod, p in sorted(self.cat.produtos.items(), key=lambda kv: (kv[1].get('PRODUTO') or '')):
            dec = self.regras.empresa('', ncm=p.get('COD_NCM'), codgrupo=p.get('CODGRUPO'), codfamilia=p.get('CODFAMILIA'))
            pv = _f(p.get('PRECOVENDA')) or 0; est = _f(p.get('ESTOQUEATUAL')) or 0
            linhas.append((cod, p.get('PRODUTO'), dec['categoria'], real(pv), f'{est:.0f}', p.get('COD_NCM') or ''))
        w = TelaConsulta('Produtos', ['Código', 'Produto', 'Categoria', 'Preço tabela', 'Estoque', 'NCM'], linhas, self,
                         ao_abrir=self._ficha_produto)
        self._janelas.append(w); w.show()


def aviso_bloqueio(motivo, pai=None):
    QtWidgets.QMessageBox.critical(pai, 'WMC Vendas desativado', f'{motivo}\n\nFale com o administrador.')


def _buscar_versao_2o_plano():
    import threading
    from . import atualizador

    def rodar():
        try:
            atualizador.verificar_e_baixar()
        except Exception:
            pass
    threading.Thread(target=rodar, daemon=True).start()


class _SemRodinha(QtCore.QObject):
    """A rodinha do mouse NÃO troca caixas de escolha / números / datas: só rola a página.
    (Rolando a tela, o mouse passava por 'Empresa' e trocava para 1 — CABLE BOX sem a pessoa ver.)
    O evento vai direto para a área de rolagem da tela; a caixa não recebe nada."""
    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.Wheel and isinstance(
                obj, (QtWidgets.QComboBox, QtWidgets.QAbstractSpinBox)):
            pai = obj.parentWidget()               # repassa a rodinha p/ a área de rolagem da tela
            while pai is not None and not isinstance(pai, QtWidgets.QAbstractScrollArea):
                pai = pai.parentWidget()
            if pai is not None:
                QtWidgets.QApplication.sendEvent(pai.viewport(), ev)
            return True
        return False


def main():
    from . import atualizador
    if atualizador.aplicar_pendente():      # versão nova já baixada: trocou o .exe e reabriu
        return
    app = QtWidgets.QApplication(sys.argv)
    app._sem_rodinha = _SemRodinha(app)
    app.installEventFilter(app._sem_rodinha)
    app.setWindowIcon(QtGui.QIcon(ICONE) if os.path.exists(ICONE) else QtGui.QIcon())
    # botões das caixas em português (Sim/Não/Cancelar) e visual claro mesmo com Windows escuro
    tr = QtCore.QTranslator(app)
    if tr.load('qtbase_pt_BR', QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.TranslationsPath)):
        app.installTranslator(tr)
    app._tradutor = tr
    try:
        app.styleHints().setColorScheme(QtCore.Qt.ColorScheme.Light)
    except Exception:
        pass
    controle.conferir(forcar=True)          # interruptor remoto (controle.json no GitHub)
    motivo = controle.estado()
    if motivo:
        aviso_bloqueio(motivo); return
    if locais.NUVEM:                         # outros PCs: dados vêm do GitHub privado (criptografados)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            nuvem.baixar_dados()
        except Exception as e:
            if not os.path.exists(os.path.join(locais.DADOS, 'produtos.json')):
                QtWidgets.QApplication.restoreOverrideCursor()
                QtWidgets.QMessageBox.critical(None, 'WMC Vendas', f'Não consegui baixar os dados.\n\n{e}\n\n'
                                               'Confira a internet e abra de novo.')
                return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
    acessos = Acessos()
    if not acessos.existe():
        QtWidgets.QMessageBox.critical(None, 'WMC Vendas', 'Não consegui carregar os acessos.\n\n'
                                       f'{acessos.erro or "lista vazia"}\n\nConfira a internet e abra de novo.')
        return
    login = DialogLogin(acessos)
    if login.exec() != QtWidgets.QDialog.Accepted:
        return  # cancelou o login
    perfil = login.perfil
    motivo = controle.estado(perfil.usuario)
    if motivo:
        aviso_bloqueio(motivo); return
    if TELA_NOVA:
        from .menu_novo import MenuNovo as Menu
    else:
        Menu = TelaMenu
    m = Menu(perfil, acessos); m.show()
    _buscar_versao_2o_plano()
    if perfil and getattr(login, 'senha_padrao', False):
        QtCore.QTimer.singleShot(300, lambda: m._trocar_senha(convite=True))
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
