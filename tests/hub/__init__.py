"""
The reader of a hub's stated cases, version 3 of the case format, for a Python port of the ltr8
family: ``suite.py``, the reader; ``hub_tests.py``, the tests a port runs over its own library
through its adapter; ``made_up.py``, a library of the tests' own; and ``test_reader.py``, the
reader's own tests over it.

Every file of this directory is one file in every Python port of the family, the same bytes in
each. They are kept in ltr8-io/ltr8-datetime-python, ``tests/hub/``, changed there, and copied
from there at a commit the manager names; no port changes its copy. A port's own adapter, and the
test that runs the suite through it, are beside this directory, in ``tests/``.
"""
