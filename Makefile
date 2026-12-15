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
	"$(PYTHON)" -B -m unittest discover -s workbench -p 'test_*.py'
	"$(PYTHON)" -B -m experiments.verify_v2

test-swift:
	@set -eu; cd workbench; out=$$(mktemp -d); \
	trap 'rm -f "$$out/transcript" "$$out/EditLab.swift" "$$out/nav"; rmdir "$$out"' EXIT; \
	swiftc -parse-as-library Transcript.swift TranscriptSmoke.swift -o "$$out/transcript"; \
	"$$out/transcript"; \
	sed '/^@main$$/d' EditLab.swift > "$$out/EditLab.swift"; \
	swiftc -parse-as-library "$$out/EditLab.swift" Transcript.swift Browser.swift Extensions.swift WorkspacePane.swift ScheduledTasks.swift NavigationSmoke.swift -o "$$out/nav"; \
	"$$out/nav"
