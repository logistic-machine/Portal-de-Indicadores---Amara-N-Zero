"""
Módulo de apoio para o painel de Transportes Realizados.

Responsabilidades:
  1. Normalizar nomes de clientes/empreiteiras (remove acentos, sufixos de
     dia da semana como "(SEX)", códigos numéricos de rota etc.).
  2. Fazer o de-para entre `Desc. Cliente` (VIW_GCS_DOC_SAIDA) e a planilha
     "Empreiteiras - Regiões.xlsx" (coluna `Desc. Cliente` -> `Região`).
  3. Resolver as coordenadas aproximadas de cada cidade de destino para
     plotar os alvos no mapa.
"""

import re
import unicodedata

import pandas as pd

from db import load_regioes

# ---------------------------------------------------------------------------
# Normalização
# ---------------------------------------------------------------------------

def _norm(s, manter_e=False):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    s = s.upper()
    if not manter_e:
        s = s.replace("&", " ")
    s = re.sub(r"\([^)]*\)", " ", s)          # remove "(SEX)", "(QUA/SEX)" etc.
    s = re.sub(r"\d+\s*/\s*\d+", " ", s)      # remove códigos "1000 / 1023"
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# Abreviações frequentes nos nomes de cidades/clientes
_ALIAS = {
    "SR": "SENHOR",
    "STA": "SANTA",
    "ST": "SAO",
    "PE": "PADRE",
    "VAL": "VALENCA",
    "SAJ": "SAO ANTONIO DE JESUS",
    "MACAUBA": "MACAUBAS",
    "CONQUISTA": "VITORIA DA CONQUISTA",
    "VTC": "VITORIA DA CONQUISTA",
    "FEIRA": "FEIRA DE SANTANA",
    "P": "PAULO",   # apenas dentro de "P AFONSO"; tratado por chave composta abaixo
}

_STOP = {"DE", "DA", "DO", "DAS", "DOS", "E", "EM", "C", "A"}


def _tokens(s):
    """Tokens normalizados de um nome, já com aliases aplicados."""
    n = _norm(s)
    toks = []
    for w in n.split():
        if w in _STOP:
            continue
        toks.append(_ALIAS.get(w, w))
    return toks


def _partes(nome):
    """Retorna (marca, conjunto_de_cidade) de um nome de cliente."""
    toks = _tokens(nome)
    if not toks:
        return "", set()
    return toks[0], set(toks[1:])


# ---------------------------------------------------------------------------
# Geolocalização das cidades de destino
# ---------------------------------------------------------------------------

# Chave -> (latitude, longitude). Chaves são texto normalizado (_norm).
CIDADE_COORDS = {
    "SALVADOR": (-12.9777, -38.5016),
    "FEIRA DE SANTANA": (-12.2661, -38.9657),
    "CAMACARI": (-12.7497, -38.2978),
    "ALAGOINHAS": (-12.1156, -38.4161),
    "ESPLANADA": (-11.3470, -39.2810),
    "COITE": (-11.7970, -38.5100),
    "CANDEIAS": (-12.6667, -38.4833),
    "SANTO ANTONIO DE JESUS": (-12.6797, -39.2772),
    "SAO ANTONIO DE JESUS": (-12.6797, -39.2772),
    "LAURO DE FREITAS": (-12.9058, -38.3249),
    "SANTO AMARO": (-12.5428, -38.7075),
    "PAULO AFONSO": (-9.4028, -38.2089),
    "RIBEIRAO POMBAL": (-11.7069, -38.3145),
    "SENHOR DO BONFIM": (-10.2730, -40.8819),
    "JACOBINA": (-11.1847, -39.3236),
    "JUAZEIRO": (-9.3497, -40.5019),
    "SERRINHA": (-11.6539, -39.0608),
    "VITORIA DA CONQUISTA": (-14.8617, -40.8443),
    "JEQUIE": (-13.8563, -41.9431),
    "ITABUNA": (-14.7918, -39.2753),
    "ILHEUS": (-14.7967, -39.0384),
    "IPIAU": (-14.6905, -39.7137),
    "VALENCA": (-13.9105, -39.3908),
    "AMARGOSA": (-12.6607, -39.0436),
    "BRUMADO": (-14.2089, -41.6727),
    "IRECE": (-11.2978, -45.2458),
    "BARRA": (-12.1457, -43.9882),
    "BARREIRAS": (-12.5733, -45.8553),
    "BOM JESUS DA LAPA": (-13.2536, -44.4117),
    "SANTA MARIA DA VITORIA": (-13.3999, -44.2614),
    "SEABRA": (-12.4167, -40.0852),
    "GUANAMBI": (-14.2189, -42.7770),
    "EUNAPOLIS": (-16.3456, -39.6037),
    "REMANSO": (-9.6258, -42.0601),
    "TEIXEIRA DE FREITAS": (-17.5436, -39.4108),
    "MACAUBAS": (-11.6413, -42.0455),
    "ITABERABA": (-12.8025, -39.9486),
    "IBOTIRAMA": (-14.8353, -43.5474),
    "NILO PECANHA": (-15.5264, -39.7028),
    "LIVRAMENTO DE NOSSA SENHORA": (-13.5639, -41.4978),
    "BRASILIA": (-15.7939, -47.8828),
    "NATAL": (-5.7945, -35.2110),
    "RECIFE": (-8.0476, -34.8770),
    "SUMARE": (-22.8088, -47.2695),
    # Chaves compostas / abreviações vistas na planilha
    "FEIRA": (-12.2661, -38.9657),
    "FEIRA NOR": (-12.2661, -38.9657),
    "FEIRA SUL": (-12.2661, -38.9657),
    "SAJ": (-12.6797, -39.2772),
    "SANTO ANTONIO JESUS": (-12.6797, -39.2772),
    "SR BONFIM": (-10.2730, -40.8819),
    "BONFIM": (-10.2730, -40.8819),
    "R POMBAL": (-11.7069, -38.3145),
    "P AFONSO": (-9.4028, -38.2089),
    "PAF": (-9.4028, -38.2089),
    "CONQUISTA": (-14.8617, -40.8443),
    "VTC": (-14.8617, -40.8443),
    "VAL": (-13.9105, -39.3908),
    "TX FREITAS": (-17.5436, -39.4108),
    "TEIXEIRA FREITAS": (-17.5436, -39.4108),
    "L FREITAS": (-12.9058, -38.3249),
    "MACAUBA": (-11.6413, -42.0455),
    "ELEKTRO SUMARE": (-22.8088, -47.2695),
    "COSERN": (-5.7945, -35.2110),
    "PERNANBUCO": (-8.0476, -34.8770),
    "CELPE": (-8.0476, -34.8770),
    "CIA DE ELETRICIDADE DE BRASILIA": (-15.7939, -47.8828),
    "NILO PECANHA": (-15.5264, -39.7028),
    "LIVRAMENTO N SR": (-13.5639, -41.4978),
    "SANTA M DA VITORIA": (-13.3999, -44.2614),
    "Q ALAGOINHAS": (-12.1156, -38.4161),
    "Q BONFIM": (-10.2730, -40.8819),
    "Q JUAZEIRO": (-9.3497, -40.5019),
    "Q P AFONSO": (-9.4028, -38.2089),
    "Q R POMBAL": (-11.7069, -38.3145),
}

# Sobrenomes/razões sociais genéricas -> cidade da matriz (fallback manual)
_NOME_COMPLETO_COORDS = {
    "COMPANHIA DE ELETR DO ESTADO DA BAHIA COELBA": "SALVADOR",
}

# Ordem importa: chaves com mais tokens primeiro para casar "FEIRA DE SANTANA"
# antes de "FEIRA", etc.
_CHAVES_ORDENADAS = sorted(CIDADE_COORDS.keys(), key=lambda k: -len(k.split()))


def _resolver_cidade(nome_cliente):
    """Resolve a cidade (chave de CIDADE_COORDS) a partir do nome do cliente."""
    n = _norm(nome_cliente, manter_e=True).replace("&", " ")
    n = re.sub(r"\s+", " ", n).strip()

    # 1) Nome completo conhecido (razões sociais genéricas)
    chave_full = _NOME_COMPLETO_COORDS.get(n)
    if chave_full:
        return chave_full

    toks = set(w for w in n.split() if w not in {"DE", "DA", "DO", "DAS", "DOS", "E"})

    # 2) Nome sem a marca (primeiro token) exato em CIDADE_COORDS
    partes = n.split(" ", 1)
    if len(partes) == 2 and partes[1] in CIDADE_COORDS:
        return partes[1]

    # 3) Subconjunto de tokens: maior chave que caiba dentro do nome
    melhor, melhor_n = None, -1
    for chave in _CHAVES_ORDENADAS:
        ct = set(chave.split())
        if ct and ct <= toks and len(ct) > melhor_n:
            melhor, melhor_n = chave, len(ct)
    return melhor


def _coords_da_chave(chave):
    return CIDADE_COORDS.get(chave, (None, None))


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------

def carregar_mapa_regioes():
    """Lê 'Empreiteiras - Regiões.xlsx' e devolve uma linha por cliente com
    Região, Cidade e coordenadas (lat/lon) quando resolvidas."""
    df = load_regioes()
    if df.empty:
        return pd.DataFrame(columns=["Cliente", "Região", "Cidade", "lat", "lon"])

    col_cliente = "Desc. Cliente" if "Desc. Cliente" in df.columns else df.columns[0]
    col_regiao = "Região" if "Região" in df.columns else df.columns[1]

    linhas = []
    for _, row in df.iterrows():
        cliente = str(row[col_cliente])
        regiao = str(row[col_regiao])
        chave = _resolver_cidade(cliente)
        lat, lon = _coords_da_chave(chave) if chave else (None, None)
        linhas.append({
            "Cliente": cliente.strip(),
            "Região": regiao.strip(),
            "Cidade": chave,
            "lat": lat,
            "lon": lon,
        })
    return pd.DataFrame(linhas)


def _assinaturas_mapa(mapa_df):
    """Pré-computa (marca, cidade_tokens) de cada cliente do Excel."""
    sigs = []
    for idx, row in mapa_df.iterrows():
        marca, cid = _partes(row["Cliente"])
        sigs.append((idx, marca, cid))
    return sigs


def _melhor_match(nome_cliente, sigs, limiar=0.6):
    marca_db, cid_db = _partes(nome_cliente)
    if not marca_db:
        return None, 0.0
    melhor_idx, melhor_score = None, 0.0
    for idx, marca_xl, cid_xl in sigs:
        if marca_xl != marca_db:
            continue
        if not cid_db or not cid_xl:
            sc = 0.5
        else:
            inter = len(cid_db & cid_xl)
            union = len(cid_db | cid_xl)
            sobrepoe = inter / union if union else 0.0
            contem = 1.0 if (cid_db <= cid_xl or cid_xl <= cid_db) else sobrepoe
            sc = 0.5 + 0.5 * max(contem, sobrepoe)
        if sc > melhor_score:
            melhor_score, melhor_idx = sc, idx
    return (melhor_idx if melhor_score >= limiar else None), melhor_score


def associar_regiao(nome_cliente, mapa_df, limiar=0.6):
    """Associa um `Desc. Cliente` do banco a uma linha do mapa de regiões.

    Retorna (Cliente_excel, Região) ou (None, None) quando não há match.
    """
    if mapa_df is None or mapa_df.empty or not nome_cliente:
        return None, None
    sigs = _assinaturas_mapa(mapa_df)
    idx, _ = _melhor_match(nome_cliente, sigs, limiar)
    if idx is None:
        return None, None
    row = mapa_df.loc[idx]
    return row["Cliente"], row["Região"]


def enriquecer_clientes(df_saidas, mapa_df):
    """Dado um DataFrame de saídas, agrega por `Desc. Cliente` e associa
    Região/Cidade/coordenadas. Retorna DataFrame analítico."""
    if df_saidas.empty or "Desc. Cliente" not in df_saidas.columns:
        return pd.DataFrame()

    col_doc = "Documento" if "Documento" in df_saidas.columns else None
    col_qtd = "Quantidade" if "Quantidade" in df_saidas.columns else None
    col_val = "Valor" if "Valor" in df_saidas.columns else None
    col_data = "Data Emissão" if "Data Emissão" in df_saidas.columns else None

    agg = df_saidas.groupby("Desc. Cliente", dropna=False).agg(
        Documentos=(col_doc, "nunique") if col_doc else ("Desc. Cliente", "size"),
        **({"Quantidade": (col_qtd, "sum")} if col_qtd else {}),
        **({"Valor": (col_val, "sum")} if col_val else {}),
        **({"Ultima_Emissao": (col_data, "max")} if col_data else {}),
    ).reset_index()

    sigs = _assinaturas_mapa(mapa_df) if not mapa_df.empty else []

    clientes, regioes, cidades, lats, lons = [], [], [], [], []
    for nome in agg["Desc. Cliente"]:
        idx, _ = _melhor_match(str(nome), sigs)
        if idx is not None:
            info = mapa_df.loc[idx]
            cli_xl, reg = info["Cliente"], info["Região"]
            cidade, lat, lon = info["Cidade"], info["lat"], info["lon"]
        else:
            cli_xl, reg = None, None
            cidade, lat, lon = None, None, None
        clientes.append(nome)
        regioes.append(reg if reg else "Sem região")
        cidades.append(cidade)
        lats.append(lat)
        lons.append(lon)

    agg["Cliente_Mapeado"] = clientes
    agg["Região"] = regioes
    agg["Cidade"] = cidades
    agg["lat"] = lats
    agg["lon"] = lons
    return agg.sort_values("Documentos", ascending=False).reset_index(drop=True)
