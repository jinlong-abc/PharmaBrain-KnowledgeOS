# GitHub Preparation Guide

This document describes how to prepare PharmaBrain KnowledgeOS for a GitHub repository.

## 1. Repository Scope

The GitHub repository should contain source code, configuration examples, documentation, query templates, and reproducible scripts.

Do not include generated or private artifacts:

- Raw downloaded datasets: data/raw/
- Silver SQLite databases: data/silver/
- Neo4j database files: data/neo4j/
- Qdrant storage: data/qdrant/
- Gold KG CSV exports: gold/kg/csv/
- Local embedding models: gold/vector/models/
- User database: pp/data/pharma_users.db
- Runtime logs: logs/, *.log
- API keys or real passwords: pp/config.yaml, .env
- Large binary caches: *.pkl, *.zip, *.gz, *.db

## 2. Recommended Repository Name

Suggested names:

- PharmaBrain-KnowledgeOS
- pharmabrain-knowledgeos
- PharmaBrain

## 3. Before Pushing

Run these checks:

`ash
git status --short
find . -type f -size +50M -not -path './.git/*'
grep -RInE 'sk-[A-Za-z0-9]|api_key|password|SECRET|TOKEN' --exclude-dir=.git .
`

Review any findings before pushing.

## 4. Create a Clean Export Copy

A clean export copy can be created using sync with excludes:

`ash
rsync -a ./ /home/wjl/pharmabrain_github_ready/PharmaBrain-KnowledgeOS/ \
  --exclude='.git/' \
  --exclude='data/raw/' \
  --exclude='data/silver/' \
  --exclude='data/neo4j/' \
  --exclude='data/qdrant/' \
  --exclude='gold/kg/csv/' \
  --exclude='gold/vector/models/' \
  --exclude='app/config.yaml' \
  --exclude='app/data/pharma_users.db*' \
  --exclude='logs/' \
  --exclude='*.log' \
  --exclude='*.db' \
  --exclude='*.pkl' \
  --exclude='*.zip' \
  --exclude='*.gz'
`

## 5. Initialize and Push

`ash
cd /home/wjl/pharmabrain_github_ready/PharmaBrain-KnowledgeOS
git init
git add .
git commit -m 'Initial public source release'
git branch -M main
git remote add origin git@github.com:jinlong-abc/PharmaBrain-KnowledgeOS.git
git push -u origin main
`

Create the GitHub repository first under the jinlong-abc account, then use its actual SSH or HTTPS URL.

## 6. License

No open-source license has been selected yet. If the repository will be public, add a LICENSE file before release. Common options include MIT, Apache-2.0, and GPL-3.0. Choose according to the intended reuse policy.
