from pathlib import Path
from time import perf_counter

import pandas as pd
import psycopg
from demoparser2 import DemoParser

# ----------------------------------------------------------------------------
# Configuração
# ----------------------------------------------------------------------------
DEMOS_FOLDER = Path("./demos")

DB_DSN = (
    "host=localhost "
    "port=5432 "
    "dbname=postgres "
    "user=postgres "
    "password=0"
)

# Quantos ticks espalhados pela partida são lidos para descobrir o clan
# de cada jogador (não precisa ler todos)
AMOSTRAS_CLAN = 20


# ----------------------------------------------------------------------------
# Funções auxiliares
# ----------------------------------------------------------------------------
def posicao(kill, prefixo):
    """Retorna [x, y, z] ou None se alguma coordenada for nula
    (ex.: kills sem atacante, como queda ou bomba)."""
    coords = [kill.get(f"{prefixo}_X"), kill.get(f"{prefixo}_Y"), kill.get(f"{prefixo}_Z")]
    if any(c is None or pd.isna(c) for c in coords):
        return None
    return [float(c) for c in coords]


def carregar_kills(parser):
    """Lê os eventos de morte e anexa a arma do atacante e da vítima.

    - O merge é feito por NOME, e não por steamid: a coluna attacker_steamid
      vira float64 quando há nulos e perde precisão, então não bate com o
      steamid (uint64) retornado por parse_ticks.
    - A arma da vítima é lida no tick ANTERIOR à morte, porque no tick da
      morte o jogador já foi removido e a arma vem vazia.
    """
    kills = parser.parse_event("player_death", player=["X", "Y", "Z"])
    kills["tick"] = kills["tick"].astype(int)
    kills["tick_prev"] = kills["tick"] - 1

    # Estado dos jogadores no tick da morte e no anterior
    all_ticks = sorted(set(kills["tick"]) | set(kills["tick_prev"]))
    ticks = parser.parse_ticks(["name", "active_weapon_name"], ticks=all_ticks)
    ticks["active_weapon_name"] = ticks["active_weapon_name"].replace("", pd.NA)
    ticks = ticks[["tick", "name", "active_weapon_name"]].drop_duplicates(["tick", "name"])

    def add_weapon(df, tick_col, name_col, out_col):
        """Junta a arma ativa de um jogador em um tick específico."""
        lookup = ticks.rename(columns={
            "tick": tick_col,
            "name": name_col,
            "active_weapon_name": out_col,
        })
        return df.merge(lookup, on=[tick_col, name_col], how="left")

    kills = add_weapon(kills, "tick", "attacker_name", "wk_now")
    kills = add_weapon(kills, "tick_prev", "attacker_name", "wk_prev")
    kills = add_weapon(kills, "tick_prev", "user_name", "wv_prev")
    kills = add_weapon(kills, "tick", "user_name", "wv_now")

    # Atacante: prefere o tick da morte. Vítima: prefere o tick anterior.
    kills["weapon_killer"] = kills["wk_now"].fillna(kills["wk_prev"])
    kills["weapon_victim"] = kills["wv_prev"].fillna(kills["wv_now"])

    # Resumo da qualidade dos dados
    sem_atacante = kills["attacker_name"].isna()
    killer_nulo = (kills["weapon_killer"].isna() & ~sem_atacante).sum()
    print(f"  Kills encontradas: {len(kills)} (sem atacante: {sem_atacante.sum()})")
    print(f"  Arma do atacante nula (com atacante válido): {killer_nulo}")
    print(f"  Arma da vítima nula: {kills['weapon_victim'].isna().sum()}")

    return kills


def carregar_orgs(parser, kills):
    """Descobre o clan (org) mais frequente de cada jogador na demo.

    Isolada em try/except: se o parser falhar ao ler team_clan_name,
    a org fica NULL e o restante da importação continua normalmente.
    """
    try:
        ticks_kills = sorted(kills["tick"].unique())
        passo = max(1, len(ticks_kills) // AMOSTRAS_CLAN)
        df = parser.parse_ticks(["name", "team_clan_name"], ticks=ticks_kills[::passo])

        df = df[["name", "team_clan_name"]].dropna()
        df = df[df["team_clan_name"].astype(str).str.strip() != ""]

        # Para cada jogador, o clan que mais aparece
        orgs = df.groupby("name")["team_clan_name"].agg(lambda s: s.mode().iat[0]).to_dict()
    except Exception as e:
        print(f"  Aviso: não foi possível ler team_clan_name ({type(e).__name__}: {e})")
        orgs = {}

    print(f"  Jogadores com org encontrada: {len(orgs)}")
    return orgs


def carregar_placar(parser):
    """Retorna (placar_ct, placar_tr) lendo o placar no último tick de round."""
    round_ends = parser.parse_event("round_end")
    last_tick = int(round_ends["tick"].max())

    score = parser.parse_ticks(["team_name", "team_rounds_total"], ticks=[last_tick])
    teams = score["team_name"].astype(str).str.upper()

    score_ct = int(score.loc[teams == "CT", "team_rounds_total"].max())
    score_tr = int(score.loc[teams.isin(["T", "TERRORIST"]), "team_rounds_total"].max())
    return score_ct, score_tr


def get_player_id(cur, nick, orgs, cache):
    """Retorna o id do jogador, criando-o se não existir.

    Se a org foi encontrada, grava no jogador novo ou atualiza o existente.
    Uma org vazia nunca apaga um valor que já esteja no banco.
    O cache evita consultar o banco a cada kill (vale só para esta demo).
    """
    if nick is None or pd.isna(nick):
        return None
    if nick in cache:
        return cache[nick]

    org = orgs.get(nick)
    org = org[:50] if org else None  # coluna é VARCHAR(50)

    cur.execute("SELECT id_player FROM player WHERE nick = %s LIMIT 1", (nick,))
    result = cur.fetchone()

    if result:
        id_player = result[0]
        if org:
            cur.execute("UPDATE player SET org = %s WHERE id_player = %s", (org, id_player))
    else:
        cur.execute(
            "INSERT INTO player (nick, org) VALUES (%s, %s) RETURNING id_player",
            (nick, org),
        )
        id_player = cur.fetchone()[0]

    cache[nick] = id_player
    return id_player


def get_arma_id(cur, nome_arma, cache):
    """Retorna o id da arma, criando-a se não existir."""
    if nome_arma is None or pd.isna(nome_arma) or nome_arma == "":
        return None
    if nome_arma in cache:
        return cache[nome_arma]

    cur.execute(
        """
        INSERT INTO arma (nome_arma)
        VALUES (%s)
        ON CONFLICT (nome_arma) DO UPDATE SET nome_arma = EXCLUDED.nome_arma
        RETURNING id_arma
        """,
        (nome_arma,),
    )
    cache[nome_arma] = cur.fetchone()[0]
    return cache[nome_arma]


# ----------------------------------------------------------------------------
# Importação de uma demo
# ----------------------------------------------------------------------------
def importar_demo(conn, file):
    """Lê uma demo e grava partida, rounds, jogadores, armas e kills.

    Tudo roda em uma única transação: se algo falhar, a demo inteira é
    revertida e nada fica gravado pela metade.
    """
    arquivo_demo = file.name[:64]  # coluna é VARCHAR(64)

    # --- Parsing ---
    print("  [1/4] Lendo cabeçalho e eventos de morte...")
    parser = DemoParser(str(file))
    header = parser.parse_header()
    kills = carregar_kills(parser)

    print("  [2/4] Lendo orgs dos jogadores...")
    orgs = carregar_orgs(parser, kills)

    print("  [3/4] Lendo rounds e placar...")
    round_starts = parser.parse_event("round_start")
    round_ticks = sorted(round_starts["tick"].dropna().astype(int).unique())
    score_ct, score_tr = carregar_placar(parser)
    print(f"  Mapa: {header['map_name']} | Rounds: {len(round_ticks)} | "
          f"Placar CT {score_ct} x {score_tr} TR")

    # --- Gravação ---
    print("  [4/4] Gravando no banco...")
    cache_players = {}  # nick -> id_player
    cache_armas = {}    # nome_arma -> id_arma
    gravadas = 0
    ignoradas = 0

    with conn.transaction():
        with conn.cursor() as cur:
            # Partida
            cur.execute(
                """
                INSERT INTO partida (placar_ct, placar_tr, mapa, arquivo_demo)
                VALUES (%s, %s, %s, %s) RETURNING id_partida
                """,
                (score_ct, score_tr, header["map_name"], arquivo_demo),
            )
            id_partida = cur.fetchone()[0]

            # Rounds (guarda o id de cada um pelo tick de início)
            rounds = {}
            for numero, tick_start in enumerate(round_ticks, start=1):
                cur.execute(
                    "INSERT INTO round (id_partida, numero) VALUES (%s, %s) RETURNING id_round",
                    (id_partida, numero),
                )
                rounds[tick_start] = cur.fetchone()[0]

            # Kills
            for _, kill in kills.iterrows():
                tick = int(kill["tick"])

                # Round da kill = último round iniciado antes dela
                round_tick = next((t for t in reversed(round_ticks) if t <= tick), None)
                if round_tick is None:
                    ignoradas += 1  # kill antes do primeiro round (ex.: aquecimento)
                    continue

                id_killer = get_player_id(cur, kill.get("attacker_name"), orgs, cache_players)
                id_victim = get_player_id(cur, kill.get("user_name"), orgs, cache_players)
                id_arma_killer = get_arma_id(cur, kill.get("weapon_killer"), cache_armas)
                id_arma_victim = get_arma_id(cur, kill.get("weapon_victim"), cache_armas)

                cur.execute(
                    """
                    INSERT INTO "kill" (id_round, killer_id, victim_id,
                                        posicao_killer, posicao_victim,
                                        id_arma_killer, id_arma_victim, hs)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        rounds[round_tick],
                        id_killer,
                        id_victim,
                        posicao(kill, "attacker"),
                        posicao(kill, "user"),
                        id_arma_killer,
                        id_arma_victim,
                        bool(kill.get("headshot", False)),
                    ),
                )
                gravadas += 1

    print(f"  Gravado: partida #{id_partida} | {gravadas} kills | "
          f"{len(cache_players)} jogadores | {len(cache_armas)} armas distintas")
    if ignoradas:
        print(f"  Kills ignoradas (antes do primeiro round): {ignoradas}")

    return gravadas


# ----------------------------------------------------------------------------
# Execução principal
# ----------------------------------------------------------------------------
def main():
    demos = sorted(f for f in DEMOS_FOLDER.rglob("*") if f.is_file() and f.suffix == ".dem")
    print(f"{len(demos)} demo(s) encontrada(s) em {DEMOS_FOLDER}\n")

    total_kills = 0
    inicio_total = perf_counter()

    with psycopg.connect(DB_DSN) as conn:
        for i, file in enumerate(demos, start=1):
            print(f"[{i}/{len(demos)}] {file.name}")
            inicio = perf_counter()

            total_kills += importar_demo(conn, file)

            print(f"  Concluída em {perf_counter() - inicio:.1f}s\n")

    print(f"Finalizado: {len(demos)} demo(s), {total_kills} kills "
          f"em {perf_counter() - inicio_total:.1f}s")


if __name__ == "__main__":
    main()