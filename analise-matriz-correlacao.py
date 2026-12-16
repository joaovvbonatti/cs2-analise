
import psycopg
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
from pathlib import Path


# ==========================================
# CONEXAO COM O BANCO
# ==========================================

conn = psycopg.connect(
    host="localhost",
    port=5432,
    dbname="postgres",
    user="postgres",
    password="SUA_SENHA"
)


# ==========================================
# CONSULTA SQL
# ==========================================

query = """
WITH participacoes AS (
    SELECT killer_id AS id_player, r.id_partida
    FROM kill k
    JOIN round r ON r.id_round = k.id_round
    WHERE killer_id IS NOT NULL

    UNION

    SELECT victim_id AS id_player, r.id_partida
    FROM kill k
    JOIN round r ON r.id_round = k.id_round
    WHERE victim_id IS NOT NULL
),

kills_partida AS (
    SELECT
        k.killer_id AS id_player,
        r.id_partida,
        COUNT(*) AS kills,
        COUNT(*) FILTER (WHERE k.hs) AS headshots,

        AVG(
            SQRT(
                POWER(k.posicao_killer[1] - k.posicao_victim[1], 2) +
                POWER(k.posicao_killer[2] - k.posicao_victim[2], 2) +
                POWER(k.posicao_killer[3] - k.posicao_victim[3], 2)
            )
        ) FILTER (
            WHERE k.posicao_killer IS NOT NULL
              AND k.posicao_victim IS NOT NULL
              AND k.posicao_killer[1] IS NOT NULL
              AND k.posicao_killer[2] IS NOT NULL
              AND k.posicao_killer[3] IS NOT NULL
              AND k.posicao_victim[1] IS NOT NULL
              AND k.posicao_victim[2] IS NOT NULL
              AND k.posicao_victim[3] IS NOT NULL
        ) AS distancia_media,

        COUNT(*) FILTER (
            WHERE k.posicao_killer IS NOT NULL
              AND k.posicao_victim IS NOT NULL
              AND k.posicao_killer[1] IS NOT NULL
              AND k.posicao_killer[2] IS NOT NULL
              AND k.posicao_killer[3] IS NOT NULL
              AND k.posicao_victim[1] IS NOT NULL
              AND k.posicao_victim[2] IS NOT NULL
              AND k.posicao_victim[3] IS NOT NULL
        ) AS kills_com_distancia

    FROM kill k
    JOIN round r ON r.id_round = k.id_round
    WHERE k.killer_id IS NOT NULL
    GROUP BY k.killer_id, r.id_partida
),

deaths_partida AS (
    SELECT
        k.victim_id AS id_player,
        r.id_partida,
        COUNT(*) AS deaths
    FROM kill k
    JOIN round r ON r.id_round = k.id_round
    WHERE k.victim_id IS NOT NULL
    GROUP BY k.victim_id, r.id_partida
),

kills_por_round AS (
    SELECT
        killer_id AS id_player,
        id_round,
        COUNT(*) AS total_kills
    FROM kill
    WHERE killer_id IS NOT NULL
    GROUP BY killer_id, id_round
),

multikills_partida AS (
    SELECT
        kr.id_player,
        r.id_partida,
        COUNT(*) FILTER (
            WHERE kr.total_kills >= 2
        ) AS multikill_rounds
    FROM kills_por_round kr
    JOIN round r ON r.id_round = kr.id_round
    GROUP BY kr.id_player, r.id_partida
),

stats_partida AS (
    SELECT
        pm.id_player,
        pm.id_partida,

        COALESCE(kp.kills, 0) AS kills,
        COALESCE(dp.deaths, 0) AS deaths,
        COALESCE(kp.headshots, 0) AS headshots,

        kp.distancia_media,
        COALESCE(kp.kills_com_distancia, 0) AS kills_com_distancia,

        COALESCE(mp.multikill_rounds, 0) AS multikill_rounds

    FROM participacoes pm

    LEFT JOIN kills_partida kp
        ON kp.id_player = pm.id_player
        AND kp.id_partida = pm.id_partida

    LEFT JOIN deaths_partida dp
        ON dp.id_player = pm.id_player
        AND dp.id_partida = pm.id_partida

    LEFT JOIN multikills_partida mp
        ON mp.id_player = pm.id_player
        AND mp.id_partida = pm.id_partida
),

stats_jogador AS (
    SELECT
        id_player,

        COUNT(*) AS partidas_observadas,

        SUM(kills) AS total_kills,
        SUM(deaths) AS total_deaths,

        SUM(kills)::NUMERIC /
            NULLIF(SUM(deaths), 0) AS kd,

        100.0 * SUM(headshots) /
            NULLIF(SUM(kills), 0) AS hs_percent,

        SUM(kills)::NUMERIC /
            COUNT(*) AS kills_por_partida,

        SUM(deaths)::NUMERIC /
            COUNT(*) AS deaths_por_partida,

        SUM(multikill_rounds)::NUMERIC /
            COUNT(*) AS multikills_por_partida,

        SUM(
            distancia_media * kills_com_distancia
        ) / NULLIF(SUM(kills_com_distancia), 0)
            AS distancia_media_kill

    FROM stats_partida
    GROUP BY id_player
)

SELECT
    p.nick,
    s.partidas_observadas,
    s.total_kills,
    s.kd,
    s.hs_percent,
    s.kills_por_partida,
    s.deaths_por_partida,
    s.multikills_por_partida,
    s.distancia_media_kill

FROM stats_jogador s
JOIN player p ON p.id_player = s.id_player

WHERE s.partidas_observadas >= 5
  AND s.total_kills >= 30

ORDER BY s.kd DESC;
"""


# ==========================================
# EXTRAÇÃO DOS DADOS
# ==========================================

with conn.cursor() as cursor:
    cursor.execute(query)

    dados = cursor.fetchall()
    colunas = [desc[0] for desc in cursor.description]

conn.close()

df = pd.DataFrame(dados, columns=colunas)


# ==========================================
# PREPARAÇÃO DOS DADOS
# ==========================================

variaveis = [
    "kd",
    "hs_percent",
    "kills_por_partida",
    "deaths_por_partida",
    "multikills_por_partida",
    "distancia_media_kill"
]

nomes = {
    "kd": "K/D",
    "hs_percent": "HS (%)",
    "kills_por_partida": "Kills/Partida",
    "deaths_por_partida": "Deaths/Partida",
    "multikills_por_partida": "Multikills/Partida",
    "distancia_media_kill": "Distância Média"
}

df_corr = df[variaveis].copy()

# Remover linhas com valores ausentes
df_corr = df_corr.dropna()

# Matriz de correlação de Pearson
corr = df_corr.corr(method="pearson")

corr = corr.rename(
    index=nomes,
    columns=nomes
)


# ==========================================
# VISUALIZACAO
# ==========================================

sns.set_theme(style="white")

plt.figure(figsize=(11, 9))

sns.heatmap(
    corr,
    annot=True,
    fmt=".2f",
    cmap="vlag",
    center=0,
    vmin=-1,
    vmax=1,
    square=True,
    linewidths=0.5,
    cbar_kws={
        "label": "Coeficiente de Pearson"
    }
)

plt.title(
    "Matriz de Correlação - Estatísticas dos Jogadores",
    fontsize=15,
    pad=20
)

plt.xticks(rotation=35, ha="right")
plt.yticks(rotation=0)

plt.tight_layout()


# ==========================================
# EXPORTACAO
# ==========================================

Path("results").mkdir(exist_ok=True)

plt.savefig(
    "results/matriz_correlacao.png",
    dpi=300,
    bbox_inches="tight"
)

plt.show()


# ==========================================
# INFORMACOES ADICIONAIS
# ==========================================

print("\nESTATISTICAS DA ANALISE")
print("=" * 40)

print(f"Jogadores analisados: {len(df_corr)}")
print(f"Variaveis analisadas: {len(variaveis)}")

print("\nMATRIZ DE CORRELACAO DE PEARSON")
print("=" * 40)

print(corr.round(3).to_string())
