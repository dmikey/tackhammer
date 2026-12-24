PYTHON ?= .venv/bin/python

.PHONY: help build run test test-python test-swift
help:
	@printf '%s\n' 'make build       Build Tackhammer.app after setup' \
		'make run         Launch the local build' \
		'make test        Run offline Python and Swift tests' \
		'make test-python Run inference, routing and project action tests' \
		'make test-swift  Check SwiftUI navigation and transcript rendering'

build:
	./workbench/build.sh

run:
	open Tackhammer.app

test: test-python test-swift

test-python:
	"$(PYTHON)" -B -m unittest discover -s tests
	PYTHONPATH="$(CURDIR)/.mcp-sdk" "$(PYTHON)" -B -m unittest discover -s workbench -p 'test_*.py'
	"$(PYTHON)" -B -m experiments.verify_v2

test-swift: test-background-search

.PHONY: test-background-search
test-background-search:
	@set -eu; cd workbench; out=$$(mktemp -d); \
	trap 'rm -f "$$out/Search.swift" "$$out/check"; rmdir "$$out"' EXIT; \
	cat tests/BackgroundSearchSmoke.swift > "$$out/Search.swift"; \
	sed -n '/^\/\/ A read-only search view/,$$p' Browser.swift >> "$$out/Search.swift"; \
	swiftc -parse-as-library "$$out/Search.swift" -o "$$out/check"; \
	"$$out/check"

test-swift:
	@set -eu; cd workbench; out=$$(mktemp -d); \
	trap 'rm -f "$$out/Smoke.swift" "$$out/nav"; rmdir "$$out"' EXIT; \
	sed '/^@main$$/d' EditLab.swift TranscriptSmoke.swift NavigationSmoke.swift > "$$out/Smoke.swift"; \
	echo '@main struct Smoke { @MainActor static func main() throws { try TranscriptSmoke.main(); try NavigationSmoke.main() } }' >> "$$out/Smoke.swift"; \
	swiftc -parse-as-library "$$out/Smoke.swift" CodingTasks.swift Transcript.swift Browser.swift Extensions.swift WorkspacePane.swift ScheduledTasks.swift Bots.swift LocalMedia.swift Recordings.swift Artifacts.swift SandboxCleanup.swift -o "$$out/nav"; \
	"$$out/nav"

.PHONY: test-harness
HARNESS_RUNTIME ?= .
test-harness:
	PYTHONPATH="$(HARNESS_RUNTIME)/workbench:$(HARNESS_RUNTIME):$(HARNESS_RUNTIME)/MCP:workbench" "$(PYTHON)" -B -m unittest test_goal_runner test_goal_readback test_goal_lookup test_autonomy test_threaded_tools test_retrieval test_turn_vectors test_response_loop test_agent_mcp test_turn_planner test_plan_review test_live_lookup
	PYTHONPATH="$(HARNESS_RUNTIME)/workbench:$(HARNESS_RUNTIME):workbench" "$(PYTHON)" -B -m benchmark_retrieval
	PYTHONPATH="$(HARNESS_RUNTIME)/workbench:$(HARNESS_RUNTIME):$(HARNESS_RUNTIME)/MCP:workbench" "$(PYTHON)" -B -m evaluate_harness
	PYTHONPATH="$(HARNESS_RUNTIME)/workbench:$(HARNESS_RUNTIME):$(HARNESS_RUNTIME)/MCP:workbench" "$(PYTHON)" -B -m evaluate_restart
