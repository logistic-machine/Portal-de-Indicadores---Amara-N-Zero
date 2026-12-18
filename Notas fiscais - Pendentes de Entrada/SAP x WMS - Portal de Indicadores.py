import os
import re
import sys
import unicodedata
import urllib.parse
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

try:  # a interface grafica e opcional para quem so quer usar o motor de cruzamento
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
except ImportError:  # pragma: no cover
    tk = ttk = filedialog = messagebox = None


# ----------------------------------------------------------------------------
# CONFIGURACAO
# ----------------------------------------------------------------------------
SQL_SERVER = '10.10.11.1,2433'
SQL_DATABASE = 'WMS_STANDARD_BOX'
SQL_DEPOSITOS = [
    'AMARA - CD NEO CJA',
    'AMARA - CD NEO VTC',
    'AMARA - CD NEO CABO',
    'AMARA - CD NEO SJM',
]
SQL_DIAS_RETROATIVOS = 360

SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = Path(r"A:\Notas fiscais - Pendentes de Entrada")
SAIDA_PADRAO = SCRIPT_DIR / 'Relatorio_Final_SAPxWMS.xlsx'

# Deixe None para procurar automaticamente o export_*.xlsx mais recente em BASE_DIR.
CAMINHO_EXPORT_NOTAS = None
# Ajuste para o caminho da base "Validacao fiscal" (Excel ou CSV).
CAMINHO_VALIDACAO_FISCAL = r"A:\Notas fiscais - Pendentes de Entrada\Validação Logística - Neo Coelba.xlsx"
CAMINHO_PEDIDOS = r"A:\Notas fiscais - Pendentes de Entrada\ME2N - PEDIDOS.TXT"

COLS_NOTAS = [
    'Nº NF-e', 'Chave de acesso', 'Data doc.', 'Última etapa do processo',
    'Valor total', 'CNPJ/CPF emissor', 'Nome emissor', 'CNPJ/CPF destinatário',
]

COLS_WMS_SQL = [
    'Desc. Depositante', 'Data Entrada', 'Cód. Produto',
    'Desc. Produto', 'Quantidade', 'Referencia documento',
]

# Colunas do relatorio final (base = todas as NF-e do Excel)
COLUNAS_FINAIS = [
    'Nº NF-e', 'Chave de acesso', 'Pedidos de Compras', 'Observações', 'Lib',
    'Data doc.', 'CNPJ/CPF emissor', 'Nome emissor', 'CNPJ/CPF destinatário',
    'Última etapa do processo', 'Valor total', 'Valor Ajustado',
    'Desc. Depositante', 'Data Entrada', 'Desc. Produto', 'Quantidade',
    'Cód. Produto', 'Tipo de match',
]

TIPO_CHAVE = 'Chave de acesso'
TIPO_SEM_WMS = 'Sem lançamento no WMS'


# ----------------------------------------------------------------------------
# UTILIDADES
# ----------------------------------------------------------------------------
def _so_digitos(x):
    """Somente digitos (remove espacos, quebras de linha, pontos, etc.)."""
    if pd.isna(x):
        return ''
    s = re.sub(r'\.0+$', '', str(x).strip())
    return re.sub(r'\D', '', s)


def _norm_nf(x):
    """Numero de NF comparavel: so digitos e sem zeros a esquerda."""
    return _so_digitos(x).lstrip('0')


def _norm_col_name(name):
    s = unicodedata.normalize('NFKD', str(name)).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]+', ' ', s.lower()).strip()


def _limpar_texto(serie):
    """Tira espacos, quebras (inclui o '_x000D_' que o Excel deixa) e vazios -> NaN."""
    s = serie.astype('string')
    s = s.str.replace(r'_x000D_|[\r\n\t]+', ' ', regex=True)
    s = s.str.replace(r'\s+', ' ', regex=True).str.strip()
    s = s.mask(s == '')
    s = s.str.replace(r'^(\d+)\.0+$', r'\1', regex=True)  # 123.0 -> 123
    return s.astype(object).where(s.notna(), np.nan)


def _para_data(serie):
    d = pd.to_datetime(serie, errors='coerce', format='ISO8601')
    falhou = d.isna() & serie.notna()
    if falhou.any():
        d[falhou] = pd.to_datetime(serie[falhou], errors='coerce', dayfirst=True)
    return d


def _para_numero(serie):
    n = pd.to_numeric(serie, errors='coerce')
    falhou = n.isna() & serie.notna()
    if falhou.any():  # texto tipo "1,5"
        n[falhou] = pd.to_numeric(
            serie[falhou].astype(str).str.replace(',', '.', regex=False), errors='coerce')
    return n


def _ler_planilha(path, sheet=None):
    ext = Path(path).suffix.lower()
    engine = 'pyxlsb' if ext == '.xlsb' else None
    return pd.read_excel(path, sheet_name=sheet if sheet is not None else 0,
                         dtype=str, engine=engine)


def _escolher_aba(path, colunas_alvo):
    """Devolve a aba que tem mais das colunas esperadas."""
    ext = Path(path).suffix.lower()
    engine = 'pyxlsb' if ext == '.xlsb' else None
    xls = pd.ExcelFile(path, engine=engine)
    melhor, melhor_n = xls.sheet_names[0], -1
    for nome in xls.sheet_names:
        cab = pd.read_excel(xls, sheet_name=nome, nrows=0)
        cols = {str(c).strip() for c in cab.columns}
        n = len(cols & set(colunas_alvo))
        if n > melhor_n:
            melhor, melhor_n = nome, n
    return melhor


def _validar(df, obrigatorias, nome):
    faltam = [c for c in obrigatorias if c not in df.columns]
    if faltam:
        raise ValueError(f"{nome}: coluna(s) não encontrada(s): {', '.join(faltam)}\n"
                         f"Colunas lidas: {', '.join(map(str, df.columns))}")


def _mais_recente(candidatos):
    if not candidatos:
        return None
    return max(candidatos, key=lambda p: (p.stat().st_mtime, p.name))


def _achar_coluna(df, predicado):
    for c in df.columns:
        if predicado(_norm_col_name(c)):
            return c
    return None


def _achar_coluna_obs(df):
    colunas = list(df.columns)
    norm = {c: _norm_col_name(c) for c in colunas}
    for preferida in ['observacoes', 'observacao', 'observacoes gbs',
                      'observacao gbs', 'observacao do gbs']:
        for c in colunas:
            if norm[c] == preferida:
                return c
    for c in colunas:
        n = norm[c]
        if 'observa' in n and 'status' not in n:
            return c
    for c in colunas:
        if 'observa' in norm[c]:
            return c
    for c in colunas:
        if 'comentario' in norm[c]:
            return c
    return None


def _extrair_pedidos(valor):
    """Extrai numeros de pedido de compra (8 a 12 digitos) de uma celula."""
    if pd.isna(valor):
        return []
    return list(dict.fromkeys(re.findall(r'\d{8,12}', str(valor))))


def _join_pedidos(xs):
    return ', '.join(dict.fromkeys(p for lst in xs for p in (lst or [])))


def _join_obs(xs):
    return ' | '.join(dict.fromkeys(o for o in xs if isinstance(o, str) and o))


# ----------------------------------------------------------------------------
# FONTES DE DADOS
# ----------------------------------------------------------------------------
def get_engine():
    params = urllib.parse.quote_plus(
        f"DRIVER={{SQL Server}};"
        f"SERVER={SQL_SERVER};"
        f"DATABASE={SQL_DATABASE};"
        f"Trusted_Connection=yes;"
    )
    return create_engine(f"mssql+pyodbc:///?odbc_connect={params}")


def _sql_query(dias=SQL_DIAS_RETROATIVOS, top_n=None):
    depositos = ', '.join(f"'{d}'" for d in SQL_DEPOSITOS)
    clausula_top = f"TOP {int(top_n)} " if top_n is not None else ""
    return f"""
        SELECT {clausula_top}[Desc. Depositante], [Data Entrada], [Cód. Produto],
               [Desc. Produto], [Quantidade], [Referencia documento]
        FROM [VIW_GCS_DOC_ENTRADA] WITH (NOLOCK)
        WHERE [Data Emissão] >= DATEADD(day, -{int(dias)}, GETDATE())
          AND [Desc. Depositante] IN ({depositos})
    """


def carregar_wms_sql(dias=SQL_DIAS_RETROATIVOS):
    engine = get_engine()
    with engine.connect() as conn:
        df = pd.read_sql(text(_sql_query(dias=dias)), conn)
    df.columns = [str(c).strip() for c in df.columns]
    _validar(df, COLS_WMS_SQL, 'WMS (SQL Server)')
    df['_chave'] = df['Referencia documento'].map(_so_digitos)
    return df


def testar_conexao_e_colunas_wms(dias=SQL_DIAS_RETROATIVOS):
    """Testa a conexao SQL Server, valida a existencia das colunas e mostra amostra."""
    print("=" * 70)
    print(f"TESTE DE CONEXÃO E COLUNAS WMS | Servidor: {SQL_SERVER} | Banco: {SQL_DATABASE}")
    print(f"Filtro: últimos {int(dias)} dias em [Data Emissão]")
    print("=" * 70)

    try:
        engine = get_engine()
        with engine.connect() as conn:
            df_amostra = pd.read_sql(text(_sql_query(dias=dias, top_n=5)), conn)
            df_amostra.columns = [str(c).strip() for c in df_amostra.columns]

            depositos = ', '.join(f"'{d}'" for d in SQL_DEPOSITOS)
            query_count = f"""
                SELECT COUNT(*) AS total_registros
                FROM [VIW_GCS_DOC_ENTRADA] WITH (NOLOCK)
                WHERE [Data Emissão] >= DATEADD(day, -{int(dias)}, GETDATE())
                  AND [Desc. Depositante] IN ({depositos})
            """
            total = conn.execute(text(query_count)).scalar()

        colunas_lidas = list(df_amostra.columns)
        faltantes = [c for c in COLS_WMS_SQL if c not in colunas_lidas]

        print("\n[OK] Conexão estabelecida com sucesso!")
        print(f"[INFO] Total de linhas no período ({dias} dias): {total}")
        print(f"[INFO] Colunas esperadas ({len(COLS_WMS_SQL)}): {COLS_WMS_SQL}")
        print(f"[INFO] Colunas retornadas ({len(colunas_lidas)}): {colunas_lidas}")

        if faltantes:
            print(f"[ERRO] Colunas ausentes na view: {faltantes}")
            return False

        print("[OK] Todas as colunas obrigatórias estão presentes!")
        if not df_amostra.empty:
            print("\n--- Amostra (até 5 primeiras linhas) ---")
            print(df_amostra.to_string(index=False))
        else:
            print("\n[AVISO] A estrutura e as colunas estão corretas, mas 0 linhas foram retornadas para o filtro de dias/depositantes.")
        return True

    except Exception as e:
        print(f"\n[FALHA] Erro ao consultar [VIW_GCS_DOC_ENTRADA]:\n{e}")
        return False


def _localizar_export_notas():
    if CAMINHO_EXPORT_NOTAS:
        caminho = Path(CAMINHO_EXPORT_NOTAS)
        if caminho.exists():
            return caminho
    candidatos = [
        p for p in BASE_DIR.rglob('*')
        if p.is_file() and p.suffix.lower() in {'.xlsx', '.xlsm', '.xlsb'}
        and p.name.lower().startswith('export')
    ]
    caminho = _mais_recente(candidatos)
    if caminho is None:
        raise FileNotFoundError(
            f"Não encontrei arquivo export_*.xlsx em: {BASE_DIR}\n"
            "Ajuste CAMINHO_EXPORT_NOTAS no script."
        )
    return caminho


def carregar_notas_fiscais(path):
    aba = _escolher_aba(path, COLS_NOTAS)
    df = _ler_planilha(path, aba)
    df.columns = [str(c).strip() for c in df.columns]
    _validar(df, ['Nº NF-e', 'Chave de acesso', 'Valor total'], f"Base fiscal (aba '{aba}')")
    for c in COLS_NOTAS:
        if c not in df.columns:
            df[c] = np.nan
    df['_chave'] = df['Chave de acesso'].map(_so_digitos)
    return df


def _score_aba_validacao(colunas):
    norm = [_norm_col_name(c) for c in colunas]
    score = 0
    if any('chave' in n and 'acesso' in n for n in norm):
        score += 4
    if any('pedido' in n and 'compra' in n for n in norm):
        score += 4
    if any('observa' in n or 'comentario' in n for n in norm):
        score += 1
    if any('valida' in n or 'fiscal' in n for n in norm):
        score += 1
    return score


def _ler_validacao_fiscal(path):
    ext = Path(path).suffix.lower()
    if ext == '.csv':
        return pd.read_csv(path, dtype=str), None
    xls = pd.ExcelFile(path)
    melhor, melhor_score = xls.sheet_names[0], -1
    for nome in xls.sheet_names:
        cols = pd.read_excel(xls, sheet_name=nome, nrows=0).columns
        score = _score_aba_validacao(cols)
        if score > melhor_score:
            melhor, melhor_score = nome, score
    df = pd.read_excel(xls, sheet_name=melhor, dtype=str)
    return df, melhor


def _localizar_validacao_fiscal():
    if CAMINHO_VALIDACAO_FISCAL:
        caminho = Path(CAMINHO_VALIDACAO_FISCAL)
        if caminho.exists():
            return caminho
    candidatos = [
        p for p in BASE_DIR.rglob('*')
        if p.is_file() and p.suffix.lower() in {'.xlsx', '.xlsm', '.xlsb', '.csv'}
        and 'valida' in p.name.lower() and 'fiscal' in p.name.lower()
    ]
    caminho = _mais_recente(candidatos)
    if caminho is None:
        raise FileNotFoundError(
            f"Não encontrei a base 'Validação fiscal' em: {BASE_DIR}\n"
            "Ajuste CAMINHO_VALIDACAO_FISCAL no script."
        )
    return caminho


def carregar_validacao_fiscal(path):
    lido = _ler_validacao_fiscal(path)
    df, aba = lido if isinstance(lido, tuple) else (lido, None)
    df.columns = [str(c).strip() for c in df.columns]
    origem = f"Validação fiscal (aba '{aba}')" if aba else 'Validação fiscal'

    col_chave = _achar_coluna(df, lambda n: 'chave' in n and 'acesso' in n)
    col_pedidos = [c for c in df.columns
                   if 'pedido' in _norm_col_name(c) and 'compra' in _norm_col_name(c)]
    if not col_chave or not col_pedidos:
        raise ValueError(
            f"{origem}: não encontrei colunas de chave de acesso e pedido de compra.\n"
            f"Colunas lidas: {', '.join(map(str, df.columns))}"
        )
    col_obs = _achar_coluna_obs(df)

    df['_chave'] = df[col_chave].map(_so_digitos)
    df = df[df['_chave'].ne('')].copy()
    df['_pedidos'] = df[col_pedidos].apply(
        lambda row: list(dict.fromkeys(p for v in row for p in _extrair_pedidos(v))), axis=1)
    df['_obs'] = _limpar_texto(df[col_obs]) if col_obs else np.nan

    grouped = df.groupby('_chave', dropna=False).agg(
        _pedidos=('_pedidos', _join_pedidos),
        Observações=('_obs', _join_obs),
    ).reset_index()
    grouped = grouped.rename(columns={'_pedidos': 'Pedidos de Compras'})
    return grouped


def _localizar_pedidos():
    if CAMINHO_PEDIDOS and Path(CAMINHO_PEDIDOS).exists():
        return Path(CAMINHO_PEDIDOS)
    candidatos = [
        p for p in BASE_DIR.rglob('*.txt')
        if p.name.upper().startswith('ME2N')
    ]
    caminho = _mais_recente(candidatos)
    if caminho is None:
        raise FileNotFoundError(
            f"Não encontrei arquivo ME2N*.TXT em: {BASE_DIR}\n"
            "Ajuste CAMINHO_PEDIDOS no script."
        )
    return caminho


def carregar_status_pedidos(path):
    """Le o TXT do ME2N e devolve {Doc.compra: Lib}."""
    linhas = Path(path).read_text(encoding='latin1', errors='replace').splitlines()
    doc_i = lib_i = None

    for line in linhas:
        if '|' not in line:
            continue
        parts = [p.strip() for p in line.split('|')]
        if 'Doc.compra' in parts and 'Lib' in parts:
            doc_i = parts.index('Doc.compra')
            lib_i = parts.index('Lib')
            break
    if doc_i is None or lib_i is None:
        doc_i, lib_i = 4, 6  # posicao padrao do layout SAP

    mapa = {}
    for line in linhas:
        if not line.lstrip().startswith('|'):
            continue
        parts = line.rstrip('\n').split('|')
        if len(parts) <= max(doc_i, lib_i):
            continue
        doc = re.sub(r'\D', '', parts[doc_i])
        lib = parts[lib_i].strip()
        if doc and lib and doc not in mapa:
            mapa[doc] = lib
    return mapa


def _libs_dos_pedidos(texto, mapa_lib):
    if pd.isna(texto):
        return ''
    libs = []
    for pedido in re.findall(r'\d{8,12}', str(texto)):
        lib = str(mapa_lib.get(pedido, '')).strip()
        if lib and lib not in libs:
            libs.append(lib)
    return ', '.join(libs)


# ----------------------------------------------------------------------------
# CRUZAMENTO
# ----------------------------------------------------------------------------
def montar_relatorio(df_nf, df_wms, df_val, mapa_lib):
    """Base = NF-e do Excel; enriquece com WMS (SQL), validacao fiscal e Lib."""
    nf = df_nf.reset_index(drop=True).copy()
    wms = df_wms.reset_index(drop=True).copy()
    val = df_val.reset_index(drop=True).copy()

    nf['_chave'] = nf['Chave de acesso'].map(_so_digitos)
    wms['_chave'] = wms['Referencia documento'].map(_so_digitos)
    wms_sem_referencia = wms[wms['_chave'].eq('')].copy()
    wms_com_chave = wms[wms['_chave'].ne('')].copy()

    wms_saida = wms_com_chave[['_chave', 'Desc. Depositante', 'Data Entrada', 'Desc. Produto',
                               'Quantidade', 'Cód. Produto']].copy()
    wms_saida['_match'] = TIPO_CHAVE

    chaves_nf = set(nf['_chave'])
    wms_sem_nf_chave = wms_com_chave[~wms_com_chave['_chave'].isin(chaves_nf)].copy()
    wms_sem_nf_chave['Motivo'] = 'Chave de acesso não encontrada na base fiscal'
    wms_sem_nf_chave = wms_sem_nf_chave.drop(columns='_chave')
    wms_sem_referencia['Motivo'] = 'Referencia documento ausente no WMS'
    wms_sem_referencia = wms_sem_referencia.drop(columns='_chave')
    wms_sem_nf = pd.concat(
        [wms_sem_nf_chave, wms_sem_referencia], ignore_index=True, sort=False)

    final = nf.merge(wms_saida, on='_chave', how='left')
    final['Tipo de match'] = final['_match'].fillna(TIPO_SEM_WMS)
    final = final.drop(columns='_match')

    val_cols = [c for c in ['_chave', 'Pedidos de Compras', 'Observações'] if c in val.columns]
    final = final.merge(val[val_cols], on='_chave', how='left')
    for c in ['Pedidos de Compras', 'Observações']:
        if c not in final.columns:
            final[c] = np.nan
    final['Lib'] = final['Pedidos de Compras'].map(lambda x: _libs_dos_pedidos(x, mapa_lib))

    for c in ['Nº NF-e', 'Chave de acesso', 'Pedidos de Compras', 'Observações', 'Lib',
              'Data doc.', 'CNPJ/CPF emissor', 'Nome emissor', 'CNPJ/CPF destinatário',
              'Última etapa do processo', 'Desc. Depositante', 'Desc. Produto', 'Cód. Produto']:
        if c in final.columns:
            final[c] = _limpar_texto(final[c])
    final['Chave de acesso'] = final['_chave']

    for c in ['Data doc.', 'Data Entrada']:
        if c in final.columns:
            final[c] = _para_data(final[c].astype('string'))
    for c in ['Quantidade', 'Valor total']:
        if c in final.columns:
            final[c] = _para_numero(final[c])
    if 'Nº NF-e' in final.columns:
        final['Nº NF-e'] = pd.to_numeric(final['Nº NF-e'], errors='coerce').astype('Int64')

    for c in COLUNAS_FINAIS:
        if c not in final.columns:
            final[c] = np.nan
    final = final[COLUNAS_FINAIS].copy()

    notas_sem_wms = final.loc[final['Tipo de match'] == TIPO_SEM_WMS, 'Chave de acesso'].nunique()
    resumo = {
        'NF-e na base fiscal': int(nf['_chave'].nunique()),
        'Itens WMS retornados': int(len(wms)),
        'Itens WMS com referência': int(len(wms_com_chave)),
        'Itens WMS com NF-e': int(len(wms_com_chave) - len(wms_sem_nf_chave)),
        'Itens WMS sem NF-e': int(len(wms_sem_nf_chave)),
        'Itens WMS sem referência': int(len(wms_sem_referencia)),
        'Linhas no relatório final': int(len(final)),
        'NF-e sem lançamento no WMS': int(notas_sem_wms),
        'NF-e com pedido de compra': int(
            final.loc[final['Pedidos de Compras'].notna(), 'Chave de acesso'].nunique()),
        'NF-e com status Lib': int(
            final.loc[final['Lib'].fillna('') != '', 'Chave de acesso'].nunique()),
    }
    return final, wms_sem_nf, resumo


def aplicar_valor_ajustado(df_final):
    """Rateio por linha duplicada no WMS (logica original): o valor da nota fica so na
    primeira linha de cada chave; as demais linhas recebem 0."""
    df_final = df_final.copy()
    if 'Valor total' in df_final.columns:
        ordem_sort = [c for c in ['Chave de acesso', 'Cód. Produto'] if c in df_final.columns]
        if ordem_sort:
            df_final = df_final.sort_values(by=ordem_sort)

        df_final['Valor Ajustado'] = np.where(
            df_final['Chave de acesso'] != df_final['Chave de acesso'].shift(),
            df_final['Valor total'],
            0
        )
    return df_final


# ----------------------------------------------------------------------------
# SAIDA
# ----------------------------------------------------------------------------
def _formatar_aba(ws, df, formatos=None, larguras=None):
    from openpyxl.styles import Font, PatternFill, Alignment
    formatos, larguras = formatos or {}, larguras or {}
    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = ws.dimensions
    fonte = Font(name='Arial', size=10)
    for j, col in enumerate(df.columns, start=1):
        cab = ws.cell(row=1, column=j)
        cab.font = Font(name='Arial', size=10, bold=True, color='FFFFFF')
        cab.fill = PatternFill('solid', start_color='003366')
        cab.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        letra = cab.column_letter
        ws.column_dimensions[letra].width = larguras.get(col, max(12, min(len(str(col)) + 4, 40)))
        for row in range(2, ws.max_row + 1):
            c = ws.cell(row=row, column=j)
            c.font = fonte
            if col in formatos:
                c.number_format = formatos[col]


def salvar_relatorio(final, wms_sem_nf, resumo, path_saida):
    df_resumo = pd.DataFrame({'Indicador': list(resumo.keys()),
                              'Valor': list(resumo.values())})
    cols_sem_nf = [c for c in ['Desc. Depositante', 'Data Entrada', 'Cód. Produto',
                               'Desc. Produto', 'Quantidade', 'Referencia documento',
                               'Motivo'] if c in wms_sem_nf.columns]
    with pd.ExcelWriter(path_saida, engine='openpyxl', datetime_format='DD/MM/YYYY') as xw:
        final.to_excel(xw, sheet_name='Relatório Final', index=False)
        wms_sem_nf[cols_sem_nf].to_excel(xw, sheet_name='WMS sem NF-e', index=False)
        df_resumo.to_excel(xw, sheet_name='Resumo', index=False)

        fmt_data = 'DD/MM/YYYY'
        _formatar_aba(
            xw.sheets['Relatório Final'], final,
            formatos={'Data doc.': fmt_data,
                      'Data Entrada': fmt_data, 'Quantidade': '#,##0.##',
                      'Valor total': '#,##0.00', 'Valor Ajustado': '#,##0.00'},
            larguras={'Chave de acesso': 48, 'Nome emissor': 38, 'Desc. Produto': 45,
                      'Desc. Depositante': 24, 'Pedidos de Compras': 22, 'Observações': 45,
                      'CNPJ/CPF emissor': 22, 'CNPJ/CPF destinatário': 22,
                      'Última etapa do processo': 28, 'Tipo de match': 30})
        _formatar_aba(xw.sheets['WMS sem NF-e'], wms_sem_nf[cols_sem_nf],
                      formatos={'Data Entrada': fmt_data, 'Quantidade': '#,##0.##'},
                      larguras={'Referencia documento': 48, 'Desc. Produto': 45,
                                'Motivo': 60, 'Desc. Depositante': 24})
        _formatar_aba(xw.sheets['Resumo'], df_resumo,
                      larguras={'Indicador': 70, 'Valor': 12})
    return path_saida


def gerar_relatorio(path_saida=None, dias=SQL_DIAS_RETROATIVOS):
    """Pipeline completo: le as fontes, cruza, aplica Valor Ajustado e salva."""
    if path_saida is None:
        path_saida = SAIDA_PADRAO
    path_nf = _localizar_export_notas()
    path_val = _localizar_validacao_fiscal()
    path_ped = _localizar_pedidos()

    df_nf = carregar_notas_fiscais(path_nf)
    df_wms = carregar_wms_sql(dias=dias)
    df_val = carregar_validacao_fiscal(path_val)
    mapa_lib = carregar_status_pedidos(path_ped)

    final, wms_sem_nf, resumo = montar_relatorio(df_nf, df_wms, df_val, mapa_lib)
    final = aplicar_valor_ajustado(final)
    salvar_relatorio(final, wms_sem_nf, resumo, path_saida)
    return resumo


# ----------------------------------------------------------------------------
# INTERFACE
# ----------------------------------------------------------------------------
class AppConciliacaoLogistica:
    def __init__(self, root):
        self.root = root
        self.root.title("Logistic Machine feito por Gabriel Passos")
        self.root.geometry("760x520")
        self.root.configure(bg="#f0f2f5")

        style = ttk.Style()
        style.configure("TButton", font=("Segoe UI", 10), padding=5)
        style.configure("TLabel", font=("Segoe UI", 10), background="#f0f2f5")

        self.setup_ui()

    def setup_ui(self):
        header = tk.Frame(self.root, bg="#003366", height=80)
        header.pack(fill="x")
        tk.Label(header, text="Logistic Machine", fg="white", bg="#003366",
                 font=("Segoe UI", 18, "bold"), pady=20).pack()

        container = tk.Frame(self.root, padx=40, pady=25, bg="#f0f2f5")
        container.pack(fill="both", expand=True)

        texto = (
            "O relatório será montado automaticamente com:\n\n"
            "• NF-e: arquivo export_*.xlsx mais recente em 'BASES (em andamento)'\n"
            f"• WMS: SQL Server (VIW_GCS_DOC_ENTRADA - últimos {SQL_DIAS_RETROATIVOS} dias)\n"
            "• Validação fiscal: arquivo configurado em CAMINHO_VALIDACAO_FISCAL\n"
            "• Liberação: ME2N - PEDIDOS.TXT\n\n"
            "Não é necessário anexar arquivos manualmente."
        )
        tk.Label(container, text=texto, justify="left", bg="#f0f2f5",
                 font=("Segoe UI", 10)).pack(anchor="w", pady=(0, 20))

        self.btn_testar = tk.Button(
            self.root, text="TESTAR CONEXÃO E COLUNAS SQL",
            command=self.testar_sql, bg="#2e7d32", fg="white",
            font=("Segoe UI", 10, "bold"), pady=8,
            relief="flat", cursor="hand2", width=40
        )
        self.btn_testar.pack(pady=(0, 10))

        self.btn_gerar = tk.Button(
            self.root, text="GERAR RELATÓRIO FINAL",
            command=self.processar, bg="#1a73e8", fg="white",
            font=("Segoe UI", 12, "bold"), pady=15,
            relief="flat", cursor="hand2", width=40
        )
        self.btn_gerar.pack(pady=10)

    def testar_sql(self):
        try:
            self.root.config(cursor="watch")
            self.root.update_idletasks()
            ok = testar_conexao_e_colunas_wms(dias=SQL_DIAS_RETROATIVOS)
            if ok:
                messagebox.showinfo(
                    "Teste SQL concluído",
                    "Conexão e todas as colunas de [VIW_GCS_DOC_ENTRADA] validadas!\n"
                    "Veja o detalhamento e a amostra no terminal."
                )
            else:
                messagebox.showwarning(
                    "Atenção nas colunas",
                    "Conexão feita, mas alguma coluna esperada não foi encontrada.\n"
                    "Confira o detalhe no terminal."
                )
        except Exception as e:
            messagebox.showerror("Erro no teste SQL", str(e))
        finally:
            self.root.config(cursor="")

    def processar(self):
        saida = filedialog.asksaveasfilename(
            defaultextension=".xlsx", initialfile="Relatorio_Final_SAPxWMS.xlsx",
            filetypes=[("Excel", "*.xlsx")])
        if not saida:
            return
        try:
            self.root.config(cursor="watch")
            self.root.update_idletasks()
            resumo = gerar_relatorio(saida, dias=SQL_DIAS_RETROATIVOS)
            texto = "\n".join(f"{k}: {v}" for k, v in resumo.items())
            messagebox.showinfo("Relatório gerado", f"{texto}\n\nArquivo salvo em:\n{saida}")
        except PermissionError:
            messagebox.showerror("Erro", "Não foi possível salvar. Feche o arquivo de saída se ele estiver aberto no Excel.")
        except Exception as e:
            messagebox.showerror("Erro", str(e))
        finally:
            self.root.config(cursor="")


if __name__ == "__main__":
    if '--test-db' in sys.argv:
        ok = testar_conexao_e_colunas_wms(dias=SQL_DIAS_RETROATIVOS)
        sys.exit(0 if ok else 1)
    elif tk is None or '--cli' in sys.argv:
        resumo = gerar_relatorio(dias=SQL_DIAS_RETROATIVOS)
        print('\n'.join(f"{k}: {v}" for k, v in resumo.items()))
        print(f"Arquivo salvo em: {SAIDA_PADRAO}")
    else:
        root = tk.Tk()
        app = AppConciliacaoLogistica(root)
        root.mainloop()