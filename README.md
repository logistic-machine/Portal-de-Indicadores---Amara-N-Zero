# Portal de Indicadores Logísticos — Amara NZero Brasil

Dashboard em **Streamlit** que consolida indicadores do WMS (SQL Server),
extrações do SAP e planilhas locais, seguindo as medidas DAX de
`Medidas_WMS_3D.dax`.

## Como executar

```bash
streamlit run Menu.py
```

> Observação: a pasta `Streamlit APP/` é uma cópia de trabalho — a versão
> principal do projeto está na raiz deste diretório.

## Fontes de dados

| Fonte | Função em `db.py` | Uso |
|---|---|---|
| `VIW_GCS_DOC_ENTRADA` | `load_entradas(dias=90)` | Página Entrada/Inbound |
| `VIW_GCS_DOC_SAIDA` | `load_saidas(dias=90)` | Página Transporte Realizado |
| `VIW_GCS_SAIDA_TEMPO_TAREFA` | `load_saida_tempo_tarefa()` | Página Saída/Outbound |
| `VIW_GCS_TAREFAS` | `load_tarefas(dias=90)` | Página Tarefas |
| `VIW_GCS_ENTRADA_TEMPO_TAREFA` | `load_entrada_tempo_tarefa()` | SLA de Entrada |
| `VIW_IVT_ENDERECOS_AREA` | `load_enderecos()` | Página Endereço |
| `Empreiteiras - Regiões.xlsx` | `load_regioes()` | Mapa de regiões (pág. Transporte) |
| `A:\SAP\MB52.TXT` | `load_mb52()` | Valor de entrada (SAP) |
| `A:\Notas fiscais - ...xlsx` | `load_notas_pendentes()` | NFs pendentes (legado) |
| `Relatorio_Final_SAPxWMS.xlsx` | `load_relatorio_sapxwms()` | NFs pendentes SAP x WMS |

## Mudanças realizadas nesta versão

### `db.py`
- As funções `load_entradas`, `load_saidas` e `load_tarefas` passaram a
  aceitar o parâmetro `dias` (padrão `90`), permitindo janelas de 12 meses.
- `load_saidas` agora traz também a coluna `Valor` e `load_entradas` faz a
  conversão de `Data Emissão`/`Data Entrada` para datetime.
- Novas funções: `load_regioes()` (planilha de regiões) e `load_enderecos()`
  (view `VIW_IVT_ENDERECOS_AREA`).
- **Portabilidade para outras máquinas**:
  - `BASE_DIR` = pasta do projeto (onde está `Menu.py`).
  - `resolver_caminho()` procura cada arquivo primeiro em `A:\` e, se não
    existir, na pasta do projeto (ex.: `A:\SAP\MB52.TXT` → `MB52.TXT` local).
  - `engine` é criada de forma tolerante: se o driver ODBC/SQL Server não
    estiver disponível, o app continua rodando e as loaders retornam
    DataFrames vazios.
  - `testar_conexao_sql()` retorna `(sucesso, mensagem)` — usar para
    diagnóstico da conexão SQL Server em outra máquina.

### `regioes.py` (novo)
- Normalização de nomes de clientes (remove acentos, sufixos "(SEX)",
  códigos de rota "1000 / 1023", "&" etc.).
- Matcher fuzzy `Desc. Cliente` (banco) → `Desc. Cliente` (Excel) por
  **marca + cidade**, com aliases (`SR→SENHOR`, `SAJ→SANTO ANTONIO DE JESUS`,
  `VTC/CONQUISTA→VITORIA DA CONQUISTA`, `VAL→VALENCA`, `PAF→PAULO AFONSO`...).
- Dicionário `CIDADE_COORDS` com coordenadas aproximadas das cidades de
  destino para o mapa.
- `enriquecer_clientes()` agrega saídas por cliente e associa
  Região/Cidade/lat/lon.

### `ui.py`
- Paleta `AMARA_CORES` e `AMARA_CORES_REGIAO` padronizadas para todos os
  gráficos do portal.
- Helpers de formatação: `fmt_moeda()` (R$ Mi / mil) e `fmt_num()`
  (Mi / mil / inteiro mais próximo). Indicadores de porcentagem mantêm o
  formato `%` e não usam essas regras.
- `botao_exportar_grafico()`: botões de exportação **PNG / PDF / PPTX**
  sob cada gráfico (requer `kaleido` e `python-pptx` instalados).
- `relatorio.py` → `botao_exportar_pagina()`: botão **"Exportar página
  (PDF)"** no rodapé de cada página — gera um PDF A4 com KPIs, gráficos
  (renderizados via kaleido) e tabelas analíticas (até 200 linhas),
  no padrão visual Amara NZero (requer `reportlab`).

### Filtro de depósitos nos gráficos mensais
- Páginas 1 (Entrada), 3 (Saída), 5 (Tarefas) e 6 (Transporte) ganharam um
  multiselect "Depósitos exibidos no gráfico mensal", independente do filtro
  global da sidebar.

### `pages/6_Transporte_Realizado.py` (reescrita)
- Mapa (`Scattermap`) com um marcador por cidade de destino, **agrupado por
  região** e dimensionado pelo volume de documentos transportados; cor por
  região seguindo a paleta Amara NZero.
- KPIs: transportes (docs), empreiteiras atendidas, regiões atendidas,
  quantidade e valor.
- Curva mensal dos últimos 12 meses (barras empilhadas por região + linha
  de total).
- Ranking Top 15 empreiteiras e tabela analítica.
- Filtros de depósito e região na sidebar.
- Clientes sem match no Excel (UTDs, rotas `DIST_*`, transportadoras)
  aparecem como "Sem região" — ver "Pontos de melhoria".

### `pages/5_Tarefas.py` (implementada)
- KPIs conforme DAX: total, finalizadas, pendentes, canceladas,
  % atendimento (Qtde Atendida/Solicitada), tempo de execução e
  produtividade (Qtd/h).
- Gráficos: tarefas por status e curva mensal de 12 meses.

### `pages/7_Endereço.py` (implementada — estava vazia)
- Ocupação de endereços via `VIW_IVT_ENDERECOS_AREA` (snapshot):
  endereços ocupados, posições, depósitos, áreas e produtos.
- Gráficos por depósito, por área e top produtos.

### `pages/4_Notas_ Pendentes de _Entrada.py` (atualizada)
- Trocada a fonte para `Relatorio_Final_SAPxWMS.xlsx` (aba "Relatório Final").
- KPIs de notas em aberto: `DISTINCTCOUNT(Chave de acesso)`,
  `SUM(Valor Ajustado)` (passivo) e `DISTINCTCOUNT(Cód. Produto)` (SKUs),
  filtrados pela etapa "Criar confirmação operação evento" (padrão; outras
  etapas disponíveis no filtro da sidebar).
- Tabela analítica com as colunas solicitadas + gráficos de passivo por
  etapa e top 10 emissores.

### `pages/1_Entrada_Inbound.py`
- Janela ampliada para 365 dias.
- Novo gráfico de curva mensal: Doc. Recebimento e Quantidade por mês.

### `pages/3_Saida_Outbound.py`
- Novo gráfico de curva mensal de ondas de expedição (`Geração Onda`).

## Pontos de melhoria / pendências

1. **Regiões de UTDs e rotas `DIST_*`**: o Excel cobre apenas clientes
   "empreiteira" (~26% dos documentos transportados). UTDs (`UTD 4.0 BONGI`),
   rotas internas (`DIST_*`) e transportadoras (`FUSION TRADE`, códigos
   numéricos `1000 / 1023 ...`) não possuem região — recomenda-se estender a
   planilha ou criar tabela de regiões para esses destinos.
2. **Coordenadas são aproximadas** (centro da cidade). Se existir cadastro de
   cidades/endereços com lat/lon no WMS, trocar `CIDADE_COORDS` por join real.
3. **Página Endereço**: as medidas DAX `Endereço - Livres/Ocupados/Bloqueados`
   exigem a tabela `ENDEREÇOS` com `Disponibilidade`/`Status`. A view
   `VIW_IVT_ENDERECOS_AREA` só traz endereços ocupados — para % de ocupação
   real é preciso o cadastro completo de endereços por depósito.
4. **DAX de Saída**: as medidas `[Saída - Atrasados acima de 7 dias]` e
   `% acima de 7 dias` estão marcadas no `.dax` como "NÃO FAZ SENTIDO
   (PERGUNTAR A MARCUS)" — pendente de confirmação da regra de negócio.
5. **`load_mb52` / `load_notas_pendentes`**: caminhos fixos em `A:\` —
   validar disponibilidade da unidade de rede no ambiente de execução.
6. **Performance**: `load_saidas(dias=365)` retorna ~236 mil linhas; se ficar
   lento, considerar agregar no SQL (GROUP BY mês/cliente) ou cache
   (`st.cache_data`).
7. **`Streamlit APP/`**: duplicata do projeto — decidir qual pasta é a oficial
   e remover/atualizar a cópia para evitar divergência.
