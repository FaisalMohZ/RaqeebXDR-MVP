SHELL := /bin/sh

.PHONY: phase status validate validate-phase ps up down restart reset demo logs health train-ml test-detections clean-demo create-indices

phase:
	@echo "Current phase: Phase 1 - Foundation Runtime"

status:
	@docker compose ps

up:
	@docker compose up -d

down:
	@docker compose down

restart:
	@docker compose restart

ps:
	@docker compose ps

logs:
	@if [ -z "$(SERVICE)" ]; then echo "Usage: make logs SERVICE=dashboard-api"; exit 1; fi
	@docker compose logs $(SERVICE) --tail=100

health:
	@curl -fsS http://localhost:8080/api/health/services | python3 -m json.tool

create-indices:
	@./scripts/create_indices.sh

validate:
	@./scripts/validate_phase01.sh

validate-phase:
	@if [ -z "$(PHASE)" ]; then echo "Usage: make validate-phase PHASE=phase01"; exit 1; fi
	@if [ "$(PHASE)" = "phase01" ]; then ./scripts/validate_phase01.sh; else echo "Validation for $(PHASE) is not implemented here."; exit 1; fi

reset:
	@echo "Not available in Phase 1."

demo:
	@echo "Not available in Phase 1."

train-ml:
	@echo "Not available in Phase 1."

test-detections:
	@echo "Not available in Phase 1."

clean-demo:
	@echo "Not available in Phase 1."
