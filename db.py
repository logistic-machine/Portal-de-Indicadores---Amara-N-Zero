import pandas as pd
from sqlalchemy import create_engine, text
import urllib
from datetime import datetime
from pathlib import Path

# Pasta onde está este arquivo (raiz do projeto, junto ao Menu.py)
BASE_DIR = Path(__file__).resolve().parent

# Configuração da Conexão com o SQL Server (Autenticação do Windows)
server = '10.10.11.1,2433'
database = 'WMS_STANDARD_BOX'

def get_engine():
    params = urllib.parse.quote_plus(
        f"DRIVER={{SQL Server}};"
        f"SERVER={server};"
        f"DATABASE={database};"
        f"Trusted_Connection=yes;"
    )
    return create_engine(f"mssql+pyodbc:///?odbc_connect={params}")

# Engine criado de forma tolerante: se o driver ODBC/SQL Server não estiver
# disponível (ex.: execução em outra máquina), o app continua sem quebrar —
# as funções de carga retornam DataFrames vazios.
try:
    engine = get_engine()
except Exception as e:
    engine = None
    print(f"[db] Não foi possível inicializar a engine SQL Server: {e}")


def testar_conexao_sql():
    """Testa a conexão com o SQL Server.

    Retorna (sucesso: bool, mensagem: str). Use para diagnóstico em outra
    máquina ou para exibir status na interface.
    """
    if engine is None:
        return False, "Engine não inicializada (driver ODBC indisponível?)"
    try:
        with engine.connect() as conn:
            versao = conn.execute(text("SELECT @@VERSION")).scalar()
        return True, str(versao).splitlines()[0] if versao else "Conexão OK"
    except Exception as e:
        return False, str(e)


def _ler_sql(query):
    """Executa uma query e retorna DataFrame. Retorna vazio se o SQL falhar."""
    if engine is None:
        return pd.DataFrame()
    try:
        with engine.connect() as conn:
            return pd.read_sql(query, con=conn)
    except Exception as e:
        print(f"[db] Erro na consulta SQL Server: {e}")
        return pd.DataFrame()


def resolver_caminho(*candidatos):
    """Retorna o primeiro caminho existente dentre os candidatos.

    Se nenhum existir, retorna o primeiro candidato (para que o erro de
    leitura mostre o caminho tentado). Prioridade: rede A:\\ -> pasta do projeto.
    """
    for c in candidatos:
        p = Path(c)
        if p.exists():
            return p
    return Path(candidatos[0])

# --- 1. ENTRADAS (Filtrado por Depósitos específicos e últimos N dias) ---
def load_entradas(dias=365):
    try:
        query = text(f"""
            SELECT  [Desc. Depósito], [Documento WMS], [Documento], [Data Emissão], [Data Entrada],
                    [Cód. CFOP], [Cnpj Fornecedor], [Desc. Fornecedor], [Doc. Recebimento], [Doc. Entrada],
                    [Desc. Tipo Documento], [Cód. Produto], [Desc. Produto], [Unidade Medida], [Lote],
                    [Preço Unitário], [Valor], [Quantidade], [Cód. Tipo Estoque], [Desc. Tipo Estoque],
                    [Peso Bruto], [Peso Líquido], [Volume(m3)]
            FROM [VIW_GCS_DOC_ENTRADA] WITH (NOLOCK)
            WHERE [Data Emissão] >= DATEADD(day, -{int(dias)}, GETDATE())
              AND [Desc. Depósito] IN (
                  'AMARA - CD NEO CJA',
                  'AMARA - CD NEO VTC',
                  'AMARA - CD NEO CABO',
                  'AMARA - CD NEO SJM'
              )
        """)

        with engine.connect() as conn:
            df = pd.read_sql(query, con=conn)

        df.columns = df.columns.str.strip()

        if not df.empty:
            if "Data Emissão" in df.columns:
                df["Data Emissão"] = pd.to_datetime(df["Data Emissão"], errors="coerce")
            if "Data Entrada" in df.columns:
                df["Data Entrada"] = pd.to_datetime(df["Data Entrada"], errors="coerce")
            if "Doc. Recebimento" in df.columns:
                df["Status Entrada"] = df["Doc. Recebimento"].apply(
                    lambda x: "PENDENTE DOC REC" if pd.isna(x) or str(x).strip() == "" else "DOC REC OK"
                )

        return df

    except Exception as e:
        print(f"Erro ao carregar entradas: {e}")
        return pd.DataFrame()

# --- 2. SAÍDAS (Últimos N dias) ---
def load_saidas(dias=360):
    query = text(f"""
        SELECT [Desc. Depósito], [Desc. Depositante], [Documento WMS], [Documento], [Desc. Cliente],
               [Data Emissão], [Data Entrada], [Onda Separação], [Desc. Tipo Documento], [Cód. Produto],
               [Desc. Produto], [Unidade Medida], [Quantidade], [Valor]
        FROM [VIW_GCS_DOC_SAIDA] WITH (NOLOCK)
        WHERE [Data Emissão] >= DATEADD(day, -{int(dias)}, GETDATE())
          AND [Desc. Depósito] IN ('AMARA - CD NEO CJA', 'AMARA - CD NEO VTC','AMARA - CD NEO CABO', 'AMARA - CD NEO SJM')
    """)
    try:
        df = _ler_sql(query)
        if df.empty:
            return df

        if 'Data Entrada' in df.columns:
            df['STATUS DE SAIDA'] = df['Data Entrada'].apply(
                lambda x: "Expedição Pendente" if pd.isna(x) or str(x).strip() == "" else "Expedido"
            )
        if 'Data Emissão' in df.columns:
            df['Data Emissão'] = pd.to_datetime(df['Data Emissão'], errors='coerce')
            hoje = pd.Timestamp(datetime.today().date())
            df['Tempo de Criação do Pedido'] = (hoje - df['Data Emissão']).dt.days
        return df
    except Exception as e:
        print(f"Erro ao carregar saídas: {e}")
        return pd.DataFrame()

# --- 3. TAREFAS (Últimos N dias) ---
def load_tarefas(dias=360):
    query = text(f"""
        SELECT [Data Geração], [Num. Tarefa], [Endereço Origem], [Endereço Destino], [Cód. Produto],
               [Qtde Solicitada], [Qtde Atendida], [Pallet], [Status], [Prioridade], [Embalagem], [Qtde Embalagem],
               [Lote], [Agrupa Pallet Misto], [Documento], [Cód. Depositante], [Desc. Depositante], [Desc. Depósito], [Desc. Tipo Documento], [Cód. Tipo End. Origem],
               [Desc. Tipo End. Origem], [Cód. Tipo End. Destino], [Desc. Tipo End. Destino], [Tipo Transação], [Desc. Produto],
               [Unidade Medida], [Usuário Exec.], [Data Hora Início], [Data Hora Fim]
        FROM [VIW_GCS_TAREFAS] WITH (NOLOCK)
        WHERE [Data Geração] >= DATEADD(day, -{int(dias)}, GETDATE())
        AND [Desc. Depósito] IN ('AMARA - CD NEO CJA', 'AMARA - CD NEO VTC','AMARA - CD NEO CABO', 'AMARA - CD NEO SJM')
    """)
    try:
        df = _ler_sql(query)
        if df.empty:
            return df

        df['Data Geração'] = pd.to_datetime(df['Data Geração'], errors='coerce')
        df['Data Hora Fim'] = pd.to_datetime(df['Data Hora Fim'], errors='coerce')
        delta = (df['Data Hora Fim'] - df['Data Geração']).dt.total_seconds() / 3600
        df['TEMPO DE EXECUÇÃO'] = delta.fillna(0).round(2)
        return df
    except Exception as e:
        print(f"Erro ao carregar tarefas: {e}")
        return pd.DataFrame()

# --- 4. MB52 (Extração do SAP - Local em TXT com delimitador |) ---
def load_mb52():
    try:
        # Procura em A:\SAP e, se não existir, na pasta do projeto
        caminho = resolver_caminho(
            r"A:\SAP\MB52.TXT",
            BASE_DIR / "MB52.TXT",
            BASE_DIR / "SAP" / "MB52.TXT",
        )
        
        # Lê o arquivo delimitado por '|' pulando as 3 primeiras linhas de cabeçalho do SAP
        df = pd.read_csv(
            caminho, 
            sep='|',            
            skiprows=3,         
            encoding='latin1',  
            low_memory=False
        )
        
        # Remove espaços em branco dos nomes das colunas
        df.columns = df.columns.str.strip()
        
        # Limpa e converte a coluna 'Montante MI' (padrão brasileiro: ponto para milhar, vírgula para decimal)
        if 'Montante MI' in df.columns:
            df['Montante MI'] = (
                df['Montante MI']
                .astype(str)
                .str.strip()
                .str.replace('.', '', regex=False)
                .str.replace(',', '.', regex=False)
            )
            df['Montante MI'] = pd.to_numeric(df['Montante MI'], errors='coerce').fillna(0)
            
        # O mesmo para Quantidade, caso necessário
        if 'Quantidade' in df.columns:
            df['Quantidade'] = (
                df['Quantidade']
                .astype(str)
                .str.strip()
                .str.replace('.', '', regex=False)
                .str.replace(',', '.', regex=False)
            )
            df['Quantidade'] = pd.to_numeric(df['Quantidade'], errors='coerce').fillna(0)
            
        return df
    except Exception as e:
        print(f"Erro ao carregar a MB52: {e}")
        return pd.DataFrame()

    # ---- 6. VIW_GCS_ENTRADA_TEMPO_TAREFA ---
def load_entrada_tempo_tarefa():
    try:
        query = """
         SELECT * 
         FROM VIW_GCS_ENTRADA_TEMPO_TAREFA
         WHERE [Desc. Depósito] IN ('AMARA - CD NEO CJA', 'AMARA - CD NEO VTC','AMARA - CD NEO CABO', 'AMARA - CD NEO SJM')
        """
        df = pd.read_sql(query, engine) 
        df.columns = df.columns.str.strip()
        return df
    except Exception as e:
        print(f"Erro ao carregar VIW_GCS_ENTRADA_TEMPO_TAREFA: {e}")
        return pd.DataFrame()

# Demais funções auxiliares de apoio
def load_saida_tempo_tarefa():
    try:
        query = """
            SELECT *
            FROM VIW_GCS_SAIDA_TEMPO_TAREFA
            WHERE [Desc. Depósito] IN (
                'AMARA - CD NEO CJA',
                'AMARA - CD NEO VTC',
                'AMARA - CD NEO CABO',
                'AMARA - CD NEO SJM'
            )
        """
        df = pd.read_sql(query, engine)
        df.columns = df.columns.str.strip()
        return df
    except Exception as e:
        print(f"Erro ao carregar VIW_GCS_SAIDA_TEMPO_TAREFA: {e}")
        return pd.DataFrame()

# --- 7. REGIÕES DAS EMPREITEIRAS / CLIENTES (Arquivo local Excel) ---
def load_regioes():
    try:
        caminho = resolver_caminho(
            r"A:\Empreiteiras - Regiões.xlsx",
            BASE_DIR / "Empreiteiras - Regiões.xlsx",
            BASE_DIR / "Empreiteiras - Regioes.xlsx",
        )
        if not Path(caminho).exists():
            print(f"Empreiteiras - Regiões.xlsx não encontrado em: {caminho}")
            return pd.DataFrame()
        df = pd.read_excel(caminho)
        df.columns = df.columns.str.strip()
        return df
    except Exception as e:
        print(f"Erro ao carregar Empreiteiras - Regiões.xlsx: {e}")
        return pd.DataFrame()

# --- 8. RELATÓRIO FINAL SAP x WMS (Notas fiscais pendentes) ---
def load_relatorio_sapxwms():
    try:
        from pathlib import Path
        caminho = resolver_caminho(
            r"A:\Notas fiscais - Pendentes de Entrada\Relatorio_Final_SAPxWMS.xlsx",
            BASE_DIR / "Relatorio_Final_SAPxWMS.xlsx",
            BASE_DIR / "Notas fiscais - Pendentes de Entrada" / "Relatorio_Final_SAPxWMS.xlsx",
        )
        xls = pd.ExcelFile(caminho)
        aba = next((s for s in xls.sheet_names if "Relat" in s), xls.sheet_names[0])
        df = pd.read_excel(xls, sheet_name=aba)
        df.columns = df.columns.str.strip()

        for c in ["Valor total", "Valor Ajustado", "Quantidade"]:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors="coerce")
        for c in ["Data doc.", "Data Entrada"]:
            if c in df.columns:
                df[c] = pd.to_datetime(df[c], errors="coerce")

        # Considera apenas notas com Data Entrada preenchida (descarta vazias/inválidas)
        if "Data Entrada" in df.columns:
            df = df[df["Data Entrada"].notna()].copy()

        return df
    except Exception as e:
        print(f"Erro ao carregar Relatorio_Final_SAPxWMS.xlsx: {e}")
        return pd.DataFrame()

# --- 9. ENDEREÇOS / OCUPAÇÃO (Snapshot de inventário de endereços) ---
def load_enderecos():
    try:
        query = text("""
            SELECT [DEPOSITO], [DEPOSITO_DESC], [DESC_INVENTARIO], [NUM_INVENTARIO],
                   [NOM_AREAS], [RETICULO], [PRODUTO], [EMBALAGEM], [NUM_AREAS]
            FROM [VIW_IVT_ENDERECOS_AREA] WITH (NOLOCK)
            WHERE [Desc. Depósito] IN (
                'AMARA - CD NEO CJA',
                'AMARA - CD NEO VTC',
                'AMARA - CD NEO CABO',
                'AMARA - CD NEO SJM'
        """)
        
        with engine.connect() as conn:
            df = pd.read_sql(query, con=conn)
        return df
    except Exception as e:
        print(f"Erro ao carregar VIW_IVT_ENDERECOS_AREA: {e}")
        return pd.DataFrame()

# --- 10. ARQUIVOS SAP (ME2N / ZMM94) ---
def _caminho_arquivo_sap(nome):
    """Procura o arquivo primeiro em A:\\SAP e depois na pasta do projeto."""
    return resolver_caminho(Path(r"A:\SAP") / nome, BASE_DIR / nome)


def _num_br(s):
    """Converte número em formato brasileiro ('1.234,56' ou '51,943') para float."""
    if pd.isna(s):
        return None
    txt = str(s).strip()
    if txt == "":
        return None
    if "," in txt:
        txt = txt.replace(".", "").replace(",", ".")
    else:
        txt = txt.replace(".", "") if txt.count(".") > 1 else txt
    try:
        return float(txt)
    except ValueError:
        return None


# --- 10.1 ME2N - PEDIDOS DE COMPRA (TXT do SAP) ---
def load_me2n_pedidos():
    try:
        caminho = _caminho_arquivo_sap("ME2N - PEDIDOS.txt")
        df = pd.read_csv(
            caminho,
            sep="|",
            skiprows=3,
            encoding="latin1",
            dtype=str,
            low_memory=False,
        )
        df.columns = [str(c).strip() for c in df.columns]

        # Remove colunas duplicadas do cabeçalho SAP ('a fornecer' aparece 2x)
        vistos, novas_cols = {}, []
        for c in df.columns:
            if c in vistos:
                vistos[c] += 1
                novas_cols.append(f"{c}#{vistos[c]}")
            else:
                vistos[c] = 0
                novas_cols.append(c)
        df.columns = novas_cols

        # Mantém apenas linhas de dados (Doc.compra numérico)
        df = df[df["Doc.compra"].astype(str).str.strip().str.fullmatch(r"\d+", na=False)].copy()

        df["Doc.compra"] = df["Doc.compra"].str.strip()
        df["Material"] = df["Material"].astype(str).str.strip()
        df["Fornecedor/CenFornec"] = df["Fornecedor/CenFornec"].astype(str).str.strip()
        df["Texto breve"] = df["Texto breve"].astype(str).str.strip()
        df["Data doc."] = pd.to_datetime(df["Data doc."], format="%d.%m.%Y", errors="coerce")

        # Saldo "a fornecer" (1ª coluna = quantidade, 2ª = valor)
        df["a_fornecer"] = df["a fornecer"].apply(_num_br).fillna(0)
        df["Valor_a_fornecer"] = df.get("a fornecer#1", pd.Series(0, index=df.index)).apply(_num_br).fillna(0)

        return df
    except Exception as e:
        print(f"Erro ao carregar ME2N - PEDIDOS.txt: {e}")
        return pd.DataFrame()


# --- 10.2 ZMM94 - DIVERGÊNCIAS DE MATERIAIS EM TRÂNSITO (TXT do SAP) ---
def load_zmm94():
    try:
        import re
        caminho = _caminho_arquivo_sap("ZMM94.txt")
        registros = []
        with open(caminho, encoding="latin1") as f:
            for linha in f:
                # Linhas de dados começam com '|' seguido de dígito (nº do pedido)
                if re.match(r"^\|\s*\d", linha):
                    partes = linha.rstrip("\n").split("|")
                    if len(partes) >= 3:
                        registros.append((partes[1].strip(), partes[2].strip()))

        df = pd.DataFrame(registros, columns=["Pedido", "Material"])
        return df.drop_duplicates().reset_index(drop=True)
    except Exception as e:
        print(f"Erro ao carregar ZMM94.txt: {e}")
        return pd.DataFrame()

