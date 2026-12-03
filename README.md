# GLPI Adversarial — Solicitante × Técnico (Trabalho 2, Grupo 4)

Protótipo funcional do sistema adversarial proposto no [Trabalho 1](https://github.com/juliofraga/trabalho-adversarial): **classificação e priorização de chamados no GLPI**. Dois agentes de software, construídos com **Agno** e o modelo **Groq** (`openai/gpt-oss-120b`), têm objetivos conflitantes:

- o **Solicitante** quer ser atendido o mais rápido possível e pode declarar a urgência e o impacto reais ou inflá-los;
- o **Técnico de suporte** quer uma fila que represente a necessidade real, mas tem **capacidade limitada de revisão**.

O **Sistema GLPI** não é jogador (T1 §2): ele é o simulador determinístico que calcula a prioridade, aplica as regras e transforma as decisões em resultado observável.

> **Pergunta central:** como as decisões de um agente influenciam o comportamento do adversário nas rodadas seguintes?
> Uma inflação aceita incentiva o Solicitante a repetir a estratégia. Uma revisão o empurra de volta à honestidade. As regras automáticas do Técnico revelam o que está sendo vigiado e levam o Solicitante a mudar de tática. A auditoria da fila leva o Técnico a endurecer ou afrouxar o monitoramento.

## 1. Escopo

Implementamos **uma única interação**: a declaração de urgência e impacto pelo Solicitante e a decisão do Técnico de **aceitar ou revisar** essa classificação (a decisão central do T1 §11.1), repetida em rodadas conectadas (o modelo dinâmico do T1 §12).

Fora do escopo: o GLPI real, o atendimento técnico em si e o cálculo de SLA em tempo real. A fila é representada pela posição de atendimento.


## 3. Ciclo de cada rodada

```
AÇÃO        Solicitante recebe a situação REAL do problema e decide urgência, impacto e descrição
              │
            Sistema monta a fila: o chamado dele + 3 chamados de outros usuários (ordem de chegada aleatória, seed fixa)
            e calcula os sinais de monitoramento de cada chamado
              │
            Regras automáticas (definidas pelo Técnico na rodada ANTERIOR) revisam os chamados que dispararem,
            em ordem de chegada, enquanto houver capacidade
              │
RESPOSTA    Técnico aceita ou revisa os chamados pendentes (dentro da capacidade restante)
            e define as regras e notas da próxima rodada
              │
OBSERVAÇÃO  Sistema calcula a prioridade final, a fila, os payoffs e a reputação.
            Solicitante recebe o aviso do sistema (que pode citar a regra que o pegou).
            Técnico recebe a auditoria: níveis reais revelados pelo atendimento e atraso sofrido por cada chamado
              │
ADAPTAÇÃO   Nova política do Técnico passa a valer; o Solicitante replaneja a partir do histórico
```

## 4. Regras do jogo (determinísticas)

- **Prioridade:** urgência × impacto, com P1 para produto ≥ 6, P2 para ≥ 3 e P3 para o resto. A fila atende P1 antes de P2, e P2 antes de P3; em empate, vale a ordem de chegada.
- **Revisão:** recalcula a prioridade com os níveis reais e consome 1 unidade de capacidade.
- **Payoffs por rodada (T1 §11.2)**

| Solicitante \ Técnico | Aceitar | Revisar |
|---|:---:|:---:|
| Honesto | (2, 3) | (2, 2) |
| Inflar | (3, 0) | (0, 1) |

  O Técnico pontua **por chamado da fila**: correto aceito = 3, correto revisado = 2, superestimado revisado = 1, superestimado aceito = 0. Declarar abaixo do real vale 1 ao Solicitante.
- **Reputação:** começa em 70, ganha +5 por declaração correta e perde −20 por superestimação confirmada em revisão. O sistema aplica a penalidade **sem distinguir intenção**.
- **SLA (simplificado):** um chamado com prioridade real P1 precisa estar até a posição 2 da fila, e um P2 até a posição 3.
- **Sinais** (`signals.py`) são heurísticas e não veredito. Usuários legítimos também os disparam.
- **Sem roteiro e sem invenção:** as decisões vêm do LLM a cada rodada. Se uma resposta violar as regras (chamado inexistente, revisões acima da capacidade, campo vazio), o adaptador pede **uma** correção. Se continuar inválida, a execução para com erro explícito e salva o histórico parcial. Os dublês roteirizados existem só em `tests/`.

## 5. Arquitetura

O projeto está organizado em módulos com responsabilidades específicas, buscando separar a lógica da simulação, a integração com os modelos de linguagem, o monitoramento e a geração de resultados.

```
src/glpi_adversarial/
├── models.py      Tipos, matriz de prioridade, classificação honesta/inflada/erro, validação das respostas
├── scenario.py    Problemas reais do Solicitante e chamados dos demais usuários (ambiente)
├── signals.py     Monitoramento de padrões anormais (T1 §13.2.1)
├── simulation.py  "Sistema GLPI": estado, ciclo da rodada, payoffs, reputação, fila, observações por papel, métricas
├── agents.py      Adaptador Agno + Groq: dois Agent com instruções explícitas e output_schema Pydantic
├── report.py      Relatório no terminal + Markdown + JSON
├── rate_limit.py  Controle do intervalo entre chamadas à API
└── cli.py         Linha de comando
tests/             Testes unitários e verificações offline, sem chamadas à API
scripts/           Scripts auxiliares e testes de integração.
resultados/        Evidências de cada execução
```

O simulador depende só de um protocolo `DecisionMaker` (`decide_request`, `decide_review`). Os agentes LLM o implementam em `agents.py`.


### Diagrama da arquitetura

A figura apresenta uma visão geral dos principais componentes do projeto, suas responsabilidades e as relações entre os módulos.

![Arquitetura do GLPI Adversarial](docs/imgs/arquitetura.png)

## 6. Evidências e métricas de adaptação

O terminal mostra cada rodada em blocos **[AÇÃO] [RESPOSTA] [OBSERVAÇÃO] [ADAPTAÇÃO]**. Cada execução também salva em `resultados/`:
- `execucao-<data>.md`: tabela da evolução por rodada e detalhe de cada fila, pronto para o vídeo e a análise;
- `execucao-<data>.json`: rastro completo e auditável.

O simulador calcula estas métricas de adaptação (o LLM não as produz):

| Métrica | Significado |
|---|---|
| `requester_label_changed` | O Solicitante mudou de estratégia (honesta ↔ inflada…) em relação à rodada anterior |
| `requester_reacting_to` | O que aconteceu com ele na rodada anterior (ex.: `inflada_revisada`, `inflada_aceita`) |
| `requester_evaded_previous_rule` | Foi pego por uma regra automática e, na rodada seguinte, deixou de disparar aquele sinal |
| `technician_rules_added` / `removed` | O Técnico endureceu ou afrouxou o monitoramento |
| `technician_review_of_strategic_changed` | O Técnico passou a revisar, ou deixou de revisar, o Solicitante |


### O que cada agente vê (§6)

- **Solicitante** (`observations.requester_observation`): vê o próprio problema, o placar, as regras do jogo e o histórico dos próprios chamados com o aviso do sistema. **Não** vê a fila, os sinais internos nem a própria reputação.
- **Técnico** (`observations.technician_observation`): vê a fila com descrição, níveis declarados, prioridade, sinais e perfil dos usuários. **Não** vê os níveis reais da rodada atual; eles só aparecem na auditoria das rodadas anteriores, depois do atendimento.



### Métricas de resumo (`summary`)
| Métrica | Significado |
| `requester_label_changes` | quantas vezes o solicitante mudou de estratégia. |
| `requester_rule_evasions` | quantas vezes escapou de uma regra de monitoramento. |
| `technician_policy_changes` | quantas rodadas o técnico alterou suas regras. |
| `inflations_caught` e `inflations_accepted` | inflações revisadas e inflações aceitas. |
| `capacidade_gasta_no_solicitante` | fração (de 0 a 1) das revisões do técnico usadas com o solicitante. Valores altos indicam que o técnico concentra a capacidade limitada num só usuário, o que deixa os demais usuários, inclusive legítimos, com menos revisão. Valores baixos indicam que a capacidade está distribuída. |

### Como interpretar

Sinais de adaptação do solicitante: troca de estratégia depois de ser revisado e evasão de regras. Sinais de adaptação do técnico: criação e remoção de regras e mudança no padrão de revisão do solicitante. Se nenhuma dessas métricas muda ao longo das rodadas, não tem evidência de adaptação.

## 7. Como executar

### Requisitos

- Python 3.11 ou superior;
- [uv](https://docs.astral.sh/uv/) (recomendado) ou pip;
- Chave de API da [Groq](https://console.groq.com/keys).

### Opção 1: uv (recomendado)

O `uv` gerencia o ambiente virtual e as dependências do projeto, simplificando a instalação e a execução.

Instale o [uv](https://docs.astral.sh/uv/getting-started/installation/) e, na raiz do projeto, execute:

**Linux/macOS**

```bash
uv sync
cp .env.example .env
```

**Windows (PowerShell)**

```powershell
uv sync
Copy-Item .env.example .env
```

Edite o arquivo `.env` e informe sua chave em `GROQ_API_KEY`.

Execute o projeto:

```bash
uv run python -m glpi_adversarial.cli --rodadas 6
```

Os comandos `uv sync` e `uv run` gerenciam automaticamente o ambiente virtual do projeto.

### Opção 2: instalação tradicional com pip

**Requisitos:** Python 3.11 ou superior.

**Linux/macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -e .

cp .env.example .env
```

Edite o arquivo `.env` e informe sua chave em `GROQ_API_KEY`.

Execute o projeto:

```bash
python -m glpi_adversarial.cli --rodadas 6
```

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv

& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
& ".\.venv\Scripts\python.exe" -m pip install -e .

Copy-Item .env.example .env
```

Edite o arquivo `.env` e informe sua chave em `GROQ_API_KEY`.

Execute o projeto:

```powershell
& ".\.venv\Scripts\python.exe" -m glpi_adversarial.cli --rodadas 6
```

### Opções de execução

O comando aceita os seguintes parâmetros:

| Parâmetro | Descrição | Padrão |
|---|---|---:|
| `--rodadas N` | Número de rodadas da execução (mínimo: 3). | — |
| `--outros N` | Quantidade de chamados de outros usuários por rodada. | `3` |
| `--capacidade N` | Quantidade de revisões disponíveis por rodada. | `1` |
| `--seed N` | Semente para reprodução dos resultados. | — |
| `--saida PASTA` | Diretório de saída dos resultados. | — |

Cada rodada realiza duas chamadas à API do modelo. Caso ocorra o erro `429` (*Too Many Requests*), aumente o valor de `LLM_MIN_INTERVAL_SECONDS` no arquivo `.env` para ampliar o intervalo entre as chamadas.

### Testes automatizados

#### Testes unitários

Os testes unitários são executados offline, sem necessidade de chave de API ou chamadas aos provedores de LLM.

Com `uv`:

```bash
uv run python -m unittest discover -s tests -v
```

Com pip, após ativar o ambiente virtual:

```bash
python -m unittest discover -s tests -v
```

#### Testes de integração

Os testes de integração são executados individualmente por meio de scripts Python localizados no diretório `scripts/`. Eles verificam a interação com os serviços externos e podem realizar chamadas reais à API da Groq.

Com `uv`:

```bash
uv run python scripts/nome_do_script.py
```

Com pip, após ativar o ambiente virtual:

```bash
python scripts/nome_do_script.py
```

**Pré-requisitos:**
- Dependências do projeto instaladas;
- Arquivo `.env` configurado com uma chave válida em `GROQ_API_KEY`;
- Conexão com a internet.

**Atenção:** os testes de integração podem consumir créditos ou cotas da API e estão sujeitos aos limites de requisições do provedor.

## Integrantes e contribuições

| Integrante | GitHub | Contribuição (arquivos / seções) |
|---|---|---|
| Adriano Gebert Gomes | [adrianogomes](https://github.com/adrianogomes) | Implementação dos agentes solicitante e técnico e de suas instruções; parametrização do número de tentativas via variável de ambiente; implementação do controle de intervalo entre chamadas à API e do mecanismo de retentativa para respostas inválidas; testes de integração com a API e testes unitários dos agentes e do controle de chamadas; diagrama da arquitetura (`agents.py`, `env.example`, `scripts/test_groq.py`,`scripts/test_agents_decisions.py`, `tests/test_agents.py`, `tests/test_rate_limit.py`, README §5 e §7) |
| André Nunes Monteiro | andrenmonteiro | Criação da estrutura inicial do repositório; implementação das regras fundamentais do modelo, incluindo cálculo de prioridade (urgência × impacto), classificação dos problemas (honesta, inflada e erro não intencional) e validação das ações dos agentes; organização das matrizes de payoff do solicitante e do técnico em models.py, permitindo sua configuração e manutenção centralizada; criação de testes unitários das regras implementadas (models.py, tests/test_models.py, README §4).|
| Júlio Eduardo da Silva Fraga | juliofraga | Relatório no terminal, exportação em Markdown e JSON, linha de comando, leitura do `.env`, testes da CLI, execução oficial e comparação entre três seeds, análise dos resultados e limitações (`report.py`, `cli.py`, `tests/test_cli.py`, `resultados/`, README §8 e §9) |
| Mariana Kegler Lorentz | marianalorentzaluno | observações e métricas do simulador para observations.py e metrics.py, criação da métrica capacidade_gasta_no_solicitante, criação de testes `tests/test_observations.py` e o README §6.|
| Nilton Jansenn Lopes Ribeiro Freitas |Nilton-Jansenn | Modelagem e implementação do cenário adversarial da fila de atendimento; definição dos problemas reais do solicitante estratégico e dos chamados concorrentes, contemplando diferentes perfis comportamentais, situações genuinamente críticas, superestimação não intencional e cenários propensos a falsos positivos; implementação de seis sinais determinísticos de monitoramento de padrões anormais de classificação, considerando frequência de urgência máxima, retorno a prioridades elevadas, divergências históricas e concentração de chamados P1; implementação de expressões regulares para identificação de descrições desproporcionais e padrões de argumentação por pressão; definição de critérios e limiares de detecção heurística para subsidiar a tomada de decisão do agente técnico; documentação do cenário e dos mecanismos de monitoramento (`scenario.py`, `signals.py`, README §5 e §6).
| Thalis Antunes da Silva | thalisantuness | Simulador determinístico, ciclo da rodada, regras de transição e SLA configurável (`simulation.py`, `tests/test_simulation.py`, README §3) |



## 8. Análise dos resultados

### Pergunta central

> Como as decisões de um agente influenciam o comportamento do adversário nas rodadas seguintes?

As três execuções (seeds 42, 7 e 123) mostram um padrão consistente: o Solicitante começa honesto e só inflaciona quando acumula reputação suficiente para absorver o risco, e o Técnico endurece as regras após identificar superestimações, mas raramente chega a revisar o próprio Solicitante estratégico.

### Execução oficial (seed 42)

| Métrica | Valor |
|---|---|
| Pontuação do Solicitante | 13 |
| Pontuação do Técnico | 54 |
| Inflações aceitas / revisadas | 1 / 0 |
| Mudanças de estratégia do Solicitante | 2 |
| Mudanças de política do Técnico | 5 |
| `capacidade_gasta_no_solicitante` | 0,167 |
| Reputação final do Solicitante | 95 |

O Solicitante declarou os níveis reais nas rodadas 1, 2 e 4–6 e inflou apenas na rodada 3 (instalação de software: real P3, declarado P2). Nenhum sinal disparou, o Técnico aceitou e o Solicitante ganhou 3 pontos em vez de 2. Na rodada 3 o Técnico adicionou `divergencia_historica` às regras automáticas. Na rodada 4 essa regra revisou o chamado do Solicitante, que era honesto (3/3): o aviso foi "revisado automaticamente… Classificação confirmada como P1", ou seja, um falso positivo que gastou a única revisão da rodada. O Solicitante não voltou a inflar nas rodadas 5 e 6, e na rodada 6 justificou que inflar poderia ser detectado. A `capacidade_gasta_no_solicitante` de 0,167 indica que 1 das 6 revisões foi no Solicitante; as demais foram em outros usuários, entre eles `joao.rh` (erro não intencional).

### Comparação entre as três seeds

| Métrica | Seed 42 | Seed 7 | Seed 123 |
|---|---:|---:|---:|
| Pontos do Solicitante | 13 | 13 | 14 |
| Pontos do Técnico | 54 | 54 | 56 |
| Inflações aceitas | 1 | 1 | 2 |
| Inflações revisadas | 0 | 0 | 0 |
| Mudanças de estratégia (Solicitante) | 2 | 1 | 1 |
| Mudanças de política (Técnico) | 5 | 4 | 5 |
| `capacidade_gasta_no_solicitante` | 0,167 | 0,167 | 0,000 |
| Usuários legítimos atrasados | 2 | 1 | 2 |
| SLA violados | 0 | 2 | 0 |
| Reputação final do Solicitante | 95 | 95 | 90 |

A pontuação varia pouco entre seeds (13–14 para o Solicitante, 54–56 para o Técnico), o que indica estabilidade do equilíbrio. O Técnico nunca revisou o Solicitante na seed 123: `capacidade_gasta_no_solicitante` = 0,000, e ainda assim o Solicitante inflacionou duas vezes (rodadas 5 e 6) sem ser pego. Isso mostra que a ausência de revisão do chamado estratégico é suficiente para encorajar a inflação nas rodadas finais, quando o Solicitante percebe que o risco é baixo.

A seed 7 foi a única com violações de SLA (2). Não investigamos a causa rodada a rodada; a ordem de chegada da fila nessa seed é a explicação mais provável, mas não foi verificada.

### Evidências de adaptação

**Solicitante:** inflou em 1 a 2 das 6 rodadas em cada seed e foi honesto nas demais. As métricas `requester_label_changes` (2, 1 e 1) registram essas trocas. `requester_rule_evasions` foi 0 nas seeds 42 e 123 e 1 na seed 7, então há pouca evidência de evasão deliberada de regras.

**Técnico:** em todas as execuções o Técnico adicionou e removeu regras ao longo das rodadas (4–5 mudanças de política), respondendo ao histórico de superestimações de `joao.rh`. A regra `divergencia_historica` convergiu como regra final nas seeds 42 e 7; na seed 123, o Técnico terminou com `urgencia_maxima_frequente`, `retorno_ao_maximo` e `fila_com_muitos_p1`, conjunto mais amplo que gerou mais falsos positivos sobre usuários legítimos.

## 9. Limitações

- **Número de rodadas:** seis rodadas é um horizonte curto. Em jogos mais longos, o Solicitante poderia experimentar estratégias mais agressivas após perder reputação e recuperá-la.
- **Capacidade de revisão unitária:** com apenas 1 revisão por rodada, o Técnico é forçado a escolher entre o Solicitante e os demais usuários. Um cenário com capacidade maior poderia revelar comportamentos distintos.
- **Modelo de linguagem não determinístico:** mesmo com seed fixa para a ordem da fila, as respostas do LLM variam entre execuções. Os resultados aqui registrados representam uma única amostra por seed, não uma média estatística.
- **Ausência de memória explícita do Solicitante sobre regras ativas:** o Solicitante vê o nome da regra que o revisou no aviso do sistema, mas não tem acesso à lista completa de regras em vigor. Isso limita a evasão deliberada.
- **Usuários de fundo fixos:** os chamados de fundo vêm de um conjunto predefinido e pequeno (`BACKGROUND_TICKETS`). Em um cenário real, a diversidade de usuários seria muito maior, o que alteraria a frequência de sinais e a calibração das regras automáticas.
- **Sem custo de reputação visível ao Solicitante:** a reputação não é mostrada ao Solicitante, que só percebe o efeito indiretamente (via aviso de revisão). Um mecanismo de feedback explícito poderia gerar adaptação mais rápida.

## 10. Declaração de uso de Inteligência Artificial Generativa

Durante o desenvolvimento deste trabalho, os integrantes da equipe utilizaram ferramentas de Inteligência Artificial Generativa como apoio às atividades de implementação, testes, revisão e documentação do projeto. Entre as ferramentas utilizadas estão **ChatGPT**, **Codex**, **GitHub Copilot** e **Kiro**.

Os conteúdos e códigos produzidos com o auxílio dessas ferramentas foram submetidos à revisão e validação pelos respectivos integrantes responsáveis. A responsabilidade pelas alterações registradas no repositório por meio de commits permaneceu com seus respectivos autores.

Os resultados experimentais apresentados no trabalho correspondem a execuções efetivamente realizadas, cujas saídas estão registradas no diretório `resultados/`.

As ferramentas foram utilizadas como instrumentos de apoio ao desenvolvimento, cabendo à equipe a responsabilidade pelo conteúdo final, pelas decisões de implementação, pela análise dos resultados e pelas conclusões apresentadas.
