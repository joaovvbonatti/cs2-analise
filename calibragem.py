import itertools
import numpy as np
import open3d as o3d
import psycopg

# ---------- Banco ----------
conn = psycopg.connect(
    host="localhost", dbname="postgres", user="postgres", password="0"
)
MAPA = "de_mirage"   # nome exato salvo na coluna partida.mapa

sql = """
    SELECT k.posicao_killer[1], k.posicao_killer[2], k.posicao_killer[3]
    FROM kill k
    JOIN round r   ON r.id_round = k.id_round
    JOIN partida p ON p.id_partida = r.id_partida
    WHERE p.mapa = %s AND k.posicao_killer IS NOT NULL
"""
with conn, conn.cursor() as cur:
    cur.execute(sql, [MAPA])
    killer_raw = np.array(cur.fetchall(), dtype=np.float64)
conn.close()
print(f"{len(killer_raw):,} pontos carregados")

# ---------- Malha ----------
mesh = o3d.io.read_triangle_mesh("./mirage/world.gltf", enable_post_processing=True)

scene = o3d.t.geometry.RaycastingScene()
scene.add_triangles(o3d.t.geometry.TriangleMesh.from_legacy(mesh))

# ---------- Teste de todas as combinações ----------
rng = np.random.default_rng(0)
amostra = killer_raw[rng.choice(len(killer_raw), min(2000, len(killer_raw)), replace=False)]

def score(p):
    d = scene.compute_distance(o3d.core.Tensor(p.astype(np.float32))).numpy()
    return np.median(d)

resultados = []
for perm in itertools.permutations(range(3)):
    for signs in itertools.product([1, -1], repeat=3):
        for scale in (0.0254, 1.0):
            p = amostra[:, perm] * np.array(signs) * scale
            resultados.append((score(p), perm, signs, scale))

resultados.sort(key=lambda r: r[0])
for s, perm, signs, scale in resultados[:5]:
    print(f"mediana={s:.3f} m  perm={perm}  signs={signs}  scale={scale}")