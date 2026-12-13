XML_VERSION := $(shell sed -nE 's|.*<version>([^<]*).*|\1|p' package.xml)
TOML_VERSION := $(shell sed -nE 's|^version = "([^"]*)"|\1|p' pyproject.toml)


release:
ifneq ($(XML_VERSION),$(TOML_VERSION))
	@echo Versions inconsistent $(XML_VERSION) != $(TOML_VERSION)
	@false
endif
	git archive HEAD --format zip --output "Blueprints-v$(XML_VERSION).zip"
