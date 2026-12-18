"""The suite exercises the single-user app: the persistent ``daniel`` workspace and the presets.

That behaviour is an explicit opt-in (``suite_storage_config.local_single_user_mode``). Tests about sign-in off or on
clear the variable themselves. ``tests/__init__.py`` sets it too, for ``python -m unittest``.
"""

import os

os.environ.setdefault("MUSIC_LOCAL_SINGLE_USER", "1")
