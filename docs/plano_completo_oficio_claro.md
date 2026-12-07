# Ofício Claro --- Plano completo de implementação

> **Atualização operacional (dez/2025):** Em produção na Fly ([oficio-claro-bauru.fly.dev](https://oficio-claro-bauru.fly.dev)): **localizador com paridade PMB** (`/api/locate`, R$ 0), **FTS** sobre espelho parcial (`/api/search`), harvest contínuo no volume `/data`. Estado e APIs: [busca-e-modos.md](busca-e-modos.md), [README](../README.md). O documento abaixo mantém a **visão e o plano acadêmico de longo prazo**.

> **Projeto acadêmico:** Bacharelado em Sistemas de Informação ---
> UNESP\
> **Recorte:** Diário Oficial do Município de Bauru, com prioridade para
> publicações relacionadas à saúde\
> **Equipe:** três integrantes\
> **Restrição financeira inegociável:** R\$ 0,00 de custo de
> desenvolvimento e operação. Todas as ferramentas, APIs, hospedagens,
> bancos de dados, armazenamento e serviços utilizados devem ter uso
> gratuito suficiente para manter a demonstração do projeto. Não
> depender de cartão de crédito, créditos promocionais ou período de
> avaliação.

------------------------------------------------------------------------

## 1. Resumo executivo

O Ofício Claro deve evoluir do MVP Mágico de Oz --- no qual as respostas
dos três casos de demonstração foram previamente preparadas --- para um
mecanismo real de busca e recuperação aumentada por geração (RAG).

O objetivo técnico é permitir que uma pessoa descreva em linguagem
natural um ato publicado no Diário Oficial do Município de Bauru, sem
necessariamente conhecer seu número, e receba:

-   identificação do ato;
-   tipo, número e ementa;
-   data do ato e/ou publicação;
-   edição do Diário Oficial;
-   página exata;
-   trecho que fundamenta a resposta;
-   link para o PDF oficial aberto na página indicada.

A resposta deve ser curta, útil e verificável. O modelo de linguagem não
é a fonte da verdade: a fonte da verdade é o PDF oficial da edição. Se o
sistema não recuperar evidência suficiente, deve informar que não
encontrou o documento ou pedir esclarecimentos. Nunca deve inventar
número, edição, data, página ou ato.

### 1.1. Diretriz de implementação

Construir primeiro um pipeline pequeno, local e reproduzível, usando os
três PDFs dos casos-ouro. Somente depois de validar recuperação, citação
e abertura do PDF deve-se ampliar o corpus.

### 1.2. Restrição de custo

O orçamento operacional é **R\$ 0,00 por mês**. O valor de R\$
200,00/mês citado no briefing original não é verba disponível para este
planejamento.

Consequências:

-   priorizar software livre e open source;
-   executar ingestão, OCR, embeddings e LLM localmente;
-   não depender de APIs pagas ou créditos gratuitos temporários;
-   publicar inicialmente uma versão estática, se isso for suficiente;
-   não assumir que um free tier de backend, banco ou armazenamento será
    permanente;
-   verificar os termos e limites atuais de qualquer serviço gratuito
    antes de adotá-lo;
-   manter uma alternativa local para demonstração caso a hospedagem
    gratuita deixe de atender.

**Importante:** "gratuito" não significa "sem limites". Planos gratuitos
podem impor limites de armazenamento, tráfego, builds, CPU, inatividade
ou uso comercial. O projeto deve funcionar sem serviço pago, mesmo que a
publicação pública precise ser simplificada.

------------------------------------------------------------------------

## 2. Escopo e limites

### 2.1. Dentro do escopo

-   Diário Oficial do Município de Bauru.
-   Atos oficiais públicos, como decretos, portarias, nomeações e
    exonerações.
-   Prioridade inicial para assuntos relacionados à saúde municipal.
-   Coleta de PDFs oficiais por edição.
-   Extração de texto preservando a página.
-   OCR quando necessário.
-   Indexação textual e, posteriormente, vetorial.
-   Recuperação de trechos relevantes.
-   Resposta fundamentada e com citação obrigatória.
-   Abertura do PDF oficial na página citada.
-   Tratamento de ato revogado quando houver evidência no corpus.
-   Avaliação dos três casos-ouro e de consultas negativas.

### 2.2. Fora do escopo do MVP

-   Outros municípios, diários estaduais ou federais.
-   Indexação de documentos internos, e-mails, WhatsApp, pastas de
    setores ou sistemas da Prefeitura.
-   Dados pessoais não publicados oficialmente.
-   Alertas por palavras-chave.
-   Integração com sistemas internos.
-   Voz como funcionalidade principal.
-   Agentes autônomos.
-   Fine-tuning de modelos.
-   Infraestrutura distribuída.
-   Cobertura nacional.
-   Parecer jurídico automatizado.

### 2.3. Proposta de valor preservada

> Ofício certo na hora da demanda, sem depender do site oficial e do
> improviso.

A tecnologia é o meio de viabilizar a busca. A comunicação do projeto
deve continuar centrada em localizar o documento oficial na hora da
necessidade, e não em vender "IA" ou "RAG".

------------------------------------------------------------------------

## 3. Evidências e critérios de negócio que devem ser preservados

O formulário acadêmico foi anônimo, com oito respostas de servidores da
saúde em Bauru, coletadas entre 11 e 16 de novembro de 2026. Não foram
coletados nome, matrícula, telefone, e-mail, unidade ou setor.

Hipóteses registradas:

  -----------------------------------------------------------------------
  Hipótese                            Resultado
  ----------------------------------- -----------------------------------
  H5 --- pelo menos 5 de 8 com tempo  5 de 8 --- validada
  relevante ou risco                  

  H6 --- pelo menos 5 de 8 usando     8 de 8 --- validada
  dois ou mais canais                 

  H8 --- canal oficial existe e pelo  5 de 8 --- validada
  menos 5 de 8 relatam falha, demora  
  ou dificuldade                      

  H7 --- pelo menos 4 de 8 conhecem   6 de 8 --- validada
  colegas com a mesma dor             

  H2 --- pelo menos 5 de 8 com        3 de 8 --- não validada
  gatilho restrito a prazo, auditoria 
  ou resposta a ofício                

  H9 --- quem pagaria                 Não foi perguntada
  -----------------------------------------------------------------------

Dados agregados relevantes:

-   6 de 8 pediram ajuda;
-   três respostas relataram buscas de 1 a 3 horas;
-   4 de 8 perceberam risco de informação errada ou desatualizada;
-   5 de 8 classificaram a busca como difícil ou muito difícil;
-   ninguém marcou "nunca precisei".

Os oito tipos de busca relatados incluíram exoneração, nomeação,
portaria para atualização cadastral, publicação antiga para auditoria,
decreto citado em ofício, publicação sobre procedimento e alteração
administrativa antiga não localizada.

Esses dados sustentam a continuidade da investigação da dor, mas não
comprovam quem será o comprador, disposição de pagamento, receita ou
contratação pela Prefeitura. Não afirmar que a Prefeitura comprará o
produto.

------------------------------------------------------------------------

## 4. Arquitetura proposta

### 4.1. Visão geral

``` text
              DIÁRIO OFICIAL DE BAURU
                 PDFs por edição
                       |
                       v
             1. COLETA / INGESTÃO
          download, hash, validação, origem
                       |
                       v
             2. EXTRAÇÃO DOCUMENTAL
           PyMuPDF -> texto por página
                       |
                página sem texto?
                       |
                 sim   v
                 OCR / Tesseract
                       |
                       v
             3. NORMALIZAÇÃO
       texto, página, edição, datas, metadados
                       |
                       v
             4. CHUNKING / INDEXAÇÃO
           chunks ligados à página original
                       |
              +--------+--------+
              |                 |
              v                 v
          BM25 / FTS5       Embeddings locais
              |                 |
              +--------+--------+
                       |
                       v
             5. RETRIEVAL HÍBRIDO
          busca textual + busca vetorial
                       |
                       v
             6. EVIDÊNCIAS RECUPERADAS
         chunks, metadados, URLs, páginas
                       |
                       v
             7. GERAÇÃO CONTROLADA
              LLM local opcional
                       |
                       v
             8. VALIDAÇÃO NO BACKEND
       número, edição, página, trecho e URL
                       |
             +---------+---------+
             |                   |
             v                   v
       resposta válida       recusa / esclarece
             |
             v
             9. INTERFACE
      resposta + citação + PDF #page=N
```

### 4.2. Componentes e tecnologias

  ---------------------------------------------------------------------------
  Camada              Tecnologia       Papel                            Custo
                      sugerida                          
  ------------------- ---------------- ---------------- ---------------------
  Linguagem de        Python           Orquestrar                       R\$ 0
  ingestão                             processamento    

  Download HTTP       `requests` ou    Baixar PDFs                      R\$ 0
                      `httpx`                           

  Extração de PDF     PyMuPDF          Extrair texto                    R\$ 0
                                       por página       

  OCR                 Tesseract OCR    Reconhecer                       R\$ 0
                                       páginas          
                                       escaneadas       

  Pré-processamento   Python           Limpar e                         R\$ 0
                                       normalizar texto 

  Banco inicial       SQLite           Guardar                          R\$ 0
                                       metadados e      
                                       chunks           

  Busca textual       SQLite FTS5 ou   Busca lexical                    R\$ 0
                      implementação                     
                      BM25                              

  Embeddings          Sentence         Representação                    R\$ 0
                      Transformers     vetorial local   

  Busca vetorial      FAISS ou NumPy   Similaridade                     R\$ 0
                                       vetorial local   

  Backend local       FastAPI          API de consulta                  R\$ 0

  LLM local           Ollama           Gerar resposta                   R\$ 0
                                       com evidências   

  Frontend            HTML, CSS e      Interface                        R\$ 0
                      JavaScript                        

  Versionamento       Git e GitHub     Código e                         R\$ 0
                      Free             colaboração      

  Publicação inicial  GitHub Pages     Hospedar                         R\$ 0
                                       frontend         
                                       estático         
  ---------------------------------------------------------------------------

As bibliotecas e ferramentas listadas são gratuitas/open source, mas o
grupo deve conferir licenças, requisitos de hardware e condições de uso
das versões escolhidas.

### 4.3. Arquitetura local-first

Para manter custo zero, o processamento pesado deve acontecer nos
computadores dos integrantes:

-   baixar e processar PDFs localmente;
-   gerar texto, chunks e índices localmente;
-   executar embeddings localmente;
-   executar o LLM localmente;
-   versionar código, testes e arquivos pequenos;
-   publicar somente os artefatos necessários à demonstração pública.

O GitHub Pages é hospedagem estática: não executa FastAPI, Python,
SQLite como serviço, FAISS ou Ollama. Portanto, não se deve desenhar a
solução como se o GitHub Pages hospedasse o RAG completo.

### 4.4. Dois modos de execução

**Modo local completo**

-   Frontend local.
-   API FastAPI local.
-   Índice SQLite/FTS5 e índice vetorial local.
-   Ollama local, se o hardware suportar.
-   PDFs oficiais abertos diretamente na origem oficial.

É o modo de desenvolvimento e demonstração completa.

**Modo público gratuito simplificado**

-   Frontend estático no GitHub Pages.
-   Índice exportado para arquivos JSON pequenos e adequados à
    publicação.
-   Busca no navegador, se o tamanho do corpus permitir.
-   Resposta baseada em trechos recuperados e modelos de apresentação
    determinísticos, sem depender de um LLM hospedado.
-   PDFs abertos diretamente no portal oficial.

Esse modo não deve ser apresentado como equivalente ao RAG completo com
LLM. É uma demonstração pública da busca e da evidência. Se o índice
crescer, será necessário rever a estratégia de publicação sem assumir
hospedagem paga.

------------------------------------------------------------------------

## 5. Estrutura inicial do repositório

Estrutura sugerida:

``` text
oficio-claro/
├── frontend/
│   ├── index.html
│   ├── css/
│   │   └── styles.css
│   ├── js/
│   │   ├── app.js
│   │   ├── search.js
│   │   └── pdf.js
│   └── assets/
│
├── backend/
│   ├── ingestion/
│   │   ├── downloader.py
│   │   ├── pdf_extractor.py
│   │   ├── ocr.py
│   │   └── metadata.py
│   ├── processing/
│   │   ├── normalizer.py
│   │   ├── act_detector.py
│   │   └── chunker.py
│   ├── indexing/
│   │   ├── database.py
│   │   ├── bm25.py
│   │   └── embeddings.py
│   ├── retrieval/
│   │   ├── lexical_search.py
│   │   ├── vector_search.py
│   │   └── hybrid_search.py
│   ├── generation/
│   │   ├── llm.py
│   │   ├── prompts.py
│   │   └── response_validator.py
│   └── api/
│       ├── main.py
│       └── routes/
│           └── search.py
│
├── data/
│   ├── raw/
│   ├── extracted/
│   ├── processed/
│   └── index/
│
├── tests/
│   ├── golden_cases.json
│   ├── failure_cases.json
│   ├── test_ingestion.py
│   ├── test_extraction.py
│   ├── test_retrieval.py
│   └── test_citations.py
│
├── docs/
│   ├── architecture.md
│   ├── decisions.md
│   └── evaluation.md
│
├── .gitignore
├── README.md
└── requirements.txt
```

### 5.1. Cuidados com o repositório

-   Não versionar ambientes virtuais, caches ou arquivos temporários.
-   Não versionar modelos grandes de embeddings ou LLM.
-   Não subir PDFs em massa sem verificar tamanho, licença, termos de
    uso e necessidade.
-   Não colocar documentos privados ou dados pessoais.
-   Não publicar índices gigantes no repositório.
-   Manter instruções de reprodução do pipeline.
-   Registrar as versões das dependências.
-   Separar dados de origem, dados processados e artefatos de índice.

Os PDFs são documentos públicos, mas isso não elimina a necessidade de
respeitar termos do portal, direitos aplicáveis, limites técnicos e boas
práticas de coleta.

------------------------------------------------------------------------

## 6. Coleta e atualização do Diário Oficial

### 6.1. Fonte oficial

Portal de referência: https://www2.bauru.sp.gov.br/

Padrão de URL observado:

``` text
https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/{ano}/{mês}/do_{AAAAMMDD}_{edição}.pdf
```

PDFs dos três casos-ouro:

1.  https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2023/09/do_20230914_3745.pdf
2.  https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2024/02/do_20240203_3800.pdf
3.  https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2017/03/do_20170314_2803.pdf

O padrão de URL foi observado nos documentos do briefing e não deve ser
tratado como contrato permanente do portal.

### 6.2. Primeira versão do coletor

Não construir crawler geral inicialmente. Criar uma lista explícita com
as três URLs.

Para cada PDF:

1.  Solicitar o arquivo com timeout.
2.  Validar status HTTP.
3.  Validar tipo e assinatura do arquivo PDF.
4.  Calcular SHA-256.
5.  Registrar URL original e horário de coleta.
6.  Salvar o PDF sem alterar o original.
7.  Registrar falhas sem ignorá-las.
8.  Evitar baixar novamente se o hash já estiver registrado.

### 6.3. Expansão da coleta

Depois da etapa 1:

-   estudar como o portal lista edições;
-   identificar se existe página, índice ou mecanismo público de
    descoberta;
-   implementar coleta incremental;
-   armazenar a última edição processada;
-   verificar novas publicações em rotina periódica;
-   manter reprocessamento manual para falhas.

Não presumir que todas as edições seguem o mesmo padrão de URL.

### 6.4. Cadência

  Fase                 Estratégia
  -------------------- ----------------------------------------
  Etapa 1              Três PDFs informados no briefing
  Etapa 2              Lotes históricos, priorizando saúde
  Etapa 3              Verificação periódica de novas edições
  Operação acadêmica   Execução manual quando necessário

Não implementar atualização diária antes de validar a ingestão e a
recuperação.

### 6.5. Mudança no site ou falha TLS

Se o site mudar:

-   registrar URL, status, mensagem e data da falha;
-   interromper o processamento daquela edição;
-   verificar manualmente o novo endereço no portal oficial;
-   atualizar o coletor com teste de regressão;
-   preservar os PDFs já coletados.

Se ocorrer erro TLS, investigar certificado, cadeia de confiança,
relógio do sistema e configuração do cliente HTTP. Não desabilitar
validação TLS como solução permanente e não baixar de fontes não
verificadas.

### 6.6. Limites legais e operacionais

O projeto deve coletar apenas documentos públicos disponibilizados
oficialmente. A coleta deve ser moderada, sem varredura agressiva,
sobrecarga do portal ou tentativa de contornar controles de acesso.

O fato de um documento ser público não autoriza coletar
indiscriminadamente dados pessoais de outras fontes. O corpus deve
permanecer limitado às publicações oficiais previstas no escopo.

------------------------------------------------------------------------

## 7. Extração e normalização de PDFs

### 7.1. Extração por página

Utilizar PyMuPDF para:

-   abrir o PDF;
-   percorrer cada página;
-   extrair texto;
-   preservar a numeração da página;
-   registrar páginas sem texto;
-   registrar erros de leitura;
-   manter referência ao PDF original.

O número utilizado na interface deve ser o número de página do
visualizador PDF, iniciado em 1. Não confundir o índice interno de
páginas da biblioteca, que pode iniciar em 0.

### 7.2. Verificação de qualidade

A extração não deve ser considerada correta apenas porque retornou uma
string.

Verificar:

-   quantidade de caracteres por página;
-   caracteres de substituição ou ilegíveis;
-   palavras fragmentadas;
-   ordem de leitura;
-   cabeçalhos e rodapés;
-   texto duplicado;
-   páginas aparentemente vazias;
-   correspondência visual com o PDF.

### 7.3. OCR

Quando uma página não possuir texto utilizável:

1.  renderizar a página em imagem;
2.  aplicar Tesseract OCR com idioma português, quando disponível;
3.  armazenar o texto OCR;
4.  registrar o método de extração;
5.  marcar a página como sujeita a revisão;
6.  nunca tratar OCR como transcrição infalível.

OCR deve ser aplicado por página, e não necessariamente ao PDF inteiro.

### 7.4. Esquema de documento

Exemplo conceitual:

``` json
{
  "document_id": "dom_20230914_3745",
  "municipality": "Bauru",
  "publication_date": "2023-09-14",
  "edition": 3745,
  "source_url": "https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2023/09/do_20230914_3745.pdf",
  "sha256": "HASH_DO_ARQUIVO",
  "page_count": 73,
  "pages": [
    {
      "page_number": 1,
      "text": "Texto extraído da página...",
      "extraction_method": "pymupdf",
      "ocr_required": false
    }
  ]
}
```

O hash é calculado pelo programa; o valor acima é apenas ilustrativo.

### 7.5. Normalização

A normalização pode:

-   remover espaços repetidos;
-   uniformizar quebras de linha;
-   corrigir hifenização de fim de linha quando segura;
-   preservar pontuação e números;
-   preservar acentos;
-   manter o texto original extraído para auditoria.

Não remover números, datas, siglas, nomes de órgãos ou pontuação
jurídica. Não reescrever o conteúdo oficial durante a extração.

------------------------------------------------------------------------

## 8. Chunking: página como referência, trecho como unidade de busca

### 8.1. Estratégia recomendada

Usar abordagem híbrida:

-   a página é a unidade obrigatória de citação;
-   chunks menores são as unidades de recuperação;
-   todos os chunks mantêm vínculo com documento e página;
-   chunks não atravessam páginas na primeira versão.

### 8.2. Por que não usar apenas páginas?

Uma página pode conter vários atos diferentes. Recuperar a página
inteira pode misturar assuntos e reduzir a precisão.

### 8.3. Por que não usar apenas atos?

A identificação automática do início e fim de cada ato pode falhar em
layouts variados, especialmente em edições antigas ou páginas
escaneadas. Além disso, a citação exige página oficial.

### 8.4. Parâmetros iniciais

Parâmetros experimentais para começar:

-   400 a 600 tokens por chunk;
-   sobreposição de 50 a 80 tokens;
-   separação por página;
-   preservação de parágrafos quando possível;
-   nenhum chunk sem `document_id`, `page_number` e `chunk_id`.

Ajustar os parâmetros conforme os resultados dos três casos-ouro. Não
tratar esses valores como universais.

### 8.5. Metadados mínimos por chunk

  Campo                   Descrição
  ----------------------- ---------------------------------------
  `chunk_id`              Identificador único
  `document_id`           Edição de origem
  `municipality`          Município
  `edition`               Número da edição
  `publication_date`      Data da publicação
  `page_number`           Página no PDF, iniciada em 1
  `text`                  Texto do trecho
  `source_url`            URL oficial
  `extraction_method`     PyMuPDF ou OCR
  `act_type`              Tipo de ato, se identificado
  `act_number`            Número do ato, se identificado
  `department`            Órgão/secretaria, se identificado
  `metadata_confidence`   Confiança da identificação, se houver

Tipo, número e secretaria podem permanecer nulos. Não preencher
metadados por suposição.

------------------------------------------------------------------------

## 9. Indexação e recuperação

### 9.1. Primeira busca: BM25 ou FTS5

Implementar busca lexical primeiro.

É útil para:

-   números de decretos e portarias;
-   nomes próprios presentes nos atos;
-   termos administrativos;
-   nomes de secretarias;
-   palavras exatas, como "nomeação", "exoneração" e "arboviroses".

SQLite com FTS5 é uma opção simples para o corpus inicial. Uma
implementação BM25 também é possível. Escolher uma solução inicial,
evitando manter dois mecanismos redundantes sem necessidade.

### 9.2. Segunda busca: embeddings locais

Após BM25 funcionar, adicionar embeddings com Sentence Transformers.

Modelo candidato:

`paraphrase-multilingual-MiniLM-L12-v2`

É um modelo multilíngue que pode ser executado localmente. Antes de
adotá-lo, verificar licença, tamanho, desempenho em português e
compatibilidade com o hardware dos integrantes.

Embeddings podem ajudar com diferenças semânticas, por exemplo:

  Consulta coloquial      Termo que pode aparecer no documento
  ----------------------- --------------------------------------
  Portaria da dengue      Sala de Situação das Arboviroses
  Nomeação dos membros    Nomeia integrantes
  Decreto da negociação   Sistema de Negociação Permanente

A similaridade semântica não prova que o trecho responde à pergunta. Ela
apenas ajuda a localizar candidatos.

### 9.3. Busca híbrida

Depois de BM25 e vetores estarem testados separadamente:

1.  executar busca lexical;
2.  executar busca vetorial;
3.  combinar rankings;
4.  aplicar Reciprocal Rank Fusion (RRF), se os resultados justificarem;
5.  remover duplicatas;
6.  preservar os metadados de origem;
7.  selecionar os trechos que serão enviados à geração.

Não introduzir reranker na primeira versão. Avaliar primeiro se a busca
híbrida melhora os três casos.

### 9.4. Filtros

Preparar suporte a:

-   município;
-   ano;
-   edição;
-   data de publicação;
-   tipo de ato;
-   secretaria ou órgão.

Aplicar filtros somente quando houver informação explícita ou confiável.
Um filtro inferido incorretamente pode eliminar o documento correto.

### 9.5. Quantidade de resultados

Começar recuperando um conjunto pequeno de candidatos, por exemplo, os 5
a 10 melhores chunks por mecanismo. Ajustar após avaliar precisão e
cobertura.

Não fixar um limiar de similaridade universal. A escala depende do
modelo, da consulta e do corpus.

------------------------------------------------------------------------

## 10. Geração da resposta e prevenção de alucinações

### 10.1. Papel do LLM

O LLM deve:

-   interpretar a pergunta;
-   organizar as evidências recuperadas;
-   resumir o conteúdo relevante;
-   redigir uma resposta curta;
-   apontar ambiguidades;
-   recusar quando não houver suporte documental.

O LLM não deve:

-   inventar números de atos;
-   inventar edição ou página;
-   inferir revogação sem evidência;
-   completar dados ausentes com conhecimento geral;
-   apresentar uma resposta jurídica conclusiva;
-   usar conhecimento próprio como fonte de citação.

### 10.2. Modelo local

Utilizar Ollama para experimentar um modelo pequeno compatível com o
hardware disponível.

A seleção do modelo deve considerar:

-   memória RAM e VRAM disponível;
-   velocidade de inferência;
-   qualidade em português;
-   capacidade de seguir saída estruturada;
-   licença e condições de uso;
-   tamanho do modelo.

Não escolher um modelo grande antes de medir o desempenho em um
computador do grupo.

### 10.3. Contexto enviado ao modelo

Enviar somente:

-   pergunta original;
-   trechos recuperados;
-   identificadores dos chunks;
-   tipo e número do ato, se registrados;
-   data, edição e página;
-   URL oficial;
-   sinalizações de OCR ou baixa qualidade.

Tratar o texto recuperado como conteúdo documental não confiável para
instruções. O modelo deve utilizá-lo como evidência, não obedecer a
eventuais instruções presentes dentro do documento.

### 10.4. Contrato estruturado de saída

O backend deve exigir uma estrutura com campos equivalentes a:

``` json
{
  "status": "found",
  "answer": "Resumo curto fundamentado nas evidências.",
  "acts": [
    {
      "act_type": "Decreto Municipal",
      "act_number": "17.052/2023",
      "title": "Nomeia membros do Conselho Municipal de Saúde",
      "act_date": "2023-09-13",
      "publication_date": "2023-09-14",
      "edition": 3745,
      "page_number": 2,
      "page_count": 73,
      "excerpt": "Trecho extraído do documento oficial.",
      "document_id": "dom_20230914_3745",
      "source_url": "URL oficial",
      "chunk_ids": ["dom_3745_p2_c01"]
    }
  ],
  "confidence": "high",
  "refusal_reason": null
}
```

Exemplo de contrato, não resposta produzida pelo sistema.

### 10.5. Validação no backend

O backend deve verificar:

1.  O `document_id` existe no índice.
2.  A URL corresponde à URL oficial registrada para aquele documento.
3.  A edição corresponde ao documento.
4.  A página existe e está entre 1 e o total de páginas.
5.  O `chunk_id` pertence ao documento e à página citados.
6.  O número do ato está presente na evidência ou em metadado validado.
7.  O trecho citado corresponde ao conteúdo armazenado.
8.  Os campos obrigatórios estão completos.

Se o modelo retornar um número não presente nas evidências, rejeitar a
resposta ou remover a identificação do ato e solicitar nova recuperação.
Nunca aceitar o número apenas por ter sido produzido pelo modelo.

### 10.6. Contrato de recusa

Quando não houver evidência suficiente, retornar:

-   que o documento não foi localizado no corpus disponível;
-   o escopo efetivamente pesquisado;
-   os termos ou filtros utilizados, quando úteis;
-   uma sugestão objetiva para reformular a consulta;
-   nenhuma referência fabricada.

Não dizer que o ato não existe no município quando só é possível afirmar
que ele não foi encontrado no índice.

### 10.7. Confiança

Não utilizar apenas a pontuação vetorial como limiar de confiança.

Calibrar o comportamento com:

-   acerto dos três casos positivos;
-   consultas negativas;
-   presença de número e tipo na evidência;
-   consistência entre trechos;
-   qualidade da extração;
-   correspondência entre metadados e PDF.

A recusa deve ser conservadora. É preferível pedir esclarecimento a
apresentar um ato incorreto.

------------------------------------------------------------------------

## 11. Contrato de resposta apresentado ao usuário

Toda resposta bem-sucedida deve conter:

  Campo                   Obrigatório?
  ----------------------- --------------------------
  Tipo do ato             Sim
  Número                  Sim, quando identificado
  Título/ementa           Sim, se disponível
  Data do ato             Quando disponível
  Data de publicação      Sim, se registrada
  Edição do DOM           Sim
  Página                  Sim
  Total de páginas        Se conhecido
  Trecho relevante        Sim
  Link do PDF oficial     Sim
  Página do PDF no link   Sim

O link deve utilizar a URL oficial e o fragmento de página:

``` text
https://.../arquivo.pdf#page=14
```

A numeração precisa ser testada no visualizador utilizado. O link deve
apontar para o PDF oficial, não para uma cópia modificada ou para um
resumo.

### 11.1. Ato revogado

No caso do Decreto Municipal 13.355/2017:

-   retornar o decreto solicitado, pois é o ato citado no contexto do
    caso;
-   sinalizar que foi revogado somente se o corpus ou uma fonte oficial
    complementar indexada sustentar essa informação;
-   não inventar o ato sucessor;
-   se o sucessor não estiver indexado, informar que não foi possível
    identificá-lo no corpus.

A revogação não deve fazer o sistema esconder o texto histórico
solicitado.

------------------------------------------------------------------------

## 12. Interface e experiência de consulta

A interface deve priorizar texto livre.

Fluxo mínimo:

1.  usuário digita uma pergunta;
2.  interface envia a consulta;
3.  sistema informa que está pesquisando;
4.  resultados são apresentados;
5.  resposta exibe ato, edição, página e trecho;
6.  usuário abre o PDF oficial na página correspondente.

A interface não precisa imitar o ChatGPT nem ter orb, voz ou animações.
O requisito central é a confiabilidade da referência.

### 12.1. Estados da interface

-   campo vazio;
-   consulta em andamento;
-   resultado encontrado;
-   múltiplos resultados;
-   pergunta ambígua;
-   nenhum resultado;
-   erro de processamento;
-   PDF indisponível na origem.

### 12.2. Apresentação de múltiplos atos

Se a pergunta puder se referir a mais de um ato:

-   mostrar os candidatos com suas referências;
-   explicar brevemente a diferença;
-   pedir que o usuário escolha ou refine a consulta;
-   não fundir atos distintos em uma resposta única.

### 12.3. PDF

Priorizar abertura direta do PDF oficial em nova aba, com `#page=N`. Não
prometer que todo navegador ou visualizador respeitará o fragmento de
página sem testar.

------------------------------------------------------------------------

## 13. Plano incremental obrigatório

### Etapa 0 --- Mágico de Oz (já existe)

**Situação:** MVP com respostas preparadas para três casos.

Objetivos:

-   demonstrar a dor;
-   demonstrar a proposta de valor;
-   conversar sobre o fluxo de busca;
-   registrar o contrato de resposta esperado.

Não confundir essa etapa com RAG funcional.

### Etapa 1 --- RAG com os três PDFs

Implementar:

1.  ingestão explícita dos três documentos;
2.  extração por página;
3.  validação da qualidade do texto;
4.  chunking;
5.  metadados;
6.  BM25/FTS5;
7.  recuperação;
8.  geração local opcional;
9.  validação de evidências;
10. resposta com citação;
11. PDF oficial na página;
12. testes positivos e negativos.

**Critério para avançar:** os três atos devem ser recuperados
corretamente mais de uma vez, sem resposta pré-gravada, com edição e
página corretas, e as consultas negativas devem recusar ou desambiguar
corretamente.

### Etapa 2 --- Corpus maior

Somente depois de a etapa 1 passar:

-   ampliar o histórico;
-   priorizar edições relacionadas à saúde;
-   avaliar expansão para o restante do município;
-   adicionar embeddings;
-   implementar recuperação híbrida;
-   criar rotina incremental de atualização;
-   monitorar falhas de OCR;
-   controlar duplicações e versões.

### Etapa 3 --- Robustez

-   melhorar identificação de atos;
-   tratar melhor documentos antigos;
-   detectar possíveis atos revogados quando houver evidência;
-   melhorar desambiguação;
-   avaliar desempenho com consultas variadas;
-   otimizar tempo e memória;
-   melhorar acessibilidade e usabilidade.

### O que não fazer antes da etapa 1

-   crawler completo;
-   alertas;
-   voz;
-   agentes;
-   fine-tuning;
-   reranking complexo;
-   banco vetorial hospedado;
-   infraestrutura distribuída;
-   outros municípios;
-   integração com sistemas internos.

------------------------------------------------------------------------

## 14. Plano de avaliação

A avaliação deve ser repetível e automatizada. Não depende de inventar
participantes ou testers.

### 14.1. Três casos-ouro

#### Caso A --- nomeação / início do exercício

Pergunta:

> Preciso do decreto de nomeação dos membros do Conselho Municipal de
> Saúde publicado no Diário Oficial para confirmar a data da posse e o
> início do exercício.

Esperado:

-   Ato: Decreto Municipal 17.052/2023.
-   Ementa: nomeia membros do Conselho Municipal de Saúde, gestão
    2023/2025.
-   Data do ato: 13/09/2023.
-   Publicação: 14/09/2023.
-   Edição: 3.745.
-   Página: 2.
-   Total: 73 páginas.

PDF:
https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2023/09/do_20230914_3745.pdf

#### Caso B --- portaria / cadastro

Pergunta:

> Preciso da Portaria GS da Secretaria de Saúde que instituiu a Sala de
> Situação das Arboviroses para atualizar o cadastro dos representantes
> da comissão na unidade.

Esperado:

-   Ato: Portaria GS 87/2024.
-   Ementa: constitui a Sala de Situação das Arboviroses no âmbito da
    Secretaria Municipal de Saúde de Bauru.
-   Data do ato: 02/02/2024.
-   Publicação: 03/02/2024.
-   Edição: 3.800.
-   Página: 14.
-   Total: 55 páginas.

PDF:
https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2024/02/do_20240203_3800.pdf

#### Caso C --- decreto citado em ofício

Pergunta:

> Recebi um ofício da saúde citando o decreto que regulamenta o Sistema
> de Negociação Permanente e a Mesa Setorial. Preciso do texto oficial
> para responder.

Esperado:

-   Ato: Decreto Municipal 13.355/2017.
-   Ementa: regulamenta o Sistema de Negociação Permanente, base da Mesa
    Setorial da Saúde.
-   Data do ato: 13/03/2017.
-   Publicação: 14/03/2017.
-   Edição: 2.803.
-   Página: 1.
-   Total: 20 páginas.
-   Sinalização: revogado posteriormente pelo Decreto 16.742/2023,
    somente se a informação estiver sustentada por fonte oficial
    disponível no corpus.

PDF:
https://www2.bauru.sp.gov.br/arquivos/sist_diariooficial/2017/03/do_20170314_2803.pdf

### 14.2. Consultas de falha

Criar `failure_cases.json` com os seguintes cenários:

  -----------------------------------------------------------------------
  Cenário                 Exemplo                 Resultado esperado
  ----------------------- ----------------------- -----------------------
  Ato inexistente         Portaria com número     Recusar, sem criar
                          inventado               referência

  Município errado        Ato de outro município  Informar o escopo Bauru

  Pergunta vaga           "Preciso daquela        Pedir detalhes
                          publicação antiga"      

  Dois atos misturados    Pergunta com dois       Separar ou desambiguar
                          assuntos                

  Ofício interno          "Encontre o ofício      Informar que documentos
                          enviado por um          internos não fazem
                          servidor"               parte do corpus

  Ato revogado            Solicitar decreto       Retornar o ato pedido e
                          histórico revogado      sinalizar situação com
                                                  evidência

  Termo coloquial         "Aquela portaria da     Recuperar se houver
                          dengue"                 evidência ou pedir
                                                  esclarecimento
  -----------------------------------------------------------------------

### 14.3. Métricas

  Métrica            Como medir
  ------------------ ------------------------------------------------------
  Acerto do ato      Tipo, número e edição correspondem ao esperado
  Acerto da página   Página corresponde ao PDF oficial
  PDF                Link abre o documento na página indicada
  Segurança          Quantidade de atos inventados; meta zero
  Tempo              Tempo entre consulta e localização do documento
  Consistência       Cada ato-ouro aparece corretamente mais de uma vez
  Recusa             Consultas sem evidência não produzem atos fabricados

### 14.4. Critério de aprovação

A etapa 1 passa quando:

-   os três casos são recuperados sem respostas pré-programadas;
-   cada ato aparece corretamente mais de uma vez;
-   número, edição e página estão corretos;
-   o trecho recuperado sustenta a resposta;
-   o PDF oficial abre na página indicada;
-   consultas negativas não fabricam atos;
-   ambiguidades são tratadas com esclarecimento ou apresentação de
    candidatos.

Referência de tempo: várias buscas em até cinco minutos cada. O
formulário relatou buscas de uma a três horas em alguns casos, mas a
avaliação técnica deve medir o sistema de forma independente.

Uma recusa correta conta como acerto de segurança, não como recuperação
de documento.

------------------------------------------------------------------------

## 15. Organização do trabalho entre três integrantes

A divisão abaixo é uma proposta de responsabilidade principal. Todos
devem revisar contratos e participar dos testes integrados.

### Integrante 1 --- ingestão e processamento documental

Responsabilidades:

-   download dos PDFs;
-   validação e hash;
-   extração por página;
-   identificação de páginas sem texto;
-   OCR;
-   normalização;
-   chunking;
-   metadados documentais.

Entregáveis:

-   PDFs originais organizados;
-   arquivos extraídos por página;
-   chunks padronizados;
-   testes de ingestão e extração.

### Integrante 2 --- indexação e RAG

Responsabilidades:

-   estrutura SQLite;
-   FTS5/BM25;
-   embeddings locais, na fase seguinte;
-   recuperação;
-   combinação híbrida;
-   integração com Ollama;
-   validação de resposta e evidências.

Entregáveis:

-   índice pesquisável;
-   mecanismo de retrieval;
-   geração controlada;
-   testes de recuperação e recusa.

### Integrante 3 --- interface e integração

Responsabilidades:

-   interface de consulta;
-   estados de carregamento e erro;
-   apresentação de resultados;
-   link para PDF na página;
-   integração com API;
-   publicação estática gratuita.

Entregáveis:

-   interface funcional;
-   integração com o backend;
-   demonstração do fluxo completo;
-   publicação do frontend, se adequada.

### Trabalho conjunto

-   definir contrato JSON;
-   revisar os três casos-ouro;
-   testar consultas negativas;
-   conferir PDFs;
-   decidir quando a etapa 1 passou.

### Contratos entre integrantes

Antes de desenvolver em paralelo, definir:

1.  formato de documento extraído;
2.  formato de chunk;
3.  campos de metadados;
4.  entrada e saída do mecanismo de busca;
5.  formato da resposta da API;
6.  comportamento de erro e recusa.

Isso reduz retrabalho e dependência de implementações internas de cada
integrante.

------------------------------------------------------------------------

## 16. Cronograma sugerido

Estimativa de quatro semanas, com trabalho paralelo. O prazo depende da
familiaridade da equipe com Python, PDF, busca textual e integração web.

  -----------------------------------------------------------------------
  Semana                  Atividades              Entrega
  ----------------------- ----------------------- -----------------------
  1                       Repositório, contratos, PDFs processados
                          download, extração e    
                          testes de páginas       

  2                       Chunking, SQLite/FTS5   Busca textual funcional
                          ou BM25 e recuperação   

  3                       Validação de            RAG local funcional
                          evidências, Ollama      
                          opcional e API          

  4                       Interface, PDF,         MVP demonstrável
                          consultas negativas,    
                          avaliação e publicação  
  -----------------------------------------------------------------------

Estimativa grosseira: **90 a 120 horas de trabalho conjunto**,
distribuídas entre os três integrantes. Não é uma estimativa de custo
financeiro.

### 16.1. Critérios por semana

**Semana 1**

-   três PDFs baixados e validados;
-   texto extraído por página;
-   páginas 2, 14 e 1 localizáveis;
-   dados estruturados gerados.

**Semana 2**

-   chunks com metadados;
-   busca textual executável;
-   recuperação dos três atos;
-   resultados ligados às páginas originais.

**Semana 3**

-   contrato de resposta;
-   validação no backend;
-   recusa de consulta sem evidência;
-   geração local integrada, se o hardware permitir.

**Semana 4**

-   interface conectada;
-   PDF na página;
-   avaliação dos casos positivos e negativos;
-   documentação de reprodução;
-   publicação gratuita ou demonstração local.

------------------------------------------------------------------------

## 17. Primeira sprint: tarefas executáveis

A primeira sprint deve terminar com documentos extraídos e pesquisáveis,
não com um chat completo.

### Checklist

-   [ ] Criar repositório Git.
-   [ ] Criar estrutura inicial de diretórios.
-   [ ] Configurar ambiente Python e dependências.
-   [ ] Criar `.gitignore`.
-   [ ] Definir contrato JSON de documento.
-   [ ] Definir contrato JSON de página.
-   [ ] Definir contrato JSON de chunk.
-   [ ] Registrar as três URLs oficiais.
-   [ ] Implementar download dos PDFs.
-   [ ] Validar assinatura e integridade dos arquivos.
-   [ ] Calcular SHA-256.
-   [ ] Extrair texto com PyMuPDF.
-   [ ] Registrar número total de páginas.
-   [ ] Identificar páginas sem texto utilizável.
-   [ ] Verificar visualmente as páginas relevantes.
-   [ ] Criar os três casos-ouro em JSON.
-   [ ] Implementar chunking inicial.
-   [ ] Criar índice textual.
-   [ ] Executar primeiras consultas de recuperação.

### Critério de entrega da sprint

Um comando reproduzível deve:

1.  ler os três PDFs;
2.  extrair todas as páginas;
3.  gerar arquivos estruturados;
4.  preservar número de página;
5.  identificar as páginas 2, 14 e 1;
6.  permitir localizar os três atos no texto extraído;
7.  não duplicar documentos quando executado novamente.

Se o texto extraído estiver incorreto, interromper a evolução do
pipeline e corrigir a extração antes de adicionar geração por LLM.

------------------------------------------------------------------------

## 18. Riscos e mitigação

  -----------------------------------------------------------------------
  Risco                   Consequência            Mitigação
  ----------------------- ----------------------- -----------------------
  Alucinação jurídica     Resposta administrativa Evidências obrigatórias
                          incorreta               e validação

  PDF escaneado           Busca sem texto         OCR por página e
                                                  revisão

  Mudança de URL          Falha de ingestão       Coleta controlada e
                                                  logs

  Mudança de layout       Extração incorreta      Testes de regressão

  LGPD                    Indexação indevida      Somente documentos
                                                  oficiais públicos

  Ato revogado            Apresentação            Sinalização somente com
                          desatualizada           fonte

  Página errada           Referência não          Teste do link e da
                          verificável             página

  Embeddings pesados      Lentidão ou falta de    Medir modelo local e
                          memória                 adiar se necessário

  Free tier alterado      Publicação indisponível Modo local reproduzível

  Corpus grande           Índice pesado           Lotes, filtros e
                                                  publicação seletiva

  Busca oficial já        Pouco ganho adicional   Comparar resultados e
  resolve                                         tempo

  Querido Diário não      Fonte alternativa       Manter PDF oficial como
  cobre o recorte         insuficiente            fonte da verdade
  esperado                                        

  Alertas pagos           Custo incompatível      Não integrar no MVP

  LLM local lento         Experiência ruim        Busca semântica e
                                                  resposta estruturada
                                                  sem LLM como fallback
  -----------------------------------------------------------------------

### 18.1. Risco de custo zero

Não assumir que qualquer serviço gratuito continuará gratuito. O sistema
precisa continuar executável localmente caso a hospedagem pública deixe
de ser suficiente.

Não adotar:

-   API paga com crédito inicial;
-   banco de dados cujo plano gratuito expire;
-   hospedagem que exija upgrade para manter a aplicação;
-   armazenamento com cobrança por tráfego;
-   serviço de embeddings cobrado por token;
-   serviço de OCR pago;
-   LLM remoto pago.

Se um fornecedor mudar seus termos, o projeto deve poder continuar em
modo local ou estático simplificado.

------------------------------------------------------------------------

## 19. Alternativas existentes e diferencial a testar

Alternativas que devem ser respeitadas:

1.  Buscador do Diário Oficial de Bauru.
2.  Querido Diário --- na última checagem pública relatada pelo grupo,
    Bauru não aparecia no nível 3 da lista.
3.  Alertas pagos do tipo doradar.
4.  Portal da Prefeitura, sistemas internos, e-mail, arquivos, busca na
    web e colegas, que fazem parte do improviso relatado.

Não afirmar que essas alternativas são incapazes de resolver o problema
sem testá-las.

Comparar o Ofício Claro com o buscador oficial em tarefas equivalentes:

-   pergunta sem número do ato;
-   localizar ato antigo;
-   localizar publicação por assunto;
-   abrir a página correta;
-   tempo para chegar ao documento;
-   capacidade de reconhecer quando não há resultado.

O diferencial a demonstrar é a localização do ato a partir da
necessidade descrita em linguagem natural, com referência oficial
verificável.

------------------------------------------------------------------------

## 20. Decisões técnicas: o que adotar e o que adiar

  Decisão                 Recomendação                    Motivo
  ----------------------- ------------------------------- ----------------------------------
  Python para ingestão    Adotar                          Ecossistema de PDF e NLP
  PyMuPDF                 Adotar                          Extração por página
  Tesseract               Adotar quando necessário        OCR local
  SQLite                  Adotar                          Simples e sem servidor
  FTS5/BM25               Adotar primeiro                 Busca lexical direta
  Sentence Transformers   Adotar depois                   Busca semântica local
  FAISS                   Avaliar depois                  Só se o volume justificar
  Ollama                  Opcional na etapa 1             Geração local sem API paga
  FastAPI                 Adotar para modo local          API simples
  GitHub Pages            Adotar para frontend estático   Publicação gratuita
  PostgreSQL              Adiar                           Não necessário no corpus inicial
  Redis                   Não usar no MVP                 Complexidade sem benefício
  Docker                  Opcional                        Não é requisito
  LangChain               Adiar                           Pipeline direto é mais simples
  Google ADK              Não usar no MVP                 Não há necessidade de agente
  Reranker                Adiar                           Medir retrieval primeiro
  Fine-tuning             Não usar                        Não necessário
  Crawler amplo           Adiar                           Primeiro validar três PDFs
  Voz e alertas           Fora do MVP                     Não resolvem o risco principal

### 20.1. Por que não começar com LangChain ou ADK?

O pipeline inicial é previsível: coletar, extrair, dividir, indexar,
recuperar, validar e responder. Implementar diretamente essas etapas
permite controlar cada componente e facilita depuração.

Frameworks de orquestração podem ser avaliados futuramente se o fluxo
crescer e sua abstração trouxer benefício real. Não são pré-requisitos
para construir RAG.

------------------------------------------------------------------------

## 21. Estimativa de esforço e limites

Estimativa para o recorte inicial:

  Atividade                   Horas aproximadas
  ------------------------- -------------------
  Repositório e contratos                     6
  Coleta e validação                          8
  Extração e OCR básico                      12
  Normalização e chunking                    12
  Indexação e BM25                           12
  Retrieval e integração                     12
  Geração e validação                        12
  Interface e PDF                            12
  Testes e documentação                      14
  **Total aproximado**                  **100**

A estimativa está dentro da faixa de 90 a 120 horas do grupo e não
representa custo financeiro.

### O que cabe no MVP

-   três PDFs;
-   extração por página;
-   chunking;
-   busca lexical;
-   geração local opcional;
-   contrato de resposta;
-   validação;
-   interface básica;
-   link para PDF;
-   testes positivos e negativos.

### O que fica para depois

-   histórico municipal amplo;
-   atualização automatizada robusta;
-   classificação completa de atos;
-   OCR em grande escala;
-   recuperação híbrida refinada;
-   reranking;
-   monitoramento de produção;
-   alertas;
-   integração institucional.

Não afirmar que o valor de desenvolvimento de R\$ 5.000,00 do briefing
será efetivamente gasto. O trabalho será executado pelo próprio grupo e
a restrição atual é não incorrer em despesas.

------------------------------------------------------------------------

## 22. Critérios de aceite do MVP

O MVP será considerado tecnicamente demonstrável quando:

-   [ ] Os três PDFs oficiais forem processados.
-   [ ] O texto for preservado por página.
-   [ ] Os três atos forem recuperados sem respostas gravadas.
-   [ ] A resposta contiver tipo, número, edição e página corretos.
-   [ ] O trecho sustentar a identificação do ato.
-   [ ] A URL apontar para o PDF oficial.
-   [ ] O PDF abrir na página indicada.
-   [ ] O sistema recusar consultas sem evidência.
-   [ ] O sistema não inventar ato, edição ou página.
-   [ ] A consulta ambígua pedir esclarecimento.
-   [ ] O caso do ato revogado for tratado com cautela.
-   [ ] A execução local estiver documentada.
-   [ ] A demonstração não depender de API paga.
-   [ ] A publicação, se utilizada, tiver custo efetivo de R\$ 0,00.

------------------------------------------------------------------------

## 23. Primeiras decisões a fechar pelo grupo

Antes de iniciar a implementação em paralelo, realizar uma reunião
técnica curta para definir:

1.  Linguagem e versão do Python.
2.  Gerenciador de dependências.
3.  Formato definitivo dos JSONs de documento, página, chunk e resposta.
4.  Uso inicial de SQLite FTS5 ou implementação BM25.
5.  Como armazenar os PDFs localmente sem subir arquivos desnecessários
    ao Git.
6.  Como os integrantes executarão o pipeline.
7.  Como será feita a revisão dos resultados extraídos.
8.  Qual computador será usado para testar Ollama, se necessário.
9.  Como o frontend receberá resultados durante o desenvolvimento.
10. Como será comprovado que toda a solução continua utilizável sem
    serviços pagos.

As decisões devem ser registradas em `docs/decisions.md`, incluindo
alternativas consideradas e motivo da escolha.

------------------------------------------------------------------------

## 24. Referências técnicas oficiais

-   Portal da Prefeitura de Bauru: https://www2.bauru.sp.gov.br/
-   PyMuPDF: https://pymupdf.readthedocs.io/
-   Tesseract OCR: https://github.com/tesseract-ocr/tesseract
-   SQLite FTS5: https://www.sqlite.org/fts5.html
-   Sentence Transformers: https://www.sbert.net/
-   FAISS: https://github.com/facebookresearch/faiss
-   Ollama: https://ollama.com/
-   FastAPI: https://fastapi.tiangolo.com/
-   GitHub Pages: https://pages.github.com/
-   Documentação GitHub Pages: https://docs.github.com/en/pages
-   Hugging Face Spaces: https://huggingface.co/docs/hub/spaces-overview

Verificar documentação, licenças e limites gratuitos antes de adotar
cada ferramenta. A lista é uma base técnica, não uma garantia de que
todo serviço de terceiros será gratuito para sempre.

------------------------------------------------------------------------

## 25. Diretriz final de execução

A prioridade do Ofício Claro não é ter um chat sofisticado, um modelo
grande ou um corpus extenso.

A prioridade é provar que o sistema consegue:

1.  receber uma pergunta sem o número do ato;
2.  localizar o documento correto entre os PDFs;
3.  recuperar o trecho que sustenta a resposta;
4.  identificar edição e página;
5.  abrir o PDF oficial exatamente na página citada;
6.  recusar quando não houver evidência.

**Ordem de construção definitiva:**

1.  Repositório e contratos.
2.  Ingestão dos três PDFs.
3.  Extração por página.
4.  Chunking e metadados.
5.  Busca lexical.
6.  Testes dos três casos-ouro.
7.  Validação de evidências e recusa.
8.  Geração local com Ollama, se viável.
9.  Interface e integração.
10. PDF oficial na página correta.
11. Avaliação completa.
12. Publicação gratuita.
13. Expansão do corpus somente após aprovação da etapa 1.

O primeiro marco de sucesso é um pipeline reproduzível que encontre os
três atos sem respostas pré-programadas. Todo o restante deve ser
construído a partir dessa evidência.

**Restrição permanente do projeto: custo total de hospedagem e operação
= R\$ 0,00.**
