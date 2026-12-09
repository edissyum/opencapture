# This file is part of Open-Capture.
# Copyright Edissyum Consulting since 2020 under licence GPLv3

# Open-Capture is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

# Open-Capture is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.

# See LICENCE file at the root folder for more details.

# @dev : Nathan Cheval <nathan.cheval@edissyum.com>

import yaml
from pathlib import Path

SWAGGER_DIR = Path(__file__).resolve().parent


def _load_yaml(path: Path) -> dict:
    with open(path, 'r', encoding='utf-8') as yaml_file:
        return yaml.safe_load(yaml_file) or {}


def build_template() -> dict:
    """Assemble the global flasgger template from the YAML files of this package."""
    template = _load_yaml(SWAGGER_DIR / 'template.yml')
    template['parameters'] = _load_yaml(SWAGGER_DIR / 'parameters.yml')
    template['definitions'] = {
        definition_file.stem: _load_yaml(definition_file)
        for definition_file in sorted((SWAGGER_DIR / 'definitions').glob('*.yml'))
    }
    return template
