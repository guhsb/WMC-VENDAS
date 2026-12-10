# -*- coding: utf-8 -*-
"""ICMS-ST e FCP-ST estimados do pedido, pelas MESMAS regras do ERP (cache dados/fiscal.json):
  CF_SUBST (MVA, com substituição — regra do produto vence a da classificação fiscal)
  CF_ICMS  (alíquota própria, alíquota interna de destino, FCP — por empresa, UF origem e destino).

Conta (igual ao ERP; conferida em 10/12/2026 com 135 itens de notas reais, 135 iguais):
  base ST  = (valor dos itens com desconto + IPI + frete + outras) × (1 + MVA) × (1 − redução da base ST)
  ICMS-ST  = base ST × alíquota interna de destino − ICMS próprio
  FCP-ST   = base ST × % FCP
No pedido não há frete nem IPI por item: o valor da nota pode mudar um pouco se tiver frete destacado.
"""
from collections import defaultdict


def _f(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


class Fiscal:
    def __init__(self, dados):
        dados = dados or {}
        self.ok = bool(dados.get('icms'))
        self.emp_uf = {str(k): v for k, v in (dados.get('emp_uf') or {}).items()}
        self.subst = dados.get('subst') or {}   # 'prod|classe|emp|ori|dest' -> {perc, red, com}
        self.icms = defaultdict(list)           # 'classe|emp|ori|dest' -> [regras]
        for k, regras in (dados.get('icms') or {}).items():
            self.icms[k] = regras

    def regra(self, codproduto, codclasse, empresa, uf_dest, contribuinte=True):
        emp = str(empresa)
        ori = self.emp_uf.get(emp, '')
        uf = (uf_dest or '').strip().upper()
        cls = str(codclasse or '')
        s = self.subst.get(f'{str(codproduto).strip()}|{cls}|{emp}|{ori}|{uf}') or \
            self.subst.get(f'|{cls}|{emp}|{ori}|{uf}')
        regs = self.icms.get(f'{cls}|{emp}|{ori}|{uf}', [])
        if not regs:
            return None
        quer = 'T' if contribuinte else 'F'
        regs = [r for r in regs if r.get('contrib') in (quer, None, '')] or regs
        ic = min(regs, key=lambda r: r.get('nro') or 0)
        return {'st': bool(s) and s.get('com') == 'T', 'mva': _f((s or {}).get('perc')),
                'red_st': _f((s or {}).get('red')), 'aliq': _f(ic.get('icms')), 'red': _f(ic.get('red')),
                'aliq_st': _f(ic.get('icms_st')), 'fcp': _f(ic.get('fcp'))}

    def calcular(self, codproduto, codclasse, empresa, uf_dest, valor, contribuinte=True):
        """valor = total do item já com desconto. Devolve {'st','fcp','base','mva','aliq_st','fcp_perc'}."""
        zero = {'st': 0.0, 'fcp': 0.0, 'base': 0.0, 'mva': 0.0, 'aliq_st': 0.0, 'fcp_perc': 0.0, 'tem_regra': False}
        r = self.regra(codproduto, codclasse, empresa, uf_dest, contribuinte)
        if not r:
            return zero
        zero['tem_regra'] = True
        if not r['st']:
            return zero
        base = valor * (1 + r['mva'] / 100) * (1 - r['red_st'] / 100)
        icms_proprio = valor * (1 - r['red'] / 100) * r['aliq'] / 100
        st = max(round(base * r['aliq_st'] / 100 - icms_proprio, 2), 0.0)
        fcp = round(base * r['fcp'] / 100, 2)
        return {'st': st, 'fcp': fcp, 'base': round(base, 2), 'mva': r['mva'], 'aliq_st': r['aliq_st'],
                'fcp_perc': r['fcp'], 'tem_regra': True}


BLOQUEIO = {'299', '999'}


def _csts(self, cls, emp, uf, contribuinte):
    ori = self.emp_uf.get(str(emp), '')
    regs = self.icms.get(f'{cls}|{emp}|{ori}|{uf}', [])
    quer = 'T' if contribuinte else 'F'
    regs = [r for r in regs if r.get('contrib') == quer] or [r for r in regs if not r.get('contrib')] or regs
    return {r.get('cst', '') for r in regs if r.get('cst')}


def empresa_lancamento(self, codclasse, uf, filial, matriz=2, contribuinte=True):
    """Empresa pelo CST do ERP (decisão de 10/12/2026). Devolve (empresa|None, motivo).
    299/999 = bloqueio daquela empresa naquele estado (só isso bloqueia; sem regra = usa a padrão).
    1) matriz bloqueada -> filial (se a filial também, None = não fatura)
    2) matriz sem regra p/ o estado e filial com x60 (ST já pago) -> filial
    3) senão -> matriz (as duas liberadas = matriz; p/ forçar filial, 299 na matriz)."""
    uf = (uf or '').strip().upper()
    cls = str(codclasse or '')
    m = _csts(self, cls, matriz, uf, contribuinte)
    f = _csts(self, cls, filial, uf, contribuinte) if filial else set()
    mb = bool(m) and m <= BLOQUEIO
    fb = bool(f) and f <= BLOQUEIO
    if mb:
        if filial and not fb:
            return filial, f"matriz bloqueada p/ {uf} ({'/'.join(sorted(m))})"
        return None, f'Produto bloqueado para faturar em {uf} (CST {"/".join(sorted(m | f))} no ERP).'
    if filial and not m and not fb and any(c[-2:] == '60' for c in f):
        return filial, f'ST já recolhido na filial ({"/".join(sorted(f))})'
    return matriz, ''


Fiscal.empresa_lancamento = empresa_lancamento


def gerar(consultar):
    """Monta o dicionário do fiscal.json a partir da réplica (só leitura)."""
    emp_uf = {str(r['CODEMPRESA']): (r['UF'] or '').strip() for r in consultar(
        "select e.CODEMPRESA, c.UF from EMPRESAS e join CIDADES c on c.CODCIDADE=e.CODCIDADE")}
    subst = {}
    for r in consultar("""select CODCLASSFISCAL, CODPRODUTO, CODEMPRESA, UF_ORIGEM, UF, PERC,
                                 PERCREDUCAO_ST, COMSUBSTITUICAO from CF_SUBST"""):
        k = f"{(r['CODPRODUTO'] or '').strip()}|{r['CODCLASSFISCAL'] or ''}|{r['CODEMPRESA']}|" \
            f"{(r['UF_ORIGEM'] or '').strip()}|{(r['UF'] or '').strip()}"
        subst[k] = {'perc': _f(r['PERC']), 'red': _f(r['PERCREDUCAO_ST']), 'com': (r['COMSUBSTITUICAO'] or '').strip()}
    icms = defaultdict(list)
    for r in consultar("""select CODCLASSFISCAL, CODEMPRESA, UF_ORIGEM, UF, NRO, PERCICMS, PERCREDUCAO,
                                 PERCICMS_ST, PERCFCP, CONTRIBUINTE, SITTRIB from CF_ICMS
                          where UF_ORIGEM is not null and UF is not null"""):
        k = f"{r['CODCLASSFISCAL']}|{r['CODEMPRESA']}|{(r['UF_ORIGEM'] or '').strip()}|{(r['UF'] or '').strip()}"
        icms[k].append({'nro': r['NRO'], 'icms': _f(r['PERCICMS']), 'red': _f(r['PERCREDUCAO']),
                        'icms_st': _f(r['PERCICMS_ST']), 'fcp': _f(r['PERCFCP']),
                        'contrib': (r['CONTRIBUINTE'] or '').strip() or None,
                        'cst': (r['SITTRIB'] or '').strip()})
    return {'emp_uf': emp_uf, 'subst': subst, 'icms': dict(icms)}
