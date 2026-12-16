import numpy as np
import open3d as o3d
import psycopg
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

# ---------- 1. Banco ----------
MAPA = "de_mirage"
ID_PARTIDA = None

sql = """
    SELECT k.posicao_killer[1], k.posicao_killer[2], k.posicao_killer[3],
           k.posicao_victim[1], k.posicao_victim[2], k.posicao_victim[3]
    FROM kill k
    JOIN round r   ON r.id_round = k.id_round
    JOIN partida p ON p.id_partida = r.id_partida
    WHERE p.mapa = %s
      AND k.posicao_killer IS NOT NULL
      AND k.posicao_victim IS NOT NULL
"""
params = [MAPA]
if ID_PARTIDA is not None:
    sql += " AND p.id_partida = %s"
    params.append(ID_PARTIDA)

with psycopg.connect(host="localhost", dbname="postgres",
                     user="postgres", password="0") as conn:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()

data = np.array(rows, dtype=np.float64)
killer_raw, victim_raw = data[:, 0:3], data[:, 3:6]
print(f"{len(killer_raw):,} kills carregadas")

# ---------- 2. Transformação calibrada ----------
PERM = (1, 2, 0)
SCALE = 0.0254
ELEVA = 0.40                    # altura extra dos pontos (m)
ALTURA_CABECA = 64 * SCALE      # ~1,63 m

def game_to_mesh(p):
    return p[:, PERM] * SCALE

pes_k = game_to_mesh(killer_raw)
pes_v = game_to_mesh(victim_raw)

killer = pes_k + [0, ELEVA, 0]
victim = pes_v + [0, ELEVA, 0]
cabeca_k = pes_k + [0, ALTURA_CABECA, 0]
cabeca_v = pes_v + [0, ALTURA_CABECA, 0]

# ---------- 3. Mapa: recorte + tons escuros por altura ----------
mesh = o3d.io.read_triangle_mesh("./mirage/world.gltf", enable_post_processing=True)

todos = np.vstack([killer, victim, cabeca_k, cabeca_v])
margem = 8.0
mesh = mesh.crop(o3d.geometry.AxisAlignedBoundingBox(
    todos.min(axis=0) - margem, todos.max(axis=0) + margem))

v = np.asarray(mesh.vertices)
h = (v[:, 1] - v[:, 1].min()) / (np.ptp(v[:, 1]) + 1e-9)
mesh.vertex_colors = o3d.utility.Vector3dVector(plt.cm.bone(0.10 + 0.40 * h)[:, :3])
mesh.compute_vertex_normals()

# ---------- 4. Pontos ----------
pcd_k = o3d.geometry.PointCloud()
pcd_k.points = o3d.utility.Vector3dVector(killer)
pcd_k.paint_uniform_color([0.0, 1.0, 0.0])   # killers: verde puro

pcd_v = o3d.geometry.PointCloud()
pcd_v.points = o3d.utility.Vector3dVector(victim)
pcd_v.paint_uniform_color([1.0, 0.0, 0.0])   # vítimas: vermelho puro

# ---------- 5. Mapa de calor das mortes ----------
CEL_CALOR = 2.0
TOP_N = 10

cel = np.floor(victim[:, [0, 2]] / CEL_CALOR).astype(int)
uniq_c, inv_c, cnt_c = np.unique(cel, axis=0, return_inverse=True, return_counts=True)
inv_c = inv_c.ravel()

dens = np.log1p(cnt_c[inv_c])
dens = (dens - dens.min()) / (dens.max() - dens.min() + 1e-9)
dens = dens ** 1.8

pcd_calor = o3d.geometry.PointCloud()
pcd_calor.points = o3d.utility.Vector3dVector(victim)
pcd_calor.colors = o3d.utility.Vector3dVector(plt.cm.YlOrRd(0.10 + 0.90 * dens)[:, :3])

soma_y = np.zeros(len(uniq_c))
np.add.at(soma_y, inv_c, victim[:, 1])
centros = np.column_stack([(uniq_c[:, 0] + 0.5) * CEL_CALOR,
                           soma_y / cnt_c,
                           (uniq_c[:, 1] + 0.5) * CEL_CALOR])
top_cel = np.argsort(cnt_c)[-TOP_N:][::-1]

# ---------- 5b. Locais de onde mais se mata ----------
cel_k = np.floor(killer[:, [0, 2]] / CEL_CALOR).astype(int)
uniq_k, inv_k, cnt_k = np.unique(cel_k, axis=0, return_inverse=True, return_counts=True)
inv_k = inv_k.ravel()

soma_yk = np.zeros(len(uniq_k))
np.add.at(soma_yk, inv_k, killer[:, 1])
centros_k = np.column_stack([(uniq_k[:, 0] + 0.5) * CEL_CALOR,
                             soma_yk / cnt_k,
                             (uniq_k[:, 1] + 0.5) * CEL_CALOR])
top_cel_k = np.argsort(cnt_k)[-TOP_N:][::-1]

# ---------- 6. Fluxos agregados (cabeça do killer -> cabeça da vítima) ----------
CELULA, TOP = 5.0, 150

ck = np.floor(pes_k[:, [0, 2]] / CELULA).astype(int)
cv = np.floor(pes_v[:, [0, 2]] / CELULA).astype(int)
uniq, inv, cnt = np.unique(np.hstack([ck, cv]), axis=0,
                           return_inverse=True, return_counts=True)
inv = inv.ravel()

soma_k = np.zeros((len(uniq), 3)); soma_v = np.zeros((len(uniq), 3))
np.add.at(soma_k, inv, cabeca_k)
np.add.at(soma_v, inv, cabeca_v)
med_k, med_v = soma_k / cnt[:, None], soma_v / cnt[:, None]

top = np.argsort(cnt)[-TOP:]
m = len(top)
linhas = o3d.geometry.LineSet()
linhas.points = o3d.utility.Vector3dVector(np.vstack([med_k[top], med_v[top]]))
linhas.lines = o3d.utility.Vector2iVector([[i, i + m] for i in range(m)])

cmap_fluxo = LinearSegmentedColormap.from_list(
    "fluxo", ["#6a00f4", "#d4009b", "#ff3b00", "#ffb000", "#ffffff"])
GAMMA = 2.0

c = np.log1p(cnt[top])
t = (c - c.min()) / (c.max() - c.min() + 1e-9)
t = t ** GAMMA
linhas.colors = o3d.utility.Vector3dVector(cmap_fluxo(t)[:, :3])

# ---------- 6b. Caixas nas regiões de destaque ----------
COR_MORTES = [0.0, 0.85, 1.0]    # ciano: onde mais se morre
COR_KILLERS = [0.0, 1.0, 0.2]    # verde: de onde mais se mata
meio = CEL_CALOR / 2
ALTURA_CAIXA = 3.5

def montar_caixas(centros_xyz, indices, cor):
    ls = o3d.geometry.LineSet()
    for idx in indices:
        cx, cy, cz = centros_xyz[idx]
        base = cy - ELEVA   # altura do chão
        box = o3d.geometry.AxisAlignedBoundingBox(
            [cx - meio, base, cz - meio],
            [cx + meio, base + ALTURA_CAIXA, cz + meio])
        ls += o3d.geometry.LineSet.create_from_axis_aligned_bounding_box(box)
    ls.paint_uniform_color(cor)
    return ls

caixas = montar_caixas(centros, top_cel, COR_MORTES)
caixas_k = montar_caixas(centros_k, top_cel_k, COR_KILLERS)

# ---------- 7. Materiais ----------
rendering = o3d.visualization.rendering

mat_mesh = rendering.MaterialRecord()
mat_mesh.shader = "defaultLit"
mat_mesh.base_color = [1, 1, 1, 1]

mat_pts = rendering.MaterialRecord()
mat_pts.shader = "defaultUnlit"
mat_pts.point_size = 5.0

mat_line = rendering.MaterialRecord()
mat_line.shader = "unlitLine"
mat_line.line_width = 3.0

mat_caixa = rendering.MaterialRecord()
mat_caixa.shader = "unlitLine"
mat_caixa.line_width = 3.0

# ---------- 8. Configuração ao abrir a janela ----------
def configurar(vis):
    LP = rendering.Open3DScene.LightingProfile
    vis.scene.set_lighting(LP.NO_SHADOWS, (0.5, -1.0, -0.3))
    view = vis.scene.view
    view.set_shadowing(False)
    view.set_ambient_occlusion(False)
    view.set_post_processing(False)

# ---------- 9. Visualizar ----------
centro = pcd_k.get_center()
o3d.visualization.draw(
    [
        {"name": "mapa", "geometry": mesh, "material": mat_mesh},
        {"name": "killers (verde)", "geometry": pcd_k, "material": mat_pts},
        {"name": "vitimas (vermelho)", "geometry": pcd_v, "material": mat_pts},
        {"name": "fluxos (cor = nº de kills)", "geometry": linhas, "material": mat_line},
        {"name": "regioes mortais (caixa ciano)", "geometry": caixas, "material": mat_caixa},
        {"name": "locais de killers (caixa verde)", "geometry": caixas_k, "material": mat_caixa},
        {"name": "calor de mortes", "geometry": pcd_calor, "material": mat_pts,
         "is_visible": False},
    ],
    title=f"Kills em {MAPA}",
    width=1600, height=900,
    show_ui=True,
    show_skybox=False,
    bg_color=(0.03, 0.03, 0.05, 1.0),
    on_init=configurar,
    lookat=centro,
    eye=centro + [0, 25, 45],
    up=[0, 1, 0],
)