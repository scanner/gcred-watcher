ROOT_DIR := $(shell git rev-parse --show-toplevel 2>/dev/null || pwd)

TOOL_NAME := gcred-watcher
LABEL := com.apricot.$(TOOL_NAME)
DOMAIN := gui/$(shell id -u)
PLIST_SRC := $(ROOT_DIR)/launchd/$(TOOL_NAME).plist.in
PLIST := $(HOME)/Library/LaunchAgents/$(LABEL).plist
LOG := $(HOME)/Library/Logs/$(TOOL_NAME).log

# The agent runs a copy of the script, so that switching branches or
# editing the working tree does not change what starts at the next login.
#
INSTALL_DIR := $(HOME)/.local/share/$(TOOL_NAME)
SCRIPT := $(INSTALL_DIR)/gcred_watcher.py

# launchd's PATH does not include uv's directory, so the plist names uv by
# its absolute path, resolved here from the PATH `make install` runs with.
#
UV := $(shell command -v uv 2>/dev/null)

.PHONY: run install uninstall status agent-stop require-uv help

run: require-uv ## Run the menu bar app from the working tree (Ctrl-C to stop)
	"$(UV)" run --script "$(ROOT_DIR)/gcred_watcher.py"

# `uv sync --script` builds the script's environment in uv's cache now,
# so that starting at login does not need the network.
#
install: require-uv agent-stop ## Install the app, and start it now and at every login
	@mkdir -p "$(INSTALL_DIR)" "$(dir $(PLIST))" "$(dir $(LOG))"
	install -m 0644 "$(ROOT_DIR)/gcred_watcher.py" "$(SCRIPT)"
	"$(UV)" sync --script "$(SCRIPT)"
	sed -e 's|@LABEL@|$(LABEL)|g' \
	    -e 's|@UV@|$(UV)|g' \
	    -e 's|@SCRIPT@|$(SCRIPT)|g' \
	    -e 's|@INSTALL_DIR@|$(INSTALL_DIR)|g' \
	    -e 's|@LOG@|$(LOG)|g' \
	    "$(PLIST_SRC)" > "$(PLIST)"
	plutil -lint "$(PLIST)"
	launchctl bootstrap $(DOMAIN) "$(PLIST)"
	@echo "Installed and started $(LABEL)."

uninstall: agent-stop ## Stop the app and remove the LaunchAgent and the installed copy
	rm -f "$(PLIST)"
	rm -rf "$(INSTALL_DIR)"
	@echo "Uninstalled $(LABEL)."

status: ## Show whether the LaunchAgent is loaded and running
	@if launchctl print $(DOMAIN)/$(LABEL) >/dev/null 2>&1; then \
	  launchctl print $(DOMAIN)/$(LABEL) \
	    | awk '/^\t(state|pid|last exit code) = /'; \
	else \
	  echo "$(LABEL) is not loaded"; \
	fi

# Unloads the agent if it is loaded, then waits for launchd to finish
# tearing it down: a bootstrap issued while that is still in progress
# fails with "Input/output error".
#
agent-stop:
	@if launchctl print $(DOMAIN)/$(LABEL) >/dev/null 2>&1; then \
	  launchctl bootout $(DOMAIN)/$(LABEL) || true; \
	  for i in 1 2 3 4 5 6 7 8 9 10; do \
	    launchctl print $(DOMAIN)/$(LABEL) >/dev/null 2>&1 || break; \
	    sleep 0.5; \
	  done; \
	fi

require-uv:
	@if [ -z "$(UV)" ]; then \
	  echo "uv not found on PATH; see https://docs.astral.sh/uv/" >&2; \
	  exit 1; \
	fi

help: ## Show this help
	@grep -hE '^[A-Za-z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'
