# Все проверки одной командой (аудит, шаг 9). То же гоняет GitHub Actions (.github/workflows/checks.yml).
#   make check        — всё: линтеры и тесты сервера и фронта
#   make test-server  — pytest в том же образе, что и прод (Python 3.12, Pillow и т. д.)
.PHONY: check lint test-server test-front

check: lint test-server test-front

lint:
	venv/bin/ruff check .
	cd frontend && npx eslint .

test-server:
	docker build -q -t overwatch-test . >/dev/null
	docker run --rm -e PYTHONDONTWRITEBYTECODE=1 -v "$(CURDIR):/app" -w /app overwatch-test \
		sh -c "pip install -q --disable-pip-version-check -r requirements-dev.txt && python -m pytest -q -p no:cacheprovider"

test-front:
	cd frontend && npm test
