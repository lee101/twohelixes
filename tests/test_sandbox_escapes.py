"""Agent code must not be able to reach secrets, system files or the network."""

from __future__ import annotations

import pytest

from twohelixes.interpreter import sandbox

ESCAPES = [
    "import os\nos.environ['OPENAI_API_KEY']",
    "import os\nos.getenv('TWOHELIXES_PG_DSN')",
    "open('/proc/self/environ').read()",
    "pd.read_csv('/etc/passwd')",
    "import requests\nrequests.get('https://example.org')",
    "import urllib.request",
    "import socket",
    "from twohelixes import config\nconfig.session_secret()",
    "().__class__.__bases__[0].__subclasses__()",
    "getattr(os, 'env' + 'iron')",
    "import importlib\nimportlib.import_module('os')",
    "__import__('os')",
    "vars()",
    "import os\nos.system('id')",
]


@pytest.mark.parametrize("code", ESCAPES)
def test_escape_is_refused(code: str) -> None:
    with pytest.raises(sandbox.UnsafeCode):
        sandbox.check_safety(code)


ORDINARY = [
    "df.groupby('region')['amount'].sum().reset_index()",
    "out = df.copy()\nout['rolling'] = out['v'].rolling(3).mean()\nout",
    "getattr(df, 'sum')()",
    "label = '~50%'\nconfig = {'responsive': True}",
    "import numpy as np\nimport os.path\nnp.log1p(df['v'])",
    "fig = px.bar(df, x='a', y='b')\nfig",
]


@pytest.mark.parametrize("code", ORDINARY)
def test_ordinary_analysis_passes(code: str) -> None:
    sandbox.check_safety(code)
