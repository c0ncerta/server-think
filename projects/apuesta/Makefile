.PHONY: check-repo-hygiene test-api test-web build-web generate-types verify security-baseline security-host security-backup

check-repo-hygiene:
	./scripts/ci/check_repo_hygiene.sh

test-api:
	./scripts/ci/run_api_tests.sh

test-web:
	./scripts/ci/run_web_checks.sh test

build-web:
	./scripts/ci/run_web_checks.sh build

generate-types:
	cd apps/web && npm run generate:types

verify: check-repo-hygiene test-api test-web build-web

security-baseline:
	./scripts/ops/check_security_baseline.sh

security-host:
	./scripts/ops/check_host_hardening.sh

security-backup:
	./scripts/ops/check_backup_posture.sh
