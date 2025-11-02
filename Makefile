SHELL := /bin/bash
ROOT  := /mnt/d/iioksana
VENV  := $(ROOT)/.venv
BIN   := $(VENV)/bin

export PIP_CACHE_DIR=$(ROOT)/.cache/pip
export HF_HOME=$(ROOT)/.cache/hf
export TRANSFORMERS_CACHE=$(ROOT)/.cache/hf
export SENTENCE_TRANSFORMERS_HOME=$(ROOT)/.cache/sentencetransformers

.PHONY: init deps run worker migrate seeds reindex export docker-up docker-down fmt test

init:
	python3 -m venv $(VENV)
	$(BIN)/pip install -U pip
	$(BIN)/pip install -e .[dev]
	@echo "✅ init done"

deps:
	$(BIN)/pip install -e .[dev]

run:
	cd $(ROOT) && $(BIN)/python -m apps.bot.bot_main

worker:
	cd $(ROOT) && $(BIN)/python -m apps.workers.queue_worker

migrate:
	$(BIN)/python -m alembic -c $(ROOT)/data/migrations/alembic.ini upgrade head

seeds:
	$(ROOT)/scripts/make_demo_data.sh

reindex:
	$(ROOT)/scripts/reindex_all.sh

export:
	@if [ -z "$(CHAT)" ]; then echo "usage: make export CHAT=<chat_id> [FMT=jsonl|csv]"; exit 1; fi
	$(ROOT)/scripts/export_chat.sh $(CHAT) $(FMT)

docker-up:
	cd $(ROOT)/docker && docker compose up -d --build

docker-down:
	cd $(ROOT)/docker && docker compose down

fmt:
	-$(BIN)/isort .
	-$(BIN)/black .

test:

ui:
	cd /mnt/d/iioksana && $(BIN)/uvicorn apps.ui.server:app --host 127.0.0.1 --port 8787 --reload
