## Summary of changes
This pull request adds a popitem() override to RequestsCookieJar in src/requests/cookies.py, because the inherited MutableMapping version always raised KeyError: __iter__ yields Cookie objects, not names. The new method takes the first cookie from the iterator and removes only that cookie with CookieJar.clear(domain, path, name), then returns its (name, value) pair, so other cookies with the same name on other domains or paths are kept. Three regression tests in tests/test_requests.py cover normal popping, cookies that share a name across domains, and the KeyError raised on an empty jar.

## Identified risks
- In src/requests/cookies.py, popitem() reads the first cookie with next(iter(self)) and then calls self.clear(...), and each call takes _cookies_lock separately, so the pair is not atomic: if another thread removes the same cookie in between, clear() raises a KeyError that wrongly suggests the jar is empty.
- CookieJar iteration walks domains and paths in sorted key order, so RequestsCookieJar.popitem() removes cookies in that sorted order, not in LIFO order like dict.popitem(); code that assumes dict-like LIFO behavior could be surprised.
- CookieJar.clear() leaves empty domain and path dictionaries inside _cookies after the last cookie under them is removed; this does no harm to correctness, but repeated popitem() calls can leave a sparse internal structure behind.
- Behavior compatibility: code that previously caught the KeyError from popitem() on non-empty jars, perhaps as a workaround, will now see cookies actually removed, though this is unlikely to matter in practice.

## Improvement suggestions
- Run the select-and-remove step in popitem() under self._cookies_lock, or catch a KeyError from self.clear(...) and retry, so concurrent use cannot produce a misleading error.
- Remove test_cookie_popitem_on_empty_jar_raises_keyerror from tests/test_requests.py, since test_cookie_popitem already asserts pytest.raises(KeyError) on the emptied jar, or drop that final assertion from test_cookie_popitem instead.
- Add a test where two cookies share a name and domain but have different paths, to show that popitem() removes only the selected path entry.
- State in the popitem() docstring that the removal order follows the jar's iteration order (sorted by domain and path) and is not LIFO, so callers do not rely on dict semantics.
- Add a HISTORY.md entry for the bug fix, and update the PR description, which mentions only one regression test while the diff adds three.

**Confidence score:** High
