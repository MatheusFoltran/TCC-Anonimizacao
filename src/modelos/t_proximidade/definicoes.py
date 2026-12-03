# Um bloco QI puro satisfaz a t-proximidade quando D[P_local,Q] <= t. Como os
# valores não têm ordem, usamos a "equal distance" D[P,Q] = (1/2)*sum|p_i-q_i|.
# Como as duas distribuições somam 1, isso é igual a D = sum max(0,
# p_local-p_global) considerando só os valores presentes no bloco, então não é
# preciso enumerar as categorias ausentes.
import sys
from pathlib import Path
import numpy as np
import pandas as pd

base_dir = Path(__file__).resolve().parent
project_dir = base_dir.parent.parent.parent
if str(project_dir) not in sys.path:
    sys.path.append(str(project_dir))

from src.utils.comum import (
    SENSIVEL_COLUNAS, normalizar_qi_sensivel as normalizar, montar_chave_qi,
    validar_colunas,
)

# Reexportado para avaliacao.py. Não é usado neste arquivo.
__all__ = ["SENSIVEL_COLUNAS"]

T_VALUES = [0.1, 0.15, 0.2, 0.3]
RESULTADOS_DIR = base_dir / "resultados"

BLOCOS_PATH = RESULTADOS_DIR / "blocos_t_proximidade.csv"
RESUMO_PATH = RESULTADOS_DIR / "resumo_t_proximidade.json"
REGISTROS_COMPARATIVO_PATH = RESULTADOS_DIR / "registros_t_proximidade_comparativo.csv"
RESUMO_COMPARATIVO_PATH = RESULTADOS_DIR / "resumo_t_proximidade_comparativo.json"
ANALISE_COMPARATIVA_K_PATH = RESULTADOS_DIR / "analise_comparativa_k.csv"
RESUMO_ANALISE_COMPARATIVA_K_PATH = RESULTADOS_DIR / "resumo_analise_comparativa_k.json"


def calcular_estatisticas_bloco(df: pd.DataFrame, sensivel_alvo: str) -> pd.DataFrame:
    # Uma linha por bloco com tamanho, distintos e EMD. Registros com
    # sensivel_alvo nulo ficam de fora.
    validar_colunas(df, sensivel_alvo)
    df = normalizar(df.copy())
    df = df[df[sensivel_alvo].notna()].copy()
    df["chave_qi"] = montar_chave_qi(df)

    # Q é a distribuição global do atributo sensível na base inteira.
    p_global = df[sensivel_alvo].value_counts(normalize=True)

    # P é a distribuição local (contagem / tamanho do bloco). O index de
    # "contagens" é (chave_qi, valor).
    contagens = df.groupby(["chave_qi", sensivel_alvo]).size()
    tamanho_bloco = contagens.groupby(level="chave_qi").transform("sum")
    p_local = contagens / tamanho_bloco

    # A soma do excesso em cada bloco é a EMD do bloco (ver a explicação no
    # início do arquivo).
    p_global_alinhado = p_local.index.get_level_values(sensivel_alvo).map(p_global)
    excesso = np.clip(p_local.to_numpy() - p_global_alinhado.to_numpy(), a_min=0, a_max=None)
    emd_por_linha = pd.Series(excesso, index=p_local.index)

    stats = pd.DataFrame({
        "tamanho_bloco": contagens.groupby(level="chave_qi").sum(),
        "distintos": contagens.groupby(level="chave_qi").size(),
        "emd": emd_por_linha.groupby(level="chave_qi").sum(),  # a soma do excesso é a EMD do bloco
    })
    return stats


def estatisticas_por_registro(df: pd.DataFrame, sensivel_alvo: str) -> pd.Series:
    # EMD do bloco para cada registro. Usa mask_valido para que o registro não
    # herde a estatística do bloco quando o próprio sensivel_alvo é nulo.
    df_norm = normalizar(df.copy())
    chave = montar_chave_qi(df_norm)
    mask_valido = df_norm[sensivel_alvo].notna()

    stats = calcular_estatisticas_bloco(df, sensivel_alvo)
    # Repete a EMD do bloco em todas as linhas que pertencem a ele (NaN quando
    # o valor é nulo).
    return chave.map(stats["emd"]).where(mask_valido)
