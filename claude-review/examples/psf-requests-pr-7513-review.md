## Summary of changes
This PR overrides RequestsCookieJar.popitem() in src/requests/cookies.py, because the popitem() inherited from MutableMapping always raised KeyError: the jar's __iter__ yields Cookie objects rather than names. The new method takes the first Cookie from iteration, removes only that cookie with CookieJar.clear(domain, path, name), and returns a (name, value) tuple, raising KeyError only when the jar is empty. Three regression tests in tests/test_requests.py cover the basic pop sequence, two same-named cookies on different domains, and the empty jar.

## Identified risks
- The PR description says the fix uses iteritems(), but src/requests/cookies.py actually calls next(iter(self)) and self.clear(...), so reviewers and maintainers may misunderstand how it works.
- In src/requests/cookies.py, reading the next cookie and calling self.clear(cookie.domain, cookie.path, cookie.name) are two separate steps with no synchronization between them: on CPython 3.12 neither CookieJar.__iter__ (deepvalues over the _cookies dict) nor CookieJar.clear() acquires _cookies_lock, so if another thread removes that cookie in between, clear() raises a raw KeyError for the domain, path or name instead of a clear popitem error.
- Unlike dict.popitem(), the order is not LIFO: CookieJar.__iter__ is deepvalues over the _cookies mapping, so cookies come out in dict insertion order (on CPython 3.12.10 a cookie set on z.example is popped before one set on a.example), and callers who expect dict-like last-in-first-out behaviour will get a different cookie.
- Other inherited MutableMapping helpers that depend on __iter__ returning keys, such as Mapping.__eq__ and Mapping.values on the base class, may still behave unexpectedly; this PR fixes only popitem, so the inconsistency in the class remains.

## Improvement suggestions
- Update the PR description to match the implementation (clear by domain, path and name rather than iteritems()), and keep the comment in src/requests/cookies.py that explains why del self[name] is avoided.
- Remove the duplicate empty-jar assertion at the end of test_cookie_popitem, since test_cookie_popitem_on_empty_jar_raises_keyerror already covers that case.
- In test_cookie_popitem_removes_only_the_selected_cookie, also assert the remaining cookie's domain differs from the popped one, so the test proves the exact cookie was removed rather than only checking values.
- Add a test that sets a cookie with a non-default path and a domain, pops it, and checks the jar is empty, to show that clear() receives the correct path and domain.
- Consider wrapping the select-and-clear sequence in a try/except KeyError that retries or re-raises with a clear popitem message, so concurrent use does not leak confusing internal KeyErrors.
- Document in the popitem docstring that removal order follows the jar's iteration order, which is dict insertion order (deepvalues over _cookies) and not LIFO, so callers do not rely on dict.popitem() ordering.

**Confidence score:** High
