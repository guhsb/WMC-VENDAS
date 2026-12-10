# -*- coding: utf-8 -*-
"""Conferir pedidos: escolhe um Excel, monta os pedidos e abre a tela de conferência.

Uso clicando no 'Conferir pedidos.bat', ou:
    python conferir.py                 # abre janela para escolher o Excel
    python conferir.py arquivo.xlsx    # usa o arquivo informado
Nada é enviado ao WMC — é só para você conferir as empresas antes de lançar.
"""
import os
import sys
import tempfile
import webbrowser

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from wmc_vendas.montar import Montador
from wmc_vendas.planilha import ler
from wmc_vendas.relatorio import gerar


def escolher_arquivo():
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk(); root.withdraw()
        arq = filedialog.askopenfilename(
            title='Escolha o Excel de pedidos',
            initialdir=os.path.join(BASE, 'modelo'),
            filetypes=[('Planilha Excel', '*.xlsx'), ('Todos', '*.*')])
        root.destroy()
        return arq
    except Exception:
        return ''


def aviso(msg):
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk(); root.withdraw()
        messagebox.showinfo('Conferir pedidos', msg)
        root.destroy()
    except Exception:
        print(msg)


def main():
    arq = sys.argv[1] if len(sys.argv) > 1 else escolher_arquivo()
    if not arq:
        aviso('Nenhum arquivo escolhido.')
        return
    if not os.path.exists(arq):
        aviso(f'Arquivo não encontrado:\n{arq}')
        return

    brutos, erros_leitura = ler(arq)
    if not brutos:
        aviso('Não achei pedidos no Excel.\n' + '\n'.join(erros_leitura))
        return
    pedidos = Montador().montar(brutos)

    saida = os.path.join(tempfile.gettempdir(), 'conferencia_pedidos.html')
    gerar(pedidos, saida, nome_arquivo=os.path.basename(arq))
    webbrowser.open('file:///' + saida.replace('\\', '/'))
    print('Tela de conferência:', saida)


if __name__ == '__main__':
    main()
