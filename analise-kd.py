
import os

import psycopg
import pandas as pd
import numpy as np
import seaborn as sns
import matplotlib.pyplot as plt
from scipy import stats
from scipy.stats import norm


# ==========================================
# 1. Conexão com o PostgreSQL
# ==========================================

conn = psycopg.connect(
    host="localhost",
    port=5432,
    dbname="postgres",
    user="postgres",
    password="0"
)


# ==========================================
# 2. Consulta SQL: K/D por jogador
# ==========================================

query = """
WITH participacoes AS (
    SELECT
        killer_id AS id_player,
        COUNT(*) AS kills,
        0::bigint AS deaths
    FROM "kill"
    WHERE killer_id IS NOT NULL
    GROUP BY killer_id

    UNION ALL

    SELECT
        victim_id AS id_player,
        0::bigint AS kills,
        COUNT(*) AS deaths
    FROM "kill"
    WHERE victim_id IS NOT NULL
    GROUP BY victim_id
),

estatisticas AS (
    SELECT
        id_player,
        SUM(kills) AS kills,
        SUM(deaths) AS deaths
    FROM participacoes
    GROUP BY id_player
)

SELECT
    p.nick,
    e.kills,
    e.deaths,
    e.kills::float / NULLIF(e.deaths, 0) AS kd
FROM estatisticas e
JOIN player p ON p.id_player = e.id_player
WHERE e.deaths >= 30
ORDER BY kd DESC;
"""


df = pd.read_sql_query(query, conn)
conn.close()


# ==========================================
# 3. Estatísticas descritivas
# ==========================================

print("\nESTATÍSTICAS DOS JOGADORES")
print("=" * 40)

print(f"Jogadores analisados: {len(df)}")
print(f"K/D médio:            {df['kd'].mean():.4f}")
print(f"K/D mediano:          {df['kd'].median():.4f}")
print(f"Desvio padrão:        {df['kd'].std():.4f}")
print(f"K/D mínimo:           {df['kd'].min():.4f}")
print(f"K/D máximo:           {df['kd'].max():.4f}")

print("\nMaiores K/Ds:")
print(df.nlargest(10, "kd")[["nick", "kills", "deaths", "kd"]])


# ==========================================
# 4. Preparação dos gráficos
# ==========================================

os.makedirs("results", exist_ok=True)

# Ajuste da distribuição normal
mu, sigma = norm.fit(df["kd"])

print("\nAJUSTE DA DISTRIBUIÇÃO NORMAL")
print("=" * 40)
print(f"Média (μ):       {mu:.4f}")
print(f"Desvio padrão:   {sigma:.4f}")







# ==========================================
# 5. Distribuição de K/D + curva normal
# ==========================================

sns.set_theme(
    style="whitegrid",
    rc={
        "figure.facecolor": "#ffffff",
        "axes.facecolor": "#ffffff",
        "axes.edgecolor": "#d1d5db",
        "axes.labelcolor": "#374151",
        "text.color": "#111827",
        "xtick.color": "#374151",
        "ytick.color": "#374151",
        "grid.color": "#e5e7eb",
        "grid.linestyle": "--",
    }
)

# Ajuste da distribuição normal
mu, sigma = norm.fit(df["kd"])

fig, ax = plt.subplots(figsize=(12, 7))

# Distribuição observada dos K/Ds (sem bins)
sns.kdeplot(
    data=df,
    x="kd",
    color="#60a5fa",
    linewidth=2.5,
    fill=True,
    alpha=0.15,
    label="Distribuição observada",
    ax=ax
)

# Curva normal teórica
x = np.linspace(
    df["kd"].min(),
    df["kd"].max(),
    1000
)

y = norm.pdf(x, mu, sigma)

ax.plot(
    x,
    y,
    color="#ef4444",
    linewidth=2.5,
    label="Distribuição normal ajustada"
)

# Linha da média
ax.axvline(
    mu,
    color="#16a34a",
    linestyle="--",
    linewidth=1.8,
    label=f"Média: {mu:.2f}"
)

# Caixa com estatísticas dos jogadores
texto_stats = (
    f"Jogadores analisados: {len(df)}\n"
    f"K/D médio:            {df['kd'].mean():.4f}\n"
    f"K/D mediano:          {df['kd'].median():.4f}\n"
    f"Desvio padrão:        {df['kd'].std():.4f}\n"
    f"K/D mínimo:           {df['kd'].min():.4f}\n"
    f"K/D máximo:           {df['kd'].max():.4f}"
)

ax.text(
    0.97,
    0.8,
    texto_stats,
    transform=ax.transAxes,
    fontsize=10,
    fontfamily="monospace",
    verticalalignment="top",
    horizontalalignment="right",
    bbox=dict(
        boxstyle="round,pad=0.7",
        facecolor="white",
        edgecolor="#d1d5db",
        alpha=0.95
    )
)

# Títulos e rótulos
ax.set_title(
    "Distribuição de K/D dos jogadores",
    fontsize=17,
    fontweight="bold",
    loc="left",
    pad=18
)

ax.set_xlabel("Kill/Death Ratio (K/D)", fontsize=12)
ax.set_ylabel("Densidade de probabilidade", fontsize=12)

ax.legend(frameon=False, loc="upper right")

# Aparência
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)

ax.grid(axis="y", alpha=0.7)
ax.grid(axis="x", visible=False)

plt.tight_layout()

plt.savefig(
    "results/kd_distribution.png",
    dpi=300,
    bbox_inches="tight",
    facecolor="white"
)

plt.show()
