.PHONY: test test-py test-go test-ts mcp tools playground remote go-stats

test: test-py test-go test-ts

test-py:
	pytest -v packages/py-tools/tests

test-go:
	cd packages/go-core && go test -v ./...

test-ts:
	cd packages/ts-web && npm test

mcp:
	python3 packages/py-tools/mcp_server.py --root .

tools:
	python3 packages/py-tools/agent_runner.py --list-tools

playground:
	node packages/ts-web/src/playground.mjs

remote:
	python3 packages/py-tools/remote_gateway.py --root .

go-stats:
	cd packages/go-core && go run ./cmd/lat-core stats --root ../..
