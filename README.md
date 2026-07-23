# PharmaBrain KnowledgeOS

PharmaBrain KnowledgeOS is a multi-source pharmacological knowledge graph and retrieval-constrained LLM question answering system for drug discovery and translational pharmacology.

The project integrates heterogeneous biomedical resources into a layered data architecture, builds a Neo4j knowledge graph and Qdrant vector index, and exposes natural language workflows for drug-target-disease-clinical evidence exploration.

## Key Features

- Multi-source biomedical data integration with Bronze / Silver / Gold layers
- Source-specific SQLite silver-layer databases
- Neo4j knowledge graph for structured pharmacological relationships
- Qdrant vector index for semantic entity retrieval
- Retrieval-constrained LLM question answering
- Template-first query routing for reliable high-frequency questions
- LLM-generated Cypher, graph traversal, and vector retrieval fallbacks
- Short-term conversational memory for multi-turn entity reference resolution
- Gradio-based Web UI with login, registration, query history, feedback, and report generation
- Result export for downstream analysis and documentation

## Architecture

`	ext
Raw biomedical databases
        |
        v
Bronze layer: raw files, metadata, checksums, versions
        |
        v
Silver layer: source-specific SQLite databases
        |
        v
Gold layer: Neo4j knowledge graph + Qdrant vector index
        |
        v
Application layer: Gradio UI + QueryEngine + LLM providers + reports
`

## Main Modules

| Path | Description |
|---|---|
| main.py | Bronze/Silver data pipeline entry point |
| dapters/ | Source-specific data adapters |
| core/ | Shared Bronze/Silver base classes and logging |
| gold/kg/ | Knowledge graph exporters and Neo4j import scripts |
| gold/vector/ | Vector text builders and Qdrant indexers |
| pp/ | Web app, query engine, retrievers, LLM providers, user management |
| pp/query_library/ | Template query library for reliable common questions |
| config/ | Pipeline path settings |
| docs/ | Deployment and GitHub preparation notes |

## What Is Not Included in GitHub

Large generated artifacts are intentionally excluded from the repository:

- Raw downloaded datasets: data/raw/
- Silver SQLite databases: data/silver/
- Neo4j database files: data/neo4j/
- Qdrant storage: data/qdrant/
- Gold-layer KG CSV exports: gold/kg/csv/
- Local embedding models: gold/vector/models/
- User database, logs, downloads, temporary files, and API keys

These artifacts should be regenerated locally or stored in separate data/model storage.

## Quick Start

`ash
conda create -n knowledgeos python=3.11
conda activate knowledgeos
pip install -r requirements.txt
cp app/config.yaml.example app/config.yaml
python -m app.ui.app
`

Neo4j and Qdrant must be available before graph/vector retrieval.

## Build Data Layers

`ash
python main.py
python -m gold.kg.run_export
python -m gold.kg.run_import --run --csv-root /csv
python -m gold.vector.run_index
`

## Query Strategies

| Strategy | Description |
|---|---|
| uto | Template first, then Cypher / graph / vector fallback |
| 	emplate | Use query-library templates only |
| cypher | Ask LLM to generate Cypher over Neo4j |
| graph | Vector entity recall followed by graph traversal |
| ector | Semantic vector retrieval only |

## Example Questions

- EGFR靶点有哪些高活性小分子？
- HER2靶点有哪些ADC药物？
- 乳腺癌相关的临床试验有哪些？
- STAT3相关通路有哪些？
- 它的临床试验有哪些？

## Documentation

- Application manual: pp/README.md
- System design: pp/DESIGN.md
- Program description: 项目文章撰写/gpt/PharmaBrain程序说明文档.md
- Figure generation scripts: 项目文章撰写/gpt/图片构建/scripts/per_figure/

## Security Notes

Do not commit real API keys, database passwords, user databases, logs, downloaded datasets, Neo4j files, Qdrant storage, or embedding model files.

Use pp/config.yaml.example and .env.example as templates only.

## License

No open-source license has been selected yet. Add a LICENSE file before public release if this repository will be made public.
