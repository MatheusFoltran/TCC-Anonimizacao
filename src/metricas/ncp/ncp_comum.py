# NCP (Xu et al., KDD'06). Cada registro é penalizado pela largura do valor
# generalizado em relação ao domínio do atributo, somando os 5 QI com peso 1.
# DT_NASC é tratado como numérico, em dias. CO_MUN_RES e CO_MUN_NOT são
# categóricos com hierarquia regional/UF, e o tamanho de cada nó é medido pelos
# códigos que aparecem na base, então não precisa de fonte externa para os
# outros estados. CS_SEXO e CS_RACA nunca são generalizados e ficam no piso
# 1/|A|, que é constante e não varia com k.
# Usado por ncp_k.py, ncp_l.py e ncp_t.py.
import calendar
from pathlib import Path
import sys

import pandas as pd

base_dir = Path(__file__).resolve().parent
project_dir = base_dir.parent.parent.parent
if str(project_dir) not in sys.path:
    sys.path.append(str(project_dir))

from src.utils.comum import QI_COLUNAS, normalizar_colunas
from src.tecnicas.generalizacao_supressao import mapear_municipio_regional
from src.tecnicas.regionais_pr import IBGE_TO_REGIONAL_PR

NCP_MAXIMO = float(len(QI_COLUNAS))  # supressão simulada custa 1.0 por atributo (pesos=1)


def montar_dominios() -> tuple[dict, dict]:
    # |A| de cada atributo e tamanho de cada nó da hierarquia de município
    # (regional/UF), calculados a partir dos valores da base bruta. Não depende
    # de candidatos.csv nem de dados externos.
    input_path = project_dir / "base_filtrada" / "dados_filtro_base.csv"
    df = pd.read_csv(input_path, sep=";", dtype=str, low_memory=False, usecols=QI_COLUNAS)
    df.columns = [c.strip().replace('"', "") for c in df.columns]
    df = normalizar_colunas(df, QI_COLUNAS)

    datas = pd.to_datetime(df["DT_NASC"], errors="coerce")
    dominio_dias = int((datas.max() - datas.min()).days)

    tamanho_no = {}
    for col in ("CO_MUN_RES", "CO_MUN_NOT"):
        codigos = df[col].dropna().unique()
        generalizados = pd.Series(codigos).apply(mapear_municipio_regional, args=(IBGE_TO_REGIONAL_PR,))
        generalizados = normalizar_colunas(pd.DataFrame({"v": generalizados}), ["v"])["v"]
        tamanho_no[col] = generalizados.value_counts().to_dict()

    dominio = {
        "dias": dominio_dias,
        "co_mun_res": int(df["CO_MUN_RES"].dropna().nunique()),
        "co_mun_not": int(df["CO_MUN_NOT"].dropna().nunique()),
        "cs_sexo": int(df["CS_SEXO"].dropna().nunique()),
        "cs_raca": int(df["CS_RACA"].dropna().nunique()),
    }
    return dominio, tamanho_no


def _dias_no_ano(ano: float) -> int:
    if pd.isna(ano):
        return 365
    if calendar.isleap(int(ano)):
        return 366
    return 365


def ncp_por_registro(df: pd.DataFrame, dominio: dict, tamanho_no: dict) -> pd.Series:
    # NCP "depois". DT_NASC já está generalizado para ano e CO_MUN_* para
    # regional/UF, nas mesmas colunas de candidatos.csv. DT_NASC nulo é raro
    # (uns 18 registros na base) e recebe a penalidade máxima nesse atributo,
    # já que a largura é desconhecida, em vez de gerar erro.
    ano = pd.to_numeric(df["DT_NASC"], errors="coerce")
    dias_ano = ano.apply(_dias_no_ano)
    ncp_dt_nasc = (dias_ano / dominio["dias"]).where(ano.notna(), 1.0)

    ncp_mun_res = df["CO_MUN_RES"].map(tamanho_no["CO_MUN_RES"]) / dominio["co_mun_res"]
    ncp_mun_not = df["CO_MUN_NOT"].map(tamanho_no["CO_MUN_NOT"]) / dominio["co_mun_not"]

    piso = 1 / dominio["cs_sexo"] + 1 / dominio["cs_raca"]
    return ncp_dt_nasc + ncp_mun_res + ncp_mun_not + piso


def ncp_fixo_antes(dominio: dict) -> float:
    # Sem generalização, DT_NASC é exato (largura de 0 dias) e os municípios
    # são folhas (size=1), então só sobra o piso 1/|A|.
    return (
        1 / dominio["co_mun_res"] + 1 / dominio["co_mun_not"]
        + 1 / dominio["cs_sexo"] + 1 / dominio["cs_raca"]
    )


def calcular_ncp(ncp_fixo_por_registro: pd.Series, mask_conforme: pd.Series) -> dict:
    total = int(len(ncp_fixo_por_registro))
    penalidade = ncp_fixo_por_registro.where(mask_conforme, NCP_MAXIMO)
    ncp = float(penalidade.sum())
    ncp_maximo_teorico = total * NCP_MAXIMO
    return {
        "ncp": round(ncp, 4),
        "ncp_maximo_teorico": ncp_maximo_teorico,
        "ncp_normalizado": round(ncp / ncp_maximo_teorico, 6),
    }
