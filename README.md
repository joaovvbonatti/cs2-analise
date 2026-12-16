# Análise de partidas de CS2

Feito em conjunto com [@AmonKooss](https://github.com/AmonKooss) e [@cris1358](https://github.com/cris1358)

Projeto para importar demos do Counter-Strike 2 para um banco PostgreSQL e analisar eliminações, jogadores, armas e posições no mapa. Os scripts de análise consultam o banco e geram gráficos ou uma visualização 3D.

## Resultados

### Visualização 3D das eliminações

![Visualização 3D das eliminações no mapa Mirage](results/3d.png)

### Distribuição de K/D

![Distribuição de K/D dos jogadores](results/kd_distribution.png)

### Matriz de correlação

![Matriz de correlação das estatísticas dos jogadores](results/matriz_correlacao.png)

### Distância de eliminações por arma

![Distribuição das distâncias de eliminação por arma](results/violin_distancia_arma.png)

## O que há no repositório

- `coleta.py`: percorre arquivos `.dem` em `demos/`, extrai partidas, rounds, jogadores, armas e eventos de morte e grava os dados no PostgreSQL. Cada demo é importada em uma transação.
- `analise-kd.py`: calcula estatísticas de K/D por jogador e salva `results/kd_distribution.png`.
- `analise-matriz-correlacao.py`: calcula métricas por jogador e salva `results/matriz_correlacao.png`.
- `analise-distancia.py`: compara as distâncias entre atacante e vítima por arma e salva `results/violin_distancia_arma.png`.
- `analise-3d.py`: abre uma visualização interativa das eliminações sobre a malha 3D do mapa Mirage.
- `calibragem.py`: ajuda a comparar transformações das coordenadas das demos com a malha do mapa.
- `mirage/`: malha do mapa e texturas usadas nas visualizações 3D.
- `results/`: gráficos já exportados pelas análises.

## Requisitos

- **Python 3.14** (versão necessária para este projeto).
- PostgreSQL em execução e acessível localmente.
- Arquivos de demo `.dem` para importar.
- Para as análises 3D, suporte gráfico compatível com Open3D.

> **Aviso:** a malha do mapa não é gerada pelo projeto. Para usar as visualizações 3D, extraia a malha correspondente dos arquivos do jogo com o [Source 2 Viewer](https://valveresourceformat.github.io/), e disponibilize-a no formato esperado pelo script (`mirage/world.gltf`). Os arquivos de mapa podem não estar incluídos neste repositório.

Instale as dependências em um ambiente virtual:

```bash
python3.14 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
```

> **Aviso:** use Python 3.14 para criar o ambiente virtual e executar os scripts.

## Banco de dados

Antes de executar os scripts, crie o banco e as tabelas esperadas. O repositório não inclui um script de criação do esquema. A importação espera as tabelas `partida`, `round`, `player`, `arma` e `kill`, com colunas compatíveis com os `INSERT`s de `coleta.py` e as consultas de análise. Em particular, `kill` deve armazenar posições tridimensionais, armas do atacante e da vítima, IDs de jogador e a indicação de headshot.

Configure a conexão PostgreSQL nos scripts antes de rodá-los. Atualmente, os parâmetros estão definidos diretamente no código e variam entre os arquivos (`coleta.py` e alguns scripts usam `localhost`, banco `postgres` e usuário `postgres`; outros ainda contêm `SUA_SENHA`). Substitua pelos dados do seu ambiente. Evite manter senhas reais versionadas no repositório.

## Importar demos

> **Aviso:** arquivos de demo (`.dem`) não são disponibilizados neste repositório. Obtenha suas próprias demos e coloque-as na pasta `demos/` antes de executar a importação.

Coloque as demos em `demos/` (subpastas também são percorridas) e execute na raiz do projeto:

```bash
python coleta.py
```

O script registra a partida, rounds e eliminações encontradas. Eliminações sem atacante ou sem coordenadas podem ser armazenadas com campos nulos; eventos anteriores ao primeiro início de round são ignorados. O código não verifica duplicidade de demos, então executar a importação novamente pode inserir a mesma partida outra vez.

## Executar análises

Execute os scripts a partir da raiz do repositório, com o banco preenchido:

```bash
python analise-kd.py
python analise-matriz-correlacao.py
python analise-distancia.py
python analise-3d.py
```

Os três primeiros geram PNGs em `results/` e também exibem os gráficos. `analise-3d.py` abre uma janela interativa e usa `mirage/world.gltf`; a seleção de mapa e, quando disponível, partida é definida no início do arquivo. `calibragem.py` também requer acesso ao banco e à malha e imprime as transformações candidatas para as coordenadas.

## Observações

- Os scripts de análise têm filtros próprios; por exemplo, a análise de K/D exige pelo menos 30 mortes, a matriz exige cinco partidas observadas e 30 eliminações, e a análise de distância exige 100 eliminações por arma.
- `analise-distancia.py` calcula distâncias nas unidades originais das coordenadas armazenadas. A visualização 3D aplica uma conversão de escala e eixos definida no próprio script.
- As configurações de conexão, mapa e filtros podem ser alteradas no início de cada arquivo.
