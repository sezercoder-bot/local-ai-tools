.PHONY: test test-py test-go test-ts mcp tools playground remote doctor build-go go-stats go-hash go-pack pipeline

test: test-py test-go test-ts

test-py:
	pytest -v packages/py-tools/tests

test-go:
	cd packages/go-core && go test -race -v ./...

test-ts:
	cd packages/ts-web && npm test

mcp:
	python3 packages/py-tools/mcp_server.py --root .

tools:
	python3 packages/py-tools/agent_runner.py --list-tools

pipeline:
	python3 local_ai_tools.py pipeline examples/pipeline.json

playground:
	node packages/ts-web/src/playground.mjs

remote:
	python3 packages/py-tools/remote_gateway.py --root .

doctor:
	python3 scripts/doctor.py

build-go:
	mkdir -p packages/go-core/bin
	cd packages/go-core && go build -o bin/lat-core ./cmd/lat-core

go-stats:
	cd packages/go-core && go run ./cmd/lat-core stats --root ../..

go-hash:
	cd packages/go-core && go run ./cmd/lat-core hash-index --root ../..

go-pack:
	cd packages/go-core && go run ./cmd/lat-core pack-context --root ../.. --budget 4096
