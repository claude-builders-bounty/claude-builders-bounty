## Summary of changes
This PR fixes #7625. When `view cache` is on, a cached `View` keeps the path it resolved and the engine function it chose, so later changes to the views directory, default engine, engine functions or the `View` class were ignored. The change empties `app.cache` when `views`, `view engine` or `view` change in `app.set`. It removes affected entries when `app.engine` replaces an existing engine. Mounted sub-apps also re-check the default engine and engine function on each cache hit in `app.render`. Seven tests are added in `test/app.render.js`.

## Identified risks
- **Sub-apps miss parent changes to `views` and `view` (lib/application.js ~561-566).** The cache-hit check compares only `view.defaultEngine` and `view.engine`. A mounted child reads its settings from the parent through the prototype chain. If the parent calls `app.set('views', â€¦)` or `app.set('view', â€¦)`, only the parent's cache is cleared. The child keeps serving the old resolved path or the old `View` instance. The PR description says mounted apps "check inherited settings on a cache hit", but that is only partly true. No test covers a parent changing `views`.
- **Custom `View` classes in sub-apps are skipped.** The check requires `view instanceof View`, so a sub-app with a custom `view` setting never notices when the parent replaces an engine or default engine. This is the same stale-cache bug for a less common setup.
- **`app.set` and `app.engine` clear the cache in different ways.** `app.set` assigns a new object to `this.cache` (lines ~368-372), while `app.engine` deletes keys from the existing object. Code that keeps a reference to `app.cache`, or inspects and clears it, sees different behaviour depending on which setter ran. With `app.set`, its reference silently stops being the live cache. Clearing the existing object in place in both places would keep the identity stable.
- **Any engine replacement throws away every custom cache entry (lines ~304-311).** `!(view instanceof View)` deletes all non-`View` entries, even when they don't use the replaced extension. This is safe, but apps that register engines on the fly will lose more cache entries than needed. It should be documented as intended.
- **Cache hits can be dropped without need.** In sub-apps, changing `view engine` drops cached views that were looked up with an explicit extension (for example `user.tmpl`), whose resolution doesn't depend on the default engine. In `app.set`, any array `views` value always clears the whole cache, even when it is unchanged. Both only cost performance and are rare at runtime.
- **The `View` â†’ `ViewConstructor` rename is required (lines ~571-573).** Without it, the function-scoped `var View` in `render` would shadow the module-level `View`, and the new `instanceof View` check would throw a TypeError. The rename is correct, but later edits must keep it that way.
- **Behaviour change.** Apps that called `app.set('views' | 'view engine' | 'view', â€¦)` at runtime while relying on the old cached results will now see re-resolution. That is the intended fix, but the release notes should mention it.

## Improvement suggestions
- In the sub-app cache-hit check, also compare `view.root !== this.get('views')`, and drop the entry when `this.get('view')` has changed. One option is to store the constructor or a settings "generation" number on the cache entry, so any change to inherited settings is caught.
- A more robust option is a version counter that `app.set`/`app.engine` increments and that sub-apps compare against their parents' counters. This would replace the field-by-field comparisons and also cover custom `View` classes.
- Clear the cache in place (delete keys, or a shared `clearViewCache()` helper) in both `app.set` and `app.engine`, so `app.cache` keeps the same object and the two paths behave the same.
- Add tests for:
  - a parent changing `views` after a child has cached a view
  - a parent replacing the `view` constructor
  - a sub-app with a custom `View` class when the parent replaces an engine
  - replacing an engine that the `View` auto-loaded through `require` (the first `app.engine` call after an implicit load should invalidate)
  - `app.engine` for one extension keeping cached entries for other extensions
- In `app.engine`, add a short comment explaining why non-`View` entries are dropped unconditionally.
- The "keep cached views" test checks several no-op calls together. Splitting it, or adding a message to each assertion, would show which call wrongly cleared the cache if it fails.

**Confidence score:** Medium
