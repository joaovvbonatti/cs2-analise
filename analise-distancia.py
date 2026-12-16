
from pathlib import Path

import psycopg
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt


# Conexão com o banco
conn = psycopg.connect(
    host="localhost",
    port=5432,
    dbname="postgres",
    user="postgres",
    password="SUA_SENHA"
)

# Quantidade mínima de eliminações por arma
MIN_KILLS = 100

query = """
SELECT
    a.nome_arma AS arma,
    SQRT(
        POWER(k.posicao_killer[1] - k.posicao_victim[1], 2) +
        POWER(k.posicao_killer[2] - k.posicao_victim[2], 2) +
        POWER(k.posicao_killer[3] - k.posicao_victim[3], 2)
    ) AS distancia
FROM kill k
JOIN arma a ON a.id_arma = k.id_arma_killer
WHERE
    k.posicao_killer IS NOT NULL
    AND k.posicao_victim IS NOT NULL
    AND k.posicao_killer[1] IS NOT NULL
    AND k.posicao_killer[2] IS NOT NULL
    AND k.posicao_killer[3] IS NOT NULL
    AND k.posicao_victim[1] IS NOT NULL
    AND k.posicao_victim[2] IS NOT NULL
    AND k.posicao_victim[3] IS NOT NULL;
"""

# Recuperação dos dados
cursor = conn.cursor()
cursor.execute(query)

df = pd.DataFrame(
    cursor.fetchall(),
    columns=["arma", "distancia"]
)

cursor.close()
conn.close()

# Filtragem de armas com poucas eliminações
contagem = df["arma"].value_counts()
armas_validas = contagem[contagem >= MIN_KILLS].index

df = df[df["arma"].isin(armas_validas)].copy()

# Ordenação pela mediana das distâncias
ordem = (
    df.groupby("arma")["distancia"]
    .median()
    .sort_values()
    .index
)

# Configuração do gráfico
sns.set_theme(style="whitegrid")

plt.figure(figsize=(12, 10))

sns.violinplot(
    data=df,
    y="arma",
    x="distancia",
    order=ordem,
    hue="arma",
    palette="husl",
    orient="h",
    inner="quartile",
    cut=0,
    linewidth=1,
    legend=False
)

plt.title(
    "Distribuição das distâncias de eliminação por arma (Violin Plot)",
    fontsize=15,
    pad=15
)

plt.xlabel("Distância de eliminação (unidades do mapa)", fontsize=12)
plt.ylabel("Arma", fontsize=12)

plt.xticks(rotation=30, ha="right")

plt.tight_layout()

# Exportação
Path("results").mkdir(exist_ok=True)

plt.savefig(
    "results/violin_distancia_arma.png",
    dpi=300,
    bbox_inches="tight"
)

plt.show()
